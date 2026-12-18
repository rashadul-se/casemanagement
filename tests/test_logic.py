from logic import decision, finance, optimize
def test_minor_never_denied():
    o, _ = decision.vet({"age_band": "child", "origin": "Syria", "risk": "low", "psych": "1"}); assert o == "ADMIT"
def test_high_risk_refers_and_needs_second():
    o, _ = decision.vet({"origin": "Syria", "risk": "high"}); assert o in decision.NEEDS_SECOND
def test_statements_balance():
    f = finance.statements([{"account": "A-Cash", "d": 100, "c": 0}, {"account": "I-Donations", "d": 0, "c": 100}]); assert f["balanced"] and f["net"] == 100
def test_allocate_priority():
    r = optimize.allocate(5, [dict(id=1, qty=5, prio=1), dict(id=2, qty=5, prio=9)]); assert r[0][0] == 2 and r[0][2]

def test_ecosystem_gap_and_full():
    from logic import ecosystem as E
    c = {"psych": "1", "status": "present", "risk": "low", "group_tag": "family"}
    assert E.score(c, [], None, None, False, 0)["layers"][E.LAYERS[4]] == 0
    full = E.score(c, [{"item": "Blankets", "status": "allocated"}], {"outcome": "ADMIT", "reviewer": ""}, None, True, 3)
    assert full["overall"] == 100
