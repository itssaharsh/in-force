"""Compare the loaded graph with the corpus: `python -m inforce.check_graph`. Walks a sample of provisions on every date."""
import asyncio
import random
import time

from bench.harness.corpus import load
from bench.harness.index import Index

from .build import connect
from .query import GraphSearch
from .read_all import CORPUS
from .structure import Corpus


async def main(sample: int = 150) -> None:
    corpus = Corpus(load(CORPUS))
    wrong, walks, took = [], 0, []
    async with connect() as graph:
        search = GraphSearch(graph, corpus, None, {})
        for place in corpus.parts:
            dates, changed = await search.timeline(place)
            if dates != corpus.dates(place):
                wrong.append(f"{place}: {len(dates)} versions in the graph, {len(corpus.dates(place))} in the corpus")
        for ref in random.Random(0).sample(sorted(corpus.by_ref), sample):
            for date in [*corpus.dates(corpus.by_ref[ref]), None]:
                start = time.perf_counter()
                got = await search.wording(ref, date)
                took.append(time.perf_counter() - start)
                walks += 1
                want = search.stored(ref, date)
                if (got and (got["name"], got["text"], got.get("until"))) != (want and (want["name"], want["text"], want["until"])):
                    wrong.append(f"{ref} on {date}: graph {got and got['name']}, corpus {want and want['name']}")
    took.sort()
    print(f"{len(corpus.parts)} timelines and {walks} dated lookups, {len(wrong)} wrong, {1000 * took[len(took) // 2]:.0f} ms median, {1000 * took[int(.95 * len(took))]:.0f} ms p95")
    print("\n".join(wrong[:20]))
    raise SystemExit(bool(wrong))


if __name__ == "__main__":
    asyncio.run(main())
