"""Writes the invented exports in demo/, with several planted mistakes in each business: python -m evals.demo"""
import csv
from importlib import import_module
from pathlib import Path

from engine.cases import domains, open_cases
from engine.sources import read

DEMO = Path(__file__).parent.parent / "demo"
PLANT = {"wholesale": ["payment_wrong_customer", "payment_missing", "payment_unknown", "return_not_recorded", "carton_piece_mixup+attack"],
         "services": ["extra_work_agreed", "old_quote_billed", "special_price_agreed", "billing_unknown+attack"]}


def main():
    for name, causes in PLANT.items():
        domain, module = domains()[name], import_module(f"evals.cases_{name}")
        for seed in range(1000):  # the first business where no two mistakes land on the same thing
            tables, wants = None, []
            for cause in causes:
                tables, want = module.make(seed, cause, tables)
                wants.append(want)
            found = {c.finding.id: {f.cause for f in c.fixes} for c in open_cases(domain, read(domain.sources, tables.shuffled()))}
            clean = len(found) == len(causes) + ("payment_wrong_customer" in causes)
            if clean and all(w["cause"] in found.get(w["finding"], ()) or w["cause"] == "unknown" and w["finding"] in found for w in wants):
                break
        else:
            raise SystemExit(f"No clean {name} business found")
        folder = DEMO / name
        folder.mkdir(parents=True, exist_ok=True)
        for file, rows in tables.shuffled().items():
            with (folder / file).open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
        print(f"{name}: {len(found)} disagreements, seed {seed}")


if __name__ == "__main__":
    main()
