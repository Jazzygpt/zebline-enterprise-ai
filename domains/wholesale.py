"""A wholesaler with vans on the road. The van app, the office accounts, the bank and the warehouse often disagree."""
from decimal import Decimal

from engine.model import Change, Domain, Finding, Fix, Record, World
from engine.sources import Source, day, money, text

SOURCES = (
    Source("office", "customer", "customers.csv", "Account", {"customer": ("Account", text), "name": ("Name", text)}, {"customer": "customer"}),
    Source("office", "item", "items.csv", "Item", {"item": ("Item", text), "name": ("Name", text), "pack": ("Pieces Per Carton", money)}, {"item": "item"}),
    Source("van", "bill", "van_bills.csv", "BillNo", {"customer": ("Cust", text), "date": ("Date", day), "amount": ("Total", money)}, {"customer": "customer"}),
    Source("van", "receipt", "van_receipts.csv", "ReceiptNo",
           {"customer": ("Cust", text), "date": ("Date", day), "amount": ("Cash Received", money), "collector": ("Collector", text)}, {"customer": "customer"}),
    Source("office", "bill", "office_bills.csv", "Voucher",
           {"customer": ("Account", text), "date": ("VDate", day), "amount": ("Amount", money), "van_bill": ("Bill Ref", text)}, {"customer": "customer"}, ("van_bill",)),
    Source("office", "payment", "office_payments.csv", "Voucher",
           {"customer": ("Account", text), "date": ("VDate", day), "amount": ("Amount", money), "receipt": ("Receipt Ref", text)}, {"customer": "customer"}, ("receipt",)),
    Source("bank", "deposit", "bank.csv", "Slip",
           {"customer": ("Depositor", text), "date": ("Date", day), "amount": ("Amount", money), "receipt": ("Reference", text)}, {"customer": "customer"}, ("receipt",)),
    Source("office", "stock", "office_stock.csv", "Entry",
           {"item": ("Item", text), "date": ("Date", day), "type": ("Type", text), "pieces": ("Pieces", money)}, {"item": "item"}),
    Source("warehouse", "count", "stock_count.csv", "Sheet", {"item": ("Item", text), "date": ("Date", day), "pieces": ("Pieces", money)}, {"item": "item"}),
    Source("notes", "note", "notes.csv", "Note",
           {"date": ("Date", day), "written_by": ("Written By", text), "customer": ("Customer", text), "item": ("Item", text), "text": ("Text", text)},
           {"customer": "customer", "item": "item"}, ("customer", "item")),
)

CAUSES = {
    "payment_missing": "The payment was collected but never entered in the office",
    "payment_wrong_customer": "The payment was entered against the wrong customer",
    "payment_twice": "The payment was entered twice",
    "payment_typed_wrong": "The payment amount was typed wrongly",
    "receipt_cancelled": "The van receipt was cancelled, or the cheque bounced",
    "bill_missing": "The van bill was never entered in the office",
    "carton_piece_mixup": "Cartons were entered as pieces, or pieces as cartons",
    "return_not_recorded": "The customer returned goods and nobody recorded it",
    "damaged": "Goods were damaged and not written off",
    "free_goods": "Goods were given free or as samples and not recorded",
    "miscounted": "The warehouse counted wrongly",
}
KEYWORDS = {
    "payment_missing": r"\bhanded\b|\bgave .*(cash|office|cashier)|\bjama\b|\bde di(y|)e?\b", "receipt_cancelled": r"\bcancel|\bbounce|\breturned unpaid|\bwapas\b",
    "return_not_recorded": r"\breturn|\bwapas\b|\bsent back\b", "damaged": r"\bdamage|\bbroke|\bleak|\btoot|\bkharab\b",
    "free_goods": r"\bfree\b|\bsample|\bmuft\b", "miscounted": r"\brecount|\bcounted again|\bmiscount",
}
NEAR = 5  # days


def _total(records) -> Decimal:
    return sum((r.data["amount"] for r in records), Decimal(0))


def _mine(world: World, thing: str, system: str, kind: str) -> list[Record]:
    return [r for r in world.of(system, kind) if thing in r.about]


def check(world: World) -> list[Finding]:
    found = []
    names = {r.about[0]: r.data["name"] for r in world.of("office", "customer") + world.of("office", "item")}
    for thing in world.things("customer"):
        van = _total(_mine(world, thing, "van", "bill")) - _total(_mine(world, thing, "van", "receipt"))
        office = _total(_mine(world, thing, "office", "bill")) - _total(_mine(world, thing, "office", "payment"))
        if van != office:
            found.append(Finding("balance", thing, f"{names.get(thing, thing)}: the two systems show a different balance", ("Van app", van), ("Office accounts", office), "money"))
    for thing in world.things("item"):
        counts = _mine(world, thing, "warehouse", "count")
        if counts:
            book = sum((r.data["pieces"] for r in _mine(world, thing, "office", "stock")), Decimal(0))
            count = max(counts, key=lambda r: (r.data["date"], r.id)).data["pieces"]
            if book != count:
                found.append(Finding("stock", thing, f"{names.get(thing, thing)}: the shelf does not match the books", ("Office stock", book), ("Warehouse count", count), "pieces"))
    return found


def _near(a: Record, b: Record) -> bool:
    return abs((a.data["date"] - b.data["date"]).days) <= NEAR


def _swapped(a: Decimal, b: Decimal) -> bool:
    return a != b and sorted(f"{a:f}") == sorted(f"{b:f}")


