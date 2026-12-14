"""The product's API: `uvicorn inforce.serve:app`. Only the page's own server may call it, with a shared secret.

Limits: 10 new questions per visitor per hour, and a daily spend cap after which only the saved examples answer.
"""
import asyncio
import datetime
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

from . import open as open_page
from .act import amending, blocks, changed_by, instruments
from .build import connect
from .dates import by_notes, dated, stepping
from .plan import MODEL, Plan
from .query import late
from .read_all import CORPUS

DAILY_USD, PER_HOUR, LONGEST = 2.00, 10, 400
asked: dict[str, deque] = defaultdict(deque)
LOOK = """Say where in a library of UK Acts the answer to a question is. You may use what you know of the Acts to choose, but only what is listed here counts.

What the library holds, Part by Part:
{library}

provisions: the sections or schedule paragraphs whose text should answer the question, the most likely first, at most three, as "<Act>, section 12A" or "<Act>, Schedule 3 paragraph 4". Leave it empty if nothing listed fits, or if the question is about a whole Part or Act. A question may name one section and need another, or name the wrong one: give the sections that hold the answer, whether or not it names them."""
FOUND = {"type": "object", "additionalProperties": False, "required": ["provisions"], "properties": {"provisions": {"type": "array", "items": {"type": "string"}}}}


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


async def picture(library: Library, reply: str, sources: list[str], path: list[dict], date: str | None, asked_for: tuple[str, ...] = ()) -> dict:
    """The provisions the answer cites, else those the question was about, each with every wording it has had, read from the graph."""
    refs = {name: ref for ref, name in library.corpus.name_of.items()}
    cited = [int(n) for group in re.findall(r"\[([\d, ]+)\]", reply) for n in re.findall(r"\d+", group)]
    named = [refs.get(sources[n - 1].split("\n", 1)[0].split("] ", 1)[1].split(": ", 1)[0]) for n in cited if 0 < n <= len(sources)]
    walked = [s["from"] for s in path if s["kind"] in ("text", "change")]
    show = [r for r in dict.fromkeys([*filter(None, named), *([] if any(named) else asked_for or walked)]) if not r.endswith("opening text")][:4]
    printed = await asyncio.gather(*(library.graph.life(r) for r in show))
    rows = [by_notes(r) for r in printed]
    changed = max((s["date"] for s in path if s["kind"] == "change" and show and s["from"] == show[0]), default=None)
    change = not date and bool(changed)
    if change:
        date = next((w["from"] for w in rows[0]["wordings"] if w["printed"] == changed), changed)
    return {"date": date, "change": change, "rows": [{**r, "late": late(p["wordings"], date), "stepping": stepping(r, date)} for r, p in zip(rows, printed)]}


def contents(library: Library) -> str:
    """The title of every section and paragraph held."""
    lines = []
    for place, title in library.titles.items():
        held = {ref: p.title for date in library.corpus.dates(place) for ref, p in library.corpus.parts[place][date].items()}
        lines += [f"{place}: {title}", *(f"- {ref.split(', ', 1)[1]}: {name[:90]}" for ref, name in held.items())]
    return "\n".join(lines)


def look(library: Library, client: Client, question: str) -> tuple[tuple[str, ...], dict]:
    """Where the answer should be, by the titles. Search alone misses a section whose words the question does not use."""
    row = client.ask(model=MODEL, system=LOOK.format(library=contents(library)), user=question, schema=FOUND, effort="low", max_tokens=2000)
    try:
        return tuple(r for r in dict.fromkeys(json.loads(row["text"])["provisions"]) if r in library.corpus.by_ref)[:3], row
    except json.JSONDecodeError:
        return (), row


async def answer(library: Library, client: Client, question: str, method: str = "graph") -> dict:
    """`method` is one of the benchmark's. Only "graph" gets what the site adds: the look through the titles, the walk
    from an Act, and the notes' dates."""
    start, walks = time.perf_counter(), method == "graph"
    library.planner.client = client
    (plan, planned), (titled, looked) = await asyncio.gather(
        asyncio.to_thread(library.planner.plan, question) if method != "strong" else asyncio.sleep(0, (None, None)),
        asyncio.to_thread(look, library, client, question) if walks else asyncio.sleep(0, ((), None)))
    if titled:              # after the ones the question names: it may name one section and need another
        plan = replace(plan, provisions=tuple(dict.fromkeys((*plan.provisions, *titled))))
    when = plan and (plan.date or plan.end or time.strftime("%Y-%m-%d", time.gmtime()))
    known = await instruments(library.graph.graph) if walks else {}
    act = amending(question, known, {t.split(", ")[0] for t in library.titles}) if known else None
    changed = await changed_by(library.graph, known[act], plan) if act else []
    fan = {"name": act, "rows": changed} if len(changed) > 1 and "changes" in plan.needs else None
    sources, path = [], []
    if not fan:             # with the whole list in hand, other passages would only add changes that other Acts made
        sources, path, _ = await library.sources(method, question, plan)
        sources = await dated(library.graph, sources, when) if walks else sources
    if changed:
        sources = first(blocks(act, changed, plan.acts), sources)
    found = time.perf_counter() - start
    reply = await asyncio.to_thread(lambda: client.ask(**prompt(question, sources)))
    usd = sum(r["usd"] for r in (reply, planned, looked) if r)
    drawn = await picture(library, reply["text"], sources, path, plan.date, plan.provisions) if walks and not fan else None
    return {"question": question, "answer": reply["text"], "sources": sources, "path": path, "picture": drawn, "usd": usd,
            "act": fan, "asked_for": list(plan.provisions) if plan else [],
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


async def look_up(request: Request) -> JSONResponse:
    """One section through time, or everything one Act changed. No model is called, so it has no budget or hourly limit."""
    if not hmac.compare_digest(request.headers.get("x-site-key", ""), os.environ["SITE_KEY"]):
        return JSONResponse({"error": "Open this through the website."}, 403)
    ref, name, date = (request.query_params.get(k) for k in ("section", "act", "on"))
    try:
        date = date and datetime.date.fromisoformat(date).isoformat()
    except ValueError:
        return JSONResponse({"error": "Give the date as year, month and day."}, 400)
    search = request.app.state.library.graph
    async with request.app.state.reads:
        if ref in search.corpus.by_ref:
            return JSONResponse(await open_page.section(search, ref, date))
        found = await open_page.act(search, name) if name else None
    return JSONResponse(found or {"error": "That is not held here."}, 200 if found else 404)


async def health(request: Request) -> JSONResponse:
    return JSONResponse({"ok": True})


@asynccontextmanager
async def lifespan(app: Starlette):
    async with connect() as graph:
        app.state.library, app.state.gate = Library(CORPUS, graph, today(), naive=False), asyncio.Semaphore(2)
        app.state.reads = asyncio.Semaphore(4)
        yield


app = Starlette(routes=[Route("/api/ask", ask, methods=["POST"]), Route("/api/open", look_up), Route("/api/health", health)], lifespan=lifespan)
