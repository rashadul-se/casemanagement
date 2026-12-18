import csv, gzip, io, logging, os, secrets, tempfile, time
from functools import wraps
from flask import Flask, Response, abort, redirect, render_template, request, send_file, send_from_directory, session
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash
import config
from core import vector, xmlio
from core.cache import Cache
from core.db import ENC, TABLES, Store
from logic import charts as gx, decision, ecosystem, finance, importer, mailer, optimize, procedure

app = Flask(__name__)
app.config.update(SECRET_KEY=config.SECRET_KEY, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=config.PROD, SEND_FILE_MAX_AGE_DEFAULT=3600, MAX_CONTENT_LENGTH=2_000_000, PERMANENT_SESSION_LIFETIME=28800)
logging.basicConfig(level=logging.INFO)
db = Store(config.DB_PATH, config.DATA_KEY); db.init(config.ADMIN_PASSWORD)
cache = Cache(config.REDIS_URL)
vindex = vector.Index()
COMPRESS = {"text/html", "text/css", "text/javascript", "application/javascript", "application/xml", "text/csv"}

CHART = ["A-Cash", "A-Inventory", "L-Payables", "Q-Capital", "I-Donations", "I-Grants", "E-Supplies", "E-Programs", "E-Salaries"]
OPTS = dict(origin=list(config.CENTROIDS) + ["unknown"], age_band=["toddler", "child", "teen", "young_adult", "adult"],
            group_tag=["individual", "family", "unaccompanied", "disability", "survivor", "community"], psych=["1", "2", "3", "4"],
            risk=["low", "moderate", "high"], kind=["checkin", "checkout"], account=CHART,
            stage=["filing", "hearing", "evidence", "ruling", "appeal", "closed"])
# label, url, colour (colour psychology), mood, roles (None = public)
TABS = [("Overview", "/", "#0f766e", "teal: stability", None), ("On-field", "/onfield", "#1d4ed8", "blue: trust", ("field", "staff")),
        ("Cases", "/cases", "#1d4ed8", "blue: trust", ("field", "staff")), ("Dashboard", "/dashboard", "#4338ca", "indigo: insight", ("staff", "finance")),
        ("Origins map", "/map", "#1d4ed8", "blue: trust", ("field", "staff", "finance")), ("Judicial", "/judicial", "#7e22ce", "purple: wisdom", ("staff",)),
        ("Inventory", "/m/inventory", "#15803d", "green: health", ("staff",)), ("Procurement", "/m/procurement", "#15803d", "green: growth", ("staff", "finance")),
        ("Fulfilment", "/m/fulfilment", "#15803d", "green: care", ("staff", "field")), ("Warehousing", "/m/warehouses", "#15803d", "green: order", ("staff",)),
        ("Fundraising", "/m/fundraising", "#c2410c", "orange: warmth", ("finance", "staff")), ("Events", "/events", "#a16207", "amber: optimism", None),
        ("Board", "/board", "#1e293b", "navy: authority", None), ("Journal", "/m/journal", "#0f766e", "teal: stability", ("finance",)),
        ("Staff", "/staff", "#475569", "slate: control", ("staff", "finance"))]
HIDE = {"pw", "blob", "ukey"}
EXPORTABLE = set(TABLES) - {"vec", "seen"}
ACCESS = {"admin": EXPORTABLE,
          "staff": {"cases", "checkins", "court", "inventory", "procurement", "fulfilment", "warehouses", "events", "board", "fundraising"},
          "finance": {"journal", "fundraising", "procurement", "board", "events"}, "field": {"cases", "checkins"}}
MOD = {  # name: (table, title, roles allowed to write, form fields, public read)
 "court": ("court", "Judicial procedures", ("staff",), [("code", "Case", "sel:code"), ("stage", "Stage", OPTS["stage"]), ("hearing_date", "Hearing", "date"), ("note", "Note (encrypted)", "text")], False),
 "inventory": ("inventory", "Inventory", ("staff",), [("item", "Item", "text"), ("qty", "Quantity", "num"), ("min_qty", "Minimum", "num"), ("warehouse", "Warehouse", "sel:warehouse")], False),
 "procurement": ("procurement", "Procurement", ("staff", "finance"), [("item", "Item", "sel:item"), ("qty", "Qty", "num"), ("cost", "Total cost", "num")], False),
 "fulfilment": ("fulfilment", "Fulfilment", ("staff", "field"), [("code", "Case", "sel:code"), ("item", "Item", "sel:item"), ("qty", "Qty", "num")], False),
 "warehouses": ("warehouses", "Warehousing", ("staff",), [("name", "Name", "text"), ("location", "Location", "text"), ("capacity", "Capacity (units)", "num")], False),
 "fundraising": ("fundraising", "Fundraising and charity", ("finance", "staff"), [("campaign", "Campaign", "text"), ("goal", "Goal", "num")], True),
 "events": ("events", "Events", ("staff",), [("title", "Title", "text"), ("date", "Date", "date"), ("place", "Place", "text")], True),
 "board": ("board", "Board decisions and bills", ("finance",), [("title", "Decision (no personal data)", "text"), ("bill", "Bill amount", "num")], True),
 "journal": ("journal", "Journal", ("finance",), [("account", "Account", CHART), ("debit", "Debit", "num"), ("credit", "Credit", "num"), ("memo", "Memo (no personal data)", "text")], True)}
DEFAULT = {"procurement": {"status": "ordered"}, "fulfilment": {"status": "pending"}, "board": {"status": "pending"}, "fundraising": {"raised": "0"}}

# ---------- security ----------
_hits = {}
def throttle(ip):
    if len(_hits) > 10000: _hits.clear()
    now = time.time(); h = [t for t in _hits.get(ip, []) if now - t < 60] + [now]; _hits[ip] = h; return len(h) > 8

@app.before_request
def guard():   # no session is created for plain GETs, so guest pages stay cookie-free and cacheable
    if request.method in ("POST", "PUT", "DELETE") and not secrets.compare_digest((request.form.get("_csrf") or request.headers.get("X-CSRF", "")).encode(), session.get("csrf", "\0").encode()):
        abort(400, "Invalid CSRF token")

