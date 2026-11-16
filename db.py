"""Database layer: schema, seeding from seed/seed.json, and small helpers (SQLite, standard library only)."""
import json
import os
import re
import sqlite3
from pathlib import Path

from werkzeug.security import generate_password_hash

BASE = Path(__file__).parent
DB_PATH = Path(os.environ.get("TRACKER_DB", BASE / "instance" / "tracker.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, name TEXT NOT NULL, password_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'student', start_date TEXT, reminder_time TEXT DEFAULT '07:00',
  prefs TEXT DEFAULT '{}', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  defaults TEXT DEFAULT '{}', ntfy_topic TEXT DEFAULT '', telegram_chat TEXT DEFAULT '', email TEXT DEFAULT '',
  reminders_on INTEGER DEFAULT 1, nudge_time TEXT DEFAULT '20:00', last_reminded TEXT DEFAULT '', last_nudged TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS day_plan(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, day_key TEXT NOT NULL, start TEXT,
  v INTEGER, c INTEGER, d INTEGER, r INTEGER, PRIMARY KEY(user_id, day_key));
CREATE TABLE IF NOT EXISTS problems(
  id INTEGER PRIMARY KEY, skill_id INTEGER NOT NULL REFERENCES skills(id) ON DELETE CASCADE, concept_id INTEGER REFERENCES concepts(id) ON DELETE SET NULL,
  title TEXT NOT NULL, difficulty TEXT DEFAULT 'Easy', statement TEXT DEFAULT '', fn TEXT DEFAULT 'solve', starter TEXT DEFAULT '',
  tests TEXT DEFAULT '[]', solution TEXT DEFAULT '', link TEXT DEFAULT '', pos INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS solved(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, problem_id INTEGER NOT NULL REFERENCES problems(id) ON DELETE CASCADE,
  code TEXT DEFAULT '', passed INTEGER DEFAULT 0, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(user_id, problem_id));
CREATE TABLE IF NOT EXISTS phases(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL DEFAULT 'main', slug TEXT, name TEXT NOT NULL, pos INTEGER NOT NULL DEFAULT 0,
  outcome TEXT DEFAULT '', project TEXT DEFAULT '', goal TEXT DEFAULT '', res TEXT DEFAULT '[]');
CREATE TABLE IF NOT EXISTS skills(
  id INTEGER PRIMARY KEY, phase_id INTEGER NOT NULL REFERENCES phases(id) ON DELETE CASCADE, slug TEXT, name TEXT NOT NULL,
  primary_l TEXT DEFAULT '', backup_l TEXT DEFAULT '', extra_l TEXT DEFAULT '', docs TEXT DEFAULT '', pos INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS concepts(
  id INTEGER PRIMARY KEY, skill_id INTEGER NOT NULL REFERENCES skills(id) ON DELETE CASCADE, name TEXT NOT NULL,
  days INTEGER NOT NULL DEFAULT 1, topics TEXT DEFAULT '', lesson TEXT DEFAULT '', pos INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS questions(
  id INTEGER PRIMARY KEY, skill_id INTEGER NOT NULL REFERENCES skills(id) ON DELETE CASCADE, q TEXT NOT NULL,
  correct TEXT NOT NULL, w1 TEXT DEFAULT '', w2 TEXT DEFAULT '', w3 TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS interviews(
  id INTEGER PRIMARY KEY, skill_id INTEGER NOT NULL REFERENCES skills(id) ON DELETE CASCADE, q TEXT NOT NULL, a TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS videos(
  id INTEGER PRIMARY KEY, concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
  user_id INTEGER REFERENCES users(id) ON DELETE CASCADE, url TEXT NOT NULL, title TEXT DEFAULT '',
  updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS progress(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, day_key TEXT NOT NULL, mask INTEGER NOT NULL,
  updated_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(user_id, day_key));
CREATE TABLE IF NOT EXISTS quiz(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, skill_id INTEGER NOT NULL, best INTEGER, last INTEGER,
  n INTEGER DEFAULT 0, updated_at TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(user_id, skill_id));
CREATE TABLE IF NOT EXISTS iq_done(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, interview_id INTEGER NOT NULL, PRIMARY KEY(user_id, interview_id));
CREATE TABLE IF NOT EXISTS notes(
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, concept_id INTEGER NOT NULL, text TEXT DEFAULT '',
  PRIMARY KEY(user_id, concept_id));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, json TEXT);
CREATE TABLE IF NOT EXISTS announcements(
  id INTEGER PRIMARY KEY, text TEXT NOT NULL, author TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS chat(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, role TEXT NOT NULL,
  content TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
"""


def connect(path=None):
    conn = sqlite3.connect(str(path or DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def get_setting(conn, key, default=""):
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(conn, key, value):
    conn.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def split_topics(topics):
    topics = (topics or "").strip()
    if not topics:
        return []
    parts = topics.split(";") if ";" in topics else topics.split(",")
    return [p.strip() for p in parts if p.strip()]


def compose_lesson(name, topics, skill_name, phase_name, kind="main", skill_slug="", project=""):
    """Build the starting lesson text (Markdown) from the roadmap data. Admins can edit it in the site."""
    items = split_topics(topics)
    if skill_slug.endswith("pj"):
        return (f"## Project brief\n{project or name}\n\n## Milestones\n"
                "1. Plan: write the features, data model and screens on one page.\n"
                "2. Build the core path end to end before adding extras.\n"
                "3. Test it and fix the bugs you find.\n"
                "4. Write a README with screenshots and run instructions, then push to GitHub.\n"
                "5. Explain the code aloud without notes.\n\n"
                "## Be ready to answer\n- Why did you choose this design?\n- What was the hardest bug?\n- How would you scale it?\n")
    if kind == "placement":
        return (f"## This week: {name}\nPlacement practice runs 60 minutes every study day alongside your main concept.\n\n"
                "## Weekly pattern\n1. Day 1: watch the topic lesson and write the pattern in your own words.\n"
                "2. Days 2 to 5: solve 3 problems a day (easy to medium) and write the time and space complexity.\n"
                "3. Day 6: take the weekly DSA test and note the mistakes.\n\n"
                "## Targets\n- About 15 quality problems this week (250 in total by the end of the roadmap).\n"
                "- Explain each solution aloud before moving on.\n")
    lines = [f"## What you will learn"]
    lines += [f"- {t}" for t in items] or [f"- {name}"]
    lines += ["", "## How to study this concept",
              "1. Video (90 min): watch the lecture linked above. Pause after each idea and write the code yourself.",
              "2. Hands-on coding (90 min): rebuild everything without the video, then solve 3 to 5 exercises.",
              "3. DSA (60 min) and revision (30 min): push your work to GitHub and explain it aloud in simple English.",
              "", "## Practice"]
    lines += [f"- Write a short example of **{t}** and explain what each line does." for t in items[:6]]
    lines += [f"- Build one small feature that combines these ideas in {skill_name}.", "",
              "## Where it fits", f"{phase_name} > {skill_name} > {name}. Check the flow panel above to see what comes before and after."]
    return "\n".join(lines)


def seed_content(conn, seed_path=None):
    if conn.execute("SELECT COUNT(*) c FROM phases").fetchone()["c"]:
        return False
    data = json.loads(Path(seed_path or BASE / "seed" / "seed.json").read_text(encoding="utf-8"))

    def add_skill(phase_id, pos, s, kind, phase_name, project):
        cur = conn.execute("INSERT INTO skills(phase_id,slug,name,primary_l,backup_l,extra_l,docs,pos) VALUES(?,?,?,?,?,?,?,?)",
                           (phase_id, s["slug"], s["name"], s["primary"], s["backup"], s["extra"], s["docs"], pos))
        sid = cur.lastrowid
        for ci, c in enumerate(s["concepts"]):
            if isinstance(c, str):
                c = {"name": c, "days": 1, "topics": ""}
            lesson = compose_lesson(c["name"], c["topics"], s["name"], phase_name, kind, s["slug"], project)
            conn.execute("INSERT INTO concepts(skill_id,name,days,topics,lesson,pos) VALUES(?,?,?,?,?,?)",
                         (sid, c["name"], c["days"], c["topics"], lesson, ci))
        for q in s["mcq"]:
            w = (q["wrong"] + ["", "", ""])[:3]
            conn.execute("INSERT INTO questions(skill_id,q,correct,w1,w2,w3) VALUES(?,?,?,?,?,?)", (sid, q["q"], q["correct"], *w))
        for i in s["iv"]:
            conn.execute("INSERT INTO interviews(skill_id,q,a) VALUES(?,?,?)", (sid, i["q"], i["a"]))

    for pi, p in enumerate(data["phases"]):
        cur = conn.execute("INSERT INTO phases(kind,slug,name,pos,outcome,project,goal,res) VALUES('main',?,?,?,?,?,?,?)",
                           (p["slug"], p["name"], pi, p["outcome"], p["project"], p["goal"], json.dumps(p["res"])))
        for si, s in enumerate(p["skills"]):
            add_skill(cur.lastrowid, si, s, "main", p["name"], p["project"])
    cur = conn.execute("INSERT INTO phases(kind,slug,name,pos,outcome,project,goal,res) VALUES('placement','placement',?,?,?,?,?,?)",
                       ("Placement preparation (parallel, 60 min daily)", 100, "Interview-ready for product companies",
                        "Solve 250 quality LeetCode problems and finish mock interviews.", "", "[]"))
    for si, s in enumerate(data["placement"]["skills"]):
        add_skill(cur.lastrowid, si, s, "placement", "Placement preparation", "")
    for k, v in data["kv"].items():
        conn.execute("INSERT OR REPLACE INTO kv(key,json) VALUES(?,?)", (k, json.dumps(v)))
    conn.commit()
    return True


def seed_problems(conn, path=None):
    if conn.execute("SELECT COUNT(*) c FROM problems").fetchone()["c"]:
        return
    p = Path(path or BASE / "seed" / "problems.json")
    if not p.exists():
        return
    for i, pr in enumerate(json.loads(p.read_text(encoding="utf-8"))):
        sk = conn.execute("SELECT id FROM skills WHERE slug=?", (pr["skill"],)).fetchone()
        if not sk:
            continue
        cid = None
        if pr.get("concept"):
            c = conn.execute("SELECT id FROM concepts WHERE skill_id=? AND name LIKE ? ORDER BY pos LIMIT 1", (sk["id"], "%" + pr["concept"] + "%")).fetchone()
            cid = c["id"] if c else None
        conn.execute("INSERT INTO problems(skill_id,concept_id,title,difficulty,statement,fn,starter,tests,solution,link,pos) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                     (sk["id"], cid, pr["title"], pr["difficulty"], pr["statement"], pr.get("fn", "solve"), pr["starter"], json.dumps(pr["tests"]),
                      pr["solution"], pr.get("link", ""), i))
    conn.commit()


def seed_users(conn):
    if conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]:
        return
    admin_user = os.environ.get("ADMIN_USERNAME", "admin")
    admin_pw = os.environ.get("ADMIN_PASSWORD", "admin123")
    conn.execute("INSERT INTO users(username,name,password_hash,role) VALUES(?,?,?,'admin')",
                 (admin_user, "Administrator", generate_password_hash(admin_pw)))
    if os.environ.get("SEED_DEMO", "1") != "0":
        conn.execute("INSERT INTO users(username,name,password_hash,role) VALUES('student','Demo Student',?,'student')",
                     (generate_password_hash("student123"),))
    conn.commit()


def init_db(path=None):
    p = Path(path or DB_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(p)
    conn.executescript(SCHEMA)
    if not conn.execute("SELECT 1 FROM settings WHERE key='start_date'").fetchone():
        set_setting(conn, "start_date", "2026-11-21")
        set_setting(conn, "allow_signup", "1")
    seed_content(conn)
    seed_problems(conn)
    seed_users(conn)
    conn.commit()
    conn.close()
