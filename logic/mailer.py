import os, smtplib, threading, time
from email.message import EmailMessage
DEFAULT_TO = "contact-project+gallery-rasha-ross-clientservice-89481018-issue-@incoming.gitlab.com"
_wake, _lock, _started = threading.Event(), threading.Lock(), [False]

def _loop(db):
    while True:
        _wake.wait(); _wake.clear()
        try: flush(db)
        except Exception: pass
        time.sleep(2)                      # coalesce bursts into one batch

def notify(db, event, ref):
    """Queue a notification (pseudonymous case code only, never personal data). A single worker thread sends the queue."""
    db.insert("outbox", {"rcpt": os.getenv("OUTBOX_TO", DEFAULT_TO), "subject": f"[refuge] {event} {ref}", "body": f"event={event}\ncase_ref={ref}\nNo personal data in this message.", "sent": 0})
    with _lock:
        if not _started[0]: threading.Thread(target=_loop, args=(db,), daemon=True).start(); _started[0] = True
    _wake.set()

def flush(db):
    host = os.getenv("SMTP_HOST")
    if not host: return 0                  # no transport configured -> stays queued (visible in /staff)
    rows = db.q("SELECT id,rcpt,subject,body FROM outbox WHERE sent=0 LIMIT 100"); n = 0
    if not rows: return 0
    try:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as s:
            s.starttls()
            if os.getenv("SMTP_USER"): s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASS", ""))
            for r in rows:
                m = EmailMessage(); m["From"] = os.getenv("SMTP_FROM", "noreply@refuge.local"); m["To"] = r["rcpt"]; m["Subject"] = r["subject"]; m.set_content(r["body"])
                s.send_message(m); db.update("outbox", r["id"], {"sent": 1}); n += 1
    except Exception: pass
    return n
