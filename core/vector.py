import hashlib, zlib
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