@app.after_request
def headers(r):
    r.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin",
        "Permissions-Policy": "geolocation=(), camera=()", "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        "Content-Security-Policy": "default-src 'self'; script-src 'self' https://unpkg.com; style-src 'self' 'unsafe-inline' https://unpkg.com; img-src 'self' data: https://tile.openstreetmap.org https://unpkg.com; connect-src 'self'; frame-ancestors 'none'; form-action 'self'"})
    if "role" in session: r.headers["Cache-Control"] = "no-store"
    elif request.method == "GET" and request.path in ("/", "/finance") and r.status_code == 200: r.headers["Cache-Control"] = "public, max-age=20, stale-while-revalidate=60"
    if r.status_code == 200 and not r.direct_passthrough and r.mimetype in COMPRESS and "gzip" in request.headers.get("Accept-Encoding", "") and "Content-Encoding" not in r.headers and len(r.get_data()) > 1024:
        r.set_data(gzip.compress(r.get_data(), 5)); r.headers["Content-Encoding"] = "gzip"; r.headers["Vary"] = "Accept-Encoding"
    return r

def need(*roles):
    def d(f):
        @wraps(f)
        def w(*a, **k):
            if "role" not in session: return redirect("/login?next=" + request.path)
            if roles and session["role"] not in roles and session["role"] != "admin": abort(403)
            return f(*a, **k)
        return w
    return d

@app.errorhandler(HTTPException)
def err(e): return view(f"{e.code} {e.name}", note=e.description), e.code

def view(title, **kw):
    role = session.get("role")
    if kw.get("forms") and "csrf" not in session: session["csrf"] = secrets.token_hex(16)
    tabs = [dict(label=l, url=u, color=c, mood=m) for l, u, c, m, r in TABS if r is None or role == "admin" or role in r]
    color = next((t["color"] for t in tabs if t["url"] != "/" and request.path.startswith(t["url"])), "#0f766e")
    return render_template("page.html", title=title, tabs=tabs, color=color, csrf=session.get("csrf", ""), user=session.get("name"), path=request.path, **kw)

# ---------- helpers ----------
def clean(d):
    d = {k: str(v)[:500] for k, v in d.items()}
    for k, o in OPTS.items():
        if k in d and d[k] not in o: d[k] = o[0]
    return d
def profile(c): return " ".join(str(c.get(k, "")) for k in ("origin", "age_band", "group_tag", "risk")) + f" psych{c.get('psych')}"
def post(dr, cr, amt, memo):
    db.insert("journal", {"account": dr, "debit": amt, "credit": 0, "memo": memo}); db.insert("journal", {"account": cr, "debit": 0, "credit": amt, "memo": memo})
def one(sql, a=()): return db.q(sql, a)[0]["v"] or 0
def money(x): return f"{x:,.2f}"
def dyn(k):
    sql = {"code": "SELECT code v FROM cases ORDER BY id DESC LIMIT 200", "warehouse": "SELECT name v FROM warehouses", "item": "SELECT DISTINCT item v FROM inventory", "campaign": "SELECT campaign v FROM fundraising"}[k]
    return [r["v"] for r in db.q(sql)] or ["-"]
def resolve(fields): return [(n, l, dyn(t[4:]) if isinstance(t, str) and t.startswith("sel:") else t) for n, l, t in fields]

def apply(table, d, notify=True, code=None):
    """Single write path for online posts, API and offline sync (so indexing + notification always happen)."""
    if table == "cases":
        d.update(code=code or "RC-" + secrets.token_hex(3).upper(), status="present"); i = db.insert("cases", d)
        db.insert("vec", {"case_id": i, "blob": vector.pack(vector.embed(profile(d)))}); notify and mailer.notify(db, "client_entry", d["code"]); cache.drop("stats"); return i
    if table == "checkins":
        c = db.q("SELECT id FROM cases WHERE code=?", (d.get("code"),))
        if not c: return None
        db.insert("checkins", {"case_id": c[0]["id"], "kind": d["kind"], "note": d.get("note", "")})
        db.update("cases", c[0]["id"], {"status": "present" if d["kind"] == "checkin" else "away"}); notify and mailer.notify(db, d["kind"], d["code"]); cache.drop("stats"); return c[0]["id"]

def stats():
    def build():
        g = lambda k, col: db.q(f"SELECT {col} k,COUNT(*) v FROM {k} GROUP BY {col} ORDER BY v DESC")
        return dict(cases=one("SELECT COUNT(*) v FROM cases"), present=one("SELECT COUNT(*) v FROM cases WHERE status='present'"),
                    by_origin=g("cases", "origin"), by_age=g("cases", "age_band"), by_psych=db.q("SELECT psych k,COUNT(*) v FROM cases GROUP BY psych ORDER BY psych"),
                    by_outcome=g("decisions", "outcome"), pending=one("SELECT COUNT(*) v FROM decisions WHERE outcome IN ('REFER','NO_RECOMMEND') AND COALESCE(reviewer,'')=''"),
                    raised=one("SELECT SUM(raised) v FROM fundraising"), goal=one("SELECT SUM(goal) v FROM fundraising"))
    return cache.get_or_set("stats", 30, build)

