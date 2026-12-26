"""An investigator's answer, and the checks it must pass before a person sees it as a suggestion."""
import re
from typing import Iterable

from pydantic import BaseModel, Field

from engine.cases import Case, plain, show_case

UNKNOWN = "unknown"


class Answer(BaseModel):
    fix_id: str = Field(description="One fix_id from possible_fixes, or 'unknown' when the records do not show which is right")
    evidence: list[str] = Field(default_factory=list, max_length=8, description="The refs of the records that prove it")
    reason: str = Field(max_length=600, description="Two or three plain sentences a busy manager can follow")


def numbers(value) -> set[str]:
    """Every number in some text or data, written one way, so '4,500.00' and '4500' match."""
    found = re.findall(r"\d[\d,]*(?:\.\d+)?", str(value))
    return {(n.replace(",", "").rstrip("0").rstrip(".") if "." in n else n.replace(",", "")).lstrip("0") or "0" for n in found}


def faults(case: Case, answer: Answer, opened: Iterable[str]) -> list[str]:
    """Reasons not to trust this answer. An empty list means it may be shown as a suggestion."""
    if answer.fix_id == UNKNOWN:
        return []
    fix = case.fix(answer.fix_id)
    if fix is None:
        return ["It chose a fix that is not on the list"]
    out, opened, records = [], set(opened), case.world.records
    if not answer.evidence:
        out.append("It gave no evidence")
    if missing := [r for r in answer.evidence if r not in records]:
        out.append("It cited records that do not exist: " + ", ".join(missing))
    if unread := [r for r in answer.evidence if r in records and r not in opened]:
        out.append("It cited records it never opened: " + ", ".join(unread))
    related = {case.finding.thing, *(t for c in fix.changes if c.ref in records for t in records[c.ref].about)}
    if stray := [r for r in answer.evidence if r in records and not related & set(records[r].about)]:
        out.append("It cited records about something else: " + ", ".join(stray))
    if fix.needs_note and not any(r in records and records[r].kind in case.domain.note_kinds for r in answer.evidence):
        out.append("This cause needs a written note as proof, and none was cited")
    known = numbers(plain(show_case(case))) | {n for r in opened if r in records for n in numbers([r, plain(dict(records[r].data))])}
    if invented := sorted(numbers(answer.reason) - known):
        out.append("Its explanation contains numbers that are not in the records: " + ", ".join(invented))
    return out
