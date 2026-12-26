"""Small helpers for inventing business data. Facts first, then the mistake, so the right answer is always known."""
import random
from collections import defaultdict
from datetime import date, timedelta

START = date(2026, 9, 1)


class Tables:
    """Invented exports from every system, in the shape those systems would produce."""

    def __init__(self, seed: int):
        self.rng, self.rows, self._next = random.Random(seed), defaultdict(list), defaultdict(int)

    def number(self, prefix: str, start: int = 100) -> str:
        self._next[prefix] += self.rng.randint(1, 4)
        return f"{prefix}{start + self._next[prefix]}"

    def day(self, low=0, high=60) -> date:
        return START + timedelta(days=self.rng.randint(low, high))

    def add(self, file: str, **row) -> dict:
        row = {k.replace("_", " "): str(v) for k, v in row.items()}
        self.rows[file].append(row)
        return row

    def shuffled(self) -> dict[str, list[dict]]:
        for rows in self.rows.values():
            self.rng.shuffle(rows)
        return dict(self.rows)


def uk(d: date) -> str:
    return d.strftime("%d/%m/%Y")
