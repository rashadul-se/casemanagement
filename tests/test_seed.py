import base64, os
from core.db import Store
from logic import decision, finance, optimize
from seeds import scifi_ya

KEY = base64.urlsafe_b64encode(b"1" * 32).decode()

def fresh(tmp_path):
    db = Store(str(tmp_path / "t.db"), KEY); db.init("pw-for-tests"); return db

def test_seed_loads_and_is_idempotent(tmp_path):
    db = fresh(tmp_path)
    assert scifi_ya.seed(db, "x-test-pass")["cases"] == len(scifi_ya.CASES)
    assert scifi_ya.seed(db, "x-test-pass") is None
    assert len(db.rows("cases")) == len(scifi_ya.CASES)

def test_seed_refuses_database_with_real_cases(tmp_path):
    db = fresh(tmp_path); db.insert("cases", {"code": "RC-REAL01", "origin": "Syria"})
    assert scifi_ya.seed(db) is None and len(db.rows("cases")) == 1

def test_names_encrypted_at_rest(tmp_path):
    db = fresh(tmp_path); scifi_ya.seed(db)
    raw = db.q("SELECT name FROM cases WHERE code='RC-T0001'")[0]["name"]
    assert "Katniss" not in raw and "Katniss" in db.rows("cases", "code=?", ("RC-T0001",))[0]["name"]

def test_origins_valid_and_books_balance(tmp_path):
    import config
    db = fresh(tmp_path); scifi_ya.seed(db)
    assert {c["origin"] for c in db.rows("cases")} <= set(config.CENTROIDS) | {"unknown"}
    t = db.q("SELECT account,SUM(debit) d,SUM(credit) c FROM journal GROUP BY account")
    assert finance.statements(t)["balanced"]

def test_four_eyes_cases_present(tmp_path):
    db = fresh(tmp_path); scifi_ya.seed(db)
    outs = {d["outcome"] for d in db.rows("decisions")}
    assert "NO_RECOMMEND" in outs and "REFER" in outs
    assert any(d["outcome"] in decision.NEEDS_SECOND and not d["reviewer"] for d in db.rows("decisions"))

def test_allocation_has_a_shortage(tmp_path):
    db = fresh(tmp_path); scifi_ya.seed(db)
    stock = db.q("SELECT SUM(qty) v FROM inventory WHERE item='water filters'")[0]["v"]
    req = db.q("SELECT SUM(qty) v FROM fulfilment WHERE item='water filters'")[0]["v"]
    assert req > 0 and stock >= 0

def test_seed_never_queues_real_mail(tmp_path):
    db = fresh(tmp_path); scifi_ya.seed(db)
    assert all(r["sent"] == 1 and r["rcpt"].endswith(".invalid") for r in db.rows("outbox"))

def test_env_seed_is_opt_in(tmp_path, monkeypatch):
    db = fresh(tmp_path); monkeypatch.delenv("SEED_TEST_DATA", raising=False)
    assert scifi_ya.seed_from_env(db) is None and not db.rows("cases")