# ---------- public (guest / investor mode) ----------
def _home():
    s = stats(); f = finance.statements(db.q("SELECT account,SUM(debit) d,SUM(credit) c FROM journal GROUP BY account"))
    T = lambda title, cols, rows: dict(title=title, cols=cols, rows=rows)
    run, trend = 0, []
    for r in db.q("SELECT substr(ts,1,10) d,SUM(debit-credit) v FROM journal WHERE account='A-Cash' GROUP BY d ORDER BY d LIMIT 90"):
        run += r["v"] or 0; trend.append((r["d"][5:], run))
    charts = [dict(title="Income vs expenses", svg=gx.bars([("Income", f["ti"]), ("Expenses", f["te"]), ("Net", f["net"])])),
              dict(title="Assets, liabilities, equity", svg=gx.bars([("Assets", f["ta"]), ("Liabilities", f["tl"]), ("Equity", f["te_q"])])),
              dict(title="Cash in vs out", svg=gx.donut([("In", f["inflow"]), ("Out", f["outflow"])])),
              dict(title="Fundraising progress", svg=gx.donut([("Raised", s["raised"]), ("Remaining", max(s["goal"] - s["raised"], 0))])),
              dict(title="Cash balance over time", svg=gx.line(trend))]
    if s["cases"] >= 5: charts.append(dict(title="Clients present vs away", svg=gx.donut([("Present", s["present"]), ("Away", s["cases"] - s["present"])])))  # no small cells
    left = [T("Income statement", ["Line", "Amount"], [[a, money(v)] for a, v in f["inc"]] + [["Total income", money(f["ti"])]] + [[a, money(v)] for a, v in f["exp"]] + [["Total expenses", money(f["te"])], ["Net surplus", money(f["net"])]]),
            T("Balance sheet", ["Line", "Amount"], [[a, money(v)] for a, v in f["ast"]] + [["Total assets", money(f["ta"])]] + [[a, money(v)] for a, v in f["lia"]] + [["Liabilities", money(f["tl"])], ["Equity incl. surplus", money(f["te_q"])], ["Books balanced", "yes" if f["balanced"] else "NO - investigate"]]),
            T("Cash flow", ["Line", "Amount"], [["Cash in", money(f["inflow"])], ["Cash out", money(f["outflow"])], ["Net cash movement", money(f["inflow"] - f["outflow"])]])]
    return view("Refuge Network: open books", note="Guest / investor mode. Aggregated figures only; no personal data is ever shown here.",
        kpis=[("Clients served", s["cases"]), ("Currently present", s["present"]), ("Raised", money(s["raised"])), ("Net surplus", money(f["net"]))], left=left, charts=charts,
        tables=[T("A. Journal log (latest 50, open)", ["ID", "When", "Account", "Debit", "Credit", "Memo"], [[r["id"], r["ts"], r["account"], r["debit"], r["credit"], r["memo"]] for r in db.rows("journal", limit=50)]),
                T("B. Board decisions and bills", ["Decision", "Status", "Bill"], [[r["title"], r["status"], money(r["bill"] or 0)] for r in db.rows("board", limit=20)]),
                T("C. Upcoming events", ["Date", "Event", "Place"], [[r["date"], r["title"], r["place"]] for r in db.rows("events", order="date", limit=10)]),
                T("Where to go", ["Area", "Link"], [["Staff (sign-in)", dict(href="/staff", text="/staff")], ["On-field", dict(href="/onfield", text="/onfield")], ["Events", dict(href="/events", text="/events")], ["Board decisions and bills", dict(href="/board", text="/board")], ["Finance", dict(href="/finance", text="/finance")]])])

@app.get("/")
@app.get("/finance")
def home():   # guests get the rendered page from cache (20 s); signed-in users always get a fresh one
    return _home() if "role" in session else cache.get_or_set("html:" + request.path, 20, _home)

@app.route("/login", methods=["GET", "POST"])
def login():
    form = dict(title="Staff sign-in", action="/login", fields=[("name", "User", "text"), ("pw", "Password", "pw")], submit="Sign in")
    if request.method == "POST":
        if throttle(request.remote_addr): abort(429, "Too many attempts. Wait a minute.")
        u = db.q("SELECT * FROM users WHERE name=?", (request.form.get("name", ""),))
        if u and check_password_hash(u[0]["pw"], request.form.get("pw", "")):
            session.clear(); session.update(csrf=secrets.token_hex(16), name=u[0]["name"], role=u[0]["role"]); session.permanent = True
            n = request.args.get("next", "/"); return redirect(n if n.startswith("/") and not n.startswith("//") else "/")
        return view("Sign in", note="Wrong user or password.", forms=[form])
    return view("Sign in", forms=[form])

@app.post("/logout")
def logout(): session.clear(); return redirect("/")
@app.get("/healthz")
def healthz(): db.q("SELECT 1"); return "ok"
@app.get("/sw.js")
def sw(): return send_from_directory("static", "sw.js", mimetype="text/javascript")

# ---------- on-field ----------
def new_case_form():
    return dict(title="Enter new case", action="/onfield/new", offline="cases", submit="Save case", fields=[("origin", "Origin", OPTS["origin"]), ("age_band", "Age band", OPTS["age_band"]),
        ("group_tag", "Group", OPTS["group_tag"]), ("psych", "Psychological level", OPTS["psych"]), ("risk", "Risk", OPTS["risk"]),
        ("name", "Name (optional, encrypted)", "text"), ("notes", "Details / notes (optional, encrypted)", "text")])

@app.get("/onfield")
@need("field", "staff")
def onfield():
    codes = dyn("code")
    return view("On-field desk", note="Taps and selects only. Works offline and syncs when the signal returns.", forms=[
        new_case_form(),
        dict(title="Check-in / check-out", action="/onfield/check", offline="checkins", submit="Record", fields=[("code", "Case", codes), ("kind", "Action", OPTS["kind"]), ("note", "Note (optional)", "text")])])

@app.post("/onfield/new")
@need("field", "staff")
def onfield_new(): return redirect(f"/case/{apply('cases', clean(request.form.to_dict()))}")
@app.post("/onfield/check")
@need("field", "staff")
def onfield_check(): apply("checkins", clean(request.form.to_dict())); return redirect("/onfield")

@app.post("/api/v1/sync")
@need("field", "staff")
def sync():
    n = 0
    for it in xmlio.loads(request.get_data()):
        t, k = it.pop("_table", ""), it.pop("_key", "")
        if t not in ("cases", "checkins") or not k or db.q("SELECT 1 FROM seen WHERE ukey=?", (k,)): continue   # idempotent replay
        db.insert("seen", {"ukey": k}); apply(t, clean(it)); n += 1
    return Response(xmlio.dumps("ack", [{"applied": n}]), mimetype="application/xml")

