"""Per-case ecosystem coverage (0-100 %) across five layers (Part D): how much of the support ecosystem is in place and recorded.
0 means nothing is recorded yet, which is a gap to act on, not a verdict on the person."""
from logic.decision import NEEDS_SECOND
LAYERS = ["Household & child", "Community", "Local market", "Home & host environment", "Policy & institutions"]
STAGES = ["filing", "hearing", "evidence", "ruling", "appeal", "closed"]
HOME_ITEMS = ("hygiene", "water", "lamp", "tent", "blanket", "cooking")
HINT = {LAYERS[0]: "Record a check-in or psychological review (Window of Tolerance, Part 5).",
        LAYERS[1]: "Link the case to peers, a mentor or a community group (Social Identity, Berry).",
        LAYERS[2]: "Request and allocate food or supplies in Fulfilment (cash/token/market).",
        LAYERS[3]: "Confirm the home is set up: check in, hygiene kit, water, light (Part H).",
        LAYERS[4]: "Record a decision and move any court procedure forward (Parts 1-8, I)."}

def label(p): return "Strong" if p >= 75 else "Partial" if p >= 40 else "Gap"
def _ratio(rows): return sum({"allocated": 1, "partial": .5}.get(r["status"], 0) for r in rows) / len(rows) if rows else 0

def score(c, ful, dec, court, recent, peers):
    """c case row; ful fulfilment rows; dec latest decision; court latest stage; recent = activity in last 30 days; peers = other cases of same origin."""
    psych = int(float(c.get("psych") or 1))
    home = [r for r in ful if any(k in (r["item"] or "").lower() for k in HOME_ITEMS)]
    d = 0 if not dec else 60 if dec["outcome"] in NEEDS_SECOND and not dec["reviewer"] else 100
    legal_need = court is not None or c.get("risk") == "high" or c.get("group_tag") in ("survivor", "community")
    legal = 100 * STAGES.index(court) // 5 if court in STAGES else 0
    v = [100 if psych == 1 or recent else 40, min(100, peers * 50), round(100 * _ratio(ful)),
         (50 if c.get("status") == "present" else 25) + round(50 * _ratio(home)), (d + legal) // 2 if legal_need else d]
    return dict(layers=dict(zip(LAYERS, v)), overall=round(sum(v) / 5))
