"""Daily phone reminders. A background thread checks every 30 seconds and sends:
  * a morning reminder (concept, sub-concepts, DSA topic, today's hours and time slots) at the student's reminder time,
  * an optional evening nudge if today's concept is still not done.
Channels: ntfy.sh push (free phone app), Telegram bot, email (SMTP). No reminders on Sundays.
The server must be running at that time. For 24/7 phone reminders, host it on an always-on machine.
"""
import json
import os
import smtplib
import threading
import time
import urllib.request
from datetime import date, datetime
from email.message import EmailMessage

import db as dbm
from schedule import build_plan, day_settings, hm, parse_date, timeline, total_minutes


def _json_post(url, payload, timeout=15):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status


def send_ntfy(conn, user, title, text):
    server = (dbm.get_setting(conn, "ntfy_server") or os.environ.get("NTFY_SERVER") or "https://ntfy.sh").rstrip("/")
    _json_post(server, {"topic": user["ntfy_topic"], "title": title, "message": text, "tags": ["books"], "priority": 3})


def send_telegram(conn, user, title, text):
    token = dbm.get_setting(conn, "telegram_token") or os.environ.get("TELEGRAM_BOT_TOKEN", "")
    if not token:
        raise RuntimeError("The admin has not added a Telegram bot token")
    base = (dbm.get_setting(conn, "telegram_api") or os.environ.get("TELEGRAM_API") or "https://api.telegram.org").rstrip("/")
    _json_post(f"{base}/bot{token}/sendMessage", {"chat_id": user["telegram_chat"], "text": f"{title}\n\n{text}"})


def send_email(conn, user, title, text):
    host = dbm.get_setting(conn, "smtp_host") or os.environ.get("SMTP_HOST", "")
    if not host:
        raise RuntimeError("The admin has not set up email (SMTP)")
    port = int(dbm.get_setting(conn, "smtp_port") or os.environ.get("SMTP_PORT", "587"))
    login = dbm.get_setting(conn, "smtp_user") or os.environ.get("SMTP_USER", "")
    pw = dbm.get_setting(conn, "smtp_pass") or os.environ.get("SMTP_PASS", "")
    sender = dbm.get_setting(conn, "smtp_from") or login
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = title, sender, user["email"]
    msg.set_content(text)
    cls = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
    with cls(host, port, timeout=20) as s:
        if port != 465:
            s.starttls()
        if login:
            s.login(login, pw)
        s.send_message(msg)


SENDERS = {"ntfy": send_ntfy, "telegram": send_telegram, "email": send_email}


def channels(user):
    c = []
    if user["ntfy_topic"]:
        c.append("ntfy")
    if user["telegram_chat"]:
        c.append("telegram")
    if user["email"]:
        c.append("email")
    return c


def deliver(conn, user, title, text):
    """Send to every channel the student set up. Returns {channel: 'ok' or error text}."""
    out = {}
    for ch in channels(user):
        try:
            SENDERS[ch](conn, user, title, text)
            out[ch] = "ok"
        except Exception as e:
            out[ch] = str(e)[:160]
    return out


def day_for(conn, user, on):
    start = parse_date(user["start_date"] or dbm.get_setting(conn, "start_date", "2026-11-21"))
    plan = build_plan(conn, start)
    return next((d for d in plan if d["date"] == on.isoformat()), None), plan


def build_message(conn, user, d, plan, nudge=False):
    names = {r["id"]: r for r in conn.execute("SELECT id,name,topics FROM concepts")}
    ov = conn.execute("SELECT * FROM day_plan WHERE user_id=? AND day_key=?", (user["id"], d["key"])).fetchone()
    st = day_settings(user["defaults"], dict(ov) if ov else None)
    slots = timeline(st)
    if d["proj"]:
        title, subs = "Mini-project + DSA test", ["Build this week's small deliverable", "Weekly DSA test", "Push to GitHub"]
    elif d["buffer"]:
        title, subs = "Buffer and revision day", ["Catch up on anything unfinished"]
    else:
        c = names.get(d["cid"])
        title = c["name"] if c else "Study"
        subs = dbm.split_topics(c["topics"]) if c else []
        if d["n"] > 1:
            title += f" (part {d['k'] + 1} of {d['n']})"
    pl = names.get(d["pcid"])
    lines = [f"Day {d['i'] + 1} of {len(plan)} · {hm(total_minutes(st))} today"]
    if nudge:
        lines.insert(0, "Not finished yet! Take the next 30 minutes to tick off today's video and coding.")
    lines.append(f"Learn: {title}")
    if subs:
        lines.append("Sub-concepts: " + "; ".join(subs))
    if pl:
        lines.append(f"DSA / placement this week: {pl['name']}")
    lines.append("Plan: " + " | ".join(f"{s['label']} {s['from']}-{s['to']}" for s in slots))
    return ("Study reminder: " + title)[:100], "\n".join(lines)


def tick(conn, now=None):
    """Run one check. Returns a list of (username, kind, results) for what was sent (used by tests)."""
    now = now or datetime.now()
    if now.weekday() == 6:  # Sunday: no schedule, no reminders
        return []
    sent = []
    today = now.date().isoformat()
    for u in conn.execute("SELECT * FROM users WHERE reminders_on=1 AND role='student'").fetchall():
        u = dict(u)
        if not channels(u):
            continue
        d, plan = day_for(conn, u, now.date())
        if not d:
            continue
        hhmm = now.strftime("%H:%M")
        prog = conn.execute("SELECT mask FROM progress WHERE user_id=? AND day_key=?", (u["id"], d["key"])).fetchone()
        done = bool(prog and (prog["mask"] & 3) == 3)
        if hhmm >= (u["reminder_time"] or "06:30") and u["last_reminded"] != today:
            title, text = build_message(conn, u, d, plan)
            res = deliver(conn, u, title, text)
            conn.execute("UPDATE users SET last_reminded=? WHERE id=?", (today, u["id"]))
            sent.append((u["username"], "morning", res))
        elif hhmm >= (u["nudge_time"] or "20:00") and not done and u["last_nudged"] != today and u["last_reminded"] == today:
            title, text = build_message(conn, u, d, plan, nudge=True)
            res = deliver(conn, u, "Still pending: " + title[16:], text)
            conn.execute("UPDATE users SET last_nudged=? WHERE id=?", (today, u["id"]))
            sent.append((u["username"], "nudge", res))
    conn.commit()
    return sent


_started = False


def start_scheduler():
    global _started
    if _started or os.environ.get("DISABLE_REMINDERS") == "1":
        return
    _started = True

    def loop():
        while True:
            try:
                c = dbm.connect(dbm.DB_PATH)
                try:
                    tick(c)
                finally:
                    c.close()
            except Exception as e:  # keep the thread alive
                print("reminder check failed:", e)
            time.sleep(30)

    threading.Thread(target=loop, daemon=True, name="reminders").start()
