"""Finds disagreements, and tests every possible fix on a copy before anyone is shown it."""
import pkgutil
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from importlib import import_module

from engine.model import Domain, Finding, Fix, World


def domains() -> dict[str, Domain]:
    """Every file in domains/ that defines DOMAIN. Adding an industry means adding a file, not editing the engine."""
    import domains as folder
    found = [import_module(f"domains.{m.name}") for m in pkgutil.iter_modules(folder.__path__)]
    return {m.DOMAIN.name: m.DOMAIN for m in found if hasattr(m, "DOMAIN")}


@dataclass(frozen=True)
class Case:
    domain: Domain
    world: World
    finding: Finding
    fixes: tuple[Fix, ...]

    @property
    def id(self) -> str:
        return f"{self.domain.name}/{self.finding.id}"

    def fix(self, id: str) -> Fix | None:
        return next((f for f in self.fixes if f.id == id), None)


def settles(domain: Domain, world: World, finding: Finding, fix: Fix) -> bool:
    """True only if the disagreement goes away and nothing else gets worse."""
    before = {f.id: abs(f.difference) for f in domain.check(world)}
    try:
        after = {f.id: abs(f.difference) for f in domain.check(world.with_changes(fix.changes))}
    except ValueError:
        return False
    return finding.id not in after and all(size <= before.get(id, Decimal(0)) for id, size in after.items())


def open_cases(domain: Domain, world: World) -> list[Case]:
    cases = []
    for finding in domain.check(world):
        fixes = {f.id: f for f in domain.fixes(world, finding) if settles(domain, world, finding, f)}
        cases.append(Case(domain, world, finding, tuple(fixes.values())))
    return cases


def plain(value):
    """Dates and exact numbers as text, for screens, tools and storage."""
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, Decimal):
        return f"{value:f}"
    return value.isoformat() if isinstance(value, date) else value


def show_record(record) -> dict:
    return {"ref": record.ref, "about": list(record.about), **plain(dict(record.data))}


def show_case(case: Case) -> dict:
    f = case.finding
    return {
        "id": case.id, "domain": case.domain.title, "title": f.title, "about": f.thing, "unit": f.unit,
        "left": {"system": f.left[0], "value": plain(f.left[1])}, "right": {"system": f.right[0], "value": plain(f.right[1])},
        "difference": plain(f.difference),
        "possible_fixes": [{"fix_id": x.id, "cause": case.domain.causes[x.cause], "summary": x.summary, "needs_written_evidence": x.needs_note,
                            "suggested_by": list(x.evidence)} for x in case.fixes]}
