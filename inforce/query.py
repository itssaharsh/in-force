"""Answer a lookup from the graph: the version in force, its history, what changed, who amended it, and what it refers to.

Every fact here is read from the graph by walking relations. `path` records each step, so the page can draw it.
"""
import difflib
from dataclasses import dataclass, field

import numpy as np
from selfgraph import NotFoundError, entity_id

from bench.harness.corpus import order
from bench.harness.index import Index

from .plan import Plan
from .structure import Corpus, version_name

HISTORY, CHANGE, HITS = 5000, 2400, 12


@dataclass
class Found:
    blocks: list[str] = field(default_factory=list)
    path: list[dict] = field(default_factory=list)

    def step(self, kind: str, start: str, relation: str, end: str, **more) -> None:
        item = {"kind": kind, "from": start, "relation": relation, "to": end, **more}
        if item not in self.path:
            self.path.append(item)


def allowed(index: Index, corpus: Corpus, plan: Plan) -> np.ndarray | None:
    """Chunks that belong to the planned Parts and, when the question gives dates, to the versions in force on them."""
    when = [d for d in (plan.date, plan.start, plan.end) if d]
    if not when and not plan.parts:
        return None
    want: dict[str, set[str] | None] = {}
    for place in plan.parts or corpus.parts:
        want[place] = {v for d in when if (v := corpus.in_force(place, d))} if when else None
    place_of = [corpus.place_of[c.key] for c in index.chunks]
    return np.array([p in want and (want[p] is None or not want[p].isdisjoint(c.versions)) for p, c in zip(place_of, index.chunks)])


def difference(old: str, new: str, size: int = CHANGE) -> tuple[str, str]:
    """Only the lines that differ, so a long section does not hide a one-word change."""
    a, b, before, after = old.split("\n"), new.split("\n"), [], []
    for op, i, j, k, m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "equal":
            before += a[i:j]
            after += b[k:m]
    return "\n".join(before)[:size], "\n".join(after)[:size]


