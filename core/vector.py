import hashlib, threading, zlib
import numpy as np
D = 128
def embed(text):
    """Hashing-trick unigram+bigram vector, L2-normalised (no vocabulary to store)."""
    t = text.lower().split(); v = np.zeros(D, np.float32)
    for g in t + [a + "_" + b for a, b in zip(t, t[1:])]:
        h = int.from_bytes(hashlib.blake2b(g.encode(), digest_size=8).digest(), "big")
        v[h % D] += 1 if (h >> 40) & 1 else -1
    n = np.linalg.norm(v); return v / n if n else v
def pack(v): return zlib.compress(v.astype(np.float16).tobytes())          # ~4x smaller than float32
def unpack(b): return np.frombuffer(zlib.decompress(b), np.float16).astype(np.float32)
def search(q, items, k=5):
    if not items: return []
    s = np.stack([unpack(b) for _, b in items]) @ q                        # one matrix product = all cosines
    top = np.argpartition(-s, min(k, len(s)) - 1)[:k]
    return [(items[i][0], float(s[i])) for i in sorted(top, key=lambda i: -s[i])]

class Index:
    """In-memory matrix of unit vectors, loaded incrementally. A search is one matrix product; SQLite blobs are never re-read."""
    def __init__(self, cap=50000): self.ids, self.m, self.last, self.cap, self.lock = np.zeros(0, np.int64), np.zeros((0, D), np.float32), 0, cap, threading.Lock()
    def sync(self, db):
        while True:
            rows = db.q("SELECT id,case_id,blob FROM vec WHERE id>? ORDER BY id LIMIT 20000", (self.last,))
            if not rows: return
            with self.lock:
                self.m = np.vstack([self.m, np.stack([unpack(r["blob"]) for r in rows])])[-self.cap:]
                self.ids = np.concatenate([self.ids, [r["case_id"] for r in rows]])[-self.cap:]; self.last = rows[-1]["id"]
    def search(self, q, k=5, skip=None):
        m, ids = self.m, self.ids
        if not len(ids): return []
        s = m @ q
        if skip is not None: s[ids == skip] = -2
        k = min(k, len(s)); top = np.argpartition(-s, k - 1)[:k]
        return [(int(ids[i]), float(s[i])) for i in sorted(top, key=lambda i: -s[i]) if s[i] > -2]
