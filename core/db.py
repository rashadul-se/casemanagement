import fcntl, sqlite3, threading
from cryptography.fernet import Fernet
from werkzeug.security import generate_password_hash

TABLES = {
 "users": ["name", "pw", "role"],
 "cases": ["code", "origin", "age_band", "group_tag", "status", "psych", "risk", "name", "notes"],
 "checkins": ["case_id", "kind", "note"],
 "decisions": ["case_id", "outcome", "reasons", "decider", "reviewer"],
 "court": ["case_id", "stage", "hearing_date", "note"],
 "inventory": ["item", "qty", "min_qty", "warehouse"],
 "procurement": ["item", "qty", "cost", "status"],
 "fulfilment": ["case_id", "item", "qty", "status"],
 "warehouses": ["name", "location", "capacity"],
 "fundraising": ["campaign", "goal", "raised"],
 "events": ["title", "date", "place"],
 "journal": ["account", "debit", "credit", "memo"],
 "board": ["title", "status", "bill"],
 "outbox": ["rcpt", "subject", "body", "sent"],
 "seen": ["ukey"],
 "vec": ["case_id", "blob"],
}
INT = {"case_id", "sent"}
NUM = {"qty", "min_qty", "cost", "capacity", "goal", "raised", "debit", "credit", "bill"}
ENC = {"cases": {"name", "notes"}, "checkins": {"note"}, "court": {"note"}}  # field-level encryption (Fernet)

class Store:
    def __init__(self, path, key): self.path, self.f, self.local = path, Fernet(key), threading.local()
    def c(self):
        """One long-lived connection per thread: no reconnect or PRAGMA cost per query."""
        c = getattr(self.local, "c", None)
        if c is None:
            c = self.local.c = sqlite3.connect(self.path, timeout=15); c.row_factory = sqlite3.Row
            for p in ("synchronous=NORMAL", "foreign_keys=ON", "temp_store=MEMORY", "cache_size=-20000", "mmap_size=268435456"): c.execute("PRAGMA " + p)
        return c
    def init(self, admin_pw):
        """gunicorn boots several workers at once; a file lock lets exactly one create the schema / switch to WAL at a time."""
        with open(self.path + ".lock", "w") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX); self._init(admin_pw)
    def _init(self, admin_pw):
        with self.c() as c:
            c.execute("PRAGMA journal_mode=WAL")
            for t, cols in TABLES.items():
                d = ",".join(f"{k} {'INTEGER' if k in INT else 'REAL' if k in NUM else 'BLOB' if k == 'blob' else 'TEXT'}" for k in cols)
                c.execute(f"CREATE TABLE IF NOT EXISTS {t}(id INTEGER PRIMARY KEY, ts TEXT DEFAULT CURRENT_TIMESTAMP, {d})")
            for i, ix in enumerate(("checkins(case_id,id)", "decisions(case_id,id)", "cases(code)", "cases(status)", "cases(origin)", "journal(account)", "seen(ukey)", "vec(case_id)", "inventory(item)", "users(name)")):
                c.execute(f"CREATE INDEX IF NOT EXISTS ix{i} ON {ix}")
            if not c.execute("SELECT 1 FROM users").fetchone():
                c.execute("INSERT INTO users(name,pw,role) VALUES('admin',?,'admin')", (generate_password_hash(admin_pw),))
    def _enc(self, t, d):
        return {k: (self.f.encrypt(str(v).encode()).decode() if k in ENC.get(t, ()) and v not in (None, "") else v) for k, v in d.items()}
    def _dec(self, t, r):
        r = dict(r)
        for k in ENC.get(t, ()):
            if r.get(k):
                try: r[k] = self.f.decrypt(r[k].encode()).decode()
                except Exception: r[k] = "[unreadable]"
        return r
    def insert(self, t, d):
        assert t in TABLES
        d = self._enc(t, {k: v for k, v in d.items() if k in TABLES[t]})
        if not d: return None
        with self.c() as c:
            return c.execute(f"INSERT INTO {t}({','.join(d)}) VALUES({','.join('?' * len(d))})", list(d.values())).lastrowid
    def update(self, t, i, d):
        assert t in TABLES
        d = self._enc(t, {k: v for k, v in d.items() if k in TABLES[t]})
        with self.c() as c: c.execute(f"UPDATE {t} SET {','.join(k + '=?' for k in d)} WHERE id=?", [*d.values(), i])
    def rows(self, t, where="", args=(), order="id DESC", limit=500):
        assert t in TABLES  # `where`/`order` are code-supplied constants, never user input
        with self.c() as c:
            rs = c.execute(f"SELECT * FROM {t} {'WHERE ' + where if where else ''} ORDER BY {order} LIMIT {int(limit)}", args).fetchall()
        return [self._dec(t, r) for r in rs]
    def q(self, sql, args=()):
        with self.c() as c: return [dict(r) for r in c.execute(sql, args).fetchall()]
    def exec(self, sql, args=()):
        with self.c() as c: c.execute(sql, args)
    def maint(self, op, path=None):
        c = sqlite3.connect(self.path, isolation_level=None)
        try:
            if op == "check": return c.execute("PRAGMA integrity_check").fetchone()[0]
            if op == "optimize": c.execute("PRAGMA optimize"); c.execute("VACUUM"); return "optimized"
            if op == "backup": c.execute("VACUUM INTO ?", (path,)); return path
        finally: c.close()
