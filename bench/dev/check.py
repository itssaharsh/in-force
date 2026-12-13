"""Check the development questions against the corpus. Run: python3 check.py [questions.jsonl gold.jsonl]"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "harness"))
from corpus import clean  # noqa: E402

CORPUS = HERE.parent / "data" / "corpus"
KINDS = ("current", "as_of", "when_changed", "what_changed", "versions", "unanswerable")
NONE = "Not in the corpus."
MONTHS = "January February March April May June July August September October November December".split()
WORDS = dict(zip(("two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                  "seventeen eighteen nineteen twenty").split(), range(2, 21)))  # "one" is mostly a pronoun
DATE = re.compile(rf"(?:(\d{{1,2}}) )?({'|'.join(MONTHS)}) (\d{{4}})|(\d{{1,2}})/(\d{{1,2}})/(\d{{4}})|(\d{{4}})-(\d\d)-(\d\d)")


def dates(text):
    """Every date in the text as (ISO date, original words); a month without a day counts as its first day."""
    out = []
    for m in DATE.finditer(text):
        d, mon, y, d2, m2, y2, y3, m3, d3 = m.groups()
        parts = (y, MONTHS.index(mon) + 1, d or 1) if mon else (y2, m2, d2) if y2 else (y3, m3, d3)
        out.append(("%04d-%02d-%02d" % tuple(map(int, parts)), m.group()))
    return out


def has_number(n, text):
    # Footnote markers are glued to the text they mark, so "[F14 years]" is marker F1 then "4 years".
    # shortcut: a marker's own digits can satisfy a number, the quotes are the stricter check.
    return re.search(rf"(?:(?<![\d.,])|F\d{{1,3}}){re.escape(n)}(?!\d|[.,]\d)", text) is not None


def plain(text):
    return re.sub(r"\s+", " ", re.sub(r"F\d+|[\[\]]", "", text))


_cache = {}


def cleaned(rel):
    if rel not in _cache:
        _cache[rel] = "\n".join(clean(x.lstrip("# ")) for x in (CORPUS / rel).read_text(encoding="utf-8").splitlines())
    return _cache[rel]


def versions(rel):
    """All version files of the same Part, oldest first, as {ISO date: relative path}."""
    return {f.stem.rsplit("_", 1)[1]: str(f.relative_to(CORPUS)) for f in sorted((CORPUS / rel).parent.glob("*.md"))}


def check_gold(kind, question, answer, evidence):
    if kind == "unanswerable":
        return [] if answer == NONE and not evidence else ["unanswerable needs the fixed answer and no evidence"]
    if answer == NONE or not evidence:
        return ["answerable kind without an answer or evidence"]
    errs = []
    for e in evidence:
        if not (CORPUS / e["file"]).is_file():
            return [f"no such file {e['file']}"]
        if not e["quote"].strip() or e["quote"] not in cleaned(e["file"]):
            errs.append(f"quote not in {e['file']}: {e['quote'][:80]!r}")
    files = sorted({e["file"] for e in evidence})
    quoted = "\n".join(cleaned(f) for f in files)
    siblings = [versions(f) for f in files]
    known = {iso for s in siblings for iso in s}

    found = dates(answer)
    for iso, words in found:
        y, m, d = map(int, iso.split("-"))
        if iso not in known and (kind == "versions" or f"({d}.{m}.{y}" not in quoted):
            errs.append(f"date not in the file names or quoted files: {words}")
    rest = DATE.sub(" ", answer)
    for n in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", rest):
        if not has_number(n, quoted) and n not in " ".join(files).replace("_", " ").split():
            errs.append(f"number not in the quoted files: {n}")
    for w in re.findall(r"[a-z]+", rest.lower()):
        if w in WORDS:
            if kind == "versions":
                ok = WORDS[w] in {len({iso for iso, _ in found}), len(siblings[0])}
            else:
                ok = re.search(rf"\b{w}\b", quoted, re.I) or has_number(str(WORDS[w]), quoted)
            if not ok:
                errs.append(f"number not supported: {w}")

    # Each kind must really be that kind.
    used = [Path(f).stem.rsplit("_", 1)[1] for f in files]
    if kind == "current" and any(v != max(s) for v, s in zip(used, siblings)):
        errs.append("current question does not quote the latest version")
    if kind == "as_of":
        asked = {iso for iso, _ in dates(question)}
        if len(asked) != 1:
            errs.append(f"as_of question needs exactly one date, has {sorted(asked)}")
        elif any(v != max((x for x in s if x <= min(asked)), default=None) for v, s in zip(used, siblings)):
            errs.append("as_of question does not quote the version in force on its date")
    if kind == "what_changed" and len(files) < 2:
        errs.append("what_changed needs quotes from two versions")
    if kind in ("as_of", "when_changed", "what_changed"):
        others = [(e["quote"], f) for e in evidence for f in versions(e["file"]).values()
                  if f != e["file"] and (kind == "as_of" or f in files or len(files) == 1)]
        if not any(plain(q) not in plain(cleaned(f)) for q, f in others):
            errs.append("no quote differs between versions")
    return errs


def main(qpath, gpath):
    qs, gs = ([json.loads(x) for x in Path(p).read_text(encoding="utf-8").splitlines() if x.strip()] for p in (qpath, gpath))
    errs = []
    gold = {g["id"]: g for g in gs}
    if len(gold) != len(gs) or len({q["id"] for q in qs}) != len(qs):
        errs.append("duplicate ids")
    if {q["id"] for q in qs} != set(gold):
        errs.append(f"ids differ: {sorted({q['id'] for q in qs} ^ set(gold))}")
    counts = Counter(q["type"] for q in qs)
    if counts != {k: 12 for k in KINDS}:
        errs.append(f"counts per kind are not 12 each: {dict(counts)}")
    if len({q["question"] for q in qs}) != len(qs):
        errs.append("duplicate questions")
    parts, acts = defaultdict(set), Counter()
    for q in qs:
        g = gold.get(q["id"])
        if g:
            errs += [f"{q['id']} {e}" for e in check_gold(q["type"], q["question"], g["answer"], g["evidence"])]
            here = {tuple(e["file"].split("/")[:2]) for e in g["evidence"]}
            for act, part in here:
                parts[act].add(part)
            acts.update({act for act, _ in here})
    n = sum(map(len, parts.values()))
    if len(parts) < 5 or n < 40:
        errs.append(f"only {len(parts)} Acts and {n} Parts")
    print("\n".join(errs) or "ok")
    print(f"{len(qs)} questions {dict(counts)}; {n} Parts; answerable per Act {dict(sorted(acts.items()))}")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(*(sys.argv[1:] or (HERE / "questions.jsonl", HERE / "gold.jsonl"))))
