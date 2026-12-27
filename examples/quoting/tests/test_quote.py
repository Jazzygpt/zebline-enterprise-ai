import pytest

from examples.quoting.pricing.engine import PricingError
from examples.quoting.pricing.quote import find_system, quote_rooms


def test_picks_the_smallest_system_that_covers_the_room():
    assert find_system("bedroom", 18)["code"] == "NA-20"   # 1.98 kW
    assert find_system("bedroom", 19)["code"] == "NA-25"   # 2.09 kW


def test_every_room_gets_an_indoor_and_outdoor_unit_and_its_own_labour():
    one, two = quote_rooms([{"room": "bedroom", "area_m2": 14}]), quote_rooms([{"room": "bedroom", "area_m2": 14}] * 2)
    assert float(two["subtotal"]) == pytest.approx(2 * float(one["subtotal"]), abs=0.01)
    assert all(i["indoor_unit"] and i["outdoor_unit"] for i in two["items"])


@pytest.mark.parametrize("rooms", [[], [{"room": "bedroom", "area_m2": 14}] * 5, [{"room": "bedroom", "area_m2": 1}],
                                   [{"room": "bedroom", "area_m2": 400}], [{"room": "conservatory", "area_m2": 45}],
                                   [{"room": "garage", "area_m2": 14}], [{"room": "bedroom", "area_m2": "NaN"}]])
def test_refuses_jobs_outside_the_rules(rooms):
    with pytest.raises(PricingError):
        quote_rooms(rooms)
