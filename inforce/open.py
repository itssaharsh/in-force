"""Two pages of the site that call no model: one section through time, and everything one Act changed.

Both are read straight from the graph, so they cost nothing and still work when the day's question budget is used up.
`python -m inforce.open <file>` writes the lists the page offers to pick from.
"""
import asyncio
import json
import sys
from collections import defaultdict
from pathlib import Path

from bench.harness.corpus import load, order

from .act import changed_by, instruments
from .build import connect
from .dates import by_notes, on, stepping
from .plan import Plan, part_titles
from .query import GraphSearch, late
from .read_all import CORPUS
from .structure import Corpus

ALL = Plan((), (), (), None, None, None, ("changes",), "")


async def section(search: GraphSearch, ref: str, date: str | None) -> dict:
    """Every wording of one provision, and the provisions it refers to or is referred to by on the date."""
    printed = await search.life(ref)
    row = by_notes(printed)
    i = on(row, date) if date else len(row["wordings"]) - 1
    links = await search.around([ref], row["wordings"][i]["printed"]) if i is not None else []
    out = [{"ref": w["ref"], "title": w["title"], "way": "out" if end == w["ref"] else "in"} for _, end, w in links]
    return {"picture": {"date": date, "change": False, "rows": [{**row, "late": late(printed["wordings"], date), "stepping": stepping(row, date)}]},
            "links": sorted(out, key=lambda x: (x["way"], x["ref"].split(", ")[0], order(x["ref"].rsplit(" ", 1)[1])))}


async def changes(search: GraphSearch, name: str, names: list[str]) -> list[dict]:
    """An Act's own sections are left out: their notes say when they began, or what they did to another Act."""
    return [r for r in await changed_by(search, names, ALL) if not r["ref"].startswith(f"{name}, ")]


async def act(search: GraphSearch, name: str) -> dict | None:
    """Every provision held here that another Act or order changed."""
    names = (await instruments(search.graph)).get(name)
    rows = await changes(search, name, names) if names else None
    return {"act": {"name": name, "rows": rows}} if rows else None


async def contents(search: GraphSearch) -> dict:
    """What can be opened: each Act's sections with their latest titles, and each amending Act with its number of changes."""
    corpus, acts = search.corpus, defaultdict(list)
    for place, title in search.titles.items():
        held = {ref: p.title for d in corpus.dates(place) for ref, p in corpus.parts[place][d].items() if not ref.endswith("opening text")}
        name, part = place.split(", ", 1)
        acts[name].append({"part": part, "title": title, "first": corpus.dates(place)[0], "sections": [[r.split(", ", 1)[1], t] for r, t in held.items()]})
    count = {name: len(await changes(search, name, names)) for name, names in (await instruments(search.graph)).items()}
    return {"acts": acts, "changed_by": sorted(((n, c) for n, c in count.items() if c), key=lambda x: (-x[1], x[0]))}


async def main(out: Path) -> None:
    async with connect() as graph:
        found = await contents(GraphSearch(graph, Corpus(load(CORPUS)), None, part_titles(CORPUS)))
    out.write_text(json.dumps(found, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(sum(len(p["sections"]) for parts in found["acts"].values() for p in parts), "sections,", len(found["changed_by"]), "amending Acts")


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
