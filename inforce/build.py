"""Build the graph: `python -m inforce.build`. Needs HydraDB (HYDRADB_URI, HYDRADB_TOKEN) and the recorded extraction.

Each distinct text of a provision is one source and one Wording node. A provision has one wording at a time: the schema
says so, so SelfGraph retires the old wording on the date the new one starts, and `as_of` reads the law of any day.
"""
import asyncio
import os
import sys
import time

from selfgraph import HydraDBStore, SelfGraph

from bench.harness.corpus import load

from .extract import SCHEMA, Reader
from .read_all import CORPUS, source_text
from .structure import Corpus, facts, wording_name

NAMESPACE = "legislation"


def connect(namespace: str = NAMESPACE, **options) -> SelfGraph:
    store = HydraDBStore(os.environ.get("HYDRADB_URI", "bolt://127.0.0.1:7687"), auth=("neo4j", os.environ["HYDRADB_TOKEN"]))
    return SelfGraph(store=store, schema=SCHEMA, contradiction="supersede", namespace=namespace, **options)


async def build(namespace: str = NAMESPACE, only: str | None = None, lanes: int = 4) -> None:
    corpus = Corpus([p for p in load(CORPUS) if not only or p.place.startswith(only)])
    start, done, gate = time.time(), 0, asyncio.Semaphore(lanes)
    total = sum(len(runs) for place in corpus.parts for runs in corpus.wordings(place).values())
    async with connect(namespace, extractor=Reader()) as graph:
        await graph.initialize()

        async def part(place: str) -> None:
            nonlocal done
            async with gate:
                await graph.insert.facts(facts(corpus, place))
                for ref, runs in corpus.wordings(place).items():
                    for first, _, p in runs:
                        name = wording_name(ref, first)
                        await graph.insert.text(source_text(p), source_id=name, event_time=first, metadata={"provision": ref, "wording": name})
                        done += 1
                        if done % 100 == 0 or done == total:
                            print(f"{done} of {total} wordings in {time.time() - start:.0f} s", flush=True)

        await asyncio.gather(*(part(p) for p in corpus.parts))


if __name__ == "__main__":
    asyncio.run(build(only=sys.argv[1] if len(sys.argv) > 1 else None, namespace=os.environ.get("GRAPH_NAMESPACE", NAMESPACE)))