def _unmatched(world: World, thing: str) -> tuple[list[Record], list[Record]]:
    """Receipts and payments left over after pairing by receipt number, then by amount and date."""
    receipts, payments = _mine(world, thing, "van", "receipt"), _mine(world, thing, "office", "payment")
    for same in (lambda r, p: p.data.get("receipt") == r.id and p.data["amount"] == r.data["amount"],
                 lambda r, p: "receipt" not in p.data and p.data["amount"] == r.data["amount"] and _near(r, p)):
        for r in list(receipts):
            if match := next((p for p in payments if same(r, p)), None):
                receipts.remove(r)
                payments.remove(match)
    return receipts, payments


def _payment_fixes(world: World, thing: str) -> list[Fix]:
    fixes, (receipts, payments) = [], _unmatched(world, thing)
    others = [t for t in world.things("customer") if t != thing]
    for r in receipts:
        slips = [d for d in world.of("bank", "deposit") if d.data.get("receipt") == r.id and d.data["amount"] == r.data["amount"]]
        entry = Change("add", f"office:payment:FIX-{r.id}", {**{k: r.data[k] for k in ("customer", "date", "amount")}, "receipt": r.id}, r.about)
        fixes.append(Fix("payment_missing", f"Enter receipt {r.id} for {r.data['amount']:,} in the office", (entry,), (r.ref, *(s.ref for s in slips)), needs_note=not slips))
        if not slips:
            fixes.append(Fix("receipt_cancelled", f"Cancel receipt {r.id} for {r.data['amount']:,} in the van app", (Change("remove", r.ref),), (r.ref,), needs_note=True))
        for p in payments:
            if _near(r, p) and (_swapped(p.data["amount"], r.data["amount"]) or p.data.get("receipt") == r.id):
                fixes.append(Fix("payment_typed_wrong", f"Change payment {p.id} from {p.data['amount']:,} to {r.data['amount']:,}",
                                 (Change("set", p.ref, {"amount": r.data["amount"]}),), (r.ref, p.ref)))
        for other in others:
            for p in _unmatched(world, other)[1]:
                if p.data["amount"] == r.data["amount"] and _near(r, p):
                    fixes.append(_move(p, r, thing))
    for p in payments:
        twin = next((q for q in _mine(world, thing, "office", "payment") if q is not p and q.data["amount"] == p.data["amount"] and _near(p, q)), None)
        if twin:
            fixes.append(Fix("payment_twice", f"Remove payment {p.id}, a repeat of {twin.id}", (Change("remove", p.ref),), (p.ref, twin.ref)))
        for other in others:
            for r in _unmatched(world, other)[0]:
                if p.data["amount"] == r.data["amount"] and _near(r, p):
                    fixes.append(_move(p, r, other))
    return fixes


def _move(payment: Record, receipt: Record, to: str) -> Fix:
    code = to.split(":", 1)[1]
    return Fix("payment_wrong_customer", f"Move payment {payment.id} for {payment.data['amount']:,} from {payment.data['customer']} to {code}",
               (Change("set", payment.ref, {"customer": code}, (to,)),), (receipt.ref, payment.ref))


def _stock_fixes(world: World, finding: Finding) -> list[Fix]:
    thing, gap, fixes = finding.thing, finding.difference, []
    item = thing.split(":", 1)[1]
    pack = next((r.data["pack"] for r in _mine(world, thing, "office", "item")), Decimal(1))
    for m in _mine(world, thing, "office", "stock"):
        for right in {m.data["pieces"] * pack, m.data["pieces"] / pack}:
            if pack > 1 and right == right.to_integral_value() and right - m.data["pieces"] == gap:
                fixes.append(Fix("carton_piece_mixup", f"Change stock entry {m.id} from {m.data['pieces']:f} to {right:f} pieces",
                                 (Change("set", m.ref, {"pieces": right}),), (m.ref,)))
    count = max(_mine(world, thing, "warehouse", "count"), key=lambda r: (r.data["date"], r.id))
    size = abs(gap)
    written = {"return_not_recorded": f"Record {size:f} pieces returned"} if gap > 0 else {
        "damaged": f"Write off {size:f} damaged pieces", "free_goods": f"Record {size:f} pieces given free"}
    for cause, summary in written.items():
        entry = Change("add", f"office:stock:FIX-{cause}-{item}", {"item": item, "date": count.data["date"], "type": cause, "pieces": gap}, (thing,))
        fixes.append(Fix(cause, summary, (entry,), (), needs_note=True))
    fixes.append(Fix("miscounted", f"Correct count sheet {count.id} to {finding.left[1]:f} pieces", (Change("set", count.ref, {"pieces": finding.left[1]}),), (count.ref,), needs_note=True))
    return fixes


def fixes(world: World, finding: Finding) -> list[Fix]:
    if finding.rule == "stock":
        return _stock_fixes(world, finding)
    entered = {r.data.get("van_bill") for r in world.of("office", "bill")}
    bills = [Fix("bill_missing", f"Enter van bill {b.id} for {b.data['amount']:,} in the office",
                 (Change("add", f"office:bill:FIX-{b.id}", {**b.data, "van_bill": b.id}, b.about),), (b.ref,))
             for b in _mine(world, finding.thing, "van", "bill") if b.id not in entered]
    return bills + _payment_fixes(world, finding.thing)


DOMAIN = Domain("wholesale", "Wholesale", SOURCES, check, fixes, CAUSES, KEYWORDS)
