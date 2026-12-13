"""Answer a lookup from the graph: the version in force, its history, what changed, who amended it, and what it refers to.

Every fact here is read from the graph by walking relations. `path` records each step, so the page can draw it.
"""
import asyncio
import difflib
from bisect import bisect_right
from dataclasses import dataclass, field

import numpy as np
from selfgraph import NotFoundError, entity_id

from bench.harness.corpus import order
from bench.harness.index import Index

from .plan import Plan
from .structure import Corpus, version_name, wording_name

HISTORY, CHANGE, HITS = 5000, 2400, 12
WORDINGS = 12_000           # characters of full texts given for the history of one named provision
FIRST, LINKED = 5, 8        # the best hits come first, then the provisions linked to them, then the other hits


@dataclass
class Found:
    blocks: list[str] = field(default_factory=list)
    path: list[dict] = field(default_factory=list)

    def step(self, kind: str, start: str, relation: str, end: str, **more) -> None:
        item = {"kind": kind, "from": start, "relation": relation, "to": end, **more}
        if item not in self.path:
            self.path.append(item)


def period(corpus: Corpus, place: str, plan: Plan) -> set[str] | None:
    """Every version the question is about: all those in its period, also the one before when it asks what changed, and
    the latest when it gives no date. None means any version, for an undated question about history."""
    if not (plan.date or plan.start or plan.end):
        return None if {"versions", "changes"} & set(plan.needs) else {corpus.in_force(place, None)}
    dates = corpus.dates(place)
    low = plan.start or ("" if plan.end else plan.date)
    high = plan.end or (plan.date if plan.date and plan.date > (plan.start or "") else "9999")
    first = bisect_right(dates, low) - 1 - ("changes" in plan.needs)
    return {*dates[max(first, 0):bisect_right(dates, high)], *([v] if plan.date and (v := corpus.in_force(place, plan.date)) else [])}


def allowed(index: Index, corpus: Corpus, plan: Plan, whole: bool = False) -> np.ndarray | None:
    """Chunks from the Parts or Acts the question names and, when it gives dates, from the versions in force on them.
    `whole` takes every version of the period instead of those at its ends."""
    when = [d for d in (plan.date, plan.start, plan.end) if d]
    if not when and not plan.parts and not plan.acts and not whole:
        return None
    places = plan.parts or plan.schedules or [x for x in corpus.parts if not plan.acts or x.split(", ")[0] in plan.acts]
    want: dict[str, set[str] | None] = {}
    for place in places:
        want[place] = period(corpus, place, plan) if whole else {v for d in when if (v := corpus.in_force(place, d))} if when else None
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


