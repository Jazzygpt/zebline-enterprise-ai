"""One case from start to finish: investigate, check the answer, stop for a person, record the decision."""
import json
import operator
from datetime import datetime, timezone
from typing import Annotated, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from mcp import Client

from engine.answer import UNKNOWN, Answer, faults
from engine.cases import Case
from engine.investigators import CallTool, Investigator

NO_FIX = "none"


class State(TypedDict, total=False):
    case_id: str
    status: Literal["suggested", "needs_person", "decided"]
    answer: dict
    faults: list[str]
    usage: dict
    decision: dict
    log: Annotated[list[dict], operator.add]


def mcp_tools(client: Client) -> CallTool:
    async def call(name: str, arguments: dict):
        result = await client.call_tool(name, arguments)
        text = result.content[0].text if result.content else ""
        if result.is_error:
            raise RuntimeError(f"{name} failed: {text}")
        return json.loads(text)
    return call


def entry(text: str) -> dict:
    return {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "what": text}


def build(cases: dict[str, Case], investigator: Investigator, call_tool: CallTool, checkpointer):
    async def investigate(state: State) -> dict:
        try:
            out = await investigator.investigate(cases[state["case_id"]], call_tool)
        except Exception as error:  # a model or network failure must still leave the case with a person
            return {"answer": Answer(fix_id=UNKNOWN, reason="The investigation could not run.").model_dump(), "usage": {"opened": [], "failed": True},
                    "log": [entry(f"{investigator.name} failed: {type(error).__name__}")]}
        usage = {"opened": out.opened, "tokens_in": out.tokens_in, "tokens_out": out.tokens_out, "seconds": out.seconds}
        return {"answer": out.answer.model_dump(), "usage": usage, "log": [entry(f"{investigator.name}: {s}") for s in out.steps]}

    async def verify(state: State) -> dict:
        answer = Answer.model_validate(state["answer"])
        problems = faults(cases[state["case_id"]], answer, state["usage"]["opened"])
        if problems:
            return {"status": "needs_person", "faults": problems, "log": [entry("Answer rejected: " + "; ".join(problems))]}
        if answer.fix_id == UNKNOWN:
            return {"status": "needs_person", "faults": [], "log": [entry("No cause could be proved. Passed to a person")]}
        return {"status": "suggested", "faults": [], "log": [entry("Answer passed every check. Waiting for a person")]}

    async def decide(state: State) -> dict:
        chosen = interrupt({"case_id": state["case_id"]})
        fix = cases[state["case_id"]].fix(chosen["fix_id"])
        if fix is None and chosen["fix_id"] != NO_FIX:
            raise ValueError("That fix is not on the list")
        said = "chose no fix" if fix is None else f"approved: {fix.summary}"
        return {"status": "decided", "decision": {"fix_id": chosen["fix_id"], "by": chosen["by"], "at": entry("")["at"]},
                "log": [entry(f"{chosen['by']} {said}")]}

    graph = StateGraph(State)
    for node in (investigate, verify, decide):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "investigate")
    graph.add_edge("investigate", "verify")
    graph.add_edge("verify", "decide")
    graph.add_edge("decide", END)
    return graph.compile(checkpointer=checkpointer)
