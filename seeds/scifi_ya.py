"""Fictional test data for Refuge Network: characters and places from sci-fi / young-adult books.

Nothing here describes a real person. Names, notes and memos are invented for testing only.
Origins reuse the countries in config.CENTROIDS because the map, filters and vetting rules need them.
Seeding is opt-in (SEED_TEST_DATA=1), idempotent, and refuses to touch a database that already holds cases.
"""
import os
from core import vector
from logic import decision

MARK = "seed:scifi_ya:v1"
TEST_RCPT = "test-outbox@example.invalid"   # never the real OUTBOX_TO; rows are pre-marked as sent

USERS = [("mission-control", "staff"), ("scout", "field"), ("quartermaster", "finance")]

# code, origin, age_band, group_tag, psych, risk, status, name (encrypted), notes (encrypted)
CASES = [
 ("RC-T0001", "Syria", "teen", "family", "3", "low", "present", "Katniss Everdeen (The Hunger Games)", "Volunteered in place of a sibling; hunts for the household."),
 ("RC-T0002", "Syria", "child", "family", "2", "low", "present", "Primrose Everdeen (The Hunger Games)", "Healer's apprentice; keeps a goat named Lady."),
 ("RC-T0003", "Syria", "teen", "individual", "2", "low", "present", "Peeta Mellark (The Hunger Games)", "Baker's son; skilled at decorating bread."),
 ("RC-T0004", "Ukraine", "teen", "survivor", "4", "moderate", "present", "Beatrice 'Tris' Prior (Divergent)", "Left a faction-based community; needs stabilisation first."),
 ("RC-T0005", "Ukraine", "young_adult", "individual", "2", "moderate", "present", "Tobias 'Four' Eaton (Divergent)", "Works as a trainer; guarded about family history."),
 ("RC-T0006", "South Sudan", "teen", "unaccompanied", "3", "low", "present", "Thomas (The Maze Runner)", "Arrived with no memory of origin; no papers."),
 ("RC-T0007", "unknown", "teen", "unaccompanied", "3", "moderate", "present", "Teresa Agnes (The Maze Runner)", "Origin not stated; re-interview with interpreter scheduled."),
 ("RC-T0008", "South Sudan", "teen", "disability", "2", "low", "present", "Newt (The Maze Runner)", "Walks with a limp; needs mobility support."),
 ("RC-T0009", "Somalia", "child", "unaccompanied", "3", "low", "present", "Andrew 'Ender' Wiggin (Ender's Game)", "Gifted child separated from family for training."),
 ("RC-T0010", "Somalia", "teen", "family", "2", "low", "present", "Valentine Wiggin (Ender's Game)", "Writes under a pseudonym; looks after her brother."),
 ("RC-T0011", "Yemen", "young_adult", "family", "3", "low", "present", "Paul Atreides (Dune)", "Displaced after a change of rule; family hosted in the desert camp."),
 ("RC-T0012", "Yemen", "adult", "family", "3", "moderate", "present", "Lady Jessica (Dune)", "Guardian of Paul; trained in observation and calm."),
 ("RC-T0013", "Yemen", "young_adult", "community", "1", "low", "away", "Chani (Dune)", "Community liaison; often away on desert crossings."),
 ("RC-T0014", "Afghanistan", "toddler", "family", "2", "low", "present", "Gabriel 'Gabe' (The Giver)", "Toddler in foster placement; sleeps poorly."),
 ("RC-T0015", "Afghanistan", "teen", "individual", "3", "moderate", "present", "Jonas (The Giver)", "Carries memories others lack; needs a trusted key worker."),
 ("RC-T0016", "Eritrea", "teen", "individual", "2", "low", "present", "Tally Youngblood (Uglies)", "Pressured toward a surgery programme she did not choose."),
 ("RC-T0017", "Eritrea", "teen", "survivor", "3", "moderate", "present", "Citra Terranova (Scythe)", "Apprenticed against her wishes; seeking safe housing."),
 ("RC-T0018", "Ethiopia", "teen", "individual", "2", "low", "present", "Kady Grant (Illuminae)", "Technically gifted; evacuated with a convoy."),
 ("RC-T0019", "DR Congo", "adult", "survivor", "4", "high", "present", "Darrow of Lykos (Red Rising)", "High-risk referral case; requires second reviewer."),
 ("RC-T0020", "Myanmar", "teen", "community", "2", "low", "present", "Cinder (Cinder)", "Mechanic; documents are held by a guardian."),
 ("RC-T0021", "Venezuela", "adult", "individual", "2", "high", "exclusion_flag", "Test Subject Zero", "Synthetic exclusion-flag case for four-eyes tests only."),
]
CHECKINS = [("RC-T0001", "checkin", "Arrived with sibling; both registered."), ("RC-T0004", "checkin", "Sleep and safety plan opened."),
            ("RC-T0004", "psych_review", "4->4: stable, continue support."), ("RC-T0013", "checkout", "Left for a supply crossing; due back next week."),
            ("RC-T0009", "checkin", "Key worker assigned."), ("RC-T0014", "checkin", "Foster placement confirmed.")]
COURT = [("RC-T0006", "filing", "2027-02-10", "Identity evidence pending."), ("RC-T0007", "hearing", "2027-03-02", "Interpreter booked."),
         ("RC-T0019", "evidence", "2027-01-20", "Referral file transferred.")]