# ---------- cases and case-based decisions ----------
@app.get("/cases")
@need("field", "staff")
def cases():
    rs = db.q("SELECT c.id,c.code,c.origin,c.age_band,c.group_tag,c.status,c.psych,c.risk,(SELECT outcome FROM decisions d WHERE d.case_id=c.id ORDER BY d.id DESC LIMIT 1) o FROM cases c ORDER BY c.id DESC LIMIT 300")
    eco = eco_scores([r["id"] for r in rs])
    return view("Cases", forms=[new_case_form()], tables=[dict(title="Latest cases", cols=["Code", "Origin", "Age", "Group", "Status", "Psych", "Risk", "Eco %", "Decision"],
        rows=[[dict(href=f"/case/{r['id']}", text=r["code"]), r["origin"], r["age_band"], r["group_tag"], r["status"], r["psych"], r["risk"], dict(bar=eco[r["id"]]["overall"], max=100), r["o"] or "undecided"] for r in rs])])

@app.get("/case/<int:i>")
@need("field", "staff")
def case(i):
    c = (db.rows("cases", "id=?", (i,)) or [None])[0] or abort(404)
    rec, why = decision.vet(c); me = session["name"]
    vindex.sync(db); sim = vindex.search(vector.embed(profile(c)), 5, skip=i)
    ids = [cid for cid, _ in sim]
    info = {r["id"]: r for r in db.q(f"SELECT c.id,c.code,c.origin,(SELECT outcome FROM decisions WHERE case_id=c.id ORDER BY id DESC LIMIT 1) o FROM cases c WHERE c.id IN ({','.join('?' * len(ids))})", ids)} if ids else {}
    prec = [dict(info[cid], s=round(sc, 2)) for cid, sc in sim if cid in info]
    votes = [p["o"] for p in prec if p["o"]]; top = max(set(votes), key=votes.count) if votes else "none yet"
    decs = db.rows("decisions", "case_id=?", (i,))
    drows = []
    for d in decs:
        st = d["reviewer"] or ("PENDING 2nd review" if d["outcome"] in decision.NEEDS_SECOND else "-")
        act = dict(post=f"/decision/{d['id']}/confirm", text="Confirm as reviewer") if st.startswith("PENDING") and session["role"] == "admin" and d["decider"] != me else ""
        drows.append([d["ts"], d["outcome"], d["decider"], st, d["reasons"], act])
    eco = eco_scores([i])[i]
    restricted = c["group_tag"] == "survivor" and session["role"] == "field"   # S4 pathway: field workers see the code only
    facts = [("Case code", c["code"]), ("Name", "Restricted" if restricted else c["name"]), ("Origin", c["origin"]), ("Age band", c["age_band"]), ("Group", c["group_tag"]),
             ("Status", c["status"]), ("Registered", c["ts"]), ("Story / notes", "Restricted (survivor pathway)" if restricted else c["notes"])]
    return view(f"Case {c['code']}", facts=facts, kpis=[("Status", c["status"]), ("Psych level", c["psych"]), ("Risk", c["risk"]), ("Ecosystem", f"{eco['overall']}%"), ("Advisory outcome", rec)],
        note="Advisory only. A person decides; refusals need written reasons, a second reviewer and appeal notice.",
        forms=[dict(title="Record decision", action=f"/case/{i}/decide", submit="Save decision", fields=[("outcome", "Outcome (advisory first)", [rec] + [o for o in decision.RANK if o != rec]), ("reason", "Written reason", "text")]),
               dict(title="Adjust psychological level", action=f"/case/{i}/psych", submit="Update", fields=[("psych", "Level (step-down: one at a time)", OPTS["psych"]), ("reason", "Reason (encrypted)", "text")])],
        tables=[eco_table(eco), dict(title="Reasons and principles", cols=["Principle / theory", "Rationale"], rows=[list(w) for w in why]),
                dict(title=f"Similar past cases (precedent leans: {top})", cols=["Code", "Origin", "Decision", "Similarity"], rows=[[p["code"], p["origin"], p["o"] or "undecided", p["s"]] for p in prec]),
                dict(title="Decision history", cols=["When", "Outcome", "By", "Review", "Reasons", ""], rows=drows),
                dict(title="Check-in timeline", cols=["When", "Event", "Note"], rows=[[r["ts"], r["kind"], r["note"]] for r in db.rows("checkins", "case_id=?", (i,), limit=30)]),
                dict(title="Court", cols=["ID", "When", "Stage", "Hearing"], rows=[[dict(href=f"/judicial/{r['id']}", text=f"#{r['id']}"), r["ts"], r["stage"], r["hearing_date"]] for r in db.rows("court", "case_id=?", (i,))])])

@app.post("/case/<int:i>/decide")
@need("staff")
def decide(i):
    c = (db.rows("cases", "id=?", (i,)) or [None])[0] or abort(404); rec, why = decision.vet(c)
    o, reason = request.form.get("outcome", ""), request.form.get("reason", "")[:300]
    if o not in decision.RANK: abort(400)
    if (o in decision.NEEDS_SECOND or o != rec) and not reason: abort(400, "A written reason is required.")
    db.insert("decisions", {"case_id": i, "outcome": o, "reasons": "; ".join(p for p, _ in why) + (" | staff: " + reason if reason else ""), "decider": session["name"], "reviewer": ""})
    cache.drop("stats"); return redirect(f"/case/{i}")

@app.post("/decision/<int:i>/confirm")
@need("admin")
def confirm(i):
    d = (db.rows("decisions", "id=?", (i,)) or [None])[0] or abort(404)
    if d["decider"] == session["name"]: abort(403, "Four-eyes rule: reviewer must differ from decider.")
    db.update("decisions", i, {"reviewer": session["name"]}); cache.drop("stats"); return redirect(f"/case/{d['case_id']}")

