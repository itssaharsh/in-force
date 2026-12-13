"""The day a change became law, read from the Act's own notes.

The benchmark holds each Part only on some dates, so a change is often first printed long after it applied. The website
moves each change to the date its notes give. The six benchmarked methods do not: they use the versions' dates.
"""
import asyncio
import re

from bench.harness.index import context

from .query import GraphSearch, difference

PRINTED = re.compile(r"^This text applies from the version dated (\S+) .*$", re.M)
WHOLE = 3000                # a longer text is given as the lines that changed


def by_notes(row: dict) -> dict:
    """A provision's wordings, each starting on the day the last change in it became law. When some change in it has no
    date, that day is not known and the version's date stands. `first` is the day the first change became law: between
    the two the law was changing in steps, and no version held here prints the steps."""
    out = []
    for w in row["wordings"]:
        days = sorted(a["date"] for a in w["made_by"] if a.get("date")) if not w["starts"] else []
        new = {**w, "printed": w["from"], "from": days[-1] if days and not w["undated"] else w["from"], "first": days[0] if days else w["from"]}
        if out and out[-1]["until"] == w["from"]:
            out[-1]["until"] = new["from"]
        out.append(new)
    return {**row, "wordings": out}


def on(row: dict, date: str) -> int | None:
    """Which wording was the law on a date."""
    return next((i for i, w in enumerate(row["wordings"]) if w["from"] <= date and not (w["until"] and w["until"] <= date)), None)


def stepping(row: dict, date: str | None) -> dict | None:
    """A change that had already begun on the date, in a wording that was complete only later."""
    for w in row["wordings"]:
        if date and w["first"] <= date < w["from"]:
            return {"by": next(a["by"] for a in w["made_by"] if a["date"] == w["first"]), "date": w["first"], "whole_from": w["from"]}
    return None


def label(row: dict, i: int) -> str:
    """When a wording applied, for the model to read."""
    w, after = row["wordings"][i], next(iter(row["wordings"][i + 1:]), None)
    start = f"from {w['from']}, the date its notes give. The first version held here that prints it is dated {w['printed']}" if w["from"] != w["printed"] else f"from the version dated {w['printed']}"
    end = f"It applied until {w['until']}" if w["until"] else "It is in the latest version"
    if after and after["from"] < after["printed"]:
        end += f", though versions before the one dated {after['printed']} still print it"
    if after and after["first"] < after["from"]:
        end += ". Parts of it changed earlier: " + "; ".join(f"from {a['date']}, {a['by']}: {a['detail'] or 'amended'}" for a in after["made_by"] if a["date"] < after["from"])
    return f"This text applies {start}. {end}"


def gone(row: dict, i: int) -> str:
    """The words that the change to wording `i` took out, when the Act now prints only dots in their place."""
    if not i or ". . . ." not in row["wordings"][i]["text"]:
        return ""
    before, _ = difference(row["wordings"][i - 1]["text"], row["wordings"][i]["text"])
    return f"\nWords that applied before {row['wordings'][i]['first']} and were then changed or taken out:\n{before}" if before else ""


async def dated(search: GraphSearch, sources: list[str], date: str) -> list[str]:
    """The same sources, with each text's dates taken from the Act's notes. Where the text of the date asked about is
    missing, because a later version was the first to print it, it is added."""
    refs = {name: ref for ref, name in search.corpus.name_of.items()}
    blocks = [s.split("] ", 1)[1] for s in sources]
    found = [(refs.get(b.split("\n", 1)[0].split(": ", 1)[0]), PRINTED.search(b)) for b in blocks]
    wanted = list(dict.fromkeys(ref for ref, m in found if ref and m))
    rows = dict(zip(wanted, map(by_notes, await asyncio.gather(*(search.life(r) for r in wanted)))))
    sent, out = {(ref, m[1]) for ref, m in found if ref and m}, []
    for block, (ref, m) in zip(blocks, found):
        texts = rows[ref]["wordings"] if ref and m else []
        i = next((i for i, w in enumerate(texts) if w["printed"] == m[1]), None) if texts else None
        if i is None:
            out.append(block)
            continue
        row, now = rows[ref], on(rows[ref], date)
        old = f". It is not the text of {date}: the oldest version held here is dated {texts[0]['printed']}" if date < texts[0]["printed"] else ""
        mine = {i: block[:m.start()] + label(row, i) + old + block[m.end():] + (gone(row, i) if i == now else "")}
        for n in [] if now is None else [now, now + 1] if stepping(row, date) else [now]:
            w = texts[n]
            if (ref, w["printed"]) in sent:
                continue
            sent.add((ref, w["printed"]))
            before, after = difference(texts[n - 1]["text"] if n else "", w["text"])
            body = w["text"] + gone(row, n) if len(w["text"]) <= WHOLE else f"Only the lines that changed.\nBefore:\n{before}\nAfter:\n{after}"
            mine[n] = f"{search.corpus.name_of[ref]}: {w['title']}\n{label(row, n)}\n{body}"
        out += [mine[n] for n in sorted(mine, key=lambda n: (n != now, n))]      # the law of the day comes first
    return context(out)
