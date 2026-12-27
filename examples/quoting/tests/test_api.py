import pytest
from fastapi.testclient import TestClient

from examples.quoting.agent.readers import RuleReader
from examples.quoting.api.app import create_app

KEY = {"X-Staff-Key": "test"}
GOOD = {"text": "Aircon for our bedroom please, 4m x 3.5m. It's a house, GL99 1AB."}


@pytest.fixture
def database(tmp_path):
    return str(tmp_path / "test.db")


def client(database):
    return TestClient(create_app(RuleReader(), database, "test"), headers=KEY)


def test_wrong_key_is_refused_everywhere(database):
    with client(database) as c:
        bad = {"X-Staff-Key": "nope"}
        assert c.get("/api/enquiries", headers=bad).status_code == 401
        assert c.post("/api/enquiries", json=GOOD, headers=bad).status_code == 401
        assert c.post("/api/enquiries/x/decision", json={"approve": True, "by": "a", "total": "1"}, headers=bad).status_code == 401


def test_quote_survives_a_restart_and_is_decided_once(database):
    with client(database) as c:
        quote = c.post("/api/enquiries", json=GOOD).json()
        assert quote["status"] == "needs_approval"
    with client(database) as c:
        url, body = f"/api/enquiries/{quote['id']}/decision", {"approve": True, "by": "Sam", "total": quote["quote"]["total"]}
        assert c.post(url, json={**body, "total": "1.00"}).status_code == 409
        assert c.post(url, json=body).json()["status"] == "approved"
        assert c.post(url, json={**body, "approve": False}).status_code == 409
        assert c.get("/api/enquiries").json()[0]["decided_by"] == "Sam"


def test_reply_only_when_details_are_wanted(database):
    with client(database) as c:
        id = c.post("/api/enquiries", json={"text": "Aircon for my bedroom, GL99 1AB"}).json()["id"]
        assert c.post(f"/api/enquiries/{id}/reply", json={"text": "4m x 3m"}).json()["status"] == "needs_approval"
        assert c.post(f"/api/enquiries/{id}/reply", json={"text": "again"}).status_code == 409
        assert c.post("/api/enquiries/missing/reply", json={"text": "hi"}).status_code == 404
