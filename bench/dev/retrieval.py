"""How often the sources for a development question hold its evidence: `python -m bench.dev.retrieval [reranker ...]`.
`python -m bench.dev.retrieval sources <run> <method> ...` reads the sources of a finished run instead.

Used to choose settings before the freeze. It never reads the test set.
"""
import json
import re
import sys
import time
from pathlib import Path

from ..harness import index as ix
from ..harness.corpus import load, read_file

ROOT = Path(__file__).parents[1]
CORPUS = ROOT / "data" / "corpus"


def squash(text: str) -> str:
    return re.sub(r"\[[A-Z]\d+\]|[\[\]\s]", "", text)


def evidence(gold: str = "gold.jsonl") -> dict[str, list[tuple[str, str, str]]]:
    """{question: [(place, version, words)]} for every quote that sits in one provision."""
    out, files = {}, {}
    for row in map(json.loads, (ROOT / "dev" / gold).read_text(encoding="utf-8").splitlines()):
        for e in row.get("evidence") or []:
            ps = files.setdefault(e["file"], read_file(CORPUS / e["file"]))
            words = squash(e["quote"])
            if any(words in squash(p.text) for p in ps):
                out.setdefault(row["id"], []).append((ps[0].place, ps[0].version, words))
    return out


def held(chunks: list[ix.Chunk], want: list[tuple[str, str, str]], limit: int = ix.CONTEXT) -> float:
    """Share of the evidence inside the shared context limit."""
    kept, used = [], 0
    for c in chunks:
        used += len(c.render()) + 6
        if used > limit:
            break
        kept.append(c)
    return sum(any(c.name.startswith(place + ",") and v in c.versions and words in squash(c.text) for c in kept) for place, v, words in want) / len(want)


def in_run(label: str, methods: list[str]) -> None:
    import collections
    import gzip
    which = "2" if label.startswith("dev2") else ""
    want = evidence(f"gold{which}.jsonl")
    kind = {r["id"]: r["type"] for r in map(json.loads, (ROOT / "dev" / f"questions{which}.jsonl").read_text(encoding="utf-8").splitlines())}
    for m in methods:
        tally = collections.defaultdict(list)
        with gzip.open(ROOT / "runs" / label / f"{m}.sources.jsonl.gz", "rt", encoding="utf-8") as f:
            for row in map(json.loads, f):
                text = squash("".join(row["sources"]))
                if row["id"] in want:
                    tally[kind[row["id"]]].append(sum(words in text for *_, words in want[row["id"]]) / len(want[row["id"]]))
        print(m, " ".join(f"{k} {sum(v) / len(v):.2f}" for k, v in tally.items()), f"all {sum(map(sum, tally.values())) / sum(map(len, tally.values())):.3f}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["sources"]:
        in_run(sys.argv[2], sys.argv[3:])
        raise SystemExit
    provisions = load(CORPUS)
    models = ix.Models()
    distinct, dated = ix.Index(ix.chunk(provisions, True), models), ix.Index(ix.chunk(provisions, False), models, keywords=False)
    asked = {r["id"]: r["question"] for r in map(json.loads, (ROOT / "dev" / "questions.jsonl").read_text(encoding="utf-8").splitlines())}
    want = evidence()
    pick = lambda index, ids: [index.chunks[i] for i in ids]  # noqa: E731

    def report(name: str, search) -> None:
        start = time.time()
        got = [held(search(asked[q]), w) for q, w in want.items()]
        print(f"{name:52} {sum(got) / len(got):.3f} of the evidence, {sum(g == 1 for g in got)}/{len(got)} complete, {(time.time() - start) / len(got):.2f} s each", flush=True)

    report("naive: embeddings, every dated copy", lambda q: pick(dated, dated.nearest(q, 60)))
    report("embeddings, copies collapsed", lambda q: pick(distinct, distinct.nearest(q, 40)))
    report("BM25, copies collapsed", lambda q: pick(distinct, distinct.keyword(q, 40)))
    for name in sys.argv[1:]:
        ix.RERANK, models._rank = name, None
        report(f"hybrid, {name}", lambda q: pick(distinct, distinct.hybrid(q)))
