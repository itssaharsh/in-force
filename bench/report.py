"""Write the measured numbers into README.md and docs/GTM.md: `python -m bench.report`.

Every figure sits between `<!-- name -->` and `<!-- /name -->` and comes from the recorded runs, so after `make eval`
an empty `git diff` means that the published numbers are the recomputed ones.
"""
import json
import re
from pathlib import Path

from bench.harness.corpus import load
from bench.harness.llm import Client
from bench.harness.run import SETS, rows
from bench.unnamed import count as count_unnamed
from bench.whole import score as count_lists
from inforce.extract import FORMAT, MODEL, SYSTEM
from inforce.plan import Planner, part_titles
from inforce.read_all import CORPUS, source_text
from inforce.structure import Corpus

ROOT = Path(__file__).parents[1]
NAMES = {"naive": "Naive RAG", "strong": "Strong RAG", "dated": "Strong RAG + date filter", "period": "Strong RAG + date filter, repaired", "noedges": "Graph, relations removed", "graph": "**Graph**"}


def build() -> dict:
    """What it cost to read the library into the graph, from the recorded reply to each text it holds."""
    seen, provisions = Client("extract").seen, load(CORPUS)
    texts = dict.fromkeys(source_text(p) for p in provisions)
    used = [seen[Client.key(Client.request(model=MODEL, system=SYSTEM, user=t, schema=FORMAT, effort="low", max_tokens=32000))] for t in texts]
    log = (ROOT / "bench" / "runs" / "build.txt").read_text()
    wordings, seconds = re.findall(r"(\d+) of \1 wordings in (\d+) s", log)[-1]
    planner = Planner(Client("plan-test"), part_titles(CORPUS), Corpus(provisions).by_ref)
    named = sum(bool(planner.plan(q["question"])[0].parts) for q in rows(SETS["test"]))
    return {"texts": len(texts), "usd": sum(r["usd"] for r in used), "wordings": int(wordings), "minutes": int(seconds) / 60, "named": named}


def pct(x: float, sign: str = "") -> str:
    return f"{100 * x:{sign}.1f}"


def sections(t: dict, made: dict) -> dict[str, str]:
    graph, strong = t["methods"]["graph"], t["methods"]["strong"]
    gap = strong["graph_minus"]
    rival = max(("naive", "strong", "dated", "period"), key=lambda m: t["methods"][m]["accuracy"])
    best = t["methods"][rival]
    out = {"claim": f"On {t['questions']} questions from a public benchmark it answers **{pct(graph['accuracy'])}%** correctly. Strong RAG over the same text, with the same model, answers **{pct(strong['accuracy'])}%**."
                    + (f" Give that search our question parser and a date filter, and it answers **{pct(best['accuracy'])}%**." if rival in ("dated", "period") else "")}

    lines = ["| Method | Right | 95% interval | Graph is ahead by | Cost per 1,000 questions | Median time | 95th percentile |", "|---|---|---|---|---|---|---|"]
    for m in NAMES:
        r = t["methods"][m]
        g = r.get("graph_minus")
        ahead = f"{pct(g[0], '+')} ({pct(g[1], '+')} to {pct(g[2], '+')})" if g else ""
        lines.append(f"| {NAMES[m]} | {pct(r['accuracy'])}% | {pct(r['interval'][0])} to {pct(r['interval'][1])} | {ahead} | ${r['usd_per_1000']:.2f} | {r['p50']:.1f} s | {r['p95']:.1f} s |")
    out["results"] = "\n".join(lines)

    lines = ["| Question type | Questions | " + " | ".join(NAMES.values()) + " | Graph minus Strong RAG |", "|---|---" + "|---" * (len(NAMES) + 1) + "|"]
    for kind, r in t["types"].items():
        g = r["graph_minus_strong"]
        lines.append(f"| {kind} | {r['questions']} | " + " | ".join(f"{100 * r[m] / r['questions']:.0f}%" for m in NAMES) + f" | {pct(g[0], '+')} ({pct(g[1], '+')} to {pct(g[2], '+')}) |")
    out["types"] = "\n".join(lines)

    kinds, shown = t["types"], ("graph", "strong", rival)
    if plain := kinds.get("Content Retrieval"):
        out["loses"] = f"the graph gets {plain['graph']} of {plain['questions']}, against {plain['strong']} for Strong RAG, {plain['dated']} for the date filter and {plain['period']} for the repaired one"
    rest = [r for k, r in kinds.items() if not k.startswith("Version Listing")]
    n = sum(r["questions"] for r in rest)
    a, b, c = (pct(sum(r[m] for r in rest) / n) for m in shown)
    out["unlisted"] = f"Without them, on {n} questions, the graph gets {a}%, Strong RAG {b}% and {NAMES[rival]} {c}%."

    out["named"] = f"{made['named']} of {t['questions']}"
    two = t["second_judge"]
    s, g = two["right"]["strong"], two["right"]["graph"]
    out["judge"] = (f"A second judge, Claude Opus 5.5, marked {two['answers']} of the answers again, drawn at random, and gave the same verdict on {two['agree']} ({100 * two['agree'] / two['answers']:.0f}%). "
                    f"In that sample the first judge passed {s[0]} of {s[2]} Strong RAG answers and {g[0]} of {g[2]} graph answers; the second passed {s[1]} and {g[1]}.")
    lines = ["| Method | Gave every date in the reference | Said so when the reference has no answer | Wrongly said there is no answer |", "|---|---|---|---|"]
    for m in NAMES:
        r = t["methods"][m]
        lines.append(f"| {NAMES[m]} | " + " | ".join(f"{r[k][0]} of {r[k][1]}" for k in ("dates_given", "abstains_when_none", "abstains_wrongly")) + " |")
    out["checks"] = "\n".join(lines)

    out["build"] = f"Reading the library into the graph took ${made['usd']:.2f} of model calls, once, for {made['texts']:,} distinct texts. Loading them into HydraDB as {made['wordings']:,} dated wordings took {made['minutes']:.0f} minutes."
    out["rival"] = f"The best method without the graph is {NAMES[rival]}, at {pct(best['accuracy'])}%. Against it the graph's difference is {pct(best['graph_minus'][0], '+')} points (95% interval {pct(best['graph_minus'][1], '+')} to {pct(best['graph_minus'][2], '+')})."
    out["cost"] = f"${graph['usd_per_1000'] / 1000:.4f}"
    out["gain"] = f"{pct(gap[0])} points more than Strong RAG (95% interval {pct(gap[1])} to {pct(gap[2])})"
    return out


