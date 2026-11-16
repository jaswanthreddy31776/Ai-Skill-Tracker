"""Builds the day-by-day study plan from the content in the database.

Rules (from the roadmap): study Monday to Saturday, Sunday is revision/rest. Each week has 5 learning days and a 6th
day for the mini-project + DSA test. A placement topic runs in parallel, one per week (60 minutes a day).
Progress is stored against stable keys, so editing content does not scramble what a student has already ticked.
"""
import math
from datetime import date, timedelta


def parse_date(s):
    y, m, d = (int(x) for x in s.split("-"))
    return date(y, m, d)


def build_plan(conn, start):
    phases = conn.execute("SELECT * FROM phases WHERE kind='main' ORDER BY pos, id").fetchall()
    placement = []
    pl = conn.execute("SELECT id FROM phases WHERE kind='placement' ORDER BY pos LIMIT 1").fetchone()
    if pl:
        placement = [r["id"] for r in conn.execute(
            "SELECT c.id FROM concepts c JOIN skills s ON s.id=c.skill_id WHERE s.phase_id=? ORDER BY s.pos, s.id, c.pos, c.id", (pl["id"],))]
    plan, g = [], 0
    for ph in phases:
        queue = []
        rows = conn.execute("SELECT c.id,c.days FROM concepts c JOIN skills s ON s.id=c.skill_id WHERE s.phase_id=? ORDER BY s.pos, s.id, c.pos, c.id", (ph["id"],)).fetchall()
        for r in rows:
            for k in range(max(1, r["days"])):
                queue.append((r["id"], k, max(1, r["days"])))
        weeks = max(1, math.ceil(len(queue) / 5))
        for w in range(weeks):
            for dow in range(5):
                if queue:
                    cid, k, n = queue.pop(0)
                    plan.append({"phase": ph["id"], "week": g, "wip": w, "dow": dow, "proj": False, "buffer": False, "cid": cid, "k": k, "n": n, "key": f"c{cid}:{k}"})
                else:
                    plan.append({"phase": ph["id"], "week": g, "wip": w, "dow": dow, "proj": False, "buffer": True, "cid": None, "k": 0, "n": 1, "key": f"b{ph['id']}-{w}-{dow}"})
            plan.append({"phase": ph["id"], "week": g, "wip": w, "dow": 5, "proj": True, "buffer": False, "cid": None, "k": 0, "n": 1,
                         "key": f"w{ph['id']}-{w}", "last_week": w == weeks - 1})
            g += 1
    d = start
    for i, day in enumerate(plan):
        while d.weekday() == 6:  # Sunday
            d += timedelta(days=1)
        day["i"] = i
        day["date"] = d.isoformat()
        day["pcid"] = placement[day["week"]] if day["week"] < len(placement) else None
        d += timedelta(days=1)
    return plan


# ---------------------------------------------------------------- daily hours and time slots
DEFAULT_DAY = {"start": "07:00", "v": 90, "c": 90, "d": 60, "r": 30}
BLOCK_KEYS = ("v", "c", "d", "r")
BLOCK_NAMES = {"v": "Video learning", "c": "Hands-on coding", "d": "DSA & placement practice", "r": "Revision"}


def day_settings(defaults_json, override=None):
    """Merge the student's default day with an optional override for one day."""
    import json
    base = dict(DEFAULT_DAY)
    try:
        base.update({k: v for k, v in json.loads(defaults_json or "{}").items() if k in base and v not in (None, "")})
    except ValueError:
        pass
    if override:
        base.update({k: override[k] for k in base if override.get(k) not in (None, "")})
    for k in BLOCK_KEYS:
        base[k] = max(0, min(int(base[k]), 480))
    return base


def timeline(settings):
    """Turn minutes into clock slots, one after another, starting at settings['start']."""
    h, m = (int(x) for x in settings["start"].split(":"))
    t, slots = h * 60 + m, []
    for k in BLOCK_KEYS:
        n = settings[k]
        if n:
            slots.append({"k": k, "label": BLOCK_NAMES[k], "minutes": n, "from": f"{(t // 60) % 24:02d}:{t % 60:02d}", "to": f"{((t + n) // 60) % 24:02d}:{(t + n) % 60:02d}"})
            t += n
    return slots


def total_minutes(settings):
    return sum(settings[k] for k in BLOCK_KEYS)


def hm(minutes):
    h, m = divmod(int(minutes), 60)
    return f"{h}h {m:02d}m" if m else f"{h}h"
