"""Do the links help where a public question names neither a Part nor a section?

We explain the tie with the date filter by the 518 of 547 questions that name one, "which is all a filter needs". If that
is right, the graph should do no worse than the filters on the other 29. This checks that explanation. A reviewer asked
for it after every score was known, so it is not a third test. The rule was committed before the count was made:

- The questions are those in which the recorded question parser found no Part, the ones `bench.report` leaves out of its
  "518 of 547". Nobody picked them by hand.
- The recorded answers and verdicts are used as they are. Nothing is asked again.
- The README gets the graph's and both date filters' counts and the graph's difference from the better filter with its 95%
  interval, whichever way it falls.

`python -m bench.unnamed` prints it.
"""
from inforce.plan import Planner, part_titles
from inforce.read_all import CORPUS
from inforce.structure import Corpus

from .harness.corpus import load
from .harness.llm import Client
from .harness.run import SETS, rows
from .harness.score import interval, judge

METHODS = ["strong", "dated", "period", "graph"]


def count() -> dict:
    planner = Planner(Client("plan-test"), part_titles(CORPUS), Corpus(load(CORPUS)).by_ref)
    ids = [q["id"] for q in rows(SETS["test"]) if not planner.plan(q["question"])[0].parts]
    marked = judge("test", "test", METHODS)
    right = {m: [float(marked[m][i]["correct"]) for i in ids] for m in METHODS}
    best = max(("dated", "period"), key=lambda m: sum(right[m]))
    gap = [a - b for a, b in zip(right["graph"], right[best])]
    return {"questions": len(ids), "right": {m: int(sum(v)) for m, v in right.items()}, "best": best,
            "graph_minus_best": [sum(gap) / len(gap), *interval(gap)]}


if __name__ == "__main__":
    print(count())
