"""Answer the page's example questions once and save them, so they open instantly: `python -m inforce.examples`."""
import asyncio
import json
from pathlib import Path

from bench.harness.llm import Client
from bench.harness.methods import Library

from .build import connect
from .read_all import CORPUS
from .serve import answer

OUT = Path(__file__).parents[1] / "web" / "data" / "examples.json"
ASK = {
    "Harassment by customers, 2012": "In March 2012, was an employer liable under the Equality Act 2010 when customers harassed its staff?",
    "EMI share options, what changed in 2026": "What changed in the EMI company limits in Schedule 5 to ITEPA 2003 between the 2014 and 2026 versions of Part 3?",
    "Sexual harassment duty, since when": "Since when have employers had a duty to prevent sexual harassment of staff, and which Act made it?",
}


async def main() -> None:
    client, out = Client("examples"), []
    async with connect() as graph:
        library = Library(CORPUS, graph, client, naive=False)
        for label, question in ASK.items():
            out.append({"label": label, **await answer(library, client, question), "strong": await answer(library, client, question, "strong")})
            print(f"{label}: {out[-1]['seconds']} s\n{out[-1]['answer']}\n--- search only\n{out[-1]['strong']['answer']}\n", flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