@app.post("/case/<int:i>/psych")
@need("field", "staff")
def psych(i):
    p = request.form.get("psych")
    if p not in OPTS["psych"]: abort(400)
    cur = int(float(db.rows("cases", "id=?", (i,))[0]["psych"] or 1))
    if int(p) < cur - 1: p = str(cur - 1)
    db.update("cases", i, {"psych": p}); db.insert("checkins", {"case_id": i, "kind": "psych_review", "note": f"{cur}->{p}: " + request.form.get("reason", "")[:300]}); cache.drop("stats")
    return redirect(f"/case/{i}")

@app.get("/dashboard")
@need("staff", "finance")
def dashboard():
    s = stats(); bar = lambda l: [[r["k"] or "-", dict(bar=r["v"], max=max([x["v"] for x in l] or [1]))] for r in l]
    todo = db.q("SELECT c.id,c.code,c.psych,c.risk,c.age_band FROM cases c WHERE NOT EXISTS(SELECT 1 FROM decisions d WHERE d.case_id=c.id) LIMIT 500")
    todo.sort(key=lambda r: -optimize.priority(r))
    low = db.q("SELECT item,SUM(qty) q,MAX(min_qty) m FROM inventory GROUP BY item HAVING q<m")
    f = finance.statements(db.q("SELECT account,SUM(debit) d,SUM(credit) c FROM journal GROUP BY account"))
    return view("Decision dashboard", kpis=[("Cases", s["cases"]), ("Awaiting decision", len(todo)), ("Awaiting 2nd review", s["pending"]), ("Pending board bills", money(one("SELECT SUM(bill) v FROM board WHERE status='pending'"))), ("Cash position", money(f["inflow"] - f["outflow"]))],
        tables=[dict(title="Decision queue (priority order)", cols=["Case", "Psych", "Risk", "Age", "Priority"], rows=[[dict(href=f"/case/{r['id']}", text=r["code"]), r["psych"], r["risk"], r["age_band"], optimize.priority(r)] for r in todo[:25]]),
                *eco_tables(), dict(title="Outcomes", cols=["Outcome", "Count"], rows=bar(s["by_outcome"])), dict(title="Psychological levels", cols=["Level", "Count"], rows=bar(s["by_psych"])),
                dict(title="Age bands", cols=["Band", "Count"], rows=bar(s["by_age"])), dict(title="Origins", cols=["Origin", "Count"], rows=bar(s["by_origin"])),
                dict(title="Low stock (reorder)", cols=["Item", "On hand", "Minimum", "Suggested order"], rows=[[r["item"], r["q"], r["m"], optimize.reorder(r["q"], r["m"])] for r in low]),
                dict(title="Fundraising", cols=["Raised vs goal"], rows=[[dict(bar=s["raised"], max=s["goal"] or 1)]])])

@app.get("/map")
@need("field", "staff", "finance")
def origins():
    s = stats(); pts = [dict(name=r["k"], n=r["v"], lat=config.CENTROIDS[r["k"]][0], lon=config.CENTROIDS[r["k"]][1]) for r in s["by_origin"] if r["k"] in config.CENTROIDS]
    return view("Where refugees come from", points=pts, tables=[dict(title="Counts", cols=["Origin", "Clients"], rows=[[r["k"], r["v"]] for r in s["by_origin"]])])

# ---------- generic business modules ----------
@app.route("/m/<name>", methods=["GET", "POST"])
@app.route("/events", defaults={"name": "events"}, methods=["GET", "POST"])
@app.route("/judicial", defaults={"name": "court"}, methods=["GET", "POST"])
@app.route("/board", defaults={"name": "board"}, methods=["GET", "POST"])
def module(name):
    if name not in MOD: abort(404)
    t, title, roles, fields, public = MOD[name]; role = session.get("role"); can = role == "admin" or role in roles
    if not (public or can): return redirect("/login?next=" + request.path) if not role else abort(403)
    if request.method == "POST":
        if not can: abort(403)
        d = clean(request.form.to_dict())
        if "code" in d: c = db.q("SELECT id FROM cases WHERE code=?", (d["code"],)); d["case_id"] = c[0]["id"] if c else None
        for k, v in DEFAULT.get(name, {}).items(): d.setdefault(k, v)
        db.insert(t, d); cache.drop("stats"); return redirect(request.path)
    if name == "court": return judicial_list(can)
    cols = [c for c in ["id", "ts"] + TABLES[t] if c not in HIDE]; head, body = cols[:], []
    if name in ("procurement", "board", "inventory"): head.append("Action" if name != "inventory" else "Suggested reorder")
    for r in db.rows(t, limit=200):
        row = [r[c] for c in cols]
        if name == "procurement": row.append(dict(post=f"/act/receive/{r['id']}", text="Receive") if can and r["status"] != "received" else "")
        if name == "board": row.append(dict(post=f"/act/approve/{r['id']}", text="Approve and post bill") if can and r["status"] == "pending" else "")
        if name == "inventory": row.append(optimize.reorder(r["qty"], r["min_qty"]))
        body.append(row)
    tables = [dict(title=title, cols=head, rows=body)]
    if name == "warehouses":
        tables.append(dict(title="Utilisation", cols=["Warehouse", "Units / capacity"], rows=[[w["name"], dict(bar=w["u"], max=w["capacity"] or 1)] for w in db.q("SELECT w.name,w.capacity,COALESCE(SUM(i.qty),0) u FROM warehouses w LEFT JOIN inventory i ON i.warehouse=w.name GROUP BY w.id")]))
    forms = []
    if can:
        forms.append(dict(title="Add", action=request.path, fields=resolve(fields), submit="Save"))
        if name == "fundraising": forms.append(dict(title="Record donation (anonymous)", action="/act/donate", submit="Record", fields=[("campaign", "Campaign", dyn("campaign")), ("amount", "Amount", ["10", "50", "100", "500"])]))
        if name == "fulfilment": forms.append(dict(title="Allocate stock by priority", action="/act/allocate", submit="Allocate", fields=[]))
    return view(title, forms=forms, tables=tables)

