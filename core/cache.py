import json, threading, time
class Cache:
    """Redis when REDIS_URL works, else an in-process TTL dict. A lock stops many requests rebuilding the same value at once."""
    def __init__(self, url):
        self.r, self.m, self.lock = None, {}, threading.RLock()
        if url:
            try:
                import redis; self.r = redis.from_url(url, socket_timeout=1); self.r.ping()
            except Exception: self.r = None
    def _get(self, k):
        if self.r:
            try:
                v = self.r.get(k); return json.loads(v) if v else None
            except Exception: return None
        h = self.m.get(k); return h[1] if h and h[0] > time.time() else None
    def _set(self, k, ttl, v):
        if self.r:
            try: self.r.setex(k, ttl, json.dumps(v))
            except Exception: pass
        else: self.m[k] = (time.time() + ttl, v)
    def get_or_set(self, k, ttl, fn):
        v = self._get(k)
        if v is not None: return v
        with self.lock:
            v = self._get(k)
            if v is None: v = fn(); self._set(k, ttl, v)
            return v
    def drop(self, k):
        self.m.pop(k, None)
        if self.r:
            try: self.r.delete(k)
            except Exception: pass
