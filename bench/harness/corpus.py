"""Read the VersionQA-Legal corpus into provisions (sections and schedule paragraphs), one record per dated version.

Every method in the benchmark reads the text produced here, so no method sees cleaner text than another.
"""
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

BROKEN = re.compile(r"No commentary item could be found for this reference key-[0-9a-f]{32}")   # an error message left in the source files
MARKER = re.compile(r"\[(F\d+)\]\(#[^()\s]*(?:\s+\"[^\"]*\")?\)")
LINK = re.compile(r"\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\([^()\s]*(?:\([^()]*\)[^()\s]*)*(?:\s+\"[^\"]*\")?\)")
EXTENT = re.compile(r"(?:(?<=\S)|(?<=\]) )(?:E\+W\+S\+N\.I\.|E\+W\+N\.I\.|E\+W\+S|E\+W|S\+N\.I\.|N\.I\.|U\.K\.|S\.)\s*$")
# Headings of the Act itself carry a territorial mark or a footnote. A heading without either is quoted text that this
# provision inserts into another Act, so it is part of the provision's own words.
OWN = re.compile(r"E\+W|U\.K\.|N\.I\.|\SS\.$|\[F\d+\]")
DIVISION = re.compile(r"^((?:PART|Part|CHAPTER|Chapter) \w+?) ?(?:E\+W\+S\+N\.I\.|E\+W\+N\.I\.|E\+W\+S|E\+W|S\+N\.I\.|N\.I\.|U\.K\.) ?(?=\S)")   # "Part 1E+W+SPublic authorities"
VALID = re.compile(r"^Valid from (\d\d)/(\d\d)/(\d{4})$")       # the heading or paragraph that follows is not law until then
HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
LEAD = re.compile(r"^(?:\[*F\d+\]\s*|\[\s*)+")        # "[[F15] 19A..." -> "19A..."
NUMBERED = re.compile(r"^((?:\[*F\d+\]\s*|\[\s*)*)(\d+(?:[A-Z]+\d+)?[A-Z]*?)(?:E\+W\+S\+N\.I\.|E\+W\+N\.I\.|E\+W\+S|E\+W|S\+N\.I\.|N\.I\.|U\.K\.)")
GLUED = re.compile(r"^([CIPS]\d+)(?=\[?(?:S|Ss|Sch|Pt|Pts)\.)")      # "I1S. 18 in force" -> "[I1] S. 18 in force"
NOTE = re.compile(r"^(?:Textual Amendments|Modifications etc|Commencement Information|Marginal Citations|\[?[A-Z]\d+\]? )")
# Titles that open with an acronym would otherwise lose it to the number: "690PAYE: ..." is 690, not 690PAYE.
ACRONYMS = ("PAYE", "NHS", "UK", "EU", "VAT", "SDLT", "GDPR", "EEA", "HMRC", "LLP", "ISA", "SIP", "SAYE", "CSOP", "EMI", "MEP", "MP", "MSP", "NIC", "PFI", "REIT")


@dataclass(frozen=True)
class Provision:
    act: str       # corpus folder name
    part: str      # part_2, schedule_1 ...
    number: str    # 17A, or "" for text that sits above the first numbered provision
    title: str
    version: str   # ISO date the text took effect, from the file header
    text: str
    place: str = ""   # "Equality Act 2010, Part 2", from the file's first line
    starts: str = ""  # the date it comes into force, when this version prints it before then
    heads: int = 0    # how many lines at the top of the text are headings

    @property
    def body(self) -> str:
        return "\n".join(self.text.split("\n")[self.heads:])

    @property
    def name(self) -> str:
        unit = "paragraph" if self.part.startswith("schedule") else "section"
        return f"{self.place}, {unit} {self.number}" if self.number else f"{self.place}, opening text"

    @property
    def ref(self) -> str:
        """The name the graph uses: "Equality Act 2010, section 19A" or "Equality Act 2010, Schedule 3 paragraph 4"."""
        act, _, part = self.place.partition(", ")
        schedule = re.match(r"Schedule \w+", part)
        unit = f"{schedule[0]} paragraph" if schedule else "section"
        return f"{act}, {unit} {self.number}" if self.number else f"{self.place}, opening text"

    @property
    def key(self) -> str:
        return f"{self.act}/{self.part}/{self.number or 'intro'}"

    @property
    def digest(self) -> str:
        return hashlib.sha256(f"{self.title}\n{self.text}{self.starts}".encode()).hexdigest()[:16]


def unlink(line: str) -> str:
    """Drop link targets, keep their words."""
    line = NUMBERED.sub(r"\1\2 ", GLUED.sub(r"[\1] ", MARKER.sub(r"[\1] ", BROKEN.sub("", line).strip().replace("**", ""))))   # "3U.K.In section" -> "3 In section"
    # keep the marker apart from the words: "[F1] 4 years", not "F14 years"
    prev = None
    while prev != line:
        prev, line = line, LINK.sub(r"\1", line)
    return line.replace("**", "").replace("​", "").strip()


