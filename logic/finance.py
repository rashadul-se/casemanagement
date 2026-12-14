def statements(t):
    """t: [{account,d,c}] journal totals. Prefix: A asset, L liability, Q equity, I income, E expense."""
    bal = {r["account"]: (r["d"] or 0) - (r["c"] or 0) for r in t}
    pick = lambda p, sign: [(a, sign * v) for a, v in sorted(bal.items()) if a.startswith(p)]
    inc, exp, ast, lia, eq = pick("I-", -1), pick("E-", 1), pick("A-", 1), pick("L-", -1), pick("Q-", -1)
    ti, te = sum(v for _, v in inc), sum(v for _, v in exp); net = ti - te
    cash = next((r for r in t if r["account"] == "A-Cash"), {"d": 0, "c": 0})
    td, tc = sum(r["d"] or 0 for r in t), sum(r["c"] or 0 for r in t)
    return dict(inc=inc, exp=exp, ast=ast, lia=lia, eq=eq, ti=ti, te=te, net=net, ta=sum(v for _, v in ast), tl=sum(v for _, v in lia),
                te_q=sum(v for _, v in eq) + net, inflow=cash["d"] or 0, outflow=cash["c"] or 0, balanced=round(td - tc, 2) == 0)
