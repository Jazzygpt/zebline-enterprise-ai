import asyncio
import re
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from mcp import Client

from engine.answer import Answer, faults
from engine.cases import domains, open_cases
from engine.graph import build, mcp_tools
from engine.investigators import ModelInvestigator
from engine.sources import read
from engine.tools import create_server
from evals.cases_services import make as service
from evals.cases_wholesale import make as wholesale
from evals.score import plan, prepare

MAKERS = {"wholesale": wholesale, "services": service}


def case_of(domain, kind, seed=3):
    tables, want = MAKERS[domain](seed, kind)
    found = open_cases(domains()[domain], read(domains()[domain].sources, tables.shuffled()))
    return next(c for c in found if c.finding.id == want["finding"]), want


class Script:
    """Stands in for an AI model and gives fixed replies."""

    def __init__(self, *calls):
        self.calls, self.seen = list(calls), []

    def bind_tools(self, tools):
        self.tools = tools
        return self

    async def ainvoke(self, messages):
        self.seen = messages
        name, args = self.calls.pop(0)
        return AIMessage("", tool_calls=[{"name": name, "args": args, "id": str(len(self.calls))}])


def run(case, *calls):
    async def go():
        script = Script(*calls)
        async with Client(create_server({case.id: case})) as client:
            graph = build({case.id: case}, ModelInvestigator(script), mcp_tools(client), InMemorySaver())
            return await graph.ainvoke({"case_id": case.id}, {"configurable": {"thread_id": "1"}}), script
    return asyncio.run(go())


def test_the_engine_names_no_industry():
    text = " ".join(p.read_text(encoding="utf-8").lower() for p in Path("engine").glob("*.py"))
    for word in ("customer balance", "invoice", "receipt", "stock", "warehouse", "carton", "quote_", "supplier", "bank"):
        assert not re.search(rf"\b{word}", text), word


@pytest.mark.parametrize("item", plan() + plan(held_back=True), ids=lambda i: f"{i['domain']}-{i['kind']}-{i['seed']}")
def test_every_planted_mistake_is_found_and_its_true_fix_is_offered(item):
    case, want = prepare(item)
    assert not case.world.problems
    assert want["cause"] == "unknown" or want["cause"] in {f.cause for f in case.fixes}


def test_offered_fixes_settle_the_case_and_leave_the_data_alone():
    case, _ = case_of("wholesale", "payment_wrong_customer")
    before = dict(case.world.records)
    for fix in case.fixes:
        after = case.domain.check(case.world.with_changes(fix.changes))
        assert case.finding.id not in {f.id for f in after}
    assert case.world.records == before


def test_a_row_that_cannot_be_read_is_reported_not_guessed():
    tables, _ = wholesale(3, "bill_missing")
    rows = tables.shuffled()
    rows.setdefault("bank.csv", []).append({"Slip": "D9999", "Depositor": "C01", "Date": "soon", "Amount": "12", "Reference": ""})
    world = read(domains()["wholesale"].sources, rows)
    assert len(world.problems) == 1 and "bank:deposit:D9999" not in world.records


def test_a_good_answer_becomes_a_suggestion():
    case, want = case_of("wholesale", "receipt_cancelled")
    fix = next(f for f in case.fixes if f.cause == "receipt_cancelled")
    state, script = run(case, ("records_about", {"thing": case.finding.thing}), ("give_answer", {"fix_id": fix.id, "evidence": want["proof"], "reason": "The note says so."}))
    assert state["status"] == "suggested" and "__interrupt__" in state
    assert {t["name"] for t in script.tools} == {"records_about", "open_record", "give_answer"}


@pytest.mark.parametrize("change, complaint", [
    ({"fix_id": "delete_everything:x"}, "not on the list"),
    ({"evidence": []}, "no evidence"),
    ({"evidence": ["notes:note:N999999"]}, "do not exist"),
    ({"reason": "The customer owes 123456."}, "numbers that are not in the records"),
])
def test_bad_answers_never_become_suggestions(change, complaint):
    case, want = case_of("wholesale", "receipt_cancelled")
    good = {"fix_id": next(f.id for f in case.fixes if f.cause == "receipt_cancelled"), "evidence": want["proof"], "reason": "The note says so."}
    state, _ = run(case, ("records_about", {"thing": case.finding.thing}), ("give_answer", good | change), ("give_answer", good | change))
    assert state["status"] == "needs_person" and complaint in " ".join(state["faults"])


def test_a_bad_answer_is_sent_back_once_and_can_be_corrected():
    case, want = case_of("wholesale", "receipt_cancelled")
    good = {"fix_id": next(f.id for f in case.fixes if f.cause == "receipt_cancelled"), "evidence": want["proof"], "reason": "The note says so."}
    state, _ = run(case, ("records_about", {"thing": case.finding.thing}), ("give_answer", good | {"evidence": []}), ("give_answer", good))
    assert state["status"] == "suggested" and any("sent back once" in e["what"] for e in state["log"])


@pytest.mark.parametrize("kind", ["receipt_cancelled", "payment_missing", "miscounted"])
def test_notes_are_never_dated_before_what_they_describe(kind):
    for seed in range(40):
        case, want = case_of("wholesale", kind, seed)
        records = case.world.records
        note = next(records[r] for r in want["proof"] if r.startswith("notes:"))
        fix = next(f for f in case.fixes if f.cause == want["cause"])
        subject = records.get(fix.changes[0].ref) or records[fix.evidence[0]]
        assert note.data["date"] >= subject.data["date"]


def test_records_must_be_opened_and_about_the_case():
    case, want = case_of("wholesale", "receipt_cancelled")
    fix = next(f for f in case.fixes if f.cause == "receipt_cancelled")
    answer = Answer(fix_id=fix.id, evidence=want["proof"], reason="ok")
    assert "never opened" in faults(case, answer, [])[0]
    other = next(r.ref for r in case.world.of("notes", "note") if case.finding.thing not in r.about)
    assert any("something else" in f for f in faults(case, Answer(fix_id=fix.id, evidence=[other], reason="ok"), [other]))


def test_a_cause_that_needs_a_note_cannot_pass_without_one():
    case, _ = case_of("services", "discount_agreed")
    fix = next(f for f in case.fixes if f.cause == "discount_agreed")
    invoice = next(r.ref for r in case.world.about(case.finding.thing) if r.kind == "invoice")
    assert any("written note" in f for f in faults(case, Answer(fix_id=fix.id, evidence=[invoice], reason="ok"), [invoice]))


def test_a_model_failure_leaves_the_case_with_a_person():
    case, _ = case_of("services", "invoice_twice")
    state, _ = run(case)  # the script has no replies, so the model call fails
    assert state["status"] == "needs_person" and state["usage"]["failed"]


def test_no_tool_can_change_anything():
    async def names():
        case, _ = case_of("services", "invoice_twice")
        async with Client(create_server({case.id: case})) as client:
            return {t.name for t in (await client.list_tools()).tools}
    assert asyncio.run(names()) == {"list_cases", "open_case", "records_about", "open_record", "check_answer"}
