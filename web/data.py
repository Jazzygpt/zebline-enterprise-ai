"""Loads every industry that has a folder of exports."""
import hashlib
import json
import os
from pathlib import Path

from engine.cases import Case, domains, open_cases, show_case, show_record
from engine.sources import read_folder

DEMO = Path(__file__).parent.parent / "demo"


def folder() -> Path:
    return Path(os.environ.get("DATA") or DEMO)


def load(data: Path) -> tuple[dict[str, Case], list[str]]:
    """Every open case, and every row that could not be read. DATA/<industry>/ holds that industry's CSV exports."""
    cases, problems = {}, []
    for name, domain in domains().items():
        if (data / name).is_dir():
            world = read_folder(domain.sources, data / name)
            problems += [f"{domain.title}: {p}" for p in world.problems]
            cases |= {c.id: c for c in open_cases(domain, world)}
    if not cases and not any((data / n).is_dir() for n in domains()):
        raise SystemExit(f"No exports found. Expected one of these folders in {data}: {', '.join(domains())}")
    return cases, problems


def key(case: Case) -> str:
    """Changes when the case or any record behind it changes, so an old investigation is never shown against new data."""
    facts = json.dumps([show_case(case), sorted((show_record(r) for r in case.world.about(case.finding.thing)), key=lambda r: r["ref"])], sort_keys=True)
    return hashlib.sha256(facts.encode()).hexdigest()[:16]
