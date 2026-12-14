import json, time
class Cache:
    """Redis when REDIS_URL works, otherwise an in-process TTL dict (offline/dev)."""
    def __init__(self, url):
        self.r, self.m = None, {}
        if url:
            try:
                import redis; self.r = redis.from_url(url, socket_timeout=1); self.r.ping()
            except Exception: self.r = None
    def get_or_set(self, k, ttl, fn):
        if self.r:
            try:
                v = self.r.get(k)
                if v: return json.loads(v)
            except Exception: pass
        elif k in self.m and self.m[k][0] > time.time(): return self.m[k][1]
        v = fn()
        if self.r:
            try: self.r.setex(k, ttl, json.dumps(v))
            except Exception: pass
        else: self.m[k] = (time.time() + ttl, v)
        return v
    def drop(self, k):
        self.m.pop(k, None)
        if self.r:
            try: self.r.delete(k)
            except Exception: pass