def eco_scores(ids):
    """Batch ecosystem scores for many cases with 5 queries (no per-case lookups)."""
    if not ids: return {}
    ph = ",".join("?" * len(ids)); latest = lambda t, col: {r["case_id"]: r for r in db.q(f"SELECT x.* FROM {t} x JOIN (SELECT case_id,MAX(id) m FROM {t} WHERE case_id IN ({ph}) GROUP BY case_id) y ON y.m=x.id", ids)}
    cs = {r["id"]: r for r in db.q(f"SELECT id,origin,age_band,group_tag,status,psych,risk FROM cases WHERE id IN ({ph})", ids)}; ful = {}
    for r in db.q(f"SELECT case_id,item,status FROM fulfilment WHERE case_id IN ({ph})", ids): ful.setdefault(r["case_id"], []).append(r)
    dec, court = latest("decisions", "outcome"), latest("court", "stage")
    recent = {r["case_id"] for r in db.q(f"SELECT DISTINCT case_id FROM checkins WHERE case_id IN ({ph}) AND ts>=date('now','-30 day')", ids)}
    peers = {r["origin"]: r["n"] for r in db.q("SELECT origin,COUNT(*) n FROM cases GROUP BY origin")}
    return {i: ecosystem.score(c, ful.get(i, []), dec.get(i), court[i]["stage"] if i in court else None, i in recent, peers.get(c["origin"], 1) - 1) for i, c in cs.items()}

def eco_table(e):
    return dict(title=f"Ecosystem coverage: {e['overall']}%", cols=["Layer", "Coverage %", "Status", "To improve"],
                rows=[[l, dict(bar=p, max=100), ecosystem.label(p), "-" if p >= 75 else ecosystem.HINT[l]] for l, p in e["layers"].items()])

def eco_tables():
    def build():
        rs = db.q("SELECT id,code FROM cases ORDER BY id DESC LIMIT 900"); sc = eco_scores([r["id"] for r in rs])
        if not sc: return None
        return dict(avg={l: round(sum(x["layers"][l] for x in sc.values()) / len(sc)) for l in ecosystem.LAYERS}, overall=round(sum(x["overall"] for x in sc.values()) / len(sc)),
                    low=[[r["id"], r["code"], sc[r["id"]]["overall"]] for r in sorted(rs, key=lambda r: sc[r["id"]]["overall"])[:10]])
    e = cache.get_or_set("eco", 30, build)
    if not e: return []
    return [dict(title=f"Ecosystem coverage, all cases: {e['overall']}%", cols=["Layer", "Average %"], rows=[[l, dict(bar=p, max=100)] for l, p in e["avg"].items()]),
            dict(title="Lowest ecosystem coverage", cols=["Case", "Coverage %"], rows=[[dict(href=f"/case/{i}", text=c), dict(bar=p, max=100)] for i, c, p in e["low"]])]

def judicial_list(can):
    g = request.args; stage, code, when = g.get("stage", "All"), g.get("code", "All"), g.get("when", "All"); today = time.strftime("%Y-%m-%d"); w, a = [], []
    if stage in OPTS["stage"]: w.append("c.stage=?"); a.append(stage)
    if code != "All": w.append("k.code=?"); a.append(code)
    if when == "Upcoming": w.append("c.hearing_date>=?"); a.append(today)
    if when == "Past": w.append("c.hearing_date<? AND c.hearing_date!=''"); a.append(today)
    rows = db.q("SELECT c.id,k.code,c.stage,c.hearing_date FROM court c LEFT JOIN cases k ON k.id=c.case_id" + (" WHERE " + " AND ".join(w) if w else "") + " ORDER BY c.id DESC LIMIT 200", a)
    codes = [r["code"] for r in db.q("SELECT DISTINCT k.code FROM court c JOIN cases k ON k.id=c.case_id ORDER BY k.code LIMIT 300")]
    forms = [dict(title="Filter", method="get", action="/judicial", submit="Apply filter", cur=dict(stage=stage, code=code, when=when), fields=[("stage", "Stage", ["All"] + OPTS["stage"]), ("code", "Case", ["All"] + codes), ("when", "Hearing", ["All", "Upcoming", "Past"])])]
    if can: forms.append(dict(title="Open a new procedure", action="/judicial", fields=resolve(MOD["court"][3]), submit="Save"))
    last = len(procedure.ORDER) - 1
    return view("Judicial procedures", note="Tap an ID to open its procedure and next steps. Notes are encrypted.", forms=forms,
        kpis=[("Showing", len(rows)), ("Upcoming hearings", one("SELECT COUNT(*) v FROM court WHERE hearing_date>=?", (today,)))],
        tables=[dict(title="Procedures", cols=["ID", "Case", "Stage", "Progress", "Hearing"], rows=[[dict(href=f"/judicial/{r['id']}", text=f"#{r['id']}"), r["code"] or "-", r["stage"], dict(bar=procedure.ORDER.index(r["stage"]) if r["stage"] in procedure.ORDER else 0, max=last), r["hearing_date"] or "-"] for r in rows])])

@app.get("/judicial/<int:i>")
@need("staff")
def procedure_page(i):
    r = (db.rows("court", "id=?", (i,)) or [None])[0] or abort(404)
    k = (db.q("SELECT id,code,group_tag,psych,risk FROM cases WHERE id=?", (r["case_id"],)) or [{}])[0]; nxt = procedure.NEXT.get(r["stage"], [])
    hist = db.rows("court", "case_id=?", (r["case_id"],), order="id") if r["case_id"] else [r]
    forms = [dict(title="Move to the next step", action=f"/judicial/{i}/advance", submit="Advance", fields=[("stage", "Next stage", nxt), ("hearing_date", "Hearing date", "date"), ("note", "Written reason (required for ruling or closing)", "text")])] if nxt else []
    return view(f"Procedure #{i}", forms=forms, facts=[("Case", k.get("code", "-")), ("Stage", r["stage"]), ("Hearing date", r["hearing_date"]), ("Group", k.get("group_tag")), ("Psych level / risk", f"{k.get('psych', '-')} / {k.get('risk', '-')}"),
        ("Guiding principle", procedure.PRINCIPLE.get(r["stage"], "-")), ("Note (encrypted)", r["note"])],
        tables=[dict(title=f"Steps for the {r['stage']} stage", cols=["Step", "What to do"], rows=[list(x) for x in procedure.STEPS.get(r["stage"], [])]),
                dict(title="Procedure history for this case", cols=["ID", "Stage", "Hearing", "When"], rows=[[dict(href=f"/judicial/{h['id']}", text=("-> " if h["id"] == i else "") + f"#{h['id']}"), h["stage"], h["hearing_date"] or "-", h["ts"]] for h in hist]),
                dict(title="Fair-hearing guarantees (every stage)", cols=["Guarantee", "Meaning"], rows=[list(x) for x in procedure.GUARANTEES]),
                dict(title="Related", cols=["Link"], rows=[[dict(href=f"/case/{k['id']}", text="Open case file")]] if k.get("id") else [])])

