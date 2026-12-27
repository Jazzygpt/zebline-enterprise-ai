import copy
import json
from decimal import Decimal
from pathlib import Path

import pytest

from examples.quoting.pricing.engine import PricingError, price

RATES = json.loads((Path(__file__).parents[1] / "business.json").read_text(encoding="utf-8"))["rates"]


def line(cost, basis="ex_vat", **extra):
    return {"cost": cost, "basis": basis, **extra}


@pytest.fixture
def job():
    return {
        "lines": {"equipment": line(1000), "pipework": line(100), "electrical_materials": line(100),
                  "condensate": line(50), "mounting": line(50), "trunking": line(100), "consumables": line(20),
                  "electrician": line(200), "access": line(0), "travel": line(30)},
        "labour": {"engineers": 2, "hours_each": 8}, "vat_rate": "0.20"}


def test_worked_by_hand(job):
    # Cost: 1000 + 420 materials + 32 waste + 640 labour + 200 + 30 = 2322; x 1.04 = 2414.88
    # Sell: 1200 + 546 + 41.60 + 640 + 220 + 30 = 2677.60; x 1.04 = 2784.704
    q = price(job, RATES)
    assert (q.cost, q.subtotal, q.vat, q.total) == tuple(map(Decimal, ("2414.88", "2784.70", "556.94", "3341.64")))
    assert q.margin == Decimal("369.82") and q.review == ()


def test_unregistered_business_carries_supplier_vat(job):
    rates = {**RATES, "vat_registered": False}
    job["vat_rate"] = 0
    assert price(job, rates).cost > price(job, RATES).cost


def test_as_paid_cost_never_has_vat_added(job):
    for item in job["lines"].values():
        item["basis"] = "as_paid"
    job["vat_rate"] = 0
    assert price(job, {**RATES, "vat_registered": False}) == price(job, RATES)


def test_unregistered_business_cannot_charge_vat(job):
    with pytest.raises(PricingError, match="cannot charge VAT"):
        price(job, {**RATES, "vat_registered": False})


@pytest.mark.parametrize("name", ["equipment", "pipework", "electrician", "travel"])
def test_missing_line_is_refused_not_guessed(job, name):
    del job["lines"][name]
    with pytest.raises(PricingError, match=name):
        price(job, RATES)


@pytest.mark.parametrize("bad", [None, "", "abc", -1, "NaN", "Infinity", True])
def test_bad_amounts_are_refused(job, bad):
    job["lines"]["trunking"]["cost"] = bad
    with pytest.raises(PricingError):
        price(job, RATES)


def test_free_equipment_and_free_labour_are_refused(job):
    for change in (lambda j: j["lines"]["equipment"].update(cost=0), lambda j: j["labour"].update(hours_each=0)):
        broken = copy.deepcopy(job)
        change(broken)
        with pytest.raises(PricingError, match="more than zero"):
            price(broken, RATES)


def test_unknown_line_is_refused(job):
    job["lines"]["discount"] = line(500)
    with pytest.raises(PricingError, match="unknown"):
        price(job, RATES)


def test_missing_electrician_and_allowances_need_review(job):
    job["lines"]["electrician"]["cost"] = 0
    job["lines"]["trunking"]["allowance"] = True
    assert len(price(job, RATES).review) == 2
