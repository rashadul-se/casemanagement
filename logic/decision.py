RANK = {"ADMIT": 0, "ADMIT_SUPPORT": 1, "DEFER": 2, "REFER": 3, "NO_RECOMMEND": 4}
NEEDS_SECOND = {"REFER", "NO_RECOMMEND"}   # four-eyes rule

def vet(c):
    """Advisory vetting only. Returns (outcome, [(principle, rationale)]). A human decides; nothing is auto-denied."""
    out, why = ["ADMIT"], []
    def up(o): out[0] = max(out[0], o, key=RANK.get)
    psych = int(float(c.get("psych") or 1))
    if c.get("age_band") in ("toddler", "child", "teen"):
        why.append(("Best interests (CRC Art.3)", "Minors are never refused on age; assign guardian and key worker (Bowlby: caregiver continuity)."))
    if psych >= 3:
        up("ADMIT_SUPPORT"); why.append(("Stabilise first (Maslow; Herman stage 1)", "Safety and regulation precede adjudication (Siegel: window of tolerance)."))
    if c.get("origin") in ("", "unknown", None):
        up("DEFER"); why.append(("Benefit of the doubt (Refugee Conv. Art.31)", "Missing papers are recorded, not penalised; re-interview with a qualified interpreter."))
    if c.get("risk") == "high":
        up("REFER"); why.append(("Jurisdiction; Risk-Need-Responsivity", "High risk exceeds community remit; refer to the competent authority with a case worker present."))
    if c.get("status") == "exclusion_flag":
        up("NO_RECOMMEND"); why.append(("Exclusion (Art.1F) and non-refoulement (Art.33)", "Only the competent authority may exclude; requires second reviewer, written reasons, appeal notice."))
    return out[0], why or [("Presumption of protection", "No adverse indicator; admit and open an Individual Care Plan.")]