def steps(dates: list[str], plan: Plan) -> list[str]:
    """The versions whose changes the question asks about. "Since 2018" has no end, even when 2018 is also the date wanted."""
    low = max((d for d in dates if d <= plan.start), default="") if plan.start else ""
    high = plan.end or (plan.date if plan.date and plan.date > (plan.start or "") else "9999")
    window = [d for d in dates[1:] if low < d <= high]
    if not plan.start and (plan.date or plan.end) and not plan.provisions:
        return window[-1:]                  # "what changed in the version of ..." means its last step
    return window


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
        return {"ref": ref, "name": wording_name(ref, run[0]), "from": run[0], "until": run[1], "starts": run[2].starts, "title": run[2].title, "text": run[2].text} if run else None

    async def linked(self, wording: str) -> tuple[list[dict], list[str]]:
        """What one wording states: the Acts that amended it, and the provisions it refers to."""
        got = await self.walk("Wording", wording, types=["AMENDED_BY", "REFERS_TO"], direction="out")
        names = {x.entity.id: x.entity.name for x in got.neighbors} if got else {}
        relations = got.relations if got else []
        amended = [{"by": names[r.to_entity], **r.properties} for r in relations if r.type == "AMENDED_BY"]
        refers = [names[r.to_entity] for r in relations if r.type == "REFERS_TO" and names[r.to_entity] in self.corpus.by_ref]
        return sorted(amended, key=lambda x: x.get("date") or ""), refers

    async def around(self, refs: list[str], as_of: str | None) -> list[tuple[str, str, dict]]:
        """Provisions one step from these on REFERS_TO, either way, with the wording of each that applied on the date."""
        edge: dict[str, tuple[str, str]] = {}
        for ref in refs:
            me = await self.wording(ref, as_of)
            for other in (await self.linked(me["name"]))[1] if me else []:
                edge.setdefault(other, (me["name"], other))
            got = await self.walk("Provision", ref, types=["REFERS_TO"], direction="in")
            for x in got.neighbors if got else []:
                until, (other, start) = x.entity.properties.get("until"), x.entity.name.rsplit(", wording from ", 1)
                if start <= as_of and not (until and until <= as_of) if as_of else not until:
                    edge.setdefault(other, (x.entity.name, ref))
        found = [o for o in edge if o not in refs and o in self.corpus.by_ref]
        wordings = await asyncio.gather(*(self.wording(o, as_of) for o in found))
        return [(*edge[o], w) for o, w in zip(found, wordings) if w and not w.get("repealed")]

    def text_block(self, w: dict, only: str | None = None) -> str:
        until = f"until the version dated {w['until']}" if w.get("until") else "and is in the latest version"
        note = f"is printed from the version dated {w['from']} {until}, but was not yet in force: it applies from {w['starts']}" if w.get("starts") else f"applies from the version dated {w['from']} {until}"
        same = [d for d in self.corpus.dates(self.corpus.by_ref[w["ref"]]) if w["from"] <= d and not (w.get("until") and d >= w["until"])]
        also = f". It is the same in the versions dated {', '.join(same)}" if len(same) > 1 else ""
        return f"{self.corpus.name_of[w['ref']]}: {w['title']}\nThis text {note}{also}\n{only or w['text']}"

    async def life(self, ref: str) -> dict:
        """Every wording a provision has had and the Acts that made each one, for the page to draw."""
        dates = self.corpus.dates(self.corpus.by_ref[ref])
        seen = {w["name"]: w for w in await asyncio.gather(*(self.wording(ref, d) for d in dates)) if w}
        wordings, before, named = [], "", set()
        for name, w in seen.items():
            notes = (await self.linked(name))[0]
            new = [a for a in notes if before < (a.get("date") or "") <= w["from"]]
            undated = sorted({a["by"] for a in notes if not a.get("date")} - named)      # changed it too, on a day its note does not give
            wordings.append({"from": w["from"], "until": w.get("until"), "starts": w.get("starts"), "repealed": bool(w.get("repealed")), "title": w["title"], "text": w["text"], "made_by": new if before else [], "undated": undated if before else []})
            before, named = w["from"], named | {a["by"] for a in notes}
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
        window = steps(dates, plan)
        items = [c for c in changed if c["date"] in window]
        items = [c for c in items if c["ref"] in plan.provisions] or items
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
            lines += [] if before or after else ["Its words did not change"]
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
            if w and (w["name"], only) not in used and (w["name"], None) not in used:
                used[w["name"], only] = None
                texts.blocks.append(self.text_block(w, only))
                texts.step("text", ref, "HAS_WORDING", w["name"], date=w["from"], until=w.get("until"))

        history = bool({"versions", "changes"} & set(plan.needs))
        for ref in plan.provisions:
            place = self.corpus.by_ref[ref]
            if edges and history:           # every wording it has had, when they fit
                dates = [d for d in self.corpus.dates(place) if (not plan.start or d >= (self.corpus.in_force(place, plan.start) or "")) and (not plan.end or d <= plan.end)]
                life = {w["name"]: w for w in await asyncio.gather(*(self.wording(ref, d) for d in dates)) if w}
                if sum(len(w["text"]) for w in life.values()) <= WORDINGS:
                    for w in life.values():
                        await add(ref, w["from"])
            for d in dict.fromkeys([plan.date, plan.start, plan.end] if (plan.date or plan.start or plan.end) else [None]):
                if d or not (plan.date or plan.start or plan.end):
                    await add(ref, self.corpus.in_force(place, d))
        named = len(texts.blocks)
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
        if history:
            for place in places:
                dates, changed = await self.timeline(place)
                if dates:
                    self.history(place, dates, changed, found)
                if dates and ("changes" in plan.needs or plan.provisions):
                    await self.change_blocks(place, dates, changed, plan, question, found)
        linked, refs = Found(), list(dict.fromkeys(name.rsplit(", wording from ", 1)[0] for name, _ in used))[:3]
        near = [x for x in await self.around(refs, as_of) if (x[2]["name"], None) not in used]
        if near:
            score = self.index.models.rerank(question, [self.text_block(w)[:1800] for *_, w in near])
            for _, (start, end, w) in sorted(zip(score, near), key=lambda x: -x[0])[:LINKED]:
                linked.blocks.append(self.text_block(w)[:3000])
                linked.step("reference", start, "REFERS_TO", end, date=w["from"])
        first = max(FIRST, named)
        out = Found(path=found.path + texts.path + linked.path)       # the history first, when the question asks for one
        out.blocks = list(dict.fromkeys(found.blocks + texts.blocks[:first] + linked.blocks + texts.blocks[first:]))
        return out
