"""Check a recorded run from end to end: `python -m bench.harness.replay test`.

For every answer it rebuilds the request from the question, the stored sources and the shared prompt, and looks up the
recorded reply to exactly that request. An answer that was edited, or came from other sources, has no such reply. Its
tokens, cost and answering time must be those of that reply, plus those of one recorded question-parser call.
Retrieval times are as the runner wrote them: nothing else records them.
"""
import gzip
import json
import sys
from collections import defaultdict

from .index import CONTEXT
from .llm import Client
from .methods import METHODS, prompt
from .run import BENCH, SETS, rows


def check(which: str, label: str) -> list[str]:
    asked = {r["id"]: r["question"] for r in rows(SETS[which])}
    replies, bad = defaultdict(list), []
    for r in rows(Client(f"answer-{which}").path):      # two, when a question the benchmark repeats was asked twice at once
        replies[r["key"]].append(r)
    parsed = {(r["seconds"], round(r["usd"], 9)) for r in rows(Client(f"plan-{which}").path)} | {(0, 0)}
    for method in METHODS:
        answers = {r["id"]: r for r in rows(BENCH / "runs" / label / f"{method}.jsonl")}
        if not answers:
            continue
        with gzip.open(BENCH / "runs" / label / f"{method}.sources.jsonl.gz", "rt", encoding="utf-8") as f:
            sources = {r["id"]: r["sources"] for r in map(json.loads, f)}
        wrong = []
        for i, question in asked.items():
            a, key = answers.get(i), Client.key(Client.request(**prompt(question, sources.get(i, []))))
            same = [r for r in replies[key] if a and r["text"] == a["answer"]]
            if not same:
                wrong.append(f"{method} {i}: no recorded reply to this question with these sources")
            elif not any([r["in"], r["out"], r["seconds"]] == [a["in"], a["out"], a["seconds"]["answer"]]
                         and (a["seconds"]["plan"], round(a["usd"] - r["usd"], 9)) in parsed for r in same):
                wrong.append(f"{method} {i}: tokens, cost or time are not those of the recorded reply")
            elif len("\n\n".join(sources[i])) > CONTEXT:
                wrong.append(f"{method} {i}: more sources than the shared limit")
        print(f"{method:9} {len(answers)} answers, {len(asked) - len(wrong)} traced to their question, sources and prompt")
        bad += wrong
    return bad


if __name__ == "__main__":
    which = sys.argv[1]
    label = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("label=")), which)
    found = check(which, label)
    print(*found[:20], sep="\n")
    sys.exit(bool(found))
