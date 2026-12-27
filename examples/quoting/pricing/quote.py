"""Turns rooms into a priced quote. The caller gives rooms and sizes only, never a price."""
import json
import os
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from examples.quoting.pricing.engine import PricingError, price


@lru_cache
def business() -> dict:
    default = Path(__file__).parents[1] / "business.json"
    return json.loads(Path(os.environ.get("BUSINESS_CONFIG", default)).read_text(encoding="utf-8"))


def find_system(room: str, area_m2) -> dict:
    """The smallest listed system that covers the room. Raises PricingError outside the safe range."""
    shop = business()
    limits = shop["limits"]
    if room not in shop["watts_per_m2"]:
        raise PricingError(f"unknown room type: {room}")
    area = Decimal(str(area_m2))
    if not area.is_finite() or not limits["min_area_m2"] <= area <= limits["max_area_m2"]:
        raise PricingError(f"{room} is outside the size range this tool may quote for")
    needed = area * shop["watts_per_m2"][room] / 1000
    for system in sorted(shop["systems"], key=lambda s: Decimal(s["kw"])):
        if Decimal(system["kw"]) >= needed:
            return {**system, "needed_kw": str(needed.quantize(Decimal("0.01")))}
    raise PricingError(f"{room} needs more than the largest listed system")


def quote_rooms(rooms: list[dict]) -> dict:
    """Price one separate system per room, using listed supplier costs."""
    shop = business()
    if not 1 <= len(rooms) <= shop["limits"]["max_rooms"]:
        raise PricingError(f"between 1 and {shop['limits']['max_rooms']} rooms can be quoted")
    systems = [find_system(r["room"], r["area_m2"]) for r in rooms]
    count, each = len(rooms), shop["per_room"]
    lines = {n: {"cost": Decimal(c) * count, "basis": "ex_vat"} for n, c in each["costs"].items()}
    lines["equipment"] = {"cost": sum(Decimal(s["cost"]) for s in systems), "basis": "ex_vat"}
    result = price({"lines": lines, "vat_rate": shop["home_vat_rate"],
                    "labour": {"engineers": each["engineers"], "hours_each": each["hours_each"] * count}}, shop["rates"])
    return {
        "items": [{"room": r["room"], "area_m2": str(r["area_m2"]), "needed_kw": s["needed_kw"], "system": s["code"],
                   "indoor_unit": s["indoor"], "outdoor_unit": s["outdoor"], "kw": s["kw"]} for r, s in zip(rooms, systems)],
        "subtotal": str(result.subtotal), "vat": str(result.vat), "total": str(result.total),
        "margin_rate": str(result.margin_rate), "review": list(result.review)}
