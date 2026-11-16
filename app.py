"""AI Full-Stack Tracker: Flask backend (JSON API + static single-page frontend).

Run:  python app.py        (then open http://127.0.0.1:5000)
Roles: student (learns, tracks, takes tests, asks the AI tutor) and admin (manages students, content, videos, settings).
"""
import json
import os
import re
import secrets
import time
from datetime import date, datetime, timedelta
from functools import wraps
from pathlib import Path

from flask import Flask, Response, g, jsonify, request, send_from_directory, session
from werkzeug.security import check_password_hash, generate_password_hash

import agent
import db as dbm
import reminders
import runner
from schedule import DEFAULT_DAY, build_plan, day_settings, hm, parse_date, timeline, total_minutes

BASE = Path(__file__).parent


def load_env(path=BASE / ".env"):
    """Read KEY=VALUE lines from a .env file next to app.py (real environment variables win)."""
    try:
        for ln in path.read_text().splitlines():
            ln = ln.strip()
            if ln and not ln.startswith("#") and "=" in ln:
                k, v = ln.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except OSError:
        pass


load_env()


def create_app(db_path=None):
    app = Flask(__name__, static_folder=str(BASE / "static"), static_url_path="/static")
    if db_path:
        dbm.DB_PATH = Path(db_path)
    dbm.init_db(dbm.DB_PATH)
    key_file = dbm.DB_PATH.parent / "secret.key"
    if os.environ.get("SECRET_KEY"):
        app.secret_key = os.environ["SECRET_KEY"]
    else:
        if not key_file.exists():
            key_file.write_text(secrets.token_hex(32))
        app.secret_key = key_file.read_text().strip()
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1", MAX_CONTENT_LENGTH=2 * 1024 * 1024,
                      PERMANENT_SESSION_LIFETIME=timedelta(days=30))
    fails = {}

    # ------------------------------------------------------------ plumbing
    def conn():
        if "db" not in g:
            g.db = dbm.connect(dbm.DB_PATH)
        return g.db

    @app.teardown_appcontext
    def close_db(_):
        c = g.pop("db", None)
        if c:
            c.close()

    @app.before_request
    def csrf_guard():
        if request.path.startswith("/api/") and request.method in ("POST", "PUT", "DELETE") and request.headers.get("X-Requested-With") != "fetch":
            return jsonify(error="Missing X-Requested-With header"), 403

    def me():
        uid = session.get("uid")
        if not uid:
            return None
        r = conn().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        return dict(r) if r else None

    def login_required(fn):
        @wraps(fn)
        def w(*a, **k):
            u = me()
            if not u:
                return jsonify(error="Please sign in"), 401
            g.user = u
            return fn(*a, **k)
        return w

    def admin_required(fn):
        @wraps(fn)
        @login_required
        def w(*a, **k):
            if g.user["role"] != "admin":
                return jsonify(error="Admin only"), 403
            return fn(*a, **k)
        return w

    def body():
        return request.get_json(silent=True) or {}

    def public_user(u):
        return {"id": u["id"], "username": u["username"], "name": u["name"], "role": u["role"], "start_date": u["start_date"],
                "reminder_time": u["reminder_time"], "nudge_time": u["nudge_time"], "reminders_on": bool(u["reminders_on"]), "ntfy_topic": u["ntfy_topic"],
                "telegram_chat": u["telegram_chat"], "email": u["email"], "defaults": day_settings(u["defaults"])}

    def clip(v, n):
        return str(v if v is not None else "").strip()[:n]

    def start_for(u):
        return parse_date(u["start_date"] or dbm.get_setting(conn(), "start_date", "2026-11-21"))

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    # ------------------------------------------------------------ auth
    @app.post("/api/login")
    def login():
        d = body()
        username = clip(d.get("username"), 60).lower()
        k = (request.remote_addr, username)
        f = fails.get(k, (0, 0))
        if f[0] >= 8 and time.time() < f[1]:
            return jsonify(error="Too many attempts. Wait a minute and try again."), 429
        r = conn().execute("SELECT * FROM users WHERE lower(username)=?", (username,)).fetchone()
        if not r or not check_password_hash(r["password_hash"], str(d.get("password", ""))):
            fails[k] = (f[0] + 1, time.time() + 60)
            return jsonify(error="Wrong username or password"), 401
        fails.pop(k, None)
        session.clear()
        session["uid"] = r["id"]
        session.permanent = True
        return jsonify(user=public_user(dict(r)))

    @app.post("/api/register")
    def register():
        c = conn()
        if dbm.get_setting(c, "allow_signup", "1") != "1":
            return jsonify(error="Sign-up is closed. Ask the admin to create your account."), 403
        d = body()
        username, name, pw = clip(d.get("username"), 40).lower(), clip(d.get("name"), 80), str(d.get("password", ""))
        if not re.fullmatch(r"[a-z0-9_.-]{3,40}", username):
            return jsonify(error="Username: 3 to 40 letters, digits, dot, dash or underscore"), 400
        if len(pw) < 6:
            return jsonify(error="Password must be at least 6 characters"), 400
        if c.execute("SELECT 1 FROM users WHERE lower(username)=?", (username,)).fetchone():
            return jsonify(error="That username is taken"), 409
        cur = c.execute("INSERT INTO users(username,name,password_hash,role) VALUES(?,?,?,'student')", (username, name or username, generate_password_hash(pw)))
        c.commit()
        session.clear()
        session["uid"] = cur.lastrowid
        session.permanent = True
        return jsonify(user=public_user(dict(c.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone())))

    @app.post("/api/logout")
    def logout():
        session.clear()
        return jsonify(ok=True)

    @app.get("/api/me")
    def api_me():
        u = me()
        if not u:
            return jsonify(error="Not signed in", signup=dbm.get_setting(conn(), "allow_signup", "1") == "1"), 401
        return jsonify(user=public_user(u))

    @app.post("/api/password")
    @login_required
    def change_password():
        d = body()
        if not check_password_hash(g.user["password_hash"], str(d.get("old", ""))):
            return jsonify(error="Current password is wrong"), 400
        if len(str(d.get("new", ""))) < 6:
            return jsonify(error="New password must be at least 6 characters"), 400
        conn().execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(d["new"]), g.user["id"]))
        conn().commit()
        return jsonify(ok=True)

    @app.put("/api/account")
    @login_required
    def update_account():
        d = body()
        c = conn()
        for key in ("reminder_time", "nudge_time"):
            if d.get(key) and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(d[key])):
                return jsonify(error="Times must look like 07:30"), 400
        if d.get("start_date"):
            try:
                parse_date(clip(d["start_date"], 10))
            except Exception:
                return jsonify(error="Start date must look like 2026-11-21"), 400
        if d.get("ntfy_topic") and not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", str(d["ntfy_topic"])):
            return jsonify(error="The ntfy topic needs 4 to 64 letters, digits, dash or underscore"), 400
        if d.get("email") and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", str(d["email"])):
            return jsonify(error="That email address does not look right"), 400
        if d.get("telegram_chat") and not re.fullmatch(r"-?\d{3,20}", str(d["telegram_chat"])):
            return jsonify(error="The Telegram chat id is a number"), 400
        cur = dict(g.user)
        vals = {"name": clip(d.get("name"), 80) or cur["name"], "start_date": clip(d.get("start_date"), 10) or cur["start_date"]}
        for k in ("reminder_time", "nudge_time"):
            vals[k] = d.get(k) or cur[k]
        for k in ("ntfy_topic", "telegram_chat", "email"):
            vals[k] = clip(d[k], 120) if k in d else cur[k]
        vals["reminders_on"] = int(bool(d["reminders_on"])) if "reminders_on" in d else cur["reminders_on"]
        if isinstance(d.get("defaults"), dict):
            merged = day_settings(json.dumps(d["defaults"]))
            vals["defaults"] = json.dumps(merged)
        else:
            vals["defaults"] = cur["defaults"]
        c.execute("UPDATE users SET name=?,start_date=?,reminder_time=?,nudge_time=?,ntfy_topic=?,telegram_chat=?,email=?,reminders_on=?,defaults=? WHERE id=?",
                  (vals["name"], vals["start_date"], vals["reminder_time"], vals["nudge_time"], vals["ntfy_topic"], vals["telegram_chat"], vals["email"], vals["reminders_on"], vals["defaults"], g.user["id"]))
        c.commit()
        return jsonify(user=public_user(dict(c.execute("SELECT * FROM users WHERE id=?", (g.user["id"],)).fetchone())))

    @app.post("/api/reminders/test")
    @login_required
    def reminder_test():
        c = conn()
        u = g.user
        if not reminders.channels(u):
            return jsonify(error="Add an ntfy topic, Telegram chat id or email first, then save."), 400
        today = date.today()
        d, plan_ = reminders.day_for(c, u, today)
        if not d:
            d, plan_ = plan_[0], plan_
        title, text = reminders.build_message(c, u, d, plan_)
        return jsonify(results=reminders.deliver(c, u, "TEST: " + title, text), preview=text)

    @app.put("/api/dayplan/<key>")
    @login_required
    def dayplan_put(key):
        if not re.fullmatch(r"[cwb][A-Za-z0-9:_-]{1,40}", key):
            return jsonify(error="Bad day"), 400
        d = body()
        start = clip(d.get("start"), 5)
        if start and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", start):
            return jsonify(error="Start time must look like 07:30"), 400
        mins = []
        for k in ("v", "c", "d", "r"):
            try:
                mins.append(max(0, min(int(d.get(k)), 480)) if d.get(k) not in (None, "") else None)
            except (TypeError, ValueError):
                return jsonify(error="Minutes must be numbers"), 400
        conn().execute("INSERT INTO day_plan(user_id,day_key,start,v,c,d,r) VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id,day_key) DO UPDATE SET start=excluded.start,v=excluded.v,c=excluded.c,d=excluded.d,r=excluded.r",
                       (g.user["id"], key, start or None, *mins))
        conn().commit()
        return jsonify(ok=True)

    @app.delete("/api/dayplan/<key>")
    @login_required
    def dayplan_del(key):
        conn().execute("DELETE FROM day_plan WHERE user_id=? AND day_key=?", (g.user["id"], key))
        conn().commit()
        return jsonify(ok=True)

    # ------------------------------------------------------------ content (read)
    @app.get("/api/content")
    @login_required
    def content():
        c = conn()
        phases = [dict(r) for r in c.execute("SELECT * FROM phases ORDER BY CASE kind WHEN 'main' THEN 0 ELSE 1 END, pos, id")]
        vids = {r["concept_id"]: r["n"] for r in c.execute("SELECT concept_id, COUNT(*) n FROM videos WHERE user_id IS NULL OR user_id=? GROUP BY concept_id", (g.user["id"],))}
        nq = {r["skill_id"]: r["n"] for r in c.execute("SELECT skill_id, COUNT(*) n FROM questions GROUP BY skill_id")}
        ni = {r["skill_id"]: r["n"] for r in c.execute("SELECT skill_id, COUNT(*) n FROM interviews GROUP BY skill_id")}
        concepts = {}
        for r in c.execute("SELECT id,skill_id,name,days,topics FROM concepts ORDER BY pos,id"):
            concepts.setdefault(r["skill_id"], []).append({"id": r["id"], "name": r["name"], "days": r["days"], "topics": r["topics"], "videos": vids.get(r["id"], 0)})
        skills = {}
        for r in c.execute("SELECT * FROM skills ORDER BY pos,id"):
            skills.setdefault(r["phase_id"], []).append({"id": r["id"], "slug": r["slug"], "name": r["name"], "primary": r["primary_l"], "backup": r["backup_l"], "extra": r["extra_l"],
                                                         "docs": r["docs"], "nq": nq.get(r["id"], 0), "ni": ni.get(r["id"], 0), "concepts": concepts.get(r["id"], [])})
        for p in phases:
            p["res"] = json.loads(p["res"] or "[]")
            p["skills"] = skills.get(p["id"], [])
        return jsonify(phases=phases)

    @app.get("/api/plan")
    @login_required
    def plan():
        c = conn()
        days = build_plan(c, start_for(g.user))
        prog = {r["day_key"]: r["mask"] for r in c.execute("SELECT day_key,mask FROM progress WHERE user_id=?", (g.user["id"],))}
        plans = {r["day_key"]: {"start": r["start"], "v": r["v"], "c": r["c"], "d": r["d"], "r": r["r"]} for r in c.execute("SELECT * FROM day_plan WHERE user_id=?", (g.user["id"],))}
        return jsonify(days=days, progress=prog, start=days[0]["date"] if days else None, defaults=day_settings(g.user["defaults"]), day_plans=plans)

    @app.post("/api/progress")
    @login_required
    def set_progress():
        ups = body().get("updates", [])
        if not isinstance(ups, list) or len(ups) > 400:
            return jsonify(error="Bad request"), 400
        c = conn()
        for u in ups:
            key, mask = str(u.get("key", "")), u.get("mask")
            if not re.fullmatch(r"[cwb][A-Za-z0-9:_-]{1,40}", key) or not isinstance(mask, int) or not 0 <= mask <= 15:
                return jsonify(error="Bad progress update"), 400
            if mask == 0:
                c.execute("DELETE FROM progress WHERE user_id=? AND day_key=?", (g.user["id"], key))
            else:
                c.execute("INSERT INTO progress(user_id,day_key,mask,updated_at) VALUES(?,?,?,CURRENT_TIMESTAMP) ON CONFLICT(user_id,day_key) DO UPDATE SET mask=excluded.mask, updated_at=CURRENT_TIMESTAMP",
                          (g.user["id"], key, mask))
        c.commit()
        return jsonify(ok=True)

    @app.get("/api/summary")
    @login_required
    def summary():
        c = conn()
        quiz = {str(r["skill_id"]): {"best": r["best"], "last": r["last"], "n": r["n"]} for r in c.execute("SELECT * FROM quiz WHERE user_id=?", (g.user["id"],))}
        iq = [r["interview_id"] for r in c.execute("SELECT interview_id FROM iq_done WHERE user_id=?", (g.user["id"],))]
        ann = [dict(r) for r in c.execute("SELECT id,text,author,created_at FROM announcements ORDER BY id DESC LIMIT 3")]
        solved = [r["problem_id"] for r in c.execute("SELECT problem_id FROM solved WHERE user_id=? AND passed=1", (g.user["id"],))]
        return jsonify(quiz=quiz, iq_done=iq, prefs=json.loads(g.user["prefs"] or "{}"), announcements=ann, solved=solved,
                       ai=agent.llm_config(c)["mode"] == "llm", runner=runner.enabled())

    @app.put("/api/prefs")
    @login_required
    def put_prefs():
        d = body()
        s = json.dumps(d)
        if len(s) > 20000:
            return jsonify(error="Too large"), 400
        conn().execute("UPDATE users SET prefs=? WHERE id=?", (s, g.user["id"]))
        conn().commit()
        return jsonify(ok=True)

    @app.get("/api/guide")
    @login_required
    def guide():
        return jsonify({r["key"]: json.loads(r["json"]) for r in conn().execute("SELECT * FROM kv")})

    # ------------------------------------------------------------ videos
    YT_ID = re.compile(r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:[^#]*&)?v=|embed/|shorts/|live/))([A-Za-z0-9_-]{11})")
    YT_LIST = re.compile(r"[?&]list=([A-Za-z0-9_-]+)")
    YT_T = re.compile(r"[?&#](?:t|start)=(\d+)")

    def parse_video(url):
        m, lst, t = YT_ID.search(url), YT_LIST.search(url), YT_T.search(url)
        if m:
            q = []
            if lst:
                q.append("list=" + lst.group(1))
            if t:
                q.append("start=" + t.group(1))
            return "youtube", f"https://www.youtube-nocookie.com/embed/{m.group(1)}" + ("?" + "&".join(q) if q else "")
        if lst and "youtube.com" in url:
            return "youtube", f"https://www.youtube-nocookie.com/embed/videoseries?list={lst.group(1)}"
        if re.search(r"\.(mp4|webm)(\?|$)", url, re.I):
            return "file", url
        return "link", None

    def video_dict(r, uid, is_admin):
        kind, embed = parse_video(r["url"])
        mine = r["user_id"] == uid
        return {"id": r["id"], "url": r["url"], "title": r["title"], "owner": "admin" if r["user_id"] is None else ("me" if mine else "student"),
                "can_edit": mine or is_admin, "kind": kind, "embed": embed}

    def valid_url(u):
        return bool(re.fullmatch(r"https?://[^\s<>\"']{4,500}", u))

    @app.post("/api/concept/<int:cid>/videos")
    @login_required
    def add_video(cid):
        d = body()
        url, title = clip(d.get("url"), 500), clip(d.get("title"), 120)
        if not valid_url(url):
            return jsonify(error="Paste a full link starting with http:// or https://"), 400
        c = conn()
        if not c.execute("SELECT 1 FROM concepts WHERE id=?", (cid,)).fetchone():
            return jsonify(error="Concept not found"), 404
        owner = None if (g.user["role"] == "admin" and not d.get("mine")) else g.user["id"]
        cur = c.execute("INSERT INTO videos(concept_id,user_id,url,title) VALUES(?,?,?,?)", (cid, owner, url, title))
        c.commit()
        return jsonify(video=video_dict(c.execute("SELECT * FROM videos WHERE id=?", (cur.lastrowid,)).fetchone(), g.user["id"], g.user["role"] == "admin"))

    def video_guard(vid):
        r = conn().execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
        if not r:
            return None, (jsonify(error="Video not found"), 404)
        if g.user["role"] != "admin" and r["user_id"] != g.user["id"]:
            return None, (jsonify(error="You can only change your own videos"), 403)
        return r, None

    @app.put("/api/videos/<int:vid>")
    @login_required
    def edit_video(vid):
        r, err = video_guard(vid)
        if err:
            return err
        d = body()
        url, title = clip(d.get("url", r["url"]), 500), clip(d.get("title", r["title"]), 120)
        if not valid_url(url):
            return jsonify(error="Paste a full link starting with http:// or https://"), 400
        conn().execute("UPDATE videos SET url=?, title=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (url, title, vid))
        conn().commit()
        return jsonify(video=video_dict(conn().execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone(), g.user["id"], g.user["role"] == "admin"))

    @app.delete("/api/videos/<int:vid>")
    @login_required
    def del_video(vid):
        r, err = video_guard(vid)
        if err:
            return err
        conn().execute("DELETE FROM videos WHERE id=?", (vid,))
        conn().commit()
        return jsonify(ok=True)

    # ------------------------------------------------------------ concept page
    @app.get("/api/concept/<int:cid>")
    @login_required
    def concept_page(cid):
        c = conn()
        r = c.execute("""SELECT c.*, s.name sname, s.slug, s.primary_l, s.backup_l, s.extra_l, s.docs, s.phase_id, p.name pname, p.kind, p.pos ppos,
                         p.project, p.outcome FROM concepts c JOIN skills s ON s.id=c.skill_id JOIN phases p ON p.id=s.phase_id WHERE c.id=?""", (cid,)).fetchone()
        if not r:
            return jsonify(error="Concept not found"), 404
        uid, adm = g.user["id"], g.user["role"] == "admin"
        vids = [video_dict(v, uid, adm) for v in c.execute(
            "SELECT * FROM videos WHERE concept_id=? AND (user_id IS NULL OR user_id=?) ORDER BY (user_id IS NULL), updated_at DESC, id DESC", (cid, uid))]
        note = c.execute("SELECT text FROM notes WHERE user_id=? AND concept_id=?", (uid, cid)).fetchone()
        iq_done = {x["interview_id"] for x in c.execute("SELECT interview_id FROM iq_done WHERE user_id=?", (uid,))}
        ivs = [{"id": i["id"], "q": i["q"], "a": i["a"], "done": i["id"] in iq_done} for i in c.execute("SELECT * FROM interviews WHERE skill_id=?", (r["skill_id"],))]
        quiz = c.execute("SELECT best FROM quiz WHERE user_id=? AND skill_id=?", (uid, r["skill_id"])).fetchone()
        flow = {
            "concepts": [dict(x) for x in c.execute("SELECT id,name,days FROM concepts WHERE skill_id=? ORDER BY pos,id", (r["skill_id"],))],
            "skills": [dict(x) for x in c.execute("SELECT id,name FROM skills WHERE phase_id=? ORDER BY pos,id", (r["phase_id"],))],
            "phases": [dict(x) for x in c.execute("SELECT id,name,kind FROM phases ORDER BY CASE kind WHEN 'main' THEN 0 ELSE 1 END,pos,id")],
        }
        sv = {x["problem_id"]: x for x in c.execute("SELECT * FROM solved WHERE user_id=?", (uid,))}
        probs = [problem_row(p, sv.get(p["id"])) for p in c.execute(
            "SELECT * FROM problems WHERE concept_id=? OR (skill_id=? AND concept_id IS NULL) ORDER BY (concept_id IS NULL), pos, id", (cid, r["skill_id"]))]
        return jsonify(problems=probs, concept={"id": r["id"], "name": r["name"], "days": r["days"], "topics": r["topics"], "lesson": r["lesson"], "skill_id": r["skill_id"]},
                       skill={"id": r["skill_id"], "name": r["sname"], "primary": r["primary_l"], "backup": r["backup_l"], "extra": r["extra_l"], "docs": r["docs"], "slug": r["slug"],
                              "nq": c.execute("SELECT COUNT(*) n FROM questions WHERE skill_id=?", (r["skill_id"],)).fetchone()["n"], "best": quiz["best"] if quiz else None},
                       phase={"id": r["phase_id"], "name": r["pname"], "kind": r["kind"], "project": r["project"], "outcome": r["outcome"]},
                       videos=vids, note=note["text"] if note else "", interviews=ivs, flow=flow)

    @app.put("/api/concept/<int:cid>/note")
    @login_required
    def save_note(cid):
        conn().execute("INSERT INTO notes(user_id,concept_id,text) VALUES(?,?,?) ON CONFLICT(user_id,concept_id) DO UPDATE SET text=excluded.text",
                       (g.user["id"], cid, clip(body().get("text"), 20000)))
        conn().commit()
        return jsonify(ok=True)

    # ------------------------------------------------------------ quiz + interview
    @app.get("/api/quiz/<sid>")
    @login_required
    def quiz_get(sid):
        c = conn()
        if sid == "mix":
            sk = [r["id"] for r in c.execute("SELECT DISTINCT skill_id id FROM questions")]
            rows = c.execute("SELECT q.*, s.name sname FROM questions q JOIN skills s ON s.id=q.skill_id").fetchall()
            rows = [dict(r) for r in rows]
            import random
            random.shuffle(rows)
            rows, title = rows[:10], "Mixed test"
        else:
            s = c.execute("SELECT * FROM skills WHERE id=?", (int(sid),)).fetchone() if sid.isdigit() else None
            if not s:
                return jsonify(error="Skill not found"), 404
            rows = [dict(r, sname=s["name"]) for r in c.execute("SELECT * FROM questions WHERE skill_id=?", (s["id"],))]
            import random
            random.shuffle(rows)
            title = s["name"] + " test"
        if not rows:
            return jsonify(error="No questions for this skill yet"), 404
        import random
        items = []
        for r in rows:
            opts = [o for o in (r["correct"], r["w1"], r["w2"], r["w3"]) if o]
            random.shuffle(opts)
            items.append({"qid": r["id"], "q": r["q"], "skill": r["sname"], "options": opts})
        return jsonify(id=sid, title=title, items=items)

    @app.post("/api/quiz/<sid>/submit")
    @login_required
    def quiz_submit(sid):
        answers = body().get("answers", {})
        c = conn()
        right, review = 0, []
        ids = [int(k) for k in answers if str(k).isdigit()]
        if not ids:
            return jsonify(error="No answers"), 400
        for r in c.execute(f"SELECT * FROM questions WHERE id IN ({','.join('?' * len(ids))})", ids):
            mine = str(answers.get(str(r["id"]), ""))
            ok = mine == r["correct"]
            right += ok
            if not ok:
                review.append({"q": r["q"], "mine": mine, "correct": r["correct"]})
        pct = round(right * 100 / len(ids))
        skill_id = int(sid) if sid.isdigit() else 0
        old = c.execute("SELECT * FROM quiz WHERE user_id=? AND skill_id=?", (g.user["id"], skill_id)).fetchone()
        best = max(old["best"] or 0, pct) if old else pct
        c.execute("INSERT INTO quiz(user_id,skill_id,best,last,n,updated_at) VALUES(?,?,?,?,1,CURRENT_TIMESTAMP) ON CONFLICT(user_id,skill_id) DO UPDATE SET best=?, last=?, n=n+1, updated_at=CURRENT_TIMESTAMP",
                  (g.user["id"], skill_id, best, pct, best, pct))
        c.commit()
        return jsonify(right=right, total=len(ids), percent=pct, best=best, review=review)

    @app.get("/api/skill/<int:sid>/interview")
    @login_required
    def interview_list(sid):
        done = {x["interview_id"] for x in conn().execute("SELECT interview_id FROM iq_done WHERE user_id=?", (g.user["id"],))}
        return jsonify(items=[{"id": i["id"], "q": i["q"], "a": i["a"], "done": i["id"] in done} for i in conn().execute("SELECT * FROM interviews WHERE skill_id=?", (sid,))])

    @app.get("/api/interview/random")
    @login_required
    def interview_random():
        r = conn().execute("""SELECT i.*, s.name sname FROM interviews i JOIN skills s ON s.id=i.skill_id
                              WHERE i.id NOT IN (SELECT interview_id FROM iq_done WHERE user_id=?) ORDER BY RANDOM() LIMIT 1""", (g.user["id"],)).fetchone()
        return jsonify(item={"id": r["id"], "q": r["q"], "a": r["a"], "skill": r["sname"]} if r else None)

    @app.post("/api/interview/<int:iid>/done")
    @login_required
    def interview_done(iid):
        if body().get("on", True):
            conn().execute("INSERT OR IGNORE INTO iq_done(user_id,interview_id) VALUES(?,?)", (g.user["id"], iid))
        else:
            conn().execute("DELETE FROM iq_done WHERE user_id=? AND interview_id=?", (g.user["id"], iid))
        conn().commit()
        return jsonify(ok=True)

    # ------------------------------------------------------------ practice problems
    def problem_row(p, solved=None, full=False):
        d = {"id": p["id"], "title": p["title"], "difficulty": p["difficulty"], "skill_id": p["skill_id"], "concept_id": p["concept_id"],
             "link": p["link"], "solved": bool(solved and solved["passed"]), "saved": bool(solved)}
        if full:
            d.update(statement=p["statement"], fn=p["fn"], starter=p["starter"], ntests=len(json.loads(p["tests"] or "[]")),
                     code=(solved["code"] if solved else "") or "")
        return d

    def get_problem(pid):
        return conn().execute("SELECT * FROM problems WHERE id=?", (pid,)).fetchone()

    def parse_tests(v):
        if isinstance(v, str):
            v = json.loads(v or "[]")
        if not isinstance(v, list) or any(not (isinstance(t, list) and len(t) == 2 and isinstance(t[0], list)) for t in v):
            raise ValueError("bad")
        return v

    @app.get("/api/problems")
    @login_required
    def problems_list():
        c = conn()
        sv = {r["problem_id"]: r for r in c.execute("SELECT * FROM solved WHERE user_id=?", (g.user["id"],))}
        sql, args, cond = ("SELECT p.*, s.name sname, c.name cname FROM problems p JOIN skills s ON s.id=p.skill_id "
                           "LEFT JOIN concepts c ON c.id=p.concept_id"), [], []
        for k, col in (("skill", "p.skill_id"), ("concept", "p.concept_id")):
            if request.args.get(k, "").isdigit():
                cond.append(col + "=?")
                args.append(int(request.args[k]))
        if cond:
            sql += " WHERE " + " AND ".join(cond)
        out = []
        for p in c.execute(sql + " ORDER BY s.pos, p.pos, p.id", args):
            d = problem_row(p, sv.get(p["id"]))
            d.update(skill=p["sname"], concept=p["cname"])
            out.append(d)
        return jsonify(problems=out, runner=runner.enabled())

    @app.get("/api/problems/<int:pid>")
    @login_required
    def problem_get(pid):
        p = get_problem(pid)
        if not p:
            return jsonify(error="Problem not found"), 404
        sv = conn().execute("SELECT * FROM solved WHERE user_id=? AND problem_id=?", (g.user["id"], pid)).fetchone()
        return jsonify(problem=problem_row(p, sv, True), runner=runner.enabled())

    @app.post("/api/problems/<int:pid>/run")
    @login_required
    def problem_run(pid):
        p = get_problem(pid)
        if not p:
            return jsonify(error="Problem not found"), 404
        if not runner.enabled():
            return jsonify(error="The code runner is switched off on this server. Set ENABLE_CODE_RUNNER=1 to turn it on (local use only)."), 400
        code = str(body().get("code") or "")[:20000]
        res = runner.run_code(code, json.loads(p["tests"] or "[]"), p["fn"] or "solve")
        passed = bool(res.get("results")) and all(x["ok"] for x in res["results"])
        c = conn()
        c.execute("INSERT INTO solved(user_id,problem_id,code,passed) VALUES(?,?,?,?) ON CONFLICT(user_id,problem_id) DO UPDATE SET code=excluded.code, "
                  "passed=MAX(solved.passed, excluded.passed), updated_at=CURRENT_TIMESTAMP", (g.user["id"], pid, code, int(passed)))
        c.commit()
        res["passed"] = passed
        return jsonify(res)

    @app.post("/api/problems/<int:pid>/solved")
    @login_required
    def problem_mark(pid):
        if not get_problem(pid):
            return jsonify(error="Problem not found"), 404
        on = bool(body().get("solved", True))
        c = conn()
        c.execute("INSERT INTO solved(user_id,problem_id,passed) VALUES(?,?,?) ON CONFLICT(user_id,problem_id) DO UPDATE SET passed=excluded.passed, updated_at=CURRENT_TIMESTAMP",
                  (g.user["id"], pid, int(on)))
        c.commit()
        return jsonify(ok=True, solved=on)

    @app.get("/api/problems/<int:pid>/solution")
    @login_required
    def problem_solution(pid):
        p = get_problem(pid)
        if not p:
            return jsonify(error="Problem not found"), 404
        return jsonify(solution=p["solution"])

    @app.post("/api/admin/problems")
    @admin_required
    def problem_add():
        d = body()
        if not clip(d.get("title"), 160) or not str(d.get("skill_id", "")).isdigit():
            return jsonify(error="Title and skill are required"), 400
        try:
            tests = parse_tests(d.get("tests", []))
        except ValueError:
            return jsonify(error="Tests must be JSON like [[[1,2],3]] (a list of [arguments, expected])"), 400
        c = conn()
        cur = c.execute("INSERT INTO problems(skill_id,concept_id,title,difficulty,statement,fn,starter,tests,solution,link,pos) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (int(d["skill_id"]), int(d["concept_id"]) if str(d.get("concept_id") or "").isdigit() else None, clip(d["title"], 160),
                         d.get("difficulty") if d.get("difficulty") in ("Easy", "Medium", "Hard") else "Easy", str(d.get("statement") or "")[:6000],
                         clip(d.get("fn"), 60) or "solve", str(d.get("starter") or "")[:6000], json.dumps(tests), str(d.get("solution") or "")[:8000],
                         clip(d.get("link"), 300), next_pos("problems", "WHERE skill_id=?", (int(d["skill_id"]),))))
        c.commit()
        return jsonify(id=cur.lastrowid)

    @app.get("/api/admin/problems/<int:pid>")
    @admin_required
    def problem_admin_get(pid):
        p = get_problem(pid)
        if not p:
            return jsonify(error="Not found"), 404
        d = dict(p)
        d["tests"] = json.loads(d["tests"] or "[]")
        return jsonify(problem=d)

    @app.put("/api/admin/problems/<int:pid>")
    @admin_required
    def problem_put(pid):
        d = body()
        c = conn()
        if "tests" in d:
            try:
                c.execute("UPDATE problems SET tests=? WHERE id=?", (json.dumps(parse_tests(d["tests"])), pid))
            except ValueError:
                return jsonify(error="Tests must be JSON like [[[1,2],3]] (a list of [arguments, expected])"), 400
        if d.get("difficulty") in ("Easy", "Medium", "Hard"):
            c.execute("UPDATE problems SET difficulty=? WHERE id=?", (d["difficulty"], pid))
        for k, n in (("title", 160), ("statement", 6000), ("fn", 60), ("starter", 6000), ("solution", 8000), ("link", 300)):
            if k in d:
                c.execute(f"UPDATE problems SET {k}=? WHERE id=?", (str(d[k] or "")[:n], pid))
        if str(d.get("concept_id", "")).isdigit() or d.get("concept_id") in (None, ""):
            if "concept_id" in d:
                c.execute("UPDATE problems SET concept_id=? WHERE id=?", (int(d["concept_id"]) if str(d["concept_id"]).isdigit() else None, pid))
        c.commit()
        return jsonify(ok=True)

    @app.delete("/api/admin/problems/<int:pid>")
    @admin_required
    def problem_del(pid):
        conn().execute("DELETE FROM problems WHERE id=?", (pid,))
        conn().commit()
        return jsonify(ok=True)

    # ------------------------------------------------------------ calendar reminders
    @app.get("/api/calendar.ics")
    @login_required
    def calendar():
        c = conn()
        days = build_plan(c, start_for(g.user))
        names = {r["id"]: r["name"] for r in c.execute("SELECT id,name FROM concepts")}
        overrides = {r["day_key"]: dict(r) for r in c.execute("SELECT * FROM day_plan WHERE user_id=?", (g.user["id"],))}
        esc = lambda s: str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
        stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//AI Full-Stack Tracker//EN", "X-WR-CALNAME:AI Full-Stack Study Plan"]
        for d in days:
            title = "Mini-project + DSA test" if d["proj"] else ("Revision / buffer day" if d["buffer"] else names.get(d["cid"], "Study"))
            st = day_settings(g.user["defaults"], overrides.get(d["key"]))
            h, m = (int(x) for x in st["start"].split(":"))
            dt = datetime.strptime(d["date"], "%Y-%m-%d")
            s, e = dt.replace(hour=h, minute=m), dt.replace(hour=h, minute=m) + timedelta(minutes=max(15, total_minutes(st)))
            lines += ["BEGIN:VEVENT", f"UID:aift-{g.user['id']}-{d['key']}@tracker.local", f"DTSTAMP:{stamp}", f"DTSTART:{s:%Y%m%dT%H%M%S}", f"DTEND:{e:%Y%m%dT%H%M%S}",
                      "SUMMARY:" + esc("Study: " + title), "DESCRIPTION:" + esc(f"Day {d['i'] + 1} of {len(days)}. {hm(total_minutes(st))} today: " + ", ".join(f"{x['label']} {x['from']}-{x['to']}" for x in timeline(st))),
                      "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Study time", "TRIGGER:-PT10M", "END:VALARM", "END:VEVENT"]
        lines.append("END:VCALENDAR")
        return Response("\r\n".join(lines) + "\r\n", mimetype="text/calendar", headers={"Content-Disposition": "attachment; filename=study-plan.ics"})

    # ------------------------------------------------------------ AI tutor
    @app.get("/api/chat")
    @login_required
    def chat_history():
        rows = conn().execute("SELECT role,content,created_at FROM chat WHERE user_id=? ORDER BY id DESC LIMIT 50", (g.user["id"],)).fetchall()
        return jsonify(messages=[dict(r) for r in rows][::-1], mode=agent.llm_config(conn())["mode"])

    @app.post("/api/chat")
    @login_required
    def chat_send():
        d = body()
        msg = clip(d.get("message"), 2000)
        if not msg:
            return jsonify(error="Type a question first"), 400
        cid = d.get("concept_id")
        res = agent.ask(conn(), g.user, msg, int(cid) if str(cid).isdigit() else None)
        conn().execute("INSERT INTO chat(user_id,role,content) VALUES(?,?,?)", (g.user["id"], "user", msg))
        conn().execute("INSERT INTO chat(user_id,role,content) VALUES(?,?,?)", (g.user["id"], "assistant", res["reply"]))
        conn().commit()
        return jsonify(res)

    @app.delete("/api/chat")
    @login_required
    def chat_clear():
        conn().execute("DELETE FROM chat WHERE user_id=?", (g.user["id"],))
        conn().commit()
        return jsonify(ok=True)

    # ------------------------------------------------------------ admin: overview + users
    def student_stats(c, u, plan_keys, phase_of_key):
        prog = {r["day_key"]: (r["mask"], r["updated_at"]) for r in c.execute("SELECT day_key,mask,updated_at FROM progress WHERE user_id=?", (u["id"],))}
        done = sum(1 for k in plan_keys if k in prog and (prog[k][0] & 3) == 3)
        last = max((v[1] for v in prog.values()), default=None)
        quiz = c.execute("SELECT COUNT(*) n, AVG(best) a FROM quiz WHERE user_id=? AND skill_id>0", (u["id"],)).fetchone()
        return {"id": u["id"], "username": u["username"], "name": u["name"], "role": u["role"], "done": done, "total": len(plan_keys),
                "percent": round(done * 100 / max(1, len(plan_keys))), "last_active": last, "quizzes": quiz["n"], "quiz_avg": round(quiz["a"]) if quiz["a"] is not None else None,
                "created_at": u["created_at"]}

    @app.get("/api/admin/overview")
    @admin_required
    def admin_overview():
        c = conn()
        plan_days = build_plan(c, parse_date(dbm.get_setting(c, "start_date", "2026-11-21")))
        keys = [d["key"] for d in plan_days]
        students = [student_stats(c, dict(u), keys, None) for u in c.execute("SELECT * FROM users WHERE role='student' ORDER BY name")]
        counts = {t: c.execute(f"SELECT COUNT(*) n FROM {t}").fetchone()["n"] for t in ("phases", "skills", "concepts", "questions", "interviews")}
        counts["videos"] = c.execute("SELECT COUNT(*) n FROM videos").fetchone()["n"]
        counts["default_videos"] = c.execute("SELECT COUNT(*) n FROM videos WHERE user_id IS NULL").fetchone()["n"]
        cutoff = (datetime.utcnow() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S")
        active = sum(1 for s in students if s["last_active"] and s["last_active"] >= cutoff)
        avg = round(sum(s["percent"] for s in students) / len(students)) if students else 0
        return jsonify(students=students, counts=counts, active_week=active, average_percent=avg, total_days=len(keys))

    @app.get("/api/admin/users/<int:uid>")
    @admin_required
    def admin_user(uid):
        c = conn()
        u = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not u:
            return jsonify(error="User not found"), 404
        days = build_plan(c, parse_date(u["start_date"] or dbm.get_setting(c, "start_date", "2026-11-21")))
        prog = {r["day_key"]: r["mask"] for r in c.execute("SELECT day_key,mask FROM progress WHERE user_id=?", (uid,))}
        per = {}
        for d in days:
            a = per.setdefault(d["phase"], [0, 0])
            a[1] += 1
            a[0] += (prog.get(d["key"], 0) & 3) == 3
        phases = [{"id": p["id"], "name": p["name"], "done": per.get(p["id"], [0, 0])[0], "total": per.get(p["id"], [0, 0])[1]} for p in c.execute("SELECT id,name FROM phases WHERE kind='main' ORDER BY pos")]
        quiz = [dict(r) for r in c.execute("SELECT s.name, q.best, q.last, q.n FROM quiz q JOIN skills s ON s.id=q.skill_id WHERE q.user_id=? ORDER BY s.name", (uid,))]
        own_vids = [dict(r) for r in c.execute("SELECT v.url, v.title, c.name concept FROM videos v JOIN concepts c ON c.id=v.concept_id WHERE v.user_id=? ORDER BY v.updated_at DESC LIMIT 30", (uid,))]
        return jsonify(user=public_user(dict(u)), phases=phases, quiz=quiz, videos=own_vids)

    @app.post("/api/admin/users")
    @admin_required
    def admin_create_user():
        d = body()
        username, name, pw = clip(d.get("username"), 40).lower(), clip(d.get("name"), 80), str(d.get("password", ""))
        role = "admin" if d.get("role") == "admin" else "student"
        if not re.fullmatch(r"[a-z0-9_.-]{3,40}", username) or len(pw) < 6:
            return jsonify(error="Username needs 3 to 40 letters or digits and the password at least 6 characters"), 400
        if conn().execute("SELECT 1 FROM users WHERE lower(username)=?", (username,)).fetchone():
            return jsonify(error="That username is taken"), 409
        conn().execute("INSERT INTO users(username,name,password_hash,role) VALUES(?,?,?,?)", (username, name or username, generate_password_hash(pw), role))
        conn().commit()
        return jsonify(ok=True)

    @app.put("/api/admin/users/<int:uid>")
    @admin_required
    def admin_update_user(uid):
        d = body()
        c = conn()
        if not c.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone():
            return jsonify(error="User not found"), 404
        if d.get("password"):
            if len(str(d["password"])) < 6:
                return jsonify(error="Password must be at least 6 characters"), 400
            c.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(str(d["password"])), uid))
        if d.get("name"):
            c.execute("UPDATE users SET name=? WHERE id=?", (clip(d["name"], 80), uid))
        if d.get("role") in ("admin", "student") and uid != g.user["id"]:
            c.execute("UPDATE users SET role=? WHERE id=?", (d["role"], uid))
        if "start_date" in d:
            sd = clip(d["start_date"], 10)
            c.execute("UPDATE users SET start_date=? WHERE id=?", (sd or None, uid))
        c.commit()
        return jsonify(ok=True)

    @app.delete("/api/admin/users/<int:uid>")
    @admin_required
    def admin_delete_user(uid):
        if uid == g.user["id"]:
            return jsonify(error="You cannot delete your own account"), 400
        conn().execute("DELETE FROM users WHERE id=?", (uid,))
        conn().commit()
        return jsonify(ok=True)

    # ------------------------------------------------------------ admin: content CRUD
    def apply_update(table, rid, d, fields):
        sets, vals = [], []
        for col, (key, kind, n) in fields.items():
            if key in d:
                v = d[key]
                if kind == "int":
                    try:
                        v = int(v)
                    except (TypeError, ValueError):
                        continue
                    v = max(0, min(v, 1000))
                else:
                    v = clip(v, n)
                sets.append(f"{col}=?")
                vals.append(v)
        if sets:
            conn().execute(f"UPDATE {table} SET {','.join(sets)} WHERE id=?", (*vals, rid))
            conn().commit()

    def next_pos(table, where="", args=()):
        r = conn().execute(f"SELECT COALESCE(MAX(pos),-1)+1 n FROM {table} {where}", args).fetchone()
        return r["n"]

    PHASE_F = {"name": ("name", "s", 120), "outcome": ("outcome", "s", 200), "project": ("project", "s", 600), "goal": ("goal", "s", 400), "pos": ("pos", "int", 0)}
    SKILL_F = {"name": ("name", "s", 120), "primary_l": ("primary", "s", 80), "backup_l": ("backup", "s", 80), "extra_l": ("extra", "s", 120), "docs": ("docs", "s", 300), "pos": ("pos", "int", 0)}
    CONCEPT_F = {"name": ("name", "s", 200), "days": ("days", "int", 0), "topics": ("topics", "s", 800), "lesson": ("lesson", "s", 30000), "pos": ("pos", "int", 0)}

    @app.post("/api/admin/phases")
    @admin_required
    def phase_add():
        name = clip(body().get("name"), 120)
        if not name:
            return jsonify(error="Give the phase a name"), 400
        cur = conn().execute("INSERT INTO phases(kind,name,pos) VALUES('main',?,?)", (name, next_pos("phases", "WHERE kind='main'")))
        conn().commit()
        return jsonify(id=cur.lastrowid)

    @app.put("/api/admin/phases/<int:rid>")
    @admin_required
    def phase_put(rid):
        apply_update("phases", rid, body(), PHASE_F)
        return jsonify(ok=True)

    @app.delete("/api/admin/phases/<int:rid>")
    @admin_required
    def phase_del(rid):
        conn().execute("DELETE FROM phases WHERE id=?", (rid,))
        conn().commit()
        return jsonify(ok=True)

    @app.post("/api/admin/skills")
    @admin_required
    def skill_add():
        d = body()
        name = clip(d.get("name"), 120)
        pid = d.get("phase_id")
        if not name or not conn().execute("SELECT 1 FROM phases WHERE id=?", (pid,)).fetchone():
            return jsonify(error="Name and a valid phase are required"), 400
        cur = conn().execute("INSERT INTO skills(phase_id,name,primary_l,backup_l,pos) VALUES(?,?,?,?,?)",
                             (pid, name, clip(d.get("primary"), 80), clip(d.get("backup"), 80), next_pos("skills", "WHERE phase_id=?", (pid,))))
        conn().commit()
        return jsonify(id=cur.lastrowid)

    @app.put("/api/admin/skills/<int:rid>")
    @admin_required
    def skill_put(rid):
        apply_update("skills", rid, body(), SKILL_F)
        return jsonify(ok=True)

    @app.delete("/api/admin/skills/<int:rid>")
    @admin_required
    def skill_del(rid):
        conn().execute("DELETE FROM skills WHERE id=?", (rid,))
        conn().commit()
        return jsonify(ok=True)

    @app.post("/api/admin/concepts")
    @admin_required
    def concept_add():
        d = body()
        name = clip(d.get("name"), 200)
        sid = d.get("skill_id")
        s = conn().execute("SELECT s.name sname, s.slug, p.name pname, p.kind, p.project FROM skills s JOIN phases p ON p.id=s.phase_id WHERE s.id=?", (sid,)).fetchone()
        if not name or not s:
            return jsonify(error="Name and a valid skill are required"), 400
        topics = clip(d.get("topics"), 800)
        lesson = clip(d.get("lesson"), 30000) or dbm.compose_lesson(name, topics, s["sname"], s["pname"], s["kind"], s["slug"] or "", s["project"])
        cur = conn().execute("INSERT INTO concepts(skill_id,name,days,topics,lesson,pos) VALUES(?,?,?,?,?,?)",
                             (sid, name, max(1, int(d.get("days") or 1)), topics, lesson, next_pos("concepts", "WHERE skill_id=?", (sid,))))
        conn().commit()
        return jsonify(id=cur.lastrowid)

    @app.get("/api/admin/concepts/<int:rid>")
    @admin_required
    def concept_get(rid):
        r = conn().execute("SELECT * FROM concepts WHERE id=?", (rid,)).fetchone()
        return (jsonify(concept=dict(r))) if r else (jsonify(error="Not found"), 404)

    @app.put("/api/admin/concepts/<int:rid>")
    @admin_required
    def concept_put(rid):
        d = body()
        if "days" in d:
            d["days"] = max(1, int(d["days"] or 1))
        apply_update("concepts", rid, d, CONCEPT_F)
        return jsonify(ok=True)

    @app.delete("/api/admin/concepts/<int:rid>")
    @admin_required
    def concept_del(rid):
        conn().execute("DELETE FROM concepts WHERE id=?", (rid,))
        conn().commit()
        return jsonify(ok=True)

    @app.post("/api/admin/reorder")
    @admin_required
    def reorder():
        d = body()
        table = {"phases": "phases", "skills": "skills", "concepts": "concepts"}.get(d.get("table"))
        ids = d.get("ids")
        if not table or not isinstance(ids, list):
            return jsonify(error="Bad request"), 400
        for pos, rid in enumerate(ids):
            conn().execute(f"UPDATE {table} SET pos=? WHERE id=?", (pos, int(rid)))
        conn().commit()
        return jsonify(ok=True)

    @app.get("/api/admin/skills/<int:sid>/items")
    @admin_required
    def skill_items(sid):
        c = conn()
        return jsonify(questions=[dict(r) for r in c.execute("SELECT * FROM questions WHERE skill_id=? ORDER BY id", (sid,))],
                       interviews=[dict(r) for r in c.execute("SELECT * FROM interviews WHERE skill_id=? ORDER BY id", (sid,))])

    @app.post("/api/admin/questions")
    @admin_required
    def question_add():
        d = body()
        wrong = (list(d.get("wrong") or []) + ["", "", ""])[:3]
        if not clip(d.get("q"), 400) or not clip(d.get("correct"), 300) or not clip(wrong[0], 300):
            return jsonify(error="A question needs text, the correct answer and at least one wrong option"), 400
        cur = conn().execute("INSERT INTO questions(skill_id,q,correct,w1,w2,w3) VALUES(?,?,?,?,?,?)",
                             (d.get("skill_id"), clip(d["q"], 400), clip(d["correct"], 300), *[clip(w, 300) for w in wrong]))
        conn().commit()
        return jsonify(id=cur.lastrowid)

    @app.put("/api/admin/questions/<int:rid>")
    @admin_required
    def question_put(rid):
        d = body()
        wrong = (list(d.get("wrong") or []) + ["", "", ""])[:3]
        conn().execute("UPDATE questions SET q=?,correct=?,w1=?,w2=?,w3=? WHERE id=?", (clip(d.get("q"), 400), clip(d.get("correct"), 300), *[clip(w, 300) for w in wrong], rid))
        conn().commit()
        return jsonify(ok=True)

    @app.delete("/api/admin/questions/<int:rid>")
    @admin_required
    def question_del(rid):
        conn().execute("DELETE FROM questions WHERE id=?", (rid,))
        conn().commit()
        return jsonify(ok=True)

    @app.post("/api/admin/interviews")
    @admin_required
    def interview_add():
        d = body()
        if not clip(d.get("q"), 400) or not clip(d.get("a"), 3000):
            return jsonify(error="A question and an answer are required"), 400
        cur = conn().execute("INSERT INTO interviews(skill_id,q,a) VALUES(?,?,?)", (d.get("skill_id"), clip(d["q"], 400), clip(d["a"], 3000)))
        conn().commit()
        return jsonify(id=cur.lastrowid)

    @app.put("/api/admin/interviews/<int:rid>")
    @admin_required
    def interview_put(rid):
        d = body()
        conn().execute("UPDATE interviews SET q=?, a=? WHERE id=?", (clip(d.get("q"), 400), clip(d.get("a"), 3000), rid))
        conn().commit()
        return jsonify(ok=True)

    @app.delete("/api/admin/interviews/<int:rid>")
    @admin_required
    def interview_del(rid):
        conn().execute("DELETE FROM interviews WHERE id=?", (rid,))
        conn().commit()
        return jsonify(ok=True)

    # ------------------------------------------------------------ admin: settings, announcements, export
    @app.get("/api/admin/settings")
    @admin_required
    def settings_get():
        c = conn()
        cfg = agent.llm_config(c)
        return jsonify(start_date=dbm.get_setting(c, "start_date"), allow_signup=dbm.get_setting(c, "allow_signup", "1") == "1",
                       llm_provider=dbm.get_setting(c, "llm_provider", "auto"), llm_model=dbm.get_setting(c, "llm_model"), llm_base=dbm.get_setting(c, "llm_base"),
                       llm_key_set=bool(dbm.get_setting(c, "llm_key")), env_key=bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY") or os.environ.get("OPENROUTER_API_KEY")),
                       active_mode=cfg["mode"], active_model=cfg.get("model", ""), runner=runner.enabled(),
                       ntfy_server=dbm.get_setting(c, "ntfy_server", "https://ntfy.sh"), telegram_api=dbm.get_setting(c, "telegram_api", ""),
                       telegram_token_set=bool(dbm.get_setting(c, "telegram_token")), smtp_host=dbm.get_setting(c, "smtp_host"), smtp_port=dbm.get_setting(c, "smtp_port", "587"),
                       smtp_user=dbm.get_setting(c, "smtp_user"), smtp_from=dbm.get_setting(c, "smtp_from"), smtp_pass_set=bool(dbm.get_setting(c, "smtp_pass")))

    @app.put("/api/admin/settings")
    @admin_required
    def settings_put():
        d = body()
        c = conn()
        if "start_date" in d:
            try:
                parse_date(clip(d["start_date"], 10))
            except Exception:
                return jsonify(error="Start date must look like 2026-11-21"), 400
            dbm.set_setting(c, "start_date", clip(d["start_date"], 10))
        if "allow_signup" in d:
            dbm.set_setting(c, "allow_signup", "1" if d["allow_signup"] else "0")
        for k in ("llm_provider", "llm_model", "llm_base"):
            if k in d:
                dbm.set_setting(c, k, clip(d[k], 200))
        for k in ("ntfy_server", "telegram_api", "smtp_host", "smtp_port", "smtp_user", "smtp_from"):
            if k in d:
                dbm.set_setting(c, k, clip(d[k], 200))
        for k in ("telegram_token", "smtp_pass"):
            if d.get(k):
                dbm.set_setting(c, k, clip(d[k], 300))
        if d.get("llm_key"):
            dbm.set_setting(c, "llm_key", clip(d["llm_key"], 300))
        if d.get("clear_llm_key"):
            dbm.set_setting(c, "llm_key", "")
        c.commit()
        return jsonify(ok=True)

    @app.post("/api/admin/ai-test")
    @admin_required
    def ai_test():
        res = agent.ask(conn(), g.user, "Reply with the single word OK, then tell me which tools you can use.")
        return jsonify(res)

    @app.post("/api/admin/announce")
    @admin_required
    def announce():
        t = clip(body().get("text"), 500)
        if not t:
            return jsonify(error="Write the announcement"), 400
        conn().execute("INSERT INTO announcements(text,author) VALUES(?,?)", (t, g.user["name"]))
        conn().commit()
        return jsonify(ok=True)

    @app.delete("/api/admin/announce/<int:rid>")
    @admin_required
    def announce_del(rid):
        conn().execute("DELETE FROM announcements WHERE id=?", (rid,))
        conn().commit()
        return jsonify(ok=True)

    @app.get("/api/admin/export")
    @admin_required
    def export():
        c = conn()
        out = {"exported": datetime.utcnow().isoformat() + "Z", "phases": []}
        for p in c.execute("SELECT * FROM phases ORDER BY kind, pos, id"):
            ph = dict(p)
            ph["skills"] = []
            for s in c.execute("SELECT * FROM skills WHERE phase_id=? ORDER BY pos,id", (p["id"],)):
                sk = dict(s)
                sk["concepts"] = [dict(x) for x in c.execute("SELECT * FROM concepts WHERE skill_id=? ORDER BY pos,id", (s["id"],))]
                for cc in sk["concepts"]:
                    cc["default_videos"] = [dict(v) for v in c.execute("SELECT url,title FROM videos WHERE concept_id=? AND user_id IS NULL", (cc["id"],))]
                sk["questions"] = [dict(x) for x in c.execute("SELECT * FROM questions WHERE skill_id=?", (s["id"],))]
                sk["interviews"] = [dict(x) for x in c.execute("SELECT * FROM interviews WHERE skill_id=?", (s["id"],))]
                ph["skills"].append(sk)
            out["phases"].append(ph)
        return Response(json.dumps(out, indent=1), mimetype="application/json", headers={"Content-Disposition": "attachment; filename=course-content.json"})

    if not app.config.get("TESTING"):
        reminders.start_scheduler()
    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "5000")), debug=os.environ.get("DEBUG") == "1")
