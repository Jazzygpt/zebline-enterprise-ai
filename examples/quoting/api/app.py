"""Web API and approval screen. Every endpoint needs the staff key."""
import asyncio
import os
import secrets
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command
from mcp import Client
from pydantic import BaseModel, Field

from examples.quoting.agent.graph import build, mcp_tools
from examples.quoting.agent.readers import ModelReader, RuleReader
from examples.quoting.tools import server

PAGE = Path(__file__).with_name("index.html")


class Text(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class Decision(BaseModel):
    approve: bool
    by: str = Field(min_length=1, max_length=80)
    total: str = Field(description="The total the approver was looking at")


def create_app(reader=None, database: str | None = None, staff_key: str | None = None) -> FastAPI:
    model = os.environ.get("MODEL")
    reader = reader or (ModelReader(model) if model else RuleReader())
    database = database or os.environ.get("DATABASE", "enquiries.db")
    key = staff_key or os.environ.get("STAFF_KEY") or secrets.token_urlsafe(12)
    if not (staff_key or os.environ.get("STAFF_KEY")):
        print(f"\nStaff key for this run: {key}\n", flush=True)
    changing = asyncio.Lock()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with aiosqlite.connect(database) as db, Client(server) as client:
            await db.execute("CREATE TABLE IF NOT EXISTS enquiries (id TEXT PRIMARY KEY, received TEXT DEFAULT CURRENT_TIMESTAMP)")
            await db.commit()
            app.state.db, app.state.graph = db, build(reader, mcp_tools(client), AsyncSqliteSaver(db))
            yield

    async def staff(x_staff_key: str = Header(default="")):
        if not secrets.compare_digest(x_staff_key.encode(), key.encode()):
            raise HTTPException(401, "Wrong staff key")

    app = FastAPI(title="Zebline quoting agent", lifespan=lifespan)

    def thread(id: str) -> dict:
        return {"configurable": {"thread_id": id}}

    async def view(id: str) -> dict:
        state = (await app.state.graph.aget_state(thread(id))).values
        if not state:
            raise HTTPException(404, "No such enquiry")
        quote = {k: v for k, v in state.get("quote", {}).items()}
        return {"id": id, **{k: state.get(k) for k in ("status", "messages", "questions", "message", "reasons", "decided_by", "log")}, "quote": quote or None}

    async def resume(id: str, expected: str, value) -> dict:
        current = await view(id)
        if current["status"] != expected:
            raise HTTPException(409, f"This enquiry is {current['status'].replace('_', ' ')}")
        await app.state.graph.ainvoke(Command(resume=value), thread(id))
        return await view(id)

    @app.get("/", response_class=HTMLResponse)
    async def page():
        return PAGE.read_text(encoding="utf-8")

    @app.get("/api/info", dependencies=[Depends(staff)])
    async def info():
        return {"reader": reader.name}

    @app.get("/api/enquiries", dependencies=[Depends(staff)])
    async def listing():
        rows = await app.state.db.execute_fetchall("SELECT id FROM enquiries ORDER BY received DESC, rowid DESC LIMIT 100")
        return [await view(row[0]) for row in rows]

    @app.post("/api/enquiries", status_code=201, dependencies=[Depends(staff)])
    async def create(body: Text):
        id = uuid.uuid4().hex[:12]
        async with changing:
            await app.state.graph.ainvoke({"messages": [body.text]}, thread(id))
            await app.state.db.execute("INSERT INTO enquiries (id) VALUES (?)", (id,))
            await app.state.db.commit()
        return await view(id)

    @app.post("/api/enquiries/{id}/reply", dependencies=[Depends(staff)])
    async def reply(id: str, body: Text):
        async with changing:
            return await resume(id, "needs_details", body.text)

    @app.post("/api/enquiries/{id}/decision", dependencies=[Depends(staff)])
    async def decide(id: str, body: Decision):
        async with changing:
            current = await view(id)
            if current["quote"] and current["quote"]["total"] != body.total:
                raise HTTPException(409, "The total has changed. Reload before deciding.")
            return await resume(id, "needs_approval", {"approve": body.approve, "by": body.by})

    return app
