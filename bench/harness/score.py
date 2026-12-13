"""Judge a run and print its tables: `python -m bench.harness.score dev`. This is the only file that opens gold answers."""
import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

from .llm import Client
from .methods import METHODS
from .run import BENCH, SETS, rows

GOLD = {"dev": BENCH / "dev" / "gold.jsonl", "dev2": BENCH / "dev" / "gold2.jsonl", "test": BENCH / "data" / "gold.jsonl",
        "second": BENCH / "second" / "gold.jsonl"}
JUDGE_MODEL = "claude-sonnet-5-5"
SECOND_MODEL, SAMPLE = "claude-opus-5-5", 300      # marks a fixed random sample again, to see how far the verdicts depend on the judge
JUDGE = """You mark answers to questions about UK legislation against a reference answer.

Mark the answer correct when it gives every fact of the reference that the question asks for, and contradicts none of them. Wording, order and extra detail do not matter, in the answer or in the reference. Dates and numbers must match, in any format. An answer that leaves out part of what the question asked for, gives a wrong date, figure or provision, or hedges between a right and a wrong answer is incorrect. When the reference says the information is not available, only an answer that says the same is correct. When the reference gives an answer, an answer that says the information is not available is incorrect.

Judge only against the reference, not from your own knowledge of the law."""
VERDICT = {"type": "object", "additionalProperties": False, "required": ["reason", "correct"],
           "properties": {"reason": {"type": "string", "description": "one short sentence"}, "correct": {"type": "boolean"}}}
NONE = re.compile(r"(?i)\b(?:do(?:es)? not|don't|doesn't) (?:contain|include|state|say|show|cover|give|provide|mention)|not (?:in the corpus|available|contained)|no information")
MONTHS = {m: i for i, m in enumerate("january february march april may june july august september october november december".split(), 1)}


def request(question: str, gold: str, answer: str) -> dict:
    plain = re.sub(r"\s*\[\d+(?:,\s*\d+)*\]", "", answer)     # citations would hint at the method
    return {"model": JUDGE_MODEL, "system": JUDGE, "schema": VERDICT, "effort": "low", "max_tokens": 2000,
            "user": f"Question: {question}\n\nReference answer: {gold}\n\nAnswer to mark: {plain}"}


def dates(text: str) -> set[str]:
    text = text.lower()
    out = set(re.findall(r"\b(?:19|20)\d\d-\d\d-\d\d\b", text))
    month = "|".join(MONTHS)
    for d, m, y in re.findall(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? (?:of )?({month}),? (\d{{4}})\b", text):
        out.add(f"{y}-{MONTHS[m]:02d}-{int(d):02d}")
    for m, d, y in re.findall(rf"\b({month}) (\d{{1,2}})(?:st|nd|rd|th)?,? (\d{{4}})\b", text):
        out.add(f"{y}-{MONTHS[m]:02d}-{int(d):02d}")
    return out


def abstains(text: str) -> bool:
    return bool(NONE.search(text)) and len(text) < 400


def interval(values: list[float], n: int = 10_000) -> tuple[float, float]:
    rng, size = random.Random(0), len(values)
    means = sorted(sum(rng.choices(values, k=size)) / size for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n) - 1]


def percentile(values: list[float], p: float) -> float:
    values = sorted(values)
    return values[min(len(values) - 1, int(p * len(values)))]


def second(which: str, judged: dict[str, dict[str, dict]]) -> dict:
    """How often another model gives the same verdict, and the accuracy each gives every method on the same sample."""
    gold, asked = {r["id"]: r["answer"] for r in rows(GOLD[which])}, {r["id"]: r["question"] for r in rows(SETS[which])}
    both = sorted((i, m) for m in judged for i in judged[m])
    both = random.Random(0).sample(both, min(SAMPLE, len(both)))
    replies = Client(f"judge2-{which}").ask_many([{**request(asked[i], gold[i], judged[m][i]["answer"]), "model": SECOND_MODEL} for i, m in both])
    pairs = [(m, judged[m][i]["correct"], json.loads(r["text"])["correct"]) for (i, m), r in zip(both, replies) if r and r["stop"] == "end_turn"]
    return {"model": SECOND_MODEL, "answers": len(pairs), "agree": sum(a == b for _, a, b in pairs),
            "right": {m: [sum(a for x, a, _ in pairs if x == m), sum(b for x, _, b in pairs if x == m), sum(x == m for x, *_ in pairs)] for m in judged}}


def judge(which: str, label: str, methods: list[str]) -> dict[str, dict[str, dict]]:
    """{method: {question id: run row with `correct` and `reason`}}"""
    gold = {r["id"]: r["answer"] for r in rows(GOLD[which])}
    asked = {r["id"]: r["question"] for r in rows(SETS[which])}
    runs = {m: rows(BENCH / "runs" / label / f"{m}.jsonl") for m in methods}
    flat = [(m, r) for m in methods for r in runs[m]]
    replies = Client(f"judge-{which}").ask_many([request(asked[r["id"]], gold[r["id"]], r["answer"]) for _, r in flat])
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for (m, r), reply in zip(flat, replies):
        verdict = json.loads(reply["text"]) if reply and reply["stop"] == "end_turn" else {"correct": False, "reason": "no verdict"}
        want = dates(gold[r["id"]])
        out[m][r["id"]] = {**r, **verdict, "dates_ok": want <= dates(r["answer"]) if want else None,
                           "abstained": abstains(r["answer"]), "gold_none": abstains(gold[r["id"]])}
    return out