WAREHOUSES = [("Caladan Dockside Store", "North quay", 800), ("Arrakis Cistern Depot", "Desert road", 500), ("Panem Supply Annex", "District row", 300)]
INVENTORY = [("blankets", 120, 40, "Caladan Dockside Store"), ("water filters", 15, 20, "Arrakis Cistern Depot"),
             ("school kits", 30, 25, "Panem Supply Annex"), ("hygiene packs", 8, 30, "Caladan Dockside Store"), ("winter coats", 60, 20, "Arrakis Cistern Depot")]
PROCUREMENT = [("water filters", 50, 900.0, "ordered"), ("hygiene packs", 100, 450.0, "ordered"), ("blankets", 40, 600.0, "received")]
FULFILMENT = [("RC-T0014", "blankets", 2), ("RC-T0002", "school kits", 1), ("RC-T0011", "water filters", 10),
              ("RC-T0003", "water filters", 10), ("RC-T0016", "hygiene packs", 5), ("RC-T0019", "hygiene packs", 5)]
FUNDRAISING = [("Beacon Winter Appeal", 5000.0, 1250.0), ("Library of Alexandria Kit Drive", 2000.0, 300.0)]
EVENTS = [("Open day at Caladan Dockside", "2027-01-15", "North quay"), ("Volunteer briefing: Panem Annex", "2027-01-22", "District row"),
          ("Community meal under the dome", "2027-02-05", "Central hall")]
BOARD = [("Approve winter coat purchase", "pending", 1200.0), ("Renew warehouse lease (Arrakis Cistern Depot)", "pending", 800.0)]
JOURNAL = [("A-Cash", 5000, 0, "Opening capital"), ("Q-Capital", 0, 5000, "Opening capital"),
           ("A-Cash", 1550, 0, "Donations to date"), ("I-Donations", 0, 1550, "Donations to date"),
           ("E-Supplies", 450, 0, "Hygiene pack order"), ("A-Cash", 0, 450, "Hygiene pack order")]


def profile(origin, age, group, risk, psych):   # mirrors app.profile()
    return f"{origin} {age} {group} {risk} psych{psych}"


def seed(db, user_password=None):
    """Populate an empty database. Returns a dict of counts, or None if skipped."""
    if db.q("SELECT 1 FROM seen WHERE ukey=?", (MARK,)) or db.q("SELECT 1 FROM cases LIMIT 1"):
        return None
    ids = {}
    for code, origin, age, group, psych, risk, status, name, notes in CASES:
        ids[code] = db.insert("cases", dict(code=code, origin=origin, age_band=age, group_tag=group, psych=psych, risk=risk, status=status, name=name, notes=notes))
        db.insert("vec", dict(case_id=ids[code], blob=vector.pack(vector.embed(profile(origin, age, group, risk, psych)))))
    for code, kind, note in CHECKINS: db.insert("checkins", dict(case_id=ids[code], kind=kind, note=note))
    for code, stage, date, note in COURT: db.insert("court", dict(case_id=ids[code], stage=stage, hearing_date=date, note=note))
    for c in CASES:   # advisory decisions from the real rules; second review only where the four-eyes rule needs it
        rec, why = decision.vet(dict(zip(("code", "origin", "age_band", "group_tag", "psych", "risk", "status"), c[:7])))
        db.insert("decisions", dict(case_id=ids[c[0]], outcome=rec, reasons="; ".join(p for p, _ in why), decider="mission-control",
                                    reviewer="admin" if rec in decision.NEEDS_SECOND and c[0] != "RC-T0021" else ""))
    for n, loc, cap in WAREHOUSES: db.insert("warehouses", dict(name=n, location=loc, capacity=cap))
    for i, q, m, w in INVENTORY: db.insert("inventory", dict(item=i, qty=q, min_qty=m, warehouse=w))
    for i, q, cost, st in PROCUREMENT: db.insert("procurement", dict(item=i, qty=q, cost=cost, status=st))
    for code, item, q in FULFILMENT: db.insert("fulfilment", dict(case_id=ids[code], item=item, qty=q, status="pending"))
    for camp, goal, raised in FUNDRAISING: db.insert("fundraising", dict(campaign=camp, goal=goal, raised=raised))
    for t, d, p in EVENTS: db.insert("events", dict(title=t, date=d, place=p))
    for t, st, b in BOARD: db.insert("board", dict(title=t, status=st, bill=b))
    for a, d, c, m in JOURNAL: db.insert("journal", dict(account=a, debit=d, credit=c, memo=m))
    db.insert("outbox", dict(rcpt=TEST_RCPT, subject="[refuge] seed test data loaded", body="Seed marker. No personal data.", sent=1))
    if user_password:
        from werkzeug.security import generate_password_hash
        for n, role in USERS:
            if not db.q("SELECT 1 FROM users WHERE name=?", (n,)): db.insert("users", dict(name=n, pw=generate_password_hash(user_password), role=role))
    db.insert("seen", dict(ukey=MARK))
    return dict(cases=len(CASES), users=len(USERS) if user_password else 0)


def seed_from_env(db):
    """Called at startup. Opt-in only; test users need TEST_USER_PASSWORD (no default, so no weak shared password)."""
    if os.getenv("SEED_TEST_DATA") != "1": return None
    pw = os.getenv("TEST_USER_PASSWORD") or None
    return seed(db, pw)
