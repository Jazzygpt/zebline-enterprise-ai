"""Web API and screen: every disagreement, what the investigator found, and the person's decision."""
import asyncio
import csv
import io
import os
import re
import secrets
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import aiosqlite
from engine.answer import UNKNOWN
from engine.cases import plain, show_case, show_record
from engine.graph import NO_FIX, build, mcp_tools
from engine.investigators import ModelInvestigator, RuleInvestigator
from engine.tools import create_server
from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from mcp import Client
from pydantic import BaseModel, Field

from web.data import DEMO, folder, key, load

PAGE = Path(__file__).with_name("index.html")


class Decision(BaseModel):
    fix_id: str = Field(min_length=1, max_length=200)
    by: str = Field(min_length=1, max_length=80, pattern=r"\S")


def cell(value) -> str:
    """Text that a spreadsheet will not run as a formula. Plain numbers are left alone."""
    text = str(value)
    return "'" + text if text[:1] in "=+-@\t\r" and not text[1:].replace(".", "", 1).isdigit() else text


def create_app(investigator=None, data: Path | None = None, database: str | None = None, staff_key: str | None = None,
               demo: bool | None = None, daily_limit: int | None = None) -> FastAPI:
    """Demo mode is for a public link: no key, invented data only, and each visitor has their own decisions."""
    demo = os.environ.get("PUBLIC_DEMO") == "1" if demo is None else demo
    daily_limit = int(os.environ.get("DAILY_AI_LIMIT", 200)) if daily_limit is None else daily_limit
    model = os.environ.get("MODEL")
    investigator = investigator or (ModelInvestigator(model) if model else RuleInvestigator())
    cases, problems = load(DEMO if demo else data or folder())
    keys = {key(c): c for c in cases.values()}
    database = database or os.environ.get("DATABASE", "cases.db")
    staff_key = staff_key or os.environ.get("STAFF_KEY")
    if not staff_key and not demo:
        staff_key = secrets.token_urlsafe(12)
        print(f"\nStaff key for this run: {staff_key}\n", flush=True)
    locks, deciding = defaultdict(asyncio.Lock), asyncio.Lock()
    uses_ai, used = not isinstance(investigator, RuleInvestigator), {"day": None, "count": 0}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with aiosqlite.connect(database) as db, Client(create_server(cases)) as client:
            saver = AsyncSqliteSaver(db)
            app.state.graph = build(cases, investigator, mcp_tools(client), saver)
            app.state.rules_graph = build(cases, RuleInvestigator(), mcp_tools(client), saver)
            yield

    def visitor(request: Request, response: Response) -> str:
        """A random id kept in the visitor's own browser. It holds nothing about them."""
        known = request.cookies.get("visitor", "")
        if not re.fullmatch(r"[\w-]{22}", known, re.ASCII):
            known = secrets.token_urlsafe(16)
        response.set_cookie("visitor", known, max_age=7 * 86400, httponly=True, samesite="lax", secure=request.url.scheme == "https")
        return known

    async def staff(request: Request, response: Response, x_staff_key: str = Header(default="")) -> str:
        """Whose work this is. Staff share one set of decisions; each demo visitor has a separate one."""
        if demo:
            return visitor(request, response) + "/"
        if not secrets.compare_digest(x_staff_key.encode(), staff_key.encode()):
            raise HTTPException(401, "Wrong staff key")
        return ""

    def ai_left() -> bool:
        today = datetime.now(timezone.utc).date()
        if used["day"] != today:
            used.update(day=today, count=0)
        return used["count"] < daily_limit

    app = FastAPI(title="Zebline Enterprise AI", lifespan=lifespan)

    def thread(id: str) -> dict:
        return {"configurable": {"thread_id": id}}

    async def states(who: str) -> dict[str, dict]:
        return {id: (await app.state.graph.aget_state(thread(who + id))).values for id in keys}

    def approved(all_states: dict) -> dict[str, tuple]:
        chosen = {id: (keys[id].fix(s["decision"]["fix_id"]), s["decision"]) for id, s in all_states.items() if s.get("decision")}
        return {id: c for id, c in chosen.items() if c[0]}

    def settled_by(id: str, done: dict) -> str | None:
        """An approved fix for one case can settle another, such as a payment moved between two customers."""
        case = keys[id]
        for other, (fix, _) in done.items():
            if other != id and keys[other].world is case.world and case.finding.id not in {f.id for f in case.domain.check(case.world.with_changes(fix.changes))}:
                return keys[other].finding.title
        return None

    def view(id: str, state: dict, done: dict, full: bool = False) -> dict:
        case = keys[id]
        settled = None if state.get("decision") else settled_by(id, done)
        out = {"key": id, **show_case(case), "status": "settled" if settled else state.get("status", "new"), "settled_by": settled, "decision": state.get("decision")}
        if full:
            answer = state.get("answer") or {}
            cited = [r for r in answer.get("evidence", []) if r in case.world.records]
            about = sorted(case.world.about(case.finding.thing), key=lambda r: r.kind not in case.domain.note_kinds)  # written notes first
            shown = dict.fromkeys(cited + [r.ref for r in about])
            suggested = state.get("answer", {}).get("fix_id") if not state.get("faults") else None
            out |= {"suggestion": None if suggested in (None, UNKNOWN) else suggested, "reason": answer.get("reason"), "evidence": cited, "faults": state.get("faults") or [],
                    "usage": state.get("usage"), "log": state.get("log", []), "records": [show_record(case.world.records[r]) for r in shown]}
        return out

    async def one(who: str, id: str) -> dict:
        if id not in keys:
            raise HTTPException(404, "No such case. The data may have changed; reload the page.")
        everything = await states(who)
        return view(id, everything[id], approved(everything), full=True)

    @app.get("/", response_class=HTMLResponse)
    async def page(request: Request):
        html = PAGE.read_text(encoding="utf-8")
        response = HTMLResponse(html.replace('<html lang="en">', '<html lang="en" data-demo="1">', 1) if demo else html)
        if demo:
            visitor(request, response)
        return response

    @app.get("/health")
    async def health():
        return {"ok": True}

    @app.get("/api/cases")
    async def listing(who: str = Depends(staff)):
        everything = await states(who)
        done = approved(everything)
        notice = "Today's AI limit for this demo is used up. New cases are investigated by fixed rules, without AI." if demo and uses_ai and not ai_left() else None
        return {"investigator": investigator.name, "notice": notice, "problems": problems, "cases": [view(id, s, done) for id, s in everything.items()]}

    @app.get("/api/cases/{id}")
    async def read(id: str, who: str = Depends(staff)):
        return await one(who, id)

    @app.post("/api/cases/{id}/investigate")
    async def investigate(id: str, who: str = Depends(staff)):
        await one(who, id)
        config = thread(who + id)
        async with locks[who + id]:
            state = await app.state.graph.aget_state(config)
            if state.values and (not state.next or "decide" in state.next):
                return await one(who, id)
            graph = app.state.graph
            if demo and uses_ai:
                if ai_left():
                    used["count"] += 1
                else:
                    graph = app.state.rules_graph
            await graph.ainvoke(None if state.values else {"case_id": keys[id].id}, config)  # None carries on if the program stopped half way
        return await one(who, id)

    @app.post("/api/cases/{id}/decision")
    async def decide(id: str, body: Decision, who: str = Depends(staff)):
        async with deciding:
            current = await one(who, id)
            if current["status"] not in ("suggested", "needs_person"):
                raise HTTPException(409, {"new": "Investigate this case first", "decided": "This case is already decided"}.get(current["status"], "Another decision already settled this case"))
            if body.fix_id != NO_FIX and keys[id].fix(body.fix_id) is None:
                raise HTTPException(422, "That fix is not on the list")
            await app.state.graph.ainvoke(Command(resume={"fix_id": body.fix_id, "by": body.by.strip()}), thread(who + id))
            return await one(who, id)

    @app.get("/api/corrections.csv")
    async def corrections(who: str = Depends(staff)):
        """Approved corrections for a person to type into the real systems. Nothing is written to them from here."""
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["Business", "Case", "Correction", "Action", "System", "Record", "Field", "Old value", "New value", "Approved by", "Approved at"])
        for id, (fix, decision) in approved(await states(who)).items():
            case = keys[id]
            for change in fix.changes:
                system, kind, record = change.ref.split(":", 2)
                old = case.world.records[change.ref].data if change.action != "add" else {}
                for name, value in (change.data or {"": ""}).items():
                    writer.writerow([cell(v) for v in (case.domain.title, case.finding.title, fix.summary, change.action, system, f"new {kind}" if change.action == "add" else record,
                                                       name, plain(old.get(name, "")), plain(value), decision["by"], decision["at"])])
        return Response("\ufeff" + out.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="corrections.csv"'})

    return app
