"""The part of the graph that needs no model: which dated versions exist, what replaced what, and which provisions changed."""
import functools
import re
from collections import defaultdict

from bench.harness.corpus import NOTE, Provision

MARK = re.compile(r"\[[FCIPS]\d+\]")


def law(text: str) -> str:
    """The words of the law without editorial notes and footnote markers, for telling a real change from a new note."""
    lines = [MARK.sub("", x) for x in text.split("\n") if not NOTE.match(x)]
    return re.sub(r"[\[\]\s]+", " ", " ".join(lines)).strip()


def empty(text: str) -> bool:
    """A repealed provision is printed as a row of dots."""
    return not re.search(r"[A-Za-z]{2}", law(text))


def version_name(place: str, date: str) -> str:
    return f"{place}, version dated {date}"


def wording_name(ref: str, start: str) -> str:
    return f"{ref}, wording from {start}"


class Corpus:
    """Provision texts by Part, date and number."""

    def __init__(self, provisions: list[Provision]):
        self.parts: dict[str, dict[str, dict[str, Provision]]] = defaultdict(lambda: defaultdict(dict))
        self.by_ref: dict[str, str] = {}       # provision name -> its Part
        self.place_of: dict[str, str] = {}     # chunk key -> Part
        self.ref_of: dict[str, str] = {}       # chunk key -> provision name
        self.name_of: dict[str, str] = {}      # provision name -> the same with its Part, as headings print it
        for p in provisions:
            self.parts[p.place][p.version][p.ref] = p
            self.by_ref[p.ref], self.place_of[p.key], self.ref_of[p.key], self.name_of[p.ref] = p.place, p.place, p.ref, p.name

    def dates(self, place: str) -> list[str]:
        return sorted(self.parts[place])

    def in_force(self, place: str, date: str | None) -> str | None:
        """The date of the version that applied on `date`, or the latest version when no date is given."""
        return max((d for d in self.parts[place] if not date or d <= date), default=None)

    def text(self, ref: str, version: str) -> Provision | None:
        return self.parts[self.by_ref[ref]].get(version, {}).get(ref)

    @functools.cache
    def wordings(self, place: str) -> dict[str, list[tuple[str, str | None, Provision]]]:
        """Each provision's texts in order, as (first version, version that ended it, text). Same text in a row is one."""
        dates, out = self.dates(place), {}
        for i, d in enumerate(dates):
            after = dates[i + 1] if i + 1 < len(dates) else None
            for ref, p in self.parts[place][d].items():
                runs = out.setdefault(ref, [])
                if runs and runs[-1][1] == d and runs[-1][2].digest == p.digest:
                    runs[-1] = (runs[-1][0], after, p)
                else:
                    runs.append((d, after, p))
        return out


def changes(before: dict[str, Provision], after: dict[str, Provision]) -> dict[str, str]:
    """What happened to each provision between two versions of a Part."""
    out = {}
    for ref in list(after) + [r for r in before if r not in after]:
        old, new = before.get(ref), after.get(ref)
        if ref.endswith("opening text") and not (old and new and law(old.text) != law(new.text)):
            continue                # only headings above the first provision
        if old is None:
            out[ref] = "inserted"
        elif new is None:
            out[ref] = "removed"
        elif old.digest != new.digest:
            if empty(new.body) and not empty(old.body):
                out[ref] = "repealed"
            elif law(f"{old.title} {old.text}") != law(f"{new.title} {new.text}"):
                out[ref] = "amended"
            elif old.starts and not new.starts:
                out[ref] = "came into force"
            else:
                out[ref] = "notes only"
    return out


def facts(corpus: Corpus, place: str) -> dict:
    """Entities and relations for one Part: its versions in order, its provisions and their wordings, and what changed."""
    from selfgraph import entity_id
    dates, versions = corpus.dates(place), corpus.parts[place]
    part = entity_id("Part", place)
    refs = list(dict.fromkeys(r for d in dates for r in versions[d]))
    entities = [{"type": "Part", "name": place, "properties": {"versions": len(dates), "first": dates[0], "latest": dates[-1]}}]
    entities += [{"type": "Provision", "name": r} for r in refs]
    relations = [{"from_entity": entity_id("Provision", r), "type": "IN_PART", "to_entity": part, "event_time": dates[0]} for r in refs]
    for ref, runs in corpus.wordings(place).items():
        for start, end, p in runs:
            name = wording_name(ref, start)
            entities.append({"type": "Wording", "name": name, "properties": {"from": start, "title": p.title, "text": p.text, **({"until": end} if end else {}),
                                                                                  **({"starts": p.starts} if p.starts else {}), **({"repealed": True} if empty(p.body) else {})}})
            relations.append({"from_entity": entity_id("Provision", ref), "type": "HAS_WORDING", "to_entity": entity_id("Wording", name), "event_time": start})
    for i, d in enumerate(dates):
        me = entity_id("Version", version_name(place, d))
        entities.append({"type": "Version", "name": version_name(place, d), "properties": {"date": d, "number": i + 1}})
        relations.append({"from_entity": me, "type": "VERSION_OF", "to_entity": part, "event_time": d, "properties": {"date": d}})
        if not i:
            continue
        relations.append({"from_entity": me, "type": "REPLACES", "to_entity": entity_id("Version", version_name(place, dates[i - 1])),
                          "event_time": d, "properties": {"date": d, "previous": dates[i - 1]}})
        for ref, kind in changes(versions[dates[i - 1]], versions[d]).items():
            relations.append({"from_entity": entity_id("Provision", ref), "type": "CHANGED_IN", "to_entity": me,
                              "event_time": d, "properties": {"kind": kind, "date": d, "previous": dates[i - 1]}})
    return {"entities": entities, "relations": relations}