def own(t: dict) -> str:
    """The second test: our own questions, about links between texts."""
    filters = {m: t["methods"][m] for m in ("dated", "period")}
    best = max(filters, key=lambda m: filters[m]["accuracy"])
    gap = filters[best]["graph_minus"]
    lines = ["| Kind | Questions | " + " | ".join(NAMES.values()) + " |", "|---|---" + "|---" * len(NAMES) + "|"]
    lines += [f"| {k} | {r['questions']} | " + " | ".join(f"{100 * r[m] / r['questions']:.0f}%" for m in NAMES) + " |" for k, r in t["types"].items()]
    lines.append(f"| **All** | {t['questions']} | " + " | ".join(f"{pct(t['methods'][m]['accuracy'])}%" for m in NAMES) + " |")
    ahead = sorted(((r["graph"] - r[best], k) for k, r in t["types"].items()), reverse=True)
    lines += ["", f"Against {NAMES[best]}, question by question: " + ", ".join(f"{n:+d} on {k}" for n, k in ahead) + "."]
    return "\n".join([*lines, "", f"Graph minus the better date filter ({NAMES[best]}): {pct(gap[0], '+')} points, 95% interval {pct(gap[1], '+')} to {pct(gap[2], '+')}."])


def linked(t: dict) -> str:
    """The second test in one sentence, for the first screen."""
    graph, best = t["methods"]["graph"], max((t["methods"][m] for m in ("dated", "period")), key=lambda r: r["accuracy"])
    gap = best["graph_minus"]
    return (f"the graph gets {pct(graph['accuracy'])}% of {t['questions']} questions and the better date filter {pct(best['accuracy'])}%, "
            f"a difference of {pct(gap[0], '+')} points (95% interval {pct(gap[1], '+')} to {pct(gap[2], '+')})")


LISTS = {"strong": "Strong RAG", "period": "Strong RAG + date filter, repaired", "graph": "Graph, as in both tests", "strong_room": "Strong RAG, with room for the whole list", "period_room": "Strong RAG + date filter, repaired, with room for the whole list", "match": "Text match on the Act's name", "walk": "**Graph, walked back from the Act**"}


