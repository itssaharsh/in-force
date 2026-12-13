"""Run the extraction for every distinct provision text: `python -m inforce.read_all`. Finished texts are not asked again."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bench.harness.corpus import Provision, load

from .extract import Reader

CORPUS = Path(__file__).parents[1] / "bench" / "data" / "corpus"


def source_text(p: Provision) -> str:
    return f"{p.ref}: {p.title}\n{p.text}"


if __name__ == "__main__":
    reader, texts = Reader(), list(dict.fromkeys(source_text(p) for p in load(CORPUS)))
    failed = []

    def one(text: str) -> None:
        try:
            reader.read(text)
        except Exception as e:  # noqa: BLE001 - reported below, and the next run retries it
            failed.append((text.split("\n", 1)[0][:90], repr(e)[:160]))

    with ThreadPoolExecutor(24) as pool:
        for n, _ in enumerate(pool.map(one, texts), 1):
            if n % 250 == 0 or n == len(texts):
                print(f"{n} of {len(texts)} texts, ${reader.client.spent:.2f} spent, {len(failed)} failed", flush=True)
    for f in failed:
        print("failed", f)
    raise SystemExit(bool(failed))
