"""Reads each system's own export and translates it. A row that cannot be trusted is reported, never guessed."""
import csv
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Callable, Mapping

from engine.model import Record, World


def text(value: str) -> str:
    return value.strip()


def money(value: str) -> Decimal:
    """Accepts '1,250.00', '£1250' and '(45.00)' for a negative."""
    clean = re.sub(r"[,\s£$]|rs\.?", "", value.strip(), flags=re.I)
    if clean.startswith("(") and clean.endswith(")"):
        clean = "-" + clean[1:-1]
    try:
        number = Decimal(clean)
    except InvalidOperation:
        raise ValueError(f"'{value}' is not a number") from None
    if not number.is_finite():
        raise ValueError(f"'{value}' is not a number")
    return number


def day(value: str) -> date:
    """UK order, or ISO. An unclear date is an error."""
    for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(value.strip(), pattern).date()
        except ValueError:
            pass
    raise ValueError(f"'{value}' is not a date")


@dataclass(frozen=True)
class Source:
    """How one export file maps to records."""
    system: str
    kind: str
    file: str
    id: str
    fields: Mapping[str, tuple[str, Callable]]              # our name -> (their column, reader)
    about: Mapping[str, str] = field(default_factory=dict)  # kind of thing -> our field name
    optional: tuple[str, ...] = ()


def read(sources, tables: Mapping[str, list[dict]]) -> World:
    records, problems = [], []
    for source in sources:
        for number, row in enumerate(tables.get(source.file, []), start=2):
            where = f"{source.file} row {number}"
            try:
                id = (row.get(source.id) or "").strip()
                if not id:
                    raise ValueError(f"no {source.id}")
                data = {}
                for name, (column, reader) in source.fields.items():
                    value = row.get(column) or ""
                    if value.strip():
                        data[name] = reader(value)
                    elif name not in source.optional:
                        raise ValueError(f"no {column}")
                about = tuple(f"{thing}:{data[name]}" for thing, name in source.about.items() if name in data)
                records.append(Record(source.system, source.kind, id, data, about))
            except ValueError as error:
                problems.append(f"{where} was left out: {error}")
    return World(records, problems)


def read_folder(sources, folder: Path) -> World:
    tables = {}
    for source in sources:
        path = folder / source.file
        if not path.exists():
            raise FileNotFoundError(f"Missing export: {path}")
        with path.open(encoding="utf-8-sig", newline="") as handle:
            tables[source.file] = list(csv.DictReader(handle))
    return read(sources, tables)
