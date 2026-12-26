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
