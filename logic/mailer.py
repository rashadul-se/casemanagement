import os, smtplib, threading
from email.message import EmailMessage
DEFAULT_TO = "contact-project+gallery-rasha-ross-clientservice-89481018-issue-@incoming.gitlab.com"

def notify(db, event, ref):
    """Queue a notification for every client entry. Body holds the pseudonymous case code only - never personal data."""
    db.insert("outbox", {"rcpt": os.getenv("OUTBOX_TO", DEFAULT_TO), "subject": f"[refuge] {event} {ref}",
                         "body": f"event={event}\ncase_ref={ref}\nNo personal data in this message.", "sent": 0})
    threading.Thread(target=flush, args=(db,), daemon=True).start()

def flush(db):
    host = os.getenv("SMTP_HOST")
    if not host: return 0            # no transport configured -> stays queued (visible in /staff)
    n = 0
    for r in db.q("SELECT id,rcpt,subject,body FROM outbox WHERE sent=0 LIMIT 50"):
        m = EmailMessage(); m["From"] = os.getenv("SMTP_FROM", "noreply@refuge.local"); m["To"] = r["rcpt"]; m["Subject"] = r["subject"]; m.set_content(r["body"])
        try:
            with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as s:
                s.starttls()
                if os.getenv("SMTP_USER"): s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASS", ""))
                s.send_message(m)
            db.update("outbox", r["id"], {"sent": 1}); n += 1
        except Exception: break
    return n
