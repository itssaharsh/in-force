"""How often a change was law before the first version that prints it, and whether the site's dates match the Acts' notes.

`python -m bench.dates count` needs the graph (`make graph`). `python -m bench.dates check` gives 60 of the changes the
site moves, drawn at random, to Claude Opus 5.5 with the text and its notes; it needs a key and costs about $1. Both
write to bench/dates/. Only the website uses these dates. The benchmarked methods use the versions' dates.
"""
import asyncio
import json
import random
import sys
from datetime import date
from pathlib import Path

from inforce.dates import by_notes
from inforce.query import difference

from .harness.llm import Client

OUT, SAMPLE, SEED = Path(__file__).parent / "dates", 60, 1
RULES = """You check dates that a programme read from the amendment notes printed under UK legislation. Judge only from the text given. A note such as "inserted (1.10.2013) by ..." gives the date 1 October 2013."""
VERDICT = {"type": "object", "additionalProperties": False, "required": ["dates_in_notes", "unexplained", "comment"], "properties": {
    "dates_in_notes": {"type": "boolean", "description": "each listed date is the date a printed note gives for that change being in force or having effect"},
    "unexplained": {"type": "boolean", "description": "some difference in the words of the law, not in notes or footnote marks, is not explained by the listed changes"},
    "comment": {"type": "string"}}}


async def count() -> None:
    from inforce.build import connect
    from inforce.query import GraphSearch
    from inforce.read_all import CORPUS
    from inforce.structure import Corpus

    from .harness.corpus import load
    corpus = Corpus(load(CORPUS))
    async with connect() as graph:
        search, gate = GraphSearch(graph, corpus, None, {}), asyncio.Semaphore(40)

        async def life(ref: str) -> dict:
            async with gate:
                return by_notes(await search.life(ref))
        rows = await asyncio.gather(*(life(ref) for ref in sorted(corpus.by_ref)))
    pairs = [(r["ref"], a, b) for r in rows for a, b in zip(r["wordings"], r["wordings"][1:])]
    early = sorted((date.fromisoformat(b["printed"]) - date.fromisoformat(b["first"])).days for _, _, b in pairs if b["first"] < b["printed"])
    moved = [p for p in pairs if p[2]["from"] < p[2]["printed"]]
    OUT.mkdir(exist_ok=True)
    (OUT / "count.json").write_text(json.dumps({"changes": len(pairs), "with_a_dated_note": sum(bool(b["made_by"]) for *_, b in pairs), "law_before_printed": len(early),
                                                "median_days": early[len(early) // 2], "moved_by_the_site": len(moved)}, indent=1) + "\n")
    (OUT / "sample.json").write_text(json.dumps(random.Random(SEED).sample(moved, SAMPLE), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print((OUT / "count.json").read_text())


def check() -> None:
    sample, client = json.loads((OUT / "sample.json").read_text(encoding="utf-8")), Client("dates", store=OUT, cap=3)
    out = []
    for ref, a, b in sample:
        before, after = difference(a["text"], b["text"], 9000)
        listed = "\n".join(f"- {n['date']}: {n['by']}: {n['detail']}" for n in b["made_by"])
        row = client.ask(model="claude-opus-5-5", system=RULES, schema=VERDICT, effort="medium", user=(
            f"{ref}\n\nThe programme says these changes, and no others, separate the two texts, and that the later text is complete from {b['from']}:\n{listed}\n\n"
            f"Lines only in the earlier text (version of {a['printed']}):\n{before}\n\nLines only in the later text (version of {b['printed']}), notes included:\n{after}\n\nThe later text in full, with its notes:\n{b['text'][:14000]}"))
        out.append({"ref": ref, "from": b["from"], "printed": b["printed"], **json.loads(row["text"])})
    (OUT / "check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{sum(x['dates_in_notes'] for x in out)} of {len(out)} dates match the notes; {sum(x['unexplained'] for x in out)} texts hold a change the notes listed do not explain")


if __name__ == "__main__":
    asyncio.run(count()) if sys.argv[1:] == ["count"] else check()
