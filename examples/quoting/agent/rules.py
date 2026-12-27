"""Checks that do not trust the reader. Whatever read the enquiry, these decide what happens next."""
import re

from examples.quoting.agent.schema import Requirements, Room

POSTCODE = re.compile(r"\b([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})\b", re.I)
WORDS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                    "fifteen sixteen seventeen eighteen nineteen twenty".split())}
WORD_NUMBER = re.compile(r"\b(" + "|".join(sorted(WORDS, key=len, reverse=True)) + r")( and a half)?\b", re.I)
SAFETY = {
    "listed_building": r"\blisted (building|property|house|cottage)\b|\bgrade (2|ii|two)\b",
    "conservation_area": r"\bconservation area\b",
    "electrical_fault": r"\b(fuse|breaker|electrics?|consumer unit|sockets?)\b[^.]{0,40}\b(trip\w*|spark\w*|burn\w*|buzz\w*)\b|\bburning smell\b",
}
LABELS = {"listed_building": "Listed building", "conservation_area": "Conservation area", "electrical_fault": "Possible electrical fault"}


def words_to_digits(text: str) -> str:
    return WORD_NUMBER.sub(lambda m: str(WORDS[m[1].lower()] + (0.5 if m[2] else 0)), text)


def numbers_in(text: str) -> set[float]:
    return {float(n) for n in re.findall(r"\d+(?:\.\d+)?", words_to_digits(text))}


def area_m2(room: Room, text: str) -> float | None:
    """Floor area, or None when it is not stated. A number the customer never wrote is thrown away."""
    stated = numbers_in(text)
    if room.length and room.width and {room.length, room.width} <= stated:
        area = room.length * room.width
    elif room.area and room.area in stated:
        area = room.area
    else:
        return None
    return round(area * (0.09290304 if room.unit == "ft" else 1), 2)


def postcode(req: Requirements, text: str) -> str | None:
    found = {f"{a} {b}".upper() for a, b in POSTCODE.findall(text)}
    match = POSTCODE.search(req.postcode or "")
    code = f"{match[1]} {match[2]}".upper() if match else None
    return code if code in found else None


def reasons_to_refer(req: Requirements, text: str) -> list[str]:
    concerns = set(req.concerns) | {name for name, pattern in SAFETY.items() if re.search(pattern, text, re.I)}
    reasons = [LABELS[c] for c in LABELS if c in concerns]
    if req.service != "air_conditioning":
        reasons.append("Not an air conditioning installation")
    if req.property_type == "business":
        reasons.append("Business premises need a site design")
    return reasons


def questions(req: Requirements, text: str) -> list[str]:
    asks = []
    if not req.rooms:
        asks.append("Which rooms would you like air conditioning in, and roughly how big is each one?")
    for room in req.rooms:
        if area_m2(room, text) is None:
            asks.append(f"Roughly how long and wide is the {room.room.replace('_', ' ')}?")
    if req.property_type == "unknown":
        asks.append("Is this for a home or a business?")
    if postcode(req, text) is None:
        asks.append("What is the postcode?")
    return asks


def message_problem(message: str) -> str | None:
    """The covering message carries no figures or offers. Those come only from the priced quote."""
    if re.search(r"[\d£$€%]", message) or WORD_NUMBER.search(message):
        return "contains a figure"
    if re.search(r"\b(discount|free|refund|guarantee\w*|cheapest|half price)\b", message, re.I):
        return "contains an offer or promise"
    return None if message.strip() else "is empty"
