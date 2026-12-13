"""Download VersionQA-Legal at a pinned revision, check it, and split questions from gold answers.

bench/data/corpus/        355 dated versions of five UK Acts (Open Government Licence v3.0)
bench/data/questions.jsonl  id, type, question: what the methods may read
bench/data/gold.jsonl       id, answer: read by bench/harness/score.py and nothing else
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

REPO = "VersionRAG/VersionQA-Legal"
REVISION = "6490cd770a69ddb451fed57a7cddf8ada9824f16"
DATA = Path(__file__).parent / "data"
SUMS = Path(__file__).parent / "data.sha256"


def digest() -> str:
    h = hashlib.sha256()
    for f in sorted(p for p in DATA.rglob("*") if p.is_file()):
        h.update(f.relative_to(DATA).as_posix().encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def main() -> None:
    if not (DATA / "gold.jsonl").exists():
        import pandas as pd
        from huggingface_hub import snapshot_download

        src = Path(snapshot_download(REPO, repo_type="dataset", revision=REVISION,
                                     allow_patterns=["corpus/*", "evaluation/evaluation_set.parquet", "LICENSES.md"]))
        DATA.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src / "corpus", DATA / "corpus", dirs_exist_ok=True)
        shutil.copy(src / "LICENSES.md", DATA / "LICENSES.md")
        rows = pd.read_parquet(src / "evaluation" / "evaluation_set.parquet")
        with open(DATA / "questions.jsonl", "w") as q, open(DATA / "gold.jsonl", "w") as g:
            for i, r in enumerate(rows.itertuples(index=False)):
                qid = f"L{i:03d}"
                q.write(json.dumps({"id": qid, "type": r.type, "question": r.question}, ensure_ascii=False) + "\n")
                g.write(json.dumps({"id": qid, "answer": r.answer}, ensure_ascii=False) + "\n")
    found = digest()
    if not SUMS.exists():
        SUMS.write_text(found + "\n")
    if SUMS.read_text().strip() != found:
        sys.exit(f"data does not match bench/data.sha256: {found}")
    n = sum(1 for _ in open(DATA / "questions.jsonl"))
    print(f"data ok: {n} questions, {len(list((DATA / 'corpus').rglob('*.md')))} documents, sha256 {found[:12]}")


if __name__ == "__main__":
    main()
