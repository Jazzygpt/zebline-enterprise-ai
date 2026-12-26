"""The shared language every industry is translated into: records about things, findings and fixes."""
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any, Callable, Iterable, Mapping


@dataclass(frozen=True)
class Record:
    """One row from one system. `about` names the real-world things it describes, such as 'customer:C1'."""
    system: str
    kind: str
    id: str
    data: Mapping[str, Any]
    about: tuple[str, ...]

    @property
    def ref(self) -> str:
        return f"{self.system}:{self.kind}:{self.id}"


@dataclass(frozen=True)
class Change:
    """A correction to one record. Only ever applied to a copy."""
    action: str  # add, set or remove
    ref: str
    data: Mapping[str, Any] = field(default_factory=dict)
    about: tuple[str, ...] = ()


class World:
    """Everything known, from every system. Never changed in place."""

    def __init__(self, records: Iterable[Record], problems: Iterable[str] = ()):
        self.records: dict[str, Record] = {}
        self.problems = list(problems)
        for record in records:
            if record.ref in self.records:
                self.problems.append(f"{record.ref} appears twice; the first was kept")
            else:
                self.records[record.ref] = record

    def of(self, system: str, kind: str) -> list[Record]:
        return [r for r in self.records.values() if (r.system, r.kind) == (system, kind)]

    def about(self, thing: str) -> list[Record]:
        return [r for r in self.records.values() if thing in r.about]

    def things(self, kind: str) -> list[str]:
        return sorted({t for r in self.records.values() for t in r.about if t.startswith(kind + ":")})

    def with_changes(self, changes: Iterable[Change]) -> "World":
        records = dict(self.records)
        for change in changes:
            exists = change.ref in records
            if (change.action == "add") == exists:
                raise ValueError(f"cannot {change.action} {change.ref}")
            if change.action == "remove":
                del records[change.ref]
            elif change.action == "add":
                system, kind, id = change.ref.split(":", 2)
                records[change.ref] = Record(system, kind, id, dict(change.data), change.about)
            elif change.action == "set":
                old = records[change.ref]
                records[change.ref] = replace(old, data={**old.data, **change.data}, about=change.about or old.about)
            else:
                raise ValueError(f"unknown action: {change.action}")
        return World(records.values())


@dataclass(frozen=True)
class Finding:
    """Two systems disagree about one thing."""
    rule: str
    thing: str
    title: str
    left: tuple[str, Decimal]
    right: tuple[str, Decimal]
    unit: str

    @property
    def id(self) -> str:
        return f"{self.rule}:{self.thing}"

    @property
    def difference(self) -> Decimal:
        return self.right[1] - self.left[1]


@dataclass(frozen=True)
class Fix:
    """One possible explanation, and the correction it would need."""
    cause: str
    summary: str
    changes: tuple[Change, ...]
    evidence: tuple[str, ...] = ()  # records that suggest it
    needs_note: bool = False        # the numbers alone cannot show it; somebody must have written it down

    @property
    def id(self) -> str:
        return f"{self.cause}:{self.changes[0].ref}"


@dataclass(frozen=True)
class Domain:
    """Everything the engine needs to know about one industry."""
    name: str
    title: str
    sources: tuple
    check: Callable[[World], list[Finding]]
    fixes: Callable[[World, Finding], list[Fix]]
    causes: Mapping[str, str]             # code -> plain English
    keywords: Mapping[str, str]           # cause -> pattern, used only by the no-AI baseline
    note_kinds: tuple[str, ...] = ("note",)
