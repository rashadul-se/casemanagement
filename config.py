import base64, os
ENV = os.getenv("APP_ENV", "development"); PROD = ENV == "production"
def req(name, dev):
    v = os.getenv(name)
    if v: return v
    if PROD: raise RuntimeError(f"{name} is required in production")
    return dev
SECRET_KEY = req("SECRET_KEY", "dev-secret")
DATA_KEY = req("DATA_KEY", base64.urlsafe_b64encode(b"0" * 32).decode())  # dev only
ADMIN_PASSWORD = req("ADMIN_PASSWORD", "admin-dev-pass")
DB_PATH = os.getenv("DB_PATH", "refuge.db")
REDIS_URL = os.getenv("REDIS_URL", "")
CENTROIDS = {"Syria": (35, 38), "Afghanistan": (33, 65), "South Sudan": (7, 30), "Sudan": (15, 30), "Myanmar": (21, 96),
             "Ukraine": (49, 32), "Somalia": (5, 46), "DR Congo": (-3, 23), "Eritrea": (15, 39), "Yemen": (15, 48),
             "Venezuela": (7, -66), "Ethiopia": (9, 40)}
