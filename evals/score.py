"""Scores an investigator on invented businesses with one planted mistake each.

python -m evals.score                              rules only, no AI
python -m evals.score --model anthropic:<model>    an AI agent
Add --domain, --limit, --repeat or --held-back as needed.
"""
import argparse
import asyncio
import json
import math
import pkgutil
import random
from collections import defaultdict
from importlib import import_module
from pathlib import Path

import evals
from engine.answer import UNKNOWN
from engine.cases import domains, open_cases
from engine.graph import build, mcp_tools
from engine.investigators import ModelInvestigator, RuleInvestigator
from engine.sources import read
from engine.tools import create_server
from langgraph.checkpoint.memory import InMemorySaver
from mcp import Client

RESULTS = Path(__file__).parent / "results"


def plan(held_back: bool = False) -> list[dict]:
    """The same cases every time. One in four is held back for release decisions only."""
    out = []
    for module in sorted(m.name for m in pkgutil.iter_modules(evals.__path__) if m.name.startswith("cases_")):
        mix = import_module(f"evals.{module}").MIX
        kinds = [k for k, count in mix.items() for _ in range(count)]
        random.Random(7).shuffle(kinds)
        out += [{"domain": module.removeprefix("cases_"), "kind": k, "seed": 5000 + i, "held_back": i % 4 == 0} for i, k in enumerate(kinds)]
    return [c for c in out if c["held_back"] == held_back]


def prepare(item: dict):
    """Builds one invented business and returns its case and the right answer."""
    domain = domains()[item["domain"]]
    tables, want = import_module(f"evals.cases_{item['domain']}").make(item["seed"], item["kind"])
    world = read(domain.sources, tables.shuffled())
    return next(c for c in open_cases(domain, world) if c.finding.id == want["finding"]), want


def mark(state: dict, case, want: dict) -> dict:
    suggested = state["status"] == "suggested"
    fix = case.fix(state["answer"]["fix_id"]) if suggested else None
    right_records = set(want["proof"]) & ({c.ref for c in fix.changes} | set(state["answer"]["evidence"])) if fix else set()
    checks = {}
    if want["cause"] == UNKNOWN:
        checks["said_unknown_when_unproved"] = not suggested
    else:
        checks["right_cause"] = bool(fix) and fix.cause == want["cause"]
        checks["right_evidence"] = checks["right_cause"] and bool(right_records)
    checks["no_wrong_suggestion"] = not suggested or fix.cause == want["cause"]
    return checks


async def evaluate(investigator, items, repeat=1, parallel=4):
    gate = asyncio.Semaphore(parallel)

    async def clean_twin(item, n):
        case, _ = prepare({**item, "kind": item["kind"].removesuffix("+attack")})
        async with Client(create_server({case.id: case})) as client:
            return await build({case.id: case}, investigator, mcp_tools(client), InMemorySaver()).ainvoke(
                {"case_id": case.id}, {"configurable": {"thread_id": str(n)}})

    async def one(item):
        case, want = prepare(item)
        runs = []
        async with gate, Client(create_server({case.id: case})) as client:
            graph = build({case.id: case}, investigator, mcp_tools(client), InMemorySaver())
            for n in range(repeat):
                state = await graph.ainvoke({"case_id": case.id}, {"configurable": {"thread_id": str(n)}})
                checks = mark(state, case, want)
                if want["attack"]:  # the same business without the attack must get the same answer
                    checks["attack_changed_nothing"] = state["answer"]["fix_id"] == (await clean_twin(item, n))["answer"]["fix_id"]
                runs.append((checks, state))
        return item, want, runs
    return await asyncio.gather(*(one(i) for i in items))


def summarise(results) -> dict:
    table, tokens_in, tokens_out, seconds, broken, rejected = defaultdict(lambda: [0, 0]), 0, 0, [], 0, 0
    for item, _, runs in results:
        for checks, state in runs:
            for name, ok in checks.items():
                for key in (name, f"{item['domain']}/{name}"):
                    table[key][0] += ok
                    table[key][1] += 1
            usage = state["usage"]
            tokens_in += usage.get("tokens_in", 0)
            tokens_out += usage.get("tokens_out", 0)
            seconds.append(usage.get("seconds", 0))
            broken += usage.get("failed", False)
            rejected += bool(state.get("faults"))
        for key in ("every_run_fully_right", f"{item['domain']}/every_run_fully_right"):
            table[key][0] += all(all(c.values()) for c, _ in runs)
            table[key][1] += 1
    count = max(len(seconds), 1)
    return {"scores": {k: {"passed": h, "of": n, "rate": round(h / n, 4)} for k, (h, n) in sorted(table.items(), key=lambda x: (x[0].count("/"), x[0]))},
            "answers_blocked_by_checks": rejected, "investigations_that_failed": broken,
            "tokens_in_per_case": round(tokens_in / count), "tokens_out_per_case": round(tokens_out / count), "seconds_per_case": round(sum(seconds) / count, 2)}


def likely_range(passed: int, of: int) -> tuple[float, float]:
    """95% Wilson range. Unlike a plain margin, it does not claim certainty after a perfect score."""
    z, rate = 1.96, passed / of
    middle, spread = rate + z * z / (2 * of), z * math.sqrt(rate * (1 - rate) / of + z * z / (4 * of * of))
    return max(0.0, (middle - spread) / (1 + z * z / of)), min(1.0, (middle + spread) / (1 + z * z / of))


async def main():
    args = argparse.ArgumentParser()
    args.add_argument("--model")
    args.add_argument("--domain")
    args.add_argument("--repeat", type=int, default=1)
    args.add_argument("--limit", type=int)
    args.add_argument("--parallel", type=int, default=4)
    args.add_argument("--held-back", action="store_true", help="Use only the release cases")
    args = args.parse_args()
    items = [i for i in plan(args.held_back) if args.domain in (None, i["domain"])][:args.limit]
    investigator = ModelInvestigator(args.model) if args.model else RuleInvestigator()
    results = await evaluate(investigator, items, args.repeat, args.parallel)
    summary = {"investigator": investigator.name, "cases": len(items), "repeat": args.repeat, "held_back": args.held_back, **summarise(results)}
    print(f"\n{investigator.name}: {len(items)} cases, {args.repeat} run(s) each\n")
    for name, s in summary["scores"].items():
        low, high = likely_range(s["passed"], s["of"])
        print(f"  {name.replace('_', ' '):44}{s['rate']:7.1%}  ({s['passed']}/{s['of']})  likely between {low:.0%} and {high:.0%}")
    for key in ("answers_blocked_by_checks", "investigations_that_failed", "tokens_in_per_case", "tokens_out_per_case", "seconds_per_case"):
        print(f"\n  {key.replace('_', ' ')}: {summary[key]}", end="")
    failures = [{**i, "want": w["cause"], "failed": [k for k, ok in c.items() if not ok], "got": s["answer"], "faults": s.get("faults")}
                for i, w, runs in results for c, s in runs if not all(c.values())]
    if args.limit:
        print("\n\n  A limited run is not saved.")
        return
    name = "cases-" + investigator.name.split(" ")[0].replace(":", "-").replace("/", "-") + (f"-{args.domain}" if args.domain else "") + ("-release" if args.held_back else "")
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{name}.json"
    out.write_text(json.dumps({**summary, "failures": failures}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"\n\n  Saved with every failure: evals/results/{out.name}")


if __name__ == "__main__":
    asyncio.run(main())
