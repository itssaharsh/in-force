"""The six methods. Each turns a question into sources; everything after that is identical."""
import time

from inforce.plan import Plan, Planner, part_titles
from inforce.query import GraphSearch, allowed
from inforce.structure import Corpus

from .corpus import load
from .index import Index, Models, chunk, context

METHODS = ("naive", "strong", "dated", "period", "noedges", "graph")      # "period" is "dated" repaired after the freeze: see PROTOCOL.md
PLANNED = {"dated", "period", "noedges", "graph"}       # these pay for and wait on the question parser

ANSWER_MODEL = "claude-haiku-5-5"
ANSWER = """You answer questions about UK legislation for a professional who will rely on the answer.

Use only the numbered sources. Acts change over time and each source gives the dates of the versions it comes from. A version applies from its date until the date of the next version of the same Part. When the question asks about a date or a version, answer from the text that applied then. When it gives no date, answer from the latest version.

Give the answer directly and completely, with the figures, dates, conditions and exceptions the question asks for, and cite sources like [2]. Do not describe the sources or your search. If the sources do not contain the answer, say "The sources do not contain this information." and nothing else."""


def prompt(question: str, sources: list[str]) -> dict:
    text = "\n\n".join(sources) or "(none found)"
    return {"model": ANSWER_MODEL, "system": ANSWER, "user": f"Sources:\n\n{text}\n\nQuestion: {question}", "effort": "low", "max_tokens": 6000}


class Library:
    def __init__(self, root, graph=None, client=None, models: Models | None = None, naive: bool = True):
        provisions = load(root)
        self.models = models or Models()
        self.corpus, self.titles = Corpus(provisions), part_titles(root)
        self.distinct = Index(chunk(provisions, collapse=True), self.models)
        self.dated = Index(chunk(provisions, collapse=False), self.models, keywords=False) if naive else None
        self.planner = Planner(client, self.titles, self.corpus.by_ref) if client else None
        self.graph = GraphSearch(graph, self.corpus, self.distinct, self.titles)

    async def sources(self, method: str, question: str, plan: Plan | None) -> tuple[list[str], list[dict], float]:
        """The numbered sources for one question, the graph path if there is one, and the seconds it took."""
        start, path = time.perf_counter(), []
        if method == "naive":
            blocks = [self.dated.chunks[i].render() for i in self.dated.nearest(question, 60)]
        elif method in ("strong", "dated", "period"):
            mask = None if method == "strong" else allowed(self.distinct, self.corpus, plan, whole=method == "period")
            blocks = [self.distinct.chunks[i].render() for i in self.distinct.hybrid(question, allowed=mask)]
        else:
            found = await self.graph.run(question, plan, edges=method == "graph")
            blocks, path = found.blocks, found.path
        return context(blocks), path, time.perf_counter() - start