@app.post("/judicial/<int:i>/advance")
@need("staff")
def advance(i):
    r = (db.rows("court", "id=?", (i,)) or [None])[0] or abort(404); to, note = request.form.get("stage", ""), request.form.get("note", "")[:500]
    if to not in procedure.NEXT.get(r["stage"], []): abort(400, "That step is not allowed from this stage.")
    if to in ("ruling", "closed") and not note.strip(): abort(400, "A written reason is required for a ruling or closing.")
    return redirect(f"/judicial/{db.insert('court', {'case_id': r['case_id'], 'stage': to, 'hearing_date': request.form.get('hearing_date', ''), 'note': note})}")

@app.post("/act/receive/<int:i>")
@need("staff", "finance")
def receive(i):
    p = db.rows("procurement", "id=?", (i,))[0]
    if p["status"] != "received":
        db.update("procurement", i, {"status": "received"}); inv = db.q("SELECT id FROM inventory WHERE item=? LIMIT 1", (p["item"],))
        if inv: db.exec("UPDATE inventory SET qty=qty+? WHERE id=?", (p["qty"], inv[0]["id"]))
        post("E-Supplies", "A-Cash", p["cost"] or 0, f"Procurement #{i}")
    return redirect("/m/procurement")

@app.post("/act/approve/<int:i>")
@need("finance")
def approve(i):
    b = db.rows("board", "id=?", (i,))[0]
    if b["status"] == "pending": db.update("board", i, {"status": "approved"}); post("E-Programs", "A-Cash", b["bill"] or 0, "Board: " + b["title"])
    return redirect("/board")

@app.post("/act/donate")
@need("finance", "staff")
def donate():
    a, c = request.form.get("amount"), request.form.get("campaign", "")
    if a not in ("10", "50", "100", "500"): abort(400)
    db.exec("UPDATE fundraising SET raised=COALESCE(raised,0)+? WHERE campaign=?", (float(a), c)); post("A-Cash", "I-Donations", float(a), "Donation: " + c); cache.drop("stats")
    return redirect("/m/fundraising")

@app.post("/act/allocate")
@need("staff", "field")
def allocate():
    pend = db.q("SELECT f.id,f.item,f.qty,c.psych,c.risk,c.age_band FROM fulfilment f LEFT JOIN cases c ON c.id=f.case_id WHERE f.status='pending'")
    for item in {p["item"] for p in pend}:
        stock = one("SELECT SUM(qty) v FROM inventory WHERE item=?", (item,))
        res = optimize.allocate(stock, [dict(id=p["id"], qty=p["qty"], prio=optimize.priority(p)) for p in pend if p["item"] == item]); G = sum(g for _, g, _ in res)
        for rid, g, full in res: db.update("fulfilment", rid, {"status": "allocated" if full else "partial" if g else "backorder"})
        for r in db.q("SELECT id,qty FROM inventory WHERE item=? ORDER BY qty DESC", (item,)):
            t = min(r["qty"], G); db.exec("UPDATE inventory SET qty=qty-? WHERE id=?", (t, r["id"])); G -= t
    return redirect("/m/fulfilment")

# ---------- staff ----------
@app.get("/staff")
@need("staff", "finance")
def staff():
    role = session["role"]; ts = sorted(ACCESS[role]); admin = role == "admin"
    forms = [dict(title="Upload dataset (CSV or XML)", action="/staff/upload", file=True, submit="Upload", fields=[("table", "Table", [t for t in importer.ORDER if t in ACCESS[role]]), ("mode", "Mode", ["Validate only", "Import"]), ("file", "CSV or XML file", "file")])]
    if admin:
        forms += [dict(title="Create user", action="/staff/user", submit="Create", fields=[("name", "User", "text"), ("role", "Role", ["staff", "field", "finance", "admin"]), ("pw", "Password (10+ chars)", "pw")])]
        forms.append(dict(title="Load demo pack (fictional data, not for production)", action="/staff/demo", submit="Load demo", fields=[]))
        forms += [dict(title=f"Database: {op}", action=f"/staff/db/{op}", submit=op.title(), fields=[]) for op in ("check", "optimize", "backup")]
    forms.append(dict(title="Send queued notifications", action="/staff/mail", submit="Flush", fields=[]))
    return view("Staff and system", note=f"Role: {role}. Exports mask encrypted fields unless you are admin.", forms=forms, tables=[
        dict(title="Datasets", cols=["Table", "Rows", "CSV", "XML"], rows=[[t, one(f"SELECT COUNT(*) v FROM {t}"), dict(href=f"/staff/export/{t}.csv", text="CSV"), dict(href=f"/staff/export/{t}.xml", text="XML")] for t in ts]),
        dict(title="Import templates and dummy CSVs", cols=["Table", "Sample"], rows=[[t, dict(href=f"/staff/sample/{t}.csv", text="Download")] for t in importer.ORDER if t in ACCESS[role]]), dict(title="Notification outbox", cols=["ID", "When", "To", "Subject", "Sent"], rows=[[r["id"], r["ts"], r["rcpt"], r["subject"], "yes" if r["sent"] else "queued"] for r in db.rows("outbox", limit=20)])])

