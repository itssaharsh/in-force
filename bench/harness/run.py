"""Answer a question set with one or more methods: `python -m bench.harness.run dev graph strong`.

Retrieval runs one question at a time so its time is honest. Finished questions are kept, so a stopped run carries on.
"""
import asyncio
import contextlib
import gzip
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .llm import Client
from .methods import METHODS, PLANNED, Library, prompt

BENCH = Path(__file__).parents[1]
SETS = {"dev": BENCH / "dev" / "questions.jsonl", "dev2": BENCH / "dev" / "questions2.jsonl", "test": BENCH / "data" / "questions.jsonl",
        "second": BENCH / "second" / "questions.jsonl"}


def rows(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


@contextlib.asynccontextmanager
async def store(methods: list[str]):
    """HydraDB, for the one method that walks the graph."""
    if "graph" not in methods:
        yield None
        return
    from inforce.build import connect
    async with connect() as graph:
        yield graph


async def main(which: str, methods: list[str], label: str) -> None:
    questions, out = rows(SETS[which]), BENCH / "runs" / label
    out.mkdir(parents=True, exist_ok=True)
    plans, answers = Client(f"plan-{which}"), Client(f"answer-{which}")
    async with store(methods) as graph:
        lib = Library(BENCH / "data" / "corpus", graph, plans, naive="naive" in methods)
        if PLANNED & set(methods):
            with ThreadPoolExecutor(12) as pool:
                list(pool.map(lambda q: lib.planner.plan(q["question"]), questions))
        for method in methods:
            path = out / f"{method}.jsonl"
            done = {r["id"] for r in rows(path)}
            found = []
            for q in (q for q in questions if q["id"] not in done):
                plan, planned = lib.planner.plan(q["question"]) if method in PLANNED else (None, None)
                sources, steps, seconds = await lib.sources(method, q["question"], plan)
                found.append((q, planned, sources, steps, seconds))

            def answer(item) -> dict:
                q, planned, sources, steps, seconds = item
                r = answers.ask(**prompt(q["question"], sources))
                return {"id": q["id"], "answer": r["text"], "stop": r["stop"], "path": steps, "sources": sources,
                        "seconds": {"retrieve": round(seconds, 3), "plan": planned["seconds"] if planned else 0, "answer": r["seconds"]},
                        "usd": r["usd"] + (planned["usd"] if planned else 0), "in": r["in"], "out": r["out"]}

            start = time.time()
            with ThreadPoolExecutor(12) as pool, path.open("a", encoding="utf-8") as f, gzip.open(out / f"{method}.sources.jsonl.gz", "at", encoding="utf-8") as g:
                for r in pool.map(answer, found):      # what each answer was given is kept too, compressed
                    g.write(json.dumps({"id": r["id"], "sources": r.pop("sources")}, ensure_ascii=False) + "\n")
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(f"{which} {method}: {len(found)} answered, {sum(x[4] for x in found) / max(len(found), 1):.2f} s retrieval each, {time.time() - start:.0f} s answering, ${answers.spent:.2f} spent so far", flush=True)


if __name__ == "__main__":
    args = sys.argv[1:]
    label = next((a.split("=", 1)[1] for a in args if a.startswith("label=")), args[0])
    asyncio.run(main(args[0], [a for a in args[1:] if a in METHODS] or list(METHODS), label))
