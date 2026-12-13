"""Whole lists: for each Act that changed others, how much of what it changed does each method find?

No model writes an answer or judges one here. The right list comes from the notes printed under each provision ("[F1] Words
in s. 5 substituted (6.4.2026) by Finance Act 2026 (c. 11), s. 13"), read by a regular expression. A model read the same
notes when the graph was built, so this shows whether that reading lost anything and whether a walk returns the whole
list. It does not show which source of truth is better. It covers every Act or order that changed two or more provisions. A search is credited with every provision it puts among the sources sent to
the model, whether or not the passage names the Act. Sections that only a version history names are not credited to the
graph. The graph's list is the walk the website uses (inforce/act.py).
Written on 14 December, after both tests were scored, and committed before it was run. It changes no score of theirs. Once
the lists were recorded, the scoring was made faster and the count of wrong entries was added; the rule did not change.

A review then pointed out that the searches stop at 24,000 characters of sources, about 14 provisions, while the walk's
list has no limit, so a long list was out of their reach however well they ranked. `room()` removes that: search ranks
at least 400 passages and is credited with its first N provisions, where N is the number on the right list. No real
search could know N. This rule was also committed before it was run, and both rows are reported whatever they show.

`python -m bench.whole` asks and `python -m bench.whole room` ranks (both need the graph's server); `score()` recomputes
the result from the recorded lists.
"""
import asyncio
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from inforce.act import plain
from inforce.read_all import CORPUS
from inforce.structure import Corpus

from bench.harness.corpus import load

OUT = Path(__file__).parent / "runs" / "whole" / "lists.jsonl"
ROOM = OUT.with_name("room.jsonl")
HEADING = re.compile(r"^(Textual Amendments|Commencement Information|Modifications etc|Extent Information|Marginal Citations)")
BY = re.compile(r"\bby (?:virtue of )?((?:The )?[A-Z][^;]*?\b(?:Act|Order|Regulations|Measure|Rules) (?:\(Northern Ireland\) )?\d{4}) \((?:c\.|asp|anaw|asc|nawm|S\.I\.|S\.S\.I\.|S\.R\.|W\.S\.I\.|N\.I\.)")
SEARCHES = ("strong", "period", "graph")
QUESTION = "Which sections and schedule paragraphs did the {act} change?"


def printed(corpus: Corpus) -> dict[str, set[str]]:
    """Amending Act -> the provisions whose notes say it changed their text, in any version held."""
    out = defaultdict(set)
    for place in corpus.parts:
        for ref, runs in corpus.wordings(place).items():
            for *_, p in runs:
                heading = ""
                for line in p.text.split("\n"):
                    if HEADING.match(line):
                        heading = line
                    elif heading.startswith("Textual Amendments") and re.match(r"\[F\d+\]", line) and (m := BY.search(line)):
                        out[plain(m[1])].add(ref)
    return {act: refs for act, refs in sorted(out.items()) if len(refs) > 1}


def mentions(texts: dict[str, str], act: str) -> set[str]:
    """A plain text match: every provision that prints the Act's name anywhere, in any version. It finds every change
    because the right list is made from the same notes, so only what it lists in error says anything."""
    name = re.compile(rf"(?<!\w){re.escape(act.lower())}(?!\w)")
    return {ref for ref, text in texts.items() if name.search(text)}


async def ask() -> None:
    from bench.harness.llm import Client
    from bench.harness.methods import Library
    from inforce.act import changed_by, instruments
    from inforce.build import connect
    from inforce.plan import Plan
    async with connect() as graph:
        library = Library(CORPUS, graph, Client("plan-whole"), naive=False)
        refs, known = {name: ref for ref, name in library.corpus.name_of.items()}, await instruments(graph)
        everything = Plan((), (), (), None, None, None, ("changes",), "")
        OUT.parent.mkdir(parents=True, exist_ok=True)
        with OUT.open("w", encoding="utf-8") as file:
            for act in printed(library.corpus):
                question = QUESTION.format(act=act)
                plan, row = library.planner.plan(question)[0], {"act": act}
                for method in SEARCHES:
                    sources = (await library.sources(method, question, plan))[0]
                    row[method] = sorted({refs[n] for s in sources if (n := s.split("\n", 1)[0].split("] ", 1)[1].split(": ", 1)[0]) in refs})
                row["walk"] = sorted(r["ref"] for r in await changed_by(library.graph, known.get(act, []), everything))
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
                print(act, {k: len(v) for k, v in row.items() if k != "act"}, flush=True)


async def room() -> None:
    from bench.harness.llm import Client
    from bench.harness.methods import Library, allowed
    from inforce.build import connect
    async with connect() as graph:
        library = Library(CORPUS, graph, Client("plan-whole"), naive=False)
        refs, index = {name: ref for ref, name in library.corpus.name_of.items()}, library.distinct
        with ROOM.open("w", encoding="utf-8") as file:
            for act, right in printed(library.corpus).items():
                question, row = QUESTION.format(act=act), {"act": act}
                plan = library.planner.plan(question)[0]
                for method in ("strong", "period"):
                    mask = None if method == "strong" else allowed(index, library.corpus, plan, whole=True)
                    ranked = index.hybrid(question, pool=max(400, 8 * len(right)), allowed=mask)
                    row[method] = list(dict.fromkeys(refs[index.chunks[i].name] for i in ranked if index.chunks[i].name in refs))[:len(right)]
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
                file.flush()
                print(act, len(right), flush=True)


def score() -> dict:
    corpus = Corpus(load(CORPUS))
    right, lists = printed(corpus), {r["act"]: r for r in map(json.loads, OUT.read_text(encoding="utf-8").splitlines())}
    for row in map(json.loads, ROOM.read_text(encoding="utf-8").splitlines()):
        lists[row["act"]] |= {f"{m}_room": row[m] for m in ("strong", "period")}
    if right.keys() != lists.keys() or any("strong_room" not in r for r in lists.values()):
        raise SystemExit("the recorded lists in bench/runs/whole do not cover the same Acts as the notes")
    texts = {ref: "\n".join(p.text for *_, p in runs).replace("’", "'").lower() for place in corpus.parts for ref, runs in corpus.wordings(place).items()}
    wrong = [(a, ref) for a in right for ref in set(lists[a]["walk"]) - right[a]]
    out = {"acts": len(right), "changes": sum(map(len, right.values())), "walk_wrong": len(wrong), "own": sum(ref.startswith(f"{a}, ") for a, ref in wrong), "methods": {}}
    for method in (*SEARCHES, "strong_room", "period_room", "match", "walk"):
        got = {a: mentions(texts, a) if method == "match" else set(lists[a][method]) for a in right}
        hit = {a: len(got[a] & right[a]) for a in right}
        out["methods"][method] = {"found": sum(hit.values()), "listed": sum(map(len, got.values())),
                                  "complete": sum(hit[a] == len(right[a]) for a in right), "exact": sum(got[a] == right[a] for a in right)}
    return out


if __name__ == "__main__":
    asyncio.run(room() if sys.argv[1:] == ["room"] else ask())
