"""A company that quotes, does and bills jobs. The quote, the invoice and the supplier's price list often disagree."""
from decimal import Decimal

from engine.model import Change, Domain, Finding, Fix, Record, World
from engine.sources import Source, day, money, text

SOURCES = (
    Source("jobs", "job", "jobs.csv", "Job", {"job": ("Job", text), "customer": ("Customer", text), "date": ("Done On", day)}, {"job": "job"}),
    Source("quotes", "quote", "quotes.csv", "Quote",
           {"job": ("Job", text), "revision": ("Rev", money), "date": ("Sent", day), "status": ("Status", text), "amount": ("Total", money),
            "model": ("Equipment", text), "equipment_cost": ("Equipment Cost", money)}, {"job": "job", "model": "model"}),
    Source("accounts", "invoice", "invoices.csv", "Invoice No", {"job": ("Job Ref", text), "date": ("Invoice Date", day), "amount": ("Net", money)}, {"job": "job"}),
    Source("supplier", "price", "supplier_prices.csv", "Code", {"model": ("Code", text), "amount": ("Your Price", money), "date": ("Valid From", day)}, {"model": "model"}),
    Source("notes", "note", "notes.csv", "Note", {"date": ("Date", day), "written_by": ("Written By", text), "job": ("Job", text), "text": ("Text", text)}, {"job": "job"}),
)

CAUSES = {
    "invoice_twice": "The job was invoiced twice",
    "old_quote_billed": "The invoice used an old version of the quote",
    "invoice_typed_wrong": "The invoice amount was typed wrongly",
    "extra_work_agreed": "Extra work was agreed on site but never added to the quote",
    "discount_agreed": "A discount was agreed but never added to the quote",
    "final_bill_due": "Only part of the job has been invoiced so far",
    "equipment_underpriced": "The quote used an equipment price below the supplier's price",
    "special_price_agreed": "The supplier agreed a special price for this job",
}
KEYWORDS = {
    "extra_work_agreed": r"\bextra\b|\badded\b|\balso (fitted|did|installed)", "discount_agreed": r"\bdiscount|\bknock|\boff the (bill|price)",
    "final_bill_due": r"\bdeposit\b|\bfirst (half|part|stage)|\bbalance\b", "special_price_agreed": r"\bspecial price|\bpromo|\bdeal\b",
}


def _of(world: World, thing: str, system: str, kind: str) -> list[Record]:
    return [r for r in world.of(system, kind) if thing in r.about]


def _accepted(world: World, job: str) -> Record | None:
    quotes = [q for q in _of(world, job, "quotes", "quote") if q.data["status"].lower() == "accepted"]
    return max(quotes, key=lambda q: q.data["revision"], default=None)


def check(world: World) -> list[Finding]:
    found = []
    for job in world.things("job"):
        quote, invoices = _accepted(world, job), _of(world, job, "accounts", "invoice")
        if quote is None:
            continue
        name = next((j.data["customer"] for j in _of(world, job, "jobs", "job")), job)
        agreed = quote.data["amount"] + sum((c.data["amount"] for c in _of(world, job, "quotes", "agreed_change")), Decimal(0))
        billed = sum((i.data["amount"] for i in invoices), Decimal(0))
        if invoices and billed != agreed:
            found.append(Finding("billing", job, f"{name}: the invoice does not match the quote", ("Accepted quote", agreed), ("Invoiced", billed), "money"))
        prices = _of(world, job, "supplier", "special_price") or _of(world, f"model:{quote.data['model']}", "supplier", "price")
        if prices:
            supplier = max(prices, key=lambda p: p.data["date"]).data["amount"]
            if quote.data["equipment_cost"] < supplier:
                found.append(Finding("equipment", job, f"{name}: the quote uses less than the supplier charges", ("Quote", quote.data["equipment_cost"]), ("Supplier", supplier), "money"))
    return found


def fixes(world: World, finding: Finding) -> list[Fix]:
    job, gap, quote = finding.thing, finding.difference, _accepted(world, finding.thing)
    code, about = job.split(":", 1)[1], (job,)
    if finding.rule == "equipment":
        special = {"job": code, "model": quote.data["model"], "amount": quote.data["equipment_cost"], "date": quote.data["date"]}
        prices = tuple(p.ref for p in _of(world, f"model:{quote.data['model']}", "supplier", "price"))
        return [Fix("equipment_underpriced", f"Raise the equipment cost on quote {quote.id} to {finding.right[1]:,}",
                    (Change("set", quote.ref, {"equipment_cost": finding.right[1]}),), (quote.ref, *prices)),
                Fix("special_price_agreed", f"Record a special supplier price of {quote.data['equipment_cost']:,} for this job",
                    (Change("add", f"supplier:special_price:FIX-{code}", special, about),), (quote.ref,), needs_note=True)]
    out, invoices = [], _of(world, job, "accounts", "invoice")
    others = [q for q in _of(world, job, "quotes", "quote") if q is not quote]
    for i in invoices:
        # the later of two identical invoices is treated as the repeat
        if twin := next((j for j in invoices if j.data["amount"] == i.data["amount"] and (j.data["date"], j.id) < (i.data["date"], i.id)), None):
            out.append(Fix("invoice_twice", f"Cancel invoice {i.id}, a repeat of {twin.id}", (Change("remove", i.ref),), (i.ref, twin.ref)))
        correct = Change("set", i.ref, {"amount": i.data["amount"] - gap})
        if old := next((q for q in others if q.data["amount"] == i.data["amount"]), None):
            out.append(Fix("old_quote_billed", f"Change invoice {i.id} from {i.data['amount']:,} to {i.data['amount'] - gap:,}", (correct,), (i.ref, old.ref, quote.ref)))
        elif sorted(f"{i.data['amount']:f}") == sorted(f"{i.data['amount'] - gap:f}"):
            out.append(Fix("invoice_typed_wrong", f"Change invoice {i.id} from {i.data['amount']:,} to {i.data['amount'] - gap:,}", (correct,), (i.ref, quote.ref)))
    latest = max(i.data["date"] for i in invoices)
    change = lambda kind: Change("add", f"quotes:agreed_change:FIX-{kind}-{code}", {"job": code, "amount": gap, "date": latest}, about)
    if gap > 0:
        out.append(Fix("extra_work_agreed", f"Add {gap:,} of agreed extra work to the quote", (change("extra"),), (), needs_note=True))
    else:
        out.append(Fix("discount_agreed", f"Add the agreed discount of {-gap:,} to the quote", (change("discount"),), (), needs_note=True))
        out.append(Fix("final_bill_due", f"Raise a final invoice for {-gap:,}",
                       (Change("add", f"accounts:invoice:FIX-{code}", {"job": code, "date": latest, "amount": -gap}, about),), (), needs_note=True))
    return out


DOMAIN = Domain("services", "Service company", SOURCES, check, fixes, CAUSES, KEYWORDS)