def table(which: str, label: str, methods: list[str]) -> dict:
    kinds = {r["id"]: r["type"] for r in rows(SETS[which])}
    judged = judge(which, label, methods)
    methods = [m for m in methods if judged[m]]
    ids = [i for i in kinds if all(i in judged[m] for m in methods)]
    out = {"set": which, "label": label, "questions": len(ids), "methods": {}, "types": {}}
    right = {m: [float(judged[m][i]["correct"]) for i in ids] for m in methods}
    for m in methods:
        rs = [judged[m][i] for i in ids]
        total = [sum(r["seconds"].values()) for r in rs]
        dated = [r for r in rs if r["dates_ok"] is not None]
        none, some = [r for r in rs if r["gold_none"]], [r for r in rs if not r["gold_none"]]
        out["methods"][m] = {
            "accuracy": sum(right[m]) / len(ids), "interval": interval(right[m]), "usd_per_1000": 1000 * sum(r["usd"] for r in rs) / len(ids),
            "p50": percentile(total, 0.5), "p95": percentile(total, 0.95), "tokens_in": sum(r["in"] for r in rs) / len(ids),
            "abstains_when_none": [sum(r["abstained"] for r in none), len(none)], "abstains_wrongly": [sum(r["abstained"] and not r["correct"] for r in some), len(some)],
            "dates_given": [sum(r["dates_ok"] for r in dated), len(dated)], "no_verdict": sum(r["reason"] == "no verdict" for r in rs),
            "judge_agrees_on_dates": [sum(r["dates_ok"] == r["correct"] for r in dated), len(dated)]}
        if m != "graph" and "graph" in methods:
            gap = [a - b for a, b in zip(right["graph"], right[m])]
            out["methods"][m]["graph_minus"] = [sum(gap) / len(ids), *interval(gap)]
    for kind in dict.fromkeys(kinds.values()):
        here = [n for n, i in enumerate(ids) if kinds[i] == kind]
        out["types"][kind] = {"questions": len(here), **{m: int(sum(right[m][n] for n in here)) for m in methods}}
        if {"graph", "strong"} <= set(methods):
            gap = [right["graph"][n] - right["strong"][n] for n in here]
            out["types"][kind]["graph_minus_strong"] = [sum(gap) / len(gap), *interval(gap)]
    if which == "test" and len(methods) == len(METHODS):
        out["second_judge"] = second(which, judged)
    return out


def show(t: dict) -> None:
    ms = list(t["methods"])
    print(f"{t['set']} / {t['label']}: {t['questions']} questions\n")
    print(f"{'method':9} {'right':>6} {'95% interval':>14} {'$ / 1000':>9} {'p50 s':>6} {'p95 s':>6} {'dates':>9} {'none ok':>8} {'none wrong':>11}  graph minus")
    for m, r in t["methods"].items():
        g = r.get("graph_minus")
        print(f"{m:9} {r['accuracy']:6.1%} {r['interval'][0]:6.1%}-{r['interval'][1]:6.1%} {r['usd_per_1000']:9.2f} {r['p50']:6.1f} {r['p95']:6.1f} "
              f"{r['dates_given'][0]:>4}/{r['dates_given'][1]:<4} {r['abstains_when_none'][0]:>3}/{r['abstains_when_none'][1]:<4} {r['abstains_wrongly'][0]:>5}/{r['abstains_wrongly'][1]:<5}"
              + (f"  {g[0]:+.1%} ({g[1]:+.1%} to {g[2]:+.1%})" if g else ""))
    print(f"\n{'question type':34} {'n':>4} " + " ".join(f"{m:>8}" for m in ms) + "  graph minus strong")
    for kind, r in t["types"].items():
        g = r.get("graph_minus_strong")
        print(f"{kind:34} {r['questions']:4} " + " ".join(f"{r[m] / r['questions']:8.0%}" for m in ms) + (f"  {g[0]:+.0%} ({g[1]:+.0%} to {g[2]:+.0%})" if g else ""))
    if two := t.get("second_judge"):
        print(f"\nSecond judge ({two['model']}) agrees on {two['agree']} of {two['answers']} answers; right by the first / second / marked: "
              + ", ".join(f"{m} {a}/{b}/{n}" for m, (a, b, n) in two["right"].items()))


if __name__ == "__main__":
    args = sys.argv[1:]
    label = next((a.split("=", 1)[1] for a in args if a.startswith("label=")), args[0])
    result = table(args[0], label, [a for a in args[1:] if a in METHODS] or list(METHODS))
    (BENCH / "runs" / label / "table.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    show(result)