@app.get("/staff/export/<t>.<fmt>")
@need("staff", "finance")
def export(t, fmt):
    if t not in ACCESS[session["role"]] or fmt not in ("csv", "xml"): abort(403)
    mask = session["role"] != "admin"
    rows = [{k: ("***" if mask and k in ENC.get(t, ()) else v) for k, v in r.items() if k not in HIDE} for r in db.rows(t, order="id", limit=100000)]
    app.logger.info("export %s.%s by %s", t, fmt, session["name"]); h = {"Content-Disposition": f"attachment; filename={t}.{fmt}"}
    if fmt == "xml": return Response(xmlio.dumps(t, rows), mimetype="application/xml", headers=h)
    safe = lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@" else v   # CSV-injection guard
    o = io.StringIO(); w = csv.DictWriter(o, fieldnames=list(rows[0]) if rows else ["id"]); w.writeheader(); w.writerows([{k: safe(v) for k, v in r.items()} for r in rows])
    return Response(o.getvalue(), mimetype="text/csv", headers=h)

def run_import(t, rows, dry=False):
    """Validate every row, skip duplicates, save the rest (unless dry). One summary notification per bulk import."""
    done, skipped, errs = 0, 0, []
    for n, raw in enumerate(rows[:5000], 2):
        r, e = importer.check(t, raw, OPTS)
        if not e and t in ("court", "fulfilment", "checkins"):
            c = db.q("SELECT id FROM cases WHERE code=?", (r.get("code"),))
            if c: r["case_id"] = c[0]["id"]
            else: e.append("unknown case code (import cases first)")
        if e: errs.append(f"row {n}: " + "; ".join(e)); continue
        cols = [k for k in r if k in TABLES[t] and r[k] != ""]
        dup = (t == "cases" and r.get("code") and db.q("SELECT 1 FROM cases WHERE code=?", (r["code"],))) or (t in importer.DEDUPE and db.q(f"SELECT 1 FROM {t} WHERE " + " AND ".join(f"{c}=?" for c in cols), [r[c] for c in cols]))
        if dup: skipped += 1; continue
        done += 1
        if dry: continue
        if t in ("cases", "checkins"): apply(t, clean(r), notify=False, code=r.get("code") if t == "cases" else None)
        else:
            for k, v in DEFAULT.get(t, {}).items(): r[k] = r.get(k) or v
            db.insert(t, {k: v for k, v in r.items() if v != ""})
    if done and not dry: mailer.notify(db, "bulk_import", f"{t}:{done}rows"); cache.drop("stats")
    return done, skipped, errs

@app.post("/staff/upload")
@need("staff", "finance")
def upload():
    t, f = request.form.get("table"), request.files.get("file")
    if t not in importer.ORDER or t not in ACCESS[session["role"]] or not f: abort(403)
    raw = f.read()
    try: rows = xmlio.loads(raw) if f.filename.lower().endswith(".xml") else list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    except Exception: abort(400, "Could not read the file. Use a UTF-8 CSV with a header row.")
    dry = request.form.get("mode") != "Import"; done, skipped, errs = run_import(t, rows, dry)
    app.logger.info("upload %s dry=%s ok=%s by %s", t, dry, done, session["name"])
    return view(f"Import {'preview' if dry else 'result'}: {t}", kpis=[("Valid rows", done), ("Already present", skipped), ("Rejected", len(errs))],
                note="Nothing was saved. Choose Import to save the valid rows." if dry else "Valid rows saved. Rejected rows were not.",
                tables=[dict(title="Rejected rows", cols=["Reason"], rows=[[x] for x in errs[:100]])])

@app.get("/staff/sample/<t>.csv")
@need("staff", "finance")
def sample(t):
    if t not in importer.ORDER or t not in ACCESS[session["role"]]: abort(403)
    return send_from_directory(os.path.join(app.root_path, "samples"), f"{t}.csv", as_attachment=True)

@app.post("/staff/demo")
@need("admin")
def demo():
    out = []
    for t in importer.ORDER:
        with open(os.path.join(app.root_path, "samples", f"{t}.csv"), encoding="utf-8") as fh: d, s, e = run_import(t, list(csv.DictReader(fh)))
        out.append([t, d, s, len(e)])
    return view("Demo pack loaded", note="Fictional data for testing. Do not use in real operations.", tables=[dict(title="Result", cols=["Table", "Imported", "Already present", "Rejected"], rows=out)])

@app.post("/staff/user")
@need("admin")
def new_user():
    n, r, p = request.form.get("name", "").strip(), request.form.get("role"), request.form.get("pw", "")
    if not n or r not in ("staff", "field", "finance", "admin") or len(p) < 10: abort(400, "Name, role and a 10+ character password are required.")
    db.insert("users", {"name": n, "pw": generate_password_hash(p), "role": r}); return redirect("/staff")

@app.post("/staff/db/<op>")
@need("admin")
def dbop(op):
    if op not in ("check", "optimize", "backup"): abort(404)
    if op == "backup":
        p = os.path.join(tempfile.mkdtemp(), "backup.db"); db.maint("backup", p); app.logger.info("backup by %s", session["name"])
        return send_file(p, as_attachment=True, download_name="refuge-backup.db")
    return view("Database", note=f"{op}: {db.maint(op)}")

@app.post("/staff/mail")
@need("staff", "finance")
def mail(): mailer.flush(db); return redirect("/staff")

@app.route("/api/v1/<t>", methods=["GET", "POST"])
@need("staff", "finance", "field")
def api(t):
    if t not in ACCESS[session["role"]]: abort(403)
    if request.method == "POST":
        n = 0
        for r in xmlio.loads(request.get_data()): n += bool(apply(t, clean(r)) if t in ("cases", "checkins") else db.insert(t, r))
        return Response(xmlio.dumps("ack", [{"applied": n}]), mimetype="application/xml")
    rows = [{k: v for k, v in r.items() if k not in HIDE and k not in ENC.get(t, ())} for r in db.rows(t, limit=1000)]
    return Response(xmlio.dumps(t, rows), mimetype="application/xml")
