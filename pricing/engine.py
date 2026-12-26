"""Fixed-rule quote pricing. No AI model is involved in any figure produced here.

The rules are explained in docs/pricing-rules.md.
"""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

PENNY = Decimal("0.01")
MATERIALS = ("pipework", "electrical_materials", "condensate", "mounting", "trunking", "consumables")
WASTED = MATERIALS[:-1]  # consumables carry no waste allowance
OTHER = ("electrician", "access", "travel")
BASES = ("ex_vat", "as_paid")


class PricingError(ValueError):
    """The job cannot be priced. Nothing is guessed."""


@dataclass(frozen=True)
class Quote:
    cost: Decimal
    subtotal: Decimal
    vat: Decimal
    total: Decimal
    margin: Decimal
    margin_rate: Decimal
    review: tuple[str, ...]


def _number(value, name):
    if value is None or isinstance(value, bool):
        raise PricingError(f"{name} is missing")
    try:
        number = Decimal(str(value))
    except ArithmeticError:
        raise PricingError(f"{name} is not a number: {value!r}") from None
    if not number.is_finite() or number < 0:
        raise PricingError(f"{name} must be zero or more")
    return number


def price(job: dict, rates: dict) -> Quote:
    """Price one job. Raises PricingError when an input is missing or invalid."""
    if not isinstance(rates.get("vat_registered"), bool):
        raise PricingError("vat_registered must be true or false")
    registered = rates["vat_registered"]
    standard = _number(rates.get("standard_vat_rate"), "standard_vat_rate")
    lines = job.get("lines", {})
    unknown = set(lines) - {"equipment", *MATERIALS, *OTHER}
    if unknown:
        raise PricingError(f"unknown cost lines: {sorted(unknown)}")

    def cost_of(name):
        line = lines.get(name)
        if line is None:
            raise PricingError(f"{name} is missing; enter 0 if it is not needed")
        if line.get("basis") not in BASES:
            raise PricingError(f"{name} needs a basis: {' or '.join(BASES)}")
        amount = _number(line.get("cost"), name)
        # A business that is not VAT registered cannot reclaim supplier VAT, so it is a real cost.
        return amount * (1 + standard) if line["basis"] == "ex_vat" and not registered else amount

    costs = {name: cost_of(name) for name in ("equipment", *MATERIALS, *OTHER)}
    if costs["equipment"] == 0:
        raise PricingError("equipment cost must be more than zero")

    costs["waste"] = sum(costs[n] for n in WASTED) * _number(rates.get("waste_rate"), "waste_rate")
    labour = job.get("labour", {})
    engineers = _number(labour.get("engineers"), "engineers")
    hours = _number(labour.get("hours_each"), "hours_each")
    if engineers == 0 or hours == 0:
        raise PricingError("labour must be more than zero")
    costs["labour"] = engineers * hours * _number(rates.get("labour_rate"), "labour_rate")

    markups = rates.get("markup", {})
    group = {"equipment": "equipment", "labour": "labour", "travel": "travel",
             "electrician": "subcontract", "access": "subcontract"}
    sell = {n: c * (1 + _number(markups.get(group.get(n, "materials")), f"{n} markup")) for n, c in costs.items()}

    contingency = 1 + _number(rates.get("contingency_rate"), "contingency_rate")
    cost, subtotal = sum(costs.values()) * contingency, sum(sell.values()) * contingency
    vat_rate = _number(job.get("vat_rate"), "vat_rate")
    if not registered and vat_rate:
        raise PricingError("a business that is not VAT registered cannot charge VAT")

    review = []
    if costs["electrician"] == 0:
        review.append("No electrician cost: confirm who does and certifies the electrical work")
    review += [f"{n} is a round-sum allowance, not built up from parts" for n in MATERIALS if lines[n].get("allowance")]

    def pence(value):
        return value.quantize(PENNY, ROUND_HALF_UP)

    subtotal_p = pence(subtotal)
    vat = pence(subtotal_p * vat_rate)
    return Quote(pence(cost), subtotal_p, vat, subtotal_p + vat, pence(subtotal - cost),
                 ((subtotal - cost) / subtotal).quantize(Decimal("0.0001")), tuple(review))
