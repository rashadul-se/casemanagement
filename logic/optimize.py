def reorder(stock, min_qty): return max(0, 2 * (min_qty or 0) - (stock or 0))   # order-up-to 2x minimum
def priority(r):
    return int(float(r.get("psych") or 1)) * 2 + {"high": 3, "moderate": 1}.get(r.get("risk"), 0) + (2 if r.get("age_band") in ("toddler", "child") else 0)
def allocate(stock, reqs):
    """Greedy, priority-first (then FIFO) allocation. O(n log n). Returns [(id, granted, fully_met)]."""
    out = []
    for r in sorted(reqs, key=lambda r: (-r["prio"], r["id"])):
        g = min(stock, r["qty"]); stock -= g; out.append((r["id"], g, g >= r["qty"]))
    return out