class GraphSearch:
    def __init__(self, graph, corpus: Corpus, index: Index, titles: dict[str, str]):
        self.graph, self.corpus, self.index, self.titles = graph, corpus, index, titles

    async def walk(self, kind: str, name: str, **kw):
        try:
            return await self.graph.neighbors(entity_id(kind, name), limit=1000, **kw)
        except NotFoundError:
            return None

    async def timeline(self, place: str) -> tuple[list[str], list[dict]]:
        """Two hops from the Part: its versions, then the provisions that changed in each, oldest first."""
        got = await self.walk("Part", place, types=["VERSION_OF", "CHANGED_IN"], direction="in", depth=2)
        if not got:
            return [], []
        names = {x.entity.id: x.entity.name for x in got.neighbors}
        dates = sorted(r.properties["date"] for r in got.relations if r.type == "VERSION_OF")
        changed = [{"ref": names[r.from_entity], **r.properties} for r in got.relations if r.type == "CHANGED_IN"]
        return dates, sorted(changed, key=lambda c: (c["date"], order(c["ref"].rsplit(" ", 1)[1])))

    async def amended(self, ref: str, as_of: str | None) -> list[dict]:
        got = await self.walk("Provision", ref, types=["AMENDED_BY"], direction="out", as_of=as_of)
        names = {x.entity.id: x.entity.name for x in got.neighbors} if got else {}
        return sorted(({"by": names.get(r.to_entity, r.to_entity), **r.properties} for r in (got.relations if got else [])), key=lambda x: x.get("date") or "")

    async def refers(self, ref: str, as_of: str | None) -> list[str]:
        got = await self.walk("Provision", ref, types=["REFERS_TO"], direction="out", as_of=as_of)
        return [x.entity.name for x in got.neighbors if x.entity.name in self.corpus.by_ref] if got else []

    def span(self, ref: str, version: str) -> tuple[str, str | None]:
        """From which version this exact text ran, and the version that ended it."""
        place = self.corpus.by_ref[ref]
        dates, now = self.corpus.dates(place), self.corpus.text(ref, version)
        at = dates.index(version)
        first = last = at
        while first and (p := self.corpus.text(ref, dates[first - 1])) and p.digest == now.digest:
            first -= 1
        while last + 1 < len(dates) and (p := self.corpus.text(ref, dates[last + 1])) and p.digest == now.digest:
            last += 1
        return dates[first], dates[last + 1] if last + 1 < len(dates) else None

    def text_block(self, ref: str, version: str, only: str | None = None) -> str | None:
        p = self.corpus.text(ref, version)
        if not p:
            return None
        start, end = self.span(ref, version)
        until = f"until the version dated {end}" if end else "and is in the latest version"
        return f"{p.name}: {p.title}\nThis text applies from the version dated {start} {until}\n{only or p.text}"

    def history(self, place: str, dates: list[str], changed: list[dict], found: Found) -> None:
        title = f" ({self.titles[place]})" if self.titles.get(place) else ""
        lines = [f"Version history of {place}{title}", f"{len(dates)} version{'s' * (len(dates) != 1)}, dated {', '.join(dates)}"]
        for a, b in zip(dates, dates[1:]):
            what = [c for c in changed if c["date"] == b and c["kind"] != "notes only"]
            names = ", ".join(f"{c['ref'].split(', ', 1)[1]} {c['kind']}" for c in what) or "editorial notes only"
            lines.append(f"The version dated {b} replaced the version dated {a}: {names}")
            found.step("version", version_name(place, b), "REPLACES", version_name(place, a), date=b)
        block = "\n".join(lines)
        found.blocks.append(block if len(block) <= HISTORY else "\n".join(x[:400] for x in lines)[:HISTORY])

    async def change_blocks(self, place: str, dates: list[str], changed: list[dict], plan: Plan, question: str, found: Found) -> None:
        low, high = plan.start or "", plan.end or plan.date or "9999"
        if plan.start and plan.start not in dates:
            low = self.corpus.in_force(place, plan.start) or ""
        window = [d for d in dates[1:] if low < d <= high]
        if not plan.start and (plan.date or plan.end) and window:
            window = window if plan.provisions else window[-1:]      # "what changed in the version of ..." means its last step
        items = [c for c in changed if c["date"] in window and (not plan.provisions or c["ref"] in plan.provisions)]
        items = [c for c in items if c["kind"] != "notes only"] or items
        blocks = []
        for c in items[:60]:
            old, new = self.corpus.text(c["ref"], c["previous"]), self.corpus.text(c["ref"], c["date"])
            before, after = difference(old.text if old else "", new.text if new else "")
            name = (new or old)
            lines = [f"{name.name}: {name.title}", f"{c['kind'].capitalize()} in the version dated {c['date']}, which replaced the version dated {c['previous']}"]
            notes = [a for a in await self.amended(c["ref"], c["date"]) if (a.get("date") or c["date"]) > c["previous"]]
            lines += [f"Amended by {a['by']}" + (f", in effect from {a['date']}" if a.get("date") else "") + (f": {a['detail']}" if a.get("detail") else "") for a in notes[:8]]
            lines += [f"Before:\n{before}"] if before else []
            lines += [f"After:\n{after}"] if after else []
            blocks.append((c, notes, "\n".join(lines)))
        if len(blocks) > 1:
            score = self.index.models.rerank(question, [b[:1800] for *_, b in blocks])
            blocks = [b for _, b in sorted(zip(score, blocks), key=lambda x: -x[0])]
        for c, notes, block in blocks:
            found.blocks.append(block)
            found.step("change", c["ref"], "CHANGED_IN", version_name(place, c["date"]), date=c["date"], what=c["kind"])
            for a in notes[:3]:
                found.step("amendment", c["ref"], "AMENDED_BY", a["by"], date=a.get("date"), what=a.get("detail"))

    async def run(self, question: str, plan: Plan, edges: bool = True) -> Found:
        found, texts = Found(), Found()
        as_of = plan.date or plan.end
        hits = self.index.hybrid(plan.search if plan.parts else question, allowed=allowed(self.index, self.corpus, plan))[:HITS]
        places = list(plan.parts) or list(dict.fromkeys(self.corpus.place_of[self.index.chunks[i].key] for i in hits[:3]))[:1]
        used: set[tuple] = set()

        async def add(ref: str, version: str | None, only: str | None = None) -> None:
            if version and (ref, version, only) not in used and (block := self.text_block(ref, version, only)):
                used.add((ref, version, only))
                texts.blocks.append(block)
                texts.step("text", ref, "IN_FORCE_IN", version_name(self.corpus.by_ref[ref], version), date=version)

        for ref in plan.provisions:
            place = self.corpus.by_ref[ref]
            for d in dict.fromkeys([plan.date, plan.start, plan.end] if (plan.date or plan.start or plan.end) else [None]):
                if d or not (plan.date or plan.start or plan.end):
                    await add(ref, self.corpus.in_force(place, d))
        for i in hits:
            c = self.index.chunks[i]
            ref, place = self.corpus.ref_of[c.key], self.corpus.place_of[c.key]
            now = self.corpus.in_force(place, as_of)
            version = now if now in c.versions else c.versions[-1]
            if not as_of and now not in c.versions:
                continue                    # no date asked: an older text of the same provision would only confuse
            whole = self.corpus.text(ref, version)
            await add(ref, version, None if whole and len(whole.text) <= 3000 else c.text)
        if not edges:
            return texts
        if {"versions", "changes"} & set(plan.needs):
            for place in places:
                dates, changed = await self.timeline(place)
                if dates:
                    self.history(place, dates, changed, found)
                if dates and "changes" in plan.needs:
                    await self.change_blocks(place, dates, changed, plan, question, found)
        refs = [r for r in dict.fromkeys(list(plan.provisions) + [s["from"] for s in texts.path])][:3]
        linked = Found()
        for ref in refs:
            for other in (await self.refers(ref, as_of))[:6]:
                place = self.corpus.by_ref[other]
                if (v := self.corpus.in_force(place, as_of)) and not any(u[0] == other for u in used) and (block := self.text_block(other, v)):
                    used.add((other, v, None))
                    linked.blocks.append(f"{block[:1800]}")
                    linked.step("reference", ref, "REFERS_TO", other, date=v)
        if "text" in plan.needs and "changes" not in plan.needs:
            order = (texts, found, linked)
        else:
            order = (found, texts, linked)
        out = Found()
        for part in order:
            out.blocks += part.blocks
            out.path += part.path
        return out
