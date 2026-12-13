"""Build the graph: `python -m inforce.build`. Needs HydraDB (HYDRADB_URI, HYDRADB_TOKEN) and the recorded extraction."""
import asyncio
import os
import sys
import time

from selfgraph import HydraDBStore, SelfGraph

from bench.harness.corpus import load

from .extract import SCHEMA, Reader
from .read_all import CORPUS, source_text
from .structure import Corpus, facts

NAMESPACE = "inforce"


def connect(namespace: str = NAMESPACE, **options) -> SelfGraph:
    store = HydraDBStore(os.environ.get("HYDRADB_URI", "bolt://127.0.0.1:7687"), auth=("neo4j", os.environ["HYDRADB_TOKEN"]))
    return SelfGraph(store=store, schema=SCHEMA, contradiction="supersede", namespace=namespace, **options)


async def build(namespace: str = NAMESPACE, only: str | None = None, lanes: int = 6) -> None:
    provisions = [p for p in load(CORPUS) if not only or p.place.startswith(only)]
    corpus = Corpus(provisions)
    start, done, gate = time.time(), 0, asyncio.Semaphore(lanes)
    async with connect(namespace, extractor=Reader(), extraction="custom") as graph:
        await graph.initialize()
        for place in corpus.parts:
            await graph.insert.facts(facts(corpus, place))
        print(f"{len(corpus.parts)} Parts laid out in {time.time() - start:.0f} s", flush=True)

        async def history(place: str, ref: str) -> None:
            """Insert one provision's texts oldest first, so each replaces the last from its own date."""
            nonlocal done
            async with gate:
                last = None
                for date in corpus.dates(place):
                    p = corpus.parts[place][date].get(ref)
                    text = source_text(p) if p else f"{ref}: not in this version" if last else None
                    if text and text != last:
                        await graph.insert.text(text, source_id=ref, event_time=date, replace_source=True)
                        last, done = text, done + 1
                        if done % 200 == 0:
                            print(f"{done} texts in {time.time() - start:.0f} s", flush=True)

        refs = {(place, ref) for place, v in corpus.parts.items() for d in v.values() for ref in d}
        await asyncio.gather(*(history(*x) for x in sorted(refs)))
    print(f"done: {done} texts in {time.time() - start:.0f} s", flush=True)


if __name__ == "__main__":
    asyncio.run(build(only=sys.argv[1] if len(sys.argv) > 1 else None, namespace=os.environ.get("GRAPH_NAMESPACE", NAMESPACE)))
