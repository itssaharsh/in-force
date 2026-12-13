"""Answer the page's example questions once and save them, so they open instantly: `python -m inforce.examples`."""
import asyncio
import json
import time
from pathlib import Path

from bench.harness.llm import Client
from bench.harness.methods import Library

from .build import connect
from .read_all import CORPUS
from .serve import answer

OUT = Path(__file__).parents[1] / "web" / "data" / "examples.json"
EMI = "EMI is a tax-favoured share option scheme for the staff of smaller companies. ITEPA 2003 is the Act that sets its rules."
ASK = {
    "EMI share options on 5 April 2026": ("Could a company with £50 million of gross assets grant EMI options under Schedule 5 to ITEPA 2003 on 5 April 2026?", EMI),
    "The same, one day later": ("Could a company with £50 million of gross assets grant EMI options under Schedule 5 to ITEPA 2003 on 6 April 2026?", EMI),
    "Harassment by customers, 2012": ("In March 2012, was an employer liable under the Equality Act 2010 when customers harassed its staff?", "The rule on harassment by customers was taken out of the Act in October 2013."),
    "What the Finance Act 2026 changed": ("What did the Finance Act 2026 change in ITEPA 2003?", "ITEPA 2003 is the Income Tax (Earnings and Pensions) Act 2003."),
}


async def main() -> None:
    client, out = Client("examples"), []
    async with connect() as graph:
        library = Library(CORPUS, graph, client, naive=False)
        for label, (question, gloss) in ASK.items():
            others = {m: await answer(library, client, question, m) for m in ("dated", "strong")}
            out.append({"label": label, "gloss": gloss, "saved": time.strftime("%Y-%m-%d", time.gmtime()), **await answer(library, client, question), **others})
            print("\n--- ".join([f"{label}: {out[-1]['seconds']} s\n{out[-1]['answer']}", *(f"{m}\n{others[m]['answer']}" for m in others)]), "\n", flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main())
