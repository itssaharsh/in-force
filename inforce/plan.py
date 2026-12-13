"""Turn a question into a lookup: which Part, which provisions, which dates. The date-filter baseline uses the same plan."""
import json
import re
from dataclasses import dataclass
from pathlib import Path

from bench.harness.corpus import HEADING, clean, unlink

MODEL = "claude-haiku-5-5"
SYSTEM = """You turn a question about UK legislation into a lookup in a library that holds several dated versions of each Part of an Act. A version applies from its date until the next version of the same Part.

The library:
{library}

Report only what the question says. Do not add Parts, provisions or dates from your own knowledge of the law: a search finds those.

Return:
acts: the Acts the question names, in full, in short or by initials.
parts: the Parts the question names by number or by title. Empty when it only describes a subject.
provisions: the sections or schedule paragraphs the question names, as "<Act>, section 12A" or "<Act>, Schedule 3 paragraph 4", without subsections. Only those it names.
date: the date whose law is wanted, as YYYY-MM-DD, or null if the question gives none. A version named by its date counts. A year alone means its last day.
from_date, to_date: when the question is about a change or a period, its start and end as YYYY-MM-DD, or null where it leaves one open. Otherwise both null.
needs: "text" when the answer is in the words of the law, "changes" when the question asks what changed, when, or by what, "versions" when it asks which versions exist, how many, or which one applied on a date. Give every one that applies.
search: the legal subject in a few words as the Act would put it, without dates or Act names."""



def answer_format(titles: dict[str, str]) -> dict:
    """The reply's shape. Acts and Parts can only be ones the library holds."""
    text, maybe = {"type": "string"}, {"type": ["string", "null"]}
    many = lambda item: {"type": "array", "items": item}  # noqa: E731
    fields = {"acts": many({"type": "string", "enum": sorted({t.split(", ")[0] for t in titles})}), "parts": many({"type": "string", "enum": list(titles)}),
              "provisions": many(text), "date": maybe, "from_date": maybe, "to_date": maybe,
              "needs": many({"type": "string", "enum": ["text", "changes", "versions"]}), "search": text}
    return {"type": "object", "additionalProperties": False, "required": list(fields), "properties": fields}


@dataclass(frozen=True)
class Plan:
    acts: tuple[str, ...]
    parts: tuple[str, ...]
    provisions: tuple[str, ...]
    date: str | None
    start: str | None
    end: str | None
    needs: tuple[str, ...]
    search: str
    schedules: tuple[str, ...] = ()     # every Part of a Schedule the question names without saying which Part


def part_titles(root: Path) -> dict[str, str]:
    """The heading of each Part, from its latest file: "Equality Act 2010, Part 5" -> "Work"."""
    out = {}
    for path in sorted(root.glob("*/*/*.md")):
        place, title = "", ""
        for line in path.read_text(encoding="utf-8").splitlines():
            m = HEADING.match(line)
            if not m:
                continue
            if not place:
                place = clean(m[2]).replace(" - ", ", ")
                continue
            head = re.sub(r"\[F\d+\]|[\[\]]", "", unlink(m[2])).strip()
            part = re.match(r"(?i)^(?:part|schedule)\s+\w+?\s*(?:E\+W\+S\+N\.I\.|E\+W\+S|E\+W|S\+N\.I\.|N\.I\.|U\.K\.|S\.)\s*(.*)$", head)
            title = part[1] if part else ""
            break
        out[place] = title.strip()
    return out


def day(value: str | None, question: str) -> str | None:
    """A date the parser returned, if the question gives its year: "in 2019", "2019-20" or "2018/19"."""
    if not value or not re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        return None
    return value if value[:4] in question or re.search(rf"\d{{4}}\s?[-–/]\s?{value[2:4]}\b", question) else None


def named(ref: str, question: str) -> bool:
    """Whether the question gives every number in a provision's name. The parser sometimes adds one it knows of."""
    return all(re.search(rf"(?<!\w){n}(?!\w)", question, re.I) for n in re.findall(r"(?:section|Schedule|paragraph) (\w+)", ref))


def numbered(part: str, question: str) -> bool:
    """Whether the question gives a Part's number: "Part 9" or "Schedule 4 Part 2"."""
    return all(re.search(rf"\b{kind}\.? {n}\b", question, re.I) for kind, n in re.findall(r"(Part|Schedule) (\w+)", part))


def schedules(question: str, acts: list[str], places) -> tuple[str, ...]:
    numbers = {n.upper() for n in re.findall(r"\b(?:Schedule|Sch\.?) (\d+[A-Z]*)\b", question, re.I)}
    return tuple(p for p in places if (m := re.search(r", Schedule (\w+)", p)) and m[1] in numbers and (not acts or p.split(", ")[0] in acts))


class Planner:
    def __init__(self, client, titles: dict[str, str], refs: dict[str, str]):
        self.client, self.titles, self.refs = client, titles, refs
        self.format = answer_format(titles)
        self.system = SYSTEM.format(library="\n".join(f"{k}: {v}" if v else k for k, v in titles.items()))

    def plan(self, question: str) -> tuple[Plan, dict]:
        row = self.client.ask(model=MODEL, system=self.system, user=question, schema=self.format, effort="low", max_tokens=4000)
        try:
            d = json.loads(row["text"])
        except json.JSONDecodeError:     # cut off or refused: search with the question itself
            d = {"acts": [], "parts": [], "provisions": [], "date": None, "from_date": None, "to_date": None, "needs": ["text"], "search": question}
        refs = tuple(r for r in d["provisions"] if r in self.refs and named(r, question))
        parts = [p for p in d["parts"] if not refs or numbered(p, question)]      # a named provision settles its own Part
        parts = tuple(dict.fromkeys([*(self.refs[r] for r in refs), *parts]))
        date, start, end = (day(d[k], question) for k in ("date", "from_date", "to_date"))
        if start and end:
            start, end = sorted((start, end))
        return Plan(tuple(dict.fromkeys(d["acts"])), parts, refs, date, start, end, tuple(d["needs"]) or ("text",), d["search"] or question,
                    schedules(question, d["acts"], self.titles)), row
