"""CSV/XML import rules: required fields, allowed values, numbers, de-duplication. No I/O here."""
import re
from core.db import NUM, TABLES
ORDER = ["warehouses", "cases", "inventory", "procurement", "fulfilment", "court", "checkins", "fundraising", "events", "board", "journal"]  # dependency order
REQ = {"cases": ["origin", "age_band"], "inventory": ["item", "qty"], "procurement": ["item", "qty", "cost"], "journal": ["account"], "fundraising": ["campaign", "goal"],
       "events": ["title", "date"], "board": ["title", "bill"], "warehouses": ["name"], "court": ["code", "stage"], "fulfilment": ["code", "item", "qty"], "checkins": ["code", "kind"]}
STATUS = {"procurement": {"ordered", "received"}, "fulfilment": {"pending", "allocated", "partial", "backorder"}, "board": {"pending", "approved"}}
DEDUPE = {"warehouses", "inventory", "procurement", "fundraising", "events", "board", "journal"}   # identical rows are skipped, so re-uploads are safe
CODE = re.compile(r"^[A-Z0-9-]{3,20}$")

def check(t, row, opts):
    r = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
    e = [f"missing {k}" for k in REQ.get(t, []) if not r.get(k)]
    for k, o in opts.items():
        if r.get(k) and k in TABLES[t] and r[k] not in o: e.append(f"{k} must be one of: {', '.join(o)}")
    if r.get("status") and t in STATUS and r["status"] not in STATUS[t]: e.append("status must be one of: " + ", ".join(sorted(STATUS[t])))
    for k in NUM & set(r):
        try: float(r[k] or 0)
        except ValueError: e.append(f"{k} must be a number")
    if t == "cases" and r.get("code") and not CODE.match(r["code"]): e.append("code must be A-Z, 0-9 or dash (3-20 chars)")
    if not e and t == "journal" and float(r.get("debit") or 0) and float(r.get("credit") or 0): e.append("a journal line has a debit or a credit, not both")
    return r, e
