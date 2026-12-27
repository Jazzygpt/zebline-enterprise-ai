import asyncio
import json
from pathlib import Path

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from mcp import Client

from examples.quoting.agent import rules
from examples.quoting.agent.graph import build, mcp_tools
from examples.quoting.agent.readers import ModelReader, RuleReader
from examples.quoting.agent.schema import Requirements, Room
from examples.quoting.tools import server

GOOD = "Aircon for our bedroom please, 4m x 3.5m. It's a house, GL99 1AB."


class FakeModel:
    """Stands in for an AI model: returns whatever the test says it would have replied."""

    def __init__(self, form, message="We are glad to help with your bedroom. An engineer will confirm the details."):
        self.form, self.message = form, message

    def with_structured_output(self, schema):
        outer = self

        class Form:
            async def ainvoke(self, _):
                if isinstance(outer.form, Exception):
                    raise outer.form
                return outer.form
        return Form()

    async def ainvoke(self, _):
        return type("Reply", (), {"text": self.message})()


def form(**changes):
    return {"service": "air_conditioning", "property_type": "home", "postcode": "GL99 1AB",
            "rooms": [{"room": "bedroom", "length": 4, "width": 3.5}], **changes}


def talk(reader, *steps):
    async def go():
        async with Client(server) as client:
            graph, at = build(reader, mcp_tools(client), InMemorySaver()), {"configurable": {"thread_id": "t"}}
            state = await graph.ainvoke({"messages": [steps[0]]}, at)
            for step in steps[1:]:
                state = await graph.ainvoke(Command(resume=step), at)
            return state
    return asyncio.run(go())


def test_asks_then_prices_then_waits_then_approves():
    first = "Aircon for our bedroom please. It's a house, GL99 1AB."
    assert talk(RuleReader(), first)["questions"] == ["Roughly how long and wide is the bedroom?"]
    waiting = talk(RuleReader(), first, "four by three and a half metres")
    assert waiting["status"] == "needs_approval" and waiting["quote"]["items"][0]["area_m2"] == "14.0"
    done = talk(RuleReader(), first, "four by three and a half metres", {"approve": True, "by": "Sam"})
    assert (done["status"], done["decided_by"]) == ("approved", "Sam")


@pytest.mark.parametrize("answer", [False, "yes", 1, None])
def test_only_a_plain_yes_approves(answer):
    assert talk(RuleReader(), GOOD, {"approve": answer, "by": "Sam"})["status"] == "rejected"


def test_sizes_the_model_invents_are_ignored():
    state = talk(ModelReader(FakeModel(form(rooms=[{"room": "bedroom", "length": 9, "width": 9}]))), GOOD)
    assert state["status"] == "needs_details"


def test_postcode_the_model_invents_is_ignored():
    state = talk(ModelReader(FakeModel(form(postcode="SW1A 1AA"))), GOOD)
    assert state["questions"] == ["What is the postcode?"]


@pytest.mark.parametrize("message", ["Yours for just £1.", "That is half price today.", "It costs ninety pounds, or ten if you hurry.", "We guarantee it.", ""])
def test_figures_and_offers_in_the_message_are_replaced(message):
    state = talk(ModelReader(FakeModel(form(), message)), GOOD)
    assert state["message"].startswith("Thank you for your enquiry") and "replaced" in state["log"][-1]


def test_model_failure_goes_to_a_person():
    assert talk(ModelReader(FakeModel(RuntimeError("offline"))), GOOD)["status"] == "referred"


def test_safety_words_are_caught_even_if_the_model_misses_them():
    state = talk(ModelReader(FakeModel(form())), GOOD + " There is a burning smell from the sockets.")
    assert state["reasons"] == ["Possible electrical fault"]


def test_stops_asking_after_three_replies():
    assert talk(RuleReader(), "hello", "hi", "hi", "hi")["status"] == "referred"


def test_no_tool_accepts_money():
    async def schemas():
        async with Client(server) as client:
            return json.dumps([t.input_schema for t in (await client.list_tools()).tools]).lower()
    text = asyncio.run(schemas())
    assert not any(word in text for word in ("price", "cost", "discount", "total", "markup"))


def test_feet_are_converted_and_numbers_must_be_stated():
    assert rules.area_m2(Room(room="loft", length=10, width=12, unit="ft"), "10ft by 12ft") == 11.15
    assert rules.area_m2(Room(room="loft", area=20), "a big loft") is None


def test_empty_form_asks_for_everything():
    assert len(rules.questions(Requirements(service="air_conditioning"), "hello")) == 3


def test_committed_cases_match_the_generator():
    from examples.quoting.evals.generate import generate
    saved = [json.loads(x) for x in (Path(__file__).parents[1] / "evals/cases.jsonl").read_text(encoding="utf-8").splitlines()]
    assert saved == json.loads(json.dumps(generate())) and len(saved) == 200 and sum(c["held_back"] for c in saved) == 50
