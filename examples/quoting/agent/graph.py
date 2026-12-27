"""The quoting workflow. One agent, a fixed route, and two places where it stops and waits for a person."""
import json
import operator
from typing import Annotated, Awaitable, Callable, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from mcp import Client

from examples.quoting.agent import rules
from examples.quoting.agent.readers import FALLBACK, Reader
from examples.quoting.agent.schema import Requirements

MAX_ASKS = 3
CallTool = Callable[[str, dict], Awaitable[dict]]


class State(TypedDict, total=False):
    messages: Annotated[list[str], operator.add]
    log: Annotated[list[str], operator.add]
    requirements: dict
    questions: list[str]
    asked: int
    quote: dict
    message: str
    reasons: list[str]
    status: Literal["needs_details", "needs_approval", "approved", "rejected", "referred"]
    decided_by: str


def mcp_tools(client: Client) -> CallTool:
    async def call(name: str, arguments: dict) -> dict:
        result = await client.call_tool(name, arguments)
        text = result.content[0].text if result.content else ""
        if result.is_error:
            raise RuntimeError(f"{name} failed: {text}")
        return json.loads(text)
    return call


def build(reader: Reader, call_tool: CallTool, checkpointer):
    async def read(state: State) -> Command[Literal["ask", "price", "refer"]]:
        text = "\n".join(state["messages"])
        try:
            req = await reader.read(text)
        except Exception as error:  # a model or network failure must not lose the enquiry
            return Command(goto="refer", update={"reasons": ["The enquiry could not be read automatically"],
                                                "log": [f"Reader failed: {type(error).__name__}"]})
        update = {"requirements": req.model_dump(), "log": [f"Read by {reader.name}"]}
        if reasons := rules.reasons_to_refer(req, text):
            return Command(goto="refer", update={**update, "reasons": reasons})
        if questions := rules.questions(req, text):
            if state.get("asked", 0) >= MAX_ASKS:
                return Command(goto="refer", update={**update, "reasons": ["Details still missing after three requests"]})
            return Command(goto="ask", update={**update, "questions": questions, "status": "needs_details"})
        return Command(goto="price", update={**update, "questions": []})

    async def ask(state: State) -> Command[Literal["read"]]:
        reply = interrupt({"questions": state["questions"]})
        return Command(goto="read", update={"messages": [reply], "asked": state.get("asked", 0) + 1, "log": ["Customer replied"]})

    async def price(state: State) -> Command[Literal["draft", "refer"]]:
        text, req = "\n".join(state["messages"]), Requirements.model_validate(state["requirements"])
        rooms = [{"room": r.room, "area_m2": rules.area_m2(r, text)} for r in req.rooms]
        quote = await call_tool("price_quote", {"rooms": rooms})
        if not quote.pop("ok"):
            return Command(goto="refer", update={"reasons": [quote["reason"]], "log": ["Pricing refused"]})
        return Command(goto="draft", update={"quote": quote, "log": [f"Priced by fixed rules: £{quote['total']}"]})

    async def draft(state: State) -> dict:
        rooms = [i["room"].replace("_", " ") for i in state["quote"]["items"]]
        try:
            message = await reader.write(rooms)
            problem = rules.message_problem(message)
        except Exception as error:
            message, problem = "", f"failed ({type(error).__name__})"
        log = [f"Message by {reader.name}"]
        if problem:
            message, log = FALLBACK.format(rooms=" and ".join(rooms)), [f"Message replaced with standard wording: it {problem}"]
        return {"message": message, "status": "needs_approval", "log": log}

    async def approve(state: State) -> dict:
        decision = interrupt({"quote": state["quote"], "message": state["message"]})
        status = "approved" if decision["approve"] is True else "rejected"
        return {"status": status, "decided_by": decision["by"], "log": [f"{status.capitalize()} by {decision['by']}"]}

    async def refer(state: State) -> dict:
        return {"status": "referred", "log": ["Passed to a person: " + "; ".join(state["reasons"])]}

    graph = StateGraph(State)
    for node in (read, ask, price, draft, approve, refer):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "read")
    graph.add_edge("draft", "approve")
    graph.add_edge("approve", END)
    graph.add_edge("refer", END)
    return graph.compile(checkpointer=checkpointer)
