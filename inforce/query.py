"""Answer a lookup from the graph: the version in force, its history, what changed, who amended it, and what it refers to.

Every fact here is read from the graph by walking relations. `path` records each step, so the page can draw it.
"""
import asyncio
import difflib
from dataclasses import dataclass, field

import numpy as np
from selfgraph import NotFoundError, entity_id

from bench.harness.corpus import order
from bench.harness.index import Index

from .plan import Plan
from .structure import Corpus, version_name, wording_name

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
    """Chunks from the Parts or Acts the question names and, when it gives dates, from the versions in force on them."""
    when = [d for d in (plan.date, plan.start, plan.end) if d]
    if not when and not plan.parts and not plan.acts:
        return None
    places = plan.parts or [x for x in corpus.parts if not plan.acts or x.split(", ")[0] in plan.acts]
    want: dict[str, set[str] | None] = {}
    for place in places:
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


def late(wordings: list[dict], date: str | None) -> dict | None:
    """A change that was already law on `date`, though the first version that shows it is dated later."""
    for w in wordings:
        for a in w["made_by"]:
            if date and a["date"] <= date < w["from"]:
                return {"by": a["by"], "date": a["date"], "shown_from": w["from"]}
    return None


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

    async def wording(self, ref: str, date: str | None) -> dict | None:
        """The text of a provision on a date: SelfGraph retired every earlier wording when the next one started."""
        got = await self.walk("Provision", ref, types=["HAS_WORDING"], direction="out", as_of=date)
        found = got.neighbors[0].entity if got and got.neighbors else None
        if not found:
            return None
        now = {"ref": ref, "name": found.name, **found.properties}
        return None if now.get("until") and (not date or date >= now["until"]) else now       # removed from the Act by then

    def stored(self, ref: str, date: str | None) -> dict | None:
        """The same text from a plain table, for the ablation that walks no relation."""
        place = self.corpus.by_ref[ref]
        when = self.corpus.in_force(place, date)
        run = next((r for r in self.corpus.wordings(place)[ref] if when and r[0] <= when and (not r[1] or when < r[1])), None)
        return {"ref": ref, "name": wording_name(ref, run[0]), "from": run[0], "until": run[1], "title": run[2].title, "text": run[2].text} if run else None

    async def linked(self, wording: str) -> tuple[list[dict], list[str]]:
        """What one wording states: the Acts that amended it, and the provisions it refers to."""
        got = await self.walk("Wording", wording, types=["AMENDED_BY", "REFERS_TO"], direction="out")
        names = {x.entity.id: x.entity.name for x in got.neighbors} if got else {}
        relations = got.relations if got else []
        amended = [{"by": names[r.to_entity], **r.properties} for r in relations if r.type == "AMENDED_BY"]
        refers = [names[r.to_entity] for r in relations if r.type == "REFERS_TO" and names[r.to_entity] in self.corpus.by_ref]
        return sorted(amended, key=lambda x: x.get("date") or ""), refers

    def text_block(self, w: dict, only: str | None = None) -> str:
        until = f"until the version dated {w['until']}" if w.get("until") else "and is in the latest version"
        return f"{self.corpus.name_of[w['ref']]}: {w['title']}\nThis text applies from the version dated {w['from']} {until}\n{only or w['text']}"

    async def life(self, ref: str) -> dict:
        """Every wording a provision has had and the Acts that made each one, for the page to draw."""
        dates = self.corpus.dates(self.corpus.by_ref[ref])
        seen = {w["name"]: w for w in await asyncio.gather(*(self.wording(ref, d) for d in dates)) if w}
        wordings, before = [], ""
        for name, w in seen.items():
            new = [a for a in (await self.linked(name))[0] if before < (a.get("date") or "") <= w["from"]]
            wordings.append({"from": w["from"], "until": w.get("until"), "title": w["title"], "text": w["text"], "made_by": new if before else []})
            before = w["from"]
        return {"ref": ref, "versions": dates, "wordings": wordings}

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
            old, new = await asyncio.gather(self.wording(c["ref"], c["previous"]), self.wording(c["ref"], c["date"]))
            before, after = difference(old["text"] if old else "", new["text"] if new else "")
            lines = [f"{self.corpus.name_of[c['ref']]}: {(new or old)['title']}", f"{c['kind'].capitalize()} in the version dated {c['date']}, which replaced the version dated {c['previous']}"]
            notes = [a for a in (await self.linked(new["name"]))[0] if (a.get("date") or c["date"]) > c["previous"]] if new else []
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
        used: dict[tuple, None] = {}

        async def add(ref: str, date: str | None, only: str | None = None) -> None:
            w = await self.wording(ref, date) if edges else self.stored(ref, date)
            if w and (w["name"], only) not in used:
                used[w["name"], only] = None
                texts.blocks.append(self.text_block(w, only))
                texts.step("text", ref, "HAS_WORDING", w["name"], date=w["from"], until=w.get("until"))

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
        linked, seen = Found(), {name for name, _ in used}
        for source in list(dict.fromkeys(name for name, _ in used))[:3]:
            for other in (await self.linked(source))[1][:6]:
                w = await self.wording(other, as_of)
                if w and w["name"] not in seen:
                    seen.add(w["name"])
                    linked.blocks.append(self.text_block(w)[:1800])
                    linked.step("reference", source, "REFERS_TO", other, date=w["from"])
        if "text" in plan.needs and "changes" not in plan.needs:
            order = (texts, found, linked)
        else:
            order = (found, texts, linked)
        out = Found()
        for part in order:
            out.blocks += part.blocks
            out.path += part.path
        return out