def whole(t: dict) -> str:
    """The lists of what each Act changed, counted by bench/whole.py."""
    lines = ["| Method | Changes found | Right, of those it listed | Complete lists | Complete, with nothing extra |", "|---|---|---|---|---|"]
    for m, name in LISTS.items():
        r = t["methods"][m]
        lines.append(f"| {name} | {r['found']:,} of {t['changes']:,} ({100 * r['found'] / t['changes']:.0f}%) | {r['found']:,} of {r['listed']:,} ({100 * r['found'] / r['listed']:.0f}%) | {r['complete']} of {t['acts']} | {r['exact']} of {t['acts']} |")
    return "\n".join(lines)


def example(e: dict) -> str:
    """The page's first saved answer, its first paragraph, and the path to the wording it rests on."""
    row = e["picture"]["rows"][0]
    date = e["picture"]["date"] or "9999"
    n = next(i for i, w in enumerate(row["wordings"]) if w["from"] <= date and (not w["until"] or date < w["until"]))
    lines = [f"> **{e['question']}**", ">", *(f"> {x}" for x in e["answer"].split("\n\n")[0].splitlines()), "", "```", row["ref"]]
    for i, w in enumerate(row["wordings"]):
        lines += [f"  AMENDED_BY {a['by']}, {a['date']}: {a['detail']}" for a in w["made_by"][:3]]
        lines.append(f"  HAS_WORDING from {w['from']}" + (f" until {w['until']}" if w["until"] else ", the latest") + ("   <- the text that applied" if i == n else ""))
    return "\n".join([*lines, "```"])


def write(path: Path, parts: dict[str, str]) -> None:
    text = path.read_text(encoding="utf-8")
    for name, body in parts.items():
        wrap = "\n" if "\n" in body else ""
        text = re.sub(rf"(<!-- {name} -->).*?(<!-- /{name} -->)", lambda m: m[1] + wrap + body + wrap + m[2], text, flags=re.S)  # noqa: B023
    path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    table = json.loads((ROOT / "bench" / "runs" / "test" / "table.json").read_text())
    parts = sections(table, build())
    parts["example"] = example(json.loads((ROOT / "web" / "data" / "examples.json").read_text(encoding="utf-8"))[0])
    ours = json.loads((ROOT / "bench" / "runs" / "second" / "table.json").read_text())
    parts["own"], parts["linked"] = own(ours), linked(ours)
    lists = count_lists()
    share = {m: f"{100 * r['found'] / lists['changes']:.0f}%" for m, r in lists["methods"].items()}
    parts["whole"], parts["acts"], parts["wrong"] = whole(lists), str(lists["acts"]), f"{lists['own']} of the {lists['walk_wrong']}"
    parts["missed"] = f"{100 - 100 * max(lists['methods'][m]['found'] for m in ('strong_room', 'period_room')) / lists['changes']:.0f}%"
    parts["lists"] = f"search finds {max(share['strong_room'], share['period_room'])} of the changes even with room for the whole list, and a walk from the Act, added after both tests, finds {share['walk']}"
    n, checked = (json.loads((ROOT / "bench" / "dates" / f"{f}.json").read_text(encoding="utf-8")) for f in ("count", "check"))
    parts["dates"] = (f"That is so for {n['law_before_printed']} of the {n['with_a_dated_note']} changes whose note gives a date, by {n['median_days']} days at the median. The site moves {n['moved_by_the_site']} of them to the day in the note. "
                      f"Claude Opus 5.5 checked {len(checked)} of those, drawn at random: the date matched the note in {sum(c['dates_in_notes'] for c in checked)}, and {sum(c['unexplained'] for c in checked)} text held a change its notes left undated.")
    u = count_unnamed()
    right, gap = u["right"], [pct(x, "+") for x in u["graph_minus_best"]]
    parts["unnamed"] = (f"On the {u['questions']} questions that name neither, the graph gets {right['graph']} right, Strong RAG {right['strong']}, the date filter {right['dated']} and the repaired one {right['period']}. "
                        f"That is too few questions to show a lead: {gap[0]} points over the better filter, 95% interval {gap[1]} to {gap[2]}.")
    for file in ("README.md", "docs/GTM.md"):
        write(ROOT / file, parts)
    (ROOT / "web" / "data" / "results.json").write_text(json.dumps({**table, "own": ours, "lists": lists}, indent=1), encoding="utf-8")
    print(parts["build"])