def clean(line: str) -> str:
    """Drop link targets and editorial glyphs, keep every word of the Act and its amendment notes."""
    return re.sub(r"[ \t]+", " ", EXTENT.sub("", DIVISION.sub(r"\1 ", unlink(line)))).strip()


def renumber(text: str) -> str:
    """Number the footnotes within each provision. In the source they run through the whole Part, so a new note in
    one section would otherwise change the text of every section after it."""
    known: dict[str, str] = {}
    count: dict[str, int] = {}

    def local(m: re.Match) -> str:
        if m[1] not in known:
            count[m[1][0]] = count.get(m[1][0], 0) + 1
            known[m[1]] = f"{m[1][0]}{count[m[1][0]]}"
        return f"[{known[m[1]]}]"

    return re.sub(r"\[([FCIPS]\d+)\]", local, text)


def split_heading(text: str) -> tuple[str, str] | None:
    """'17ATransfers based on ...' -> ('17A', 'Transfers based on ...'); None when there is no number."""
    m = re.match(r"^(\d+(?:[A-Z]+\d+)?)([A-Z]*)(.*)$", LEAD.sub("", text))
    if not m:
        return None
    number, caps, rest = m.groups()
    for word in ACRONYMS:
        if caps.endswith(word) and not rest[:1].islower():
            return number + caps[: -len(word)], word + rest
    if caps and rest[:1].islower():          # the last capital starts the title
        return number + caps[:-1], caps[-1] + rest
    if caps and re.match(r"^(?: [a-z]|[,’'])", rest):   # "12A person ..." -> the last capital is a one-letter word
        return number + caps[:-1], caps[-1] + rest
    return number + caps, rest.lstrip("] ")


def order(number: str) -> tuple:
    """Sort key for provision numbers: 40 < 40A < 40B < 41."""
    return tuple(int(x) if x.isdigit() else x for x in re.findall(r"\d+|[A-Z]+", number)) or (0,)


def split_paragraph(line: str, last: str, seen: set[str]) -> str | None:
    """The number of a schedule paragraph that starts on this line, if one does and it follows the last one."""
    body = LEAD.sub("", line)
    m = re.match(r"^(\d+(?:[A-Z]+\d+)?)([A-Z]*)(?=\s*(?:\[|\(|\.\(|\. \.|“|$))", body)
    if m:
        number = m.group(1) + m.group(2)
    else:
        found = split_heading(body)
        if not found or not re.match(r"^ ?[A-Z“(\[]", found[1]):
            return None
        number = found[0]
    if number in seen:
        return None
    return number if not last or 0 <= order(number)[0] - order(last)[0] <= 12 else None


def read_file(path: Path) -> list[Provision]:
    act, part = path.parts[-3], path.parts[-2]
    version = path.stem.rsplit("_", 1)[1]
    schedule = part.startswith("schedule")
    out: list[Provision] = []
    number, title, place = "", "", ""
    lines: list[str] = []
    pending: list[str] = []      # unnumbered headings, and the notes under them, belong to the provision that follows
    cross = ""                   # the last unnumbered heading: a schedule paragraph has no other title
    seen: set[str] = set()
    valid = ""                   # a "Valid from" date waiting for the heading or paragraph it belongs to
    marks: list[tuple[int, str]] = []      # headings marked so, as (level, date), from the outside in
    starts, heads = "", 0

    def flush() -> None:
        body = renumber("\n".join(x for x in lines if x))
        if body:
            out.append(Provision(act, part, number, title, version, body, place, starts, heads))

    for raw in path.read_text(encoding="utf-8").splitlines():
        if raw.startswith(("Source:", "Version:", "---")):
            continue
        m = HEADING.match(raw)
        text = clean(m.group(2) if m else raw)
        if not text:
            continue
        if found := VALID.match(text):
            valid = "-".join(reversed(found.groups()))
            continue
        if m and not place:
            place = text.replace(" - ", ", ")
            continue
        if m and not OWN.search(unlink(m.group(2))):
            m = None
        if m:
            marks = [x for x in marks if x[0] < len(m.group(1))] + ([(len(m.group(1)), valid)] if valid else [])
            valid = ""
            found = None if schedule else split_heading(text)
            if found:
                flush()
                starts, heads = marks[-1][1] if marks else "", len(pending)
                number, title = found[0], EXTENT.sub("", found[1]).strip(" ]")
                lines, pending = pending, []
            else:
                cross = LEAD.sub("", text).strip()
                pending.append(cross)
            continue
        start = split_paragraph(text, number, seen) if schedule else None
        if start:
            flush()
            starts, heads, valid = valid or (marks[-1][1] if marks else ""), len(pending), ""
            seen.add(start)
            number, title = start, cross
            lines, pending = pending, []
        elif pending and NOTE.match(text):
            pending.append(text)
            continue
        elif pending:
            lines, pending = lines + pending, []
        lines.append(text)
    lines += pending
    flush()
    return out


def load(root: Path) -> list[Provision]:
    return [p for f in sorted(root.glob("*/*/*.md")) for p in read_file(f)]
