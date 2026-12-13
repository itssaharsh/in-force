"""Every provision one amending Act changed: the graph walked backwards, from the Act along AMENDED_BY.

The website uses this, and bench/whole.py counts its lists. It was written after both tests were scored, and none of the
six methods in them calls it.
"""
import asyncio
import re
from collections import defaultdict

from bench.harness.corpus import order

from .plan import Plan
from .query import GraphSearch, difference

LIST, SIZE = 12_000, 1200   # shortcut: the list takes at most half of the shared source limit and names every change; the texts that fit come after it, in order. Pick them by the question if that falls short


def plain(name: str) -> str:
    return name.replace("’", "'").removeprefix("The ").strip()


async def instruments(graph) -> dict[str, list[str]]:
    """The names of the Acts and orders that amended something. "The X Order" and "X Order" are one."""
    out = defaultdict(list)
    for row in (await graph.run_cypher("MATCH (n:Instrument) RETURN n.name AS name")).rows:
        out[plain(row["name"])].append(row["name"])
    return dict(out)


def amending(question: str, known, held) -> str | None:
    """The amending Act a question names. An Act whose text we hold is the one being asked about, so it does not count."""
    text = re.sub(r"\bFA (\d{4})\b", r"Finance Act \1", question.replace("’", "'"))
    for name in sorted({*known, *held}, key=len, reverse=True):
        found = re.search(rf"(?<!\w){re.escape(name)}(?!\w)(?!(?: \([^)]*\))+ (?:Order|Regulations|Rules)\b)", text, re.I)
        if found and name not in held:
            return name
        text = text[:found.start()] + "|" + text[found.end():] if found else text
    return None


def notes(found: list[tuple[str, str | None, str | None]]) -> list[dict]:
    """One provision's changes by one Act, from (wording's date, date of the change, detail). Later wordings print the
    same note again, so after the first wording only a date later than it counts."""
    first, seen = min(start for start, *_ in found), {}
    for start, date, detail in sorted(found, key=lambda x: (x[0], x[1] or "")):
        if start == first or (date and date > first):
            seen.setdefault(date, {"date": date, "detail": detail, "shown": start})
    return list(seen.values())


async def changed_by(search: GraphSearch, names: list[str], plan: Plan) -> list[dict]:
    """Each provision the Act changed, its notes, and its text before and after."""
    found, corpus = defaultdict(list), search.corpus
    for got in await asyncio.gather(*(search.walk("Instrument", n, types=["AMENDED_BY"], direction="in") for n in names)):
        wording = {x.entity.id: x.entity.name for x in got.neighbors} if got else {}
        for r in got.relations if got else []:
            ref, start = wording[r.from_entity].rsplit(", wording from ", 1)
            found[ref].append((start, r.properties.get("date"), r.properties.get("detail")))
    places = plan.parts or plan.schedules
    for keep in (lambda r: r.split(", ")[0] in plan.acts, lambda r: corpus.by_ref[r] in places, lambda r: r in plan.provisions):
        found = {r: n for r, n in found.items() if keep(r)} or found

    async def row(ref: str) -> dict:
        made, place = notes(found[ref]), corpus.by_ref[ref]
        earlier = [d for d in corpus.dates(place) if d < made[0]["shown"]]
        both = await asyncio.gather(*(search.wording(ref, d) for d in ([earlier[-1]] if earlier else []) + [made[-1]["shown"]]))
        wordings = [{"from": w["from"], "until": w.get("until"), "starts": w.get("starts"), "repealed": bool(w.get("repealed")), "title": w["title"], "text": w["text"], "made_by": []} for w in both if w]
        return {"ref": ref, "name": corpus.name_of[ref], "notes": made, "new": bool(earlier) and not both[0], "held": bool(earlier), "versions": corpus.dates(place), "wordings": wordings}

    return await asyncio.gather(*(row(r) for r in sorted(found, key=lambda r: (corpus.by_ref[r].split(", ")[0], order(r.rsplit(" ", 1)[1])))))


def blocks(act: str, rows: list[dict], asked: tuple[str, ...] = ()) -> list[str]:
    """The whole list as one source, then the text of each change. It says so when the Acts asked about have none."""
    none = [a for a in asked if not any(r["ref"].startswith(f"{a}, ") for r in rows)]
    def line(r: dict) -> str:
        return f"{r['name']}: {r['wordings'][-1]['title']}" if r["wordings"] else r["name"]

    listed = [f"- {line(r)}. " + "; ".join((f"From {n['date']}: " if n["date"] else "") + (n["detail"] or "amended") for n in r["notes"]) for r in rows]
    listed = [x[:LIST // len(rows)] for x in listed]
    out = []
    for r in rows:
        if r["held"] and r["wordings"]:
            old, new = ("" if r["new"] else r["wordings"][0]["text"]), r["wordings"][-1]["text"]
            before, after = difference(old, new, SIZE)
            what = "; ".join((f"from {n['date']}: " if n["date"] else "") + (n["detail"] or "amended") for n in r["notes"])
            out.append("\n".join([line(r), f"Changed by the {act}, {what}", "The texts are from the versions before and after. Any other difference between them was made by another Act", *([f"Before:\n{before}"] if before else []), *([f"After:\n{after}"] if after else [])]))
    return ["\n".join([f"Every provision changed by the {act}", f"{len(rows)} in the Parts held here, from the note each one prints" + (f". The {act} changed nothing in the {' or the '.join(none)} held here" if none else ""), *listed]), *out]
