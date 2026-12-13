"""The product's API: `uvicorn inforce.serve:app`. Only the page's own server may call it, with a shared secret.

Limits: 10 new questions per visitor per hour, and a daily spend cap after which only the saved examples answer.
"""
import asyncio
import hashlib
import hmac
import json
import os
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from bench.harness.index import context
from bench.harness.llm import Client, OverBudget
from bench.harness.methods import Library, prompt

from .act import amending, blocks, changed_by, instruments
from .build import connect
from .plan import MODEL, Plan
from .query import late
from .read_all import CORPUS

DAILY_USD, PER_HOUR, LONGEST = 1.00, 10, 400
asked: dict[str, deque] = defaultdict(deque)
NOTHING = re.compile(r"\W*The sources (?:do not|don't) (?:contain|include|give|state|say)\b")
ELSEWHERE = """A search of a library of UK Acts found no answer to a question. Say where in the library the answer should be.

The library:
{library}

parts: up to three Parts most likely to hold the answer.
provisions: up to three sections or schedule paragraphs most likely to hold it, as "<Act>, section 12A" or "<Act>, Schedule 3 paragraph 4". Leave it empty if you are not sure."""


def too_many(visitor: str, now: float) -> bool:
    """Counts this question against the visitor's hour. Addresses are kept only as hashes, in memory."""
    for old in [v for v, times in asked.items() if not times or times[-1] < now - 3600]:
        del asked[old]
    times = asked[visitor]
    while times and times[0] < now - 3600:
        times.popleft()
    if len(times) >= PER_HOUR:
        return True
    times.append(now)
    return False


def today() -> Client:
    """One folder of recorded calls a day, so the client's own cap is the daily cap."""
    return Client("product", store=Path(os.environ["PRODUCT_DATA"]) / time.strftime("%Y-%m-%d", time.gmtime()), cap=DAILY_USD)


def first(new: list[str], sources: list[str]) -> list[str]:
    """Puts sources ahead of numbered ones and counts again from 1, under the limit every method had in the benchmark."""
    return context([*new, *(s.split("] ", 1)[1] for s in sources)])


async def picture(library: Library, reply: str, sources: list[str], path: list[dict], date: str | None) -> dict:
    """The provisions the answer cites, each with every wording it has had, read from the graph."""
    refs = {name: ref for ref, name in library.corpus.name_of.items()}
    cited = [int(n) for group in re.findall(r"\[([\d, ]+)\]", reply) for n in group.split(",") if n.strip()]
    named = [refs.get(sources[n - 1].split("\n", 1)[0].split("] ", 1)[1].split(": ", 1)[0]) for n in cited if 0 < n <= len(sources)]
    walked = [s["from"] for s in path if s["kind"] in ("text", "change")]
    show = [r for r in dict.fromkeys([*filter(None, named), *([] if any(named) else walked)]) if not r.endswith("opening text")][:4]
    rows = await asyncio.gather(*(library.graph.life(r) for r in show))
    changed = [s["date"] for s in path if s["kind"] == "change" and show and s["from"] == show[0]]
    change = not date and bool(changed)
    date = date or max(changed, default=None)
    return {"date": date, "change": change, "rows": [{**r, "late": late(r["wordings"], date)} for r in rows]}


def elsewhere(library: Library, client: Client, question: str, plan: Plan) -> tuple[Plan, float] | None:
    """Where else to look when the first search found no answer: the model may use what it knows of the Acts to pick a
    place, and only places the library holds count. The answer still has to come from their text."""
    places = library.planner
    form = {"type": "object", "additionalProperties": False, "required": ["parts", "provisions"], "properties": {
        "parts": {"type": "array", "items": {"type": "string", "enum": list(places.titles)}}, "provisions": {"type": "array", "items": {"type": "string"}}}}
    row = client.ask(model=MODEL, system=ELSEWHERE.format(library="\n".join(f"{k}: {v}" if v else k for k, v in places.titles.items())), user=question, schema=form, effort="low", max_tokens=2000)
    try:
        d = json.loads(row["text"])
    except json.JSONDecodeError:
        return None
    refs = tuple(r for r in dict.fromkeys(d["provisions"]) if r in places.refs)[:4]
    parts = tuple(dict.fromkeys([*(places.refs[r] for r in refs), *d["parts"]]))[:4]
    return (replace(plan, parts=parts, provisions=refs), row["usd"]) if parts else None


async def answer(library: Library, client: Client, question: str, method: str = "graph") -> dict:
    start = time.perf_counter()
    library.planner.client = client
    plan, planned = await asyncio.to_thread(library.planner.plan, question) if method == "graph" else (None, None)
    known = await instruments(library.graph.graph) if plan else {}
    act = amending(question, known, {t.split(", ")[0] for t in library.titles}) if known else None
    changed = await changed_by(library.graph, known[act], plan) if act else []
    fan = {"name": act, "rows": changed} if len(changed) > 1 and "changes" in plan.needs else None
    sources, path = [], []
    if not fan:             # with the whole list in hand, other passages would only add changes that other Acts made
        sources, path, _ = await library.sources(method, question, plan)
    if changed:
        sources = first(blocks(act, changed, plan.acts), sources)
    found = time.perf_counter() - start
    reply = await asyncio.to_thread(lambda: client.ask(**prompt(question, sources)))
    usd = reply["usd"] + (planned["usd"] if planned else 0)
    if plan and NOTHING.match(reply["text"]) and (other := await asyncio.to_thread(elsewhere, library, client, question, plan)):
        wider, steps, _ = await library.sources(method, question, other[0])
        second = await asyncio.to_thread(lambda: client.ask(**prompt(question, wider)))
        usd += other[1] + second["usd"]
        if not NOTHING.match(second["text"]):
            reply, sources, path = second, wider, steps
    drawn = await picture(library, reply["text"], sources, path, plan.date) if plan and not fan else None
    return {"question": question, "answer": reply["text"], "sources": sources, "path": path, "picture": drawn, "usd": usd,
            "act": fan,
            "seconds": round(time.perf_counter() - start, 2), "seconds_to_find": round(found, 2)}


async def ask(request: Request) -> JSONResponse:
    if not hmac.compare_digest(request.headers.get("x-site-key", ""), os.environ["SITE_KEY"]):
        return JSONResponse({"error": "Ask through the website."}, 403)
    try:
        question = " ".join(str(json.loads(await request.body())["question"]).split())
    except (ValueError, KeyError, TypeError):
        return JSONResponse({"error": "Send a question."}, 400)
    if not 8 <= len(question) <= LONGEST:
        return JSONResponse({"error": f"A question needs 8 to {LONGEST} characters."}, 400)
    visitor = hashlib.sha256((os.environ["SITE_KEY"] + request.headers.get("x-visitor", "")).encode()).hexdigest()
    if too_many(visitor, time.time()):
        return JSONResponse({"error": f"You have asked {PER_HOUR} questions this hour. The examples still work."}, 429)
    try:
        async with request.app.state.gate:
            return JSONResponse(await answer(request.app.state.library, today(), question))
    except OverBudget:
        return JSONResponse({"error": "Today's question budget is used up. The examples still work."}, 429)


async def health(request: Request) -> JSONResponse:
    return JSONResponse({"ok": True})


@asynccontextmanager
async def lifespan(app: Starlette):
    async with connect() as graph:
        app.state.library, app.state.gate = Library(CORPUS, graph, today(), naive=False), asyncio.Semaphore(2)
        yield


app = Starlette(routes=[Route("/api/ask", ask, methods=["POST"]), Route("/api/health", health)], lifespan=lifespan)
