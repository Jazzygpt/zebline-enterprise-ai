import csv
import io
import shutil

import pytest
from fastapi.testclient import TestClient

from engine.investigators import RuleInvestigator
from web.app import cell, create_app
from web.data import DEMO


@pytest.fixture
def client(tmp_path):
    def start(data=DEMO, key="test"):
        return TestClient(create_app(RuleInvestigator(), data, str(tmp_path / "t.db"), "test"), headers={"X-Staff-Key": key})
    return start


def cases(c):
    return {x["title"].split(":")[0]: x for x in c.get("/api/cases").json()["cases"]}


def test_wrong_key_is_refused_everywhere(client):
    with client(key="nope") as c:
        assert {c.get(p).status_code for p in ("/api/cases", "/api/cases/x", "/api/corrections.csv")} == {401}
        assert {c.post(f"/api/cases/x/{a}", json={"fix_id": "none", "by": "a"}).status_code for a in ("investigate", "decision")} == {401}


def test_a_case_from_start_to_correction_across_a_restart(client):
    with client() as c:
        case = cases(c)["New Star Traders"]
        url = f"/api/cases/{case['key']}"
        assert c.post(url + "/decision", json={"fix_id": "none", "by": "Sam"}).status_code == 409  # not investigated yet
        assert c.post(url + "/investigate").json()["status"] in ("suggested", "needs_person")
    with client() as c:
        assert c.get(url).json()["status"] in ("suggested", "needs_person")
        fix = next(f["fix_id"] for f in case["possible_fixes"] if f["fix_id"].startswith("payment_wrong_customer"))
        assert c.post(url + "/decision", json={"fix_id": "made_up", "by": "Sam"}).status_code == 422
        assert c.post(url + "/decision", json={"fix_id": fix, "by": "   "}).status_code == 422
        assert c.post(url + "/decision", json={"fix_id": fix, "by": "Sam"}).json()["decision"]["by"] == "Sam"
        assert c.post(url + "/decision", json={"fix_id": "none", "by": "Ann"}).status_code == 409
        other = cases(c)["Star Traders"]
        assert other["status"] == "settled" and "New Star" in other["settled_by"]
        c.post(f"/api/cases/{other['key']}/investigate")
        assert c.post(f"/api/cases/{other['key']}/decision", json={"fix_id": "none", "by": "Sam"}).status_code == 409
        rows = list(csv.DictReader(io.StringIO(c.get("/api/corrections.csv").text.lstrip("\ufeff"))))
        assert [(r["Field"], r["Old value"], r["New value"], r["Approved by"]) for r in rows] == [("customer", "C06", "C05", "Sam")]


def test_changed_data_is_never_shown_with_an_old_investigation(client, tmp_path):
    data = tmp_path / "data"
    shutil.copytree(DEMO, data)
    with client(data) as c:
        old = cases(c)["Hilltop Motors"]["key"]
        c.post(f"/api/cases/{old}/investigate")
    notes = data / "wholesale" / "notes.csv"
    notes.write_text(notes.read_text(encoding="utf-8") + "N9999,01/10/2026,Kate,C03,,New information\n", encoding="utf-8")
    with client(data) as c:
        new = cases(c)["Hilltop Motors"]
        assert new["key"] != old and new["status"] == "new"


def test_spreadsheet_formulas_are_disarmed():
    assert cell("=1+1") == "'=1+1" and cell("@x") == "'@x" and cell("-15") == "-15"


class CountingAI:
    """Stands in for an AI model, so the daily limit can be tested without paying for one."""
    name = "pretend-ai"

    def __init__(self):
        self.calls = 0

    async def investigate(self, case, call_tool):
        self.calls += 1
        return await RuleInvestigator().investigate(case, call_tool)


def demo_app(tmp_path, ai=None, limit=100, data=None):
    return create_app(ai or RuleInvestigator(), data, str(tmp_path / "demo.db"), demo=True, daily_limit=limit)


def test_demo_needs_no_key_and_visitors_do_not_see_each_other(tmp_path):
    app = demo_app(tmp_path)
    with TestClient(app) as ann:
        bob = TestClient(app)
        assert "data-demo" in ann.get("/").text
        case = cases(ann)["New Star Traders"]
        url = f"/api/cases/{case['key']}"
        ann.post(url + "/investigate")
        assert ann.post(url + "/decision", json={"fix_id": "none", "by": "Ann"}).json()["status"] == "decided"
        assert bob.get(url).json()["status"] == "new"
        assert ann.get(url).json()["decision"]["by"] == "Ann"


def test_demo_stops_paying_for_ai_at_the_daily_limit(tmp_path):
    ai = CountingAI()
    with TestClient(demo_app(tmp_path, ai, limit=2)) as c:
        listing = c.get("/api/cases").json()
        assert listing["notice"] is None
        for x in listing["cases"][:4]:
            for _ in range(2):  # asking again must not pay again
                assert c.post(f"/api/cases/{x['key']}/investigate").json()["status"] in ("suggested", "needs_person")
        assert ai.calls == 2
        assert "limit" in c.get("/api/cases").json()["notice"]
        assert "rules" in c.get(f"/api/cases/{listing['cases'][3]['key']}").json()["log"][0]["what"]


def test_demo_never_opens_real_exports(tmp_path, client):
    data = tmp_path / "real"
    shutil.copytree(DEMO, data)
    (data / "wholesale" / "customers.csv").write_text((data / "wholesale" / "customers.csv").read_text(encoding="utf-8").replace("Hilltop Motors", "Real Customer"), encoding="utf-8")
    with client(data) as staff:
        assert "Real Customer" in cases(staff)
    with TestClient(demo_app(tmp_path, data=data)) as c:
        assert "Real Customer" not in cases(c)
