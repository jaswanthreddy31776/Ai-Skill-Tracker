"""AI tutor agent.

Two modes:
  * LLM mode: an agent loop with tools (search the course, read a concept, check progress, see the plan, get practice
    questions). Works with the Anthropic Messages API or any OpenAI-compatible chat API (OpenAI, Groq, Ollama...).
  * Offline mode: no key needed. A retrieval tutor answers from the course content stored in the database.
Configuration comes from the admin Settings page, or from environment variables (ANTHROPIC_API_KEY, OPENAI_API_KEY,
OPENAI_BASE_URL, LLM_MODEL, LLM_PROVIDER).
"""
import json
import os
import random
import re
import urllib.error
import urllib.request
from datetime import date

import db as dbm
from schedule import build_plan, parse_date

MAX_STEPS = 5

TOOLS = [
    {"name": "search_content", "description": "Search the course (concepts, lessons, interview answers) for a topic. Use before explaining anything specific.",
     "schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "get_concept", "description": "Read one concept: topics, lesson text, where it sits in the skill and phase.",
     "schema": {"type": "object", "properties": {"concept_id": {"type": "integer"}}, "required": ["concept_id"]}},
    {"name": "get_my_progress", "description": "The student's overall progress, per-phase progress, streak, study days behind and quiz scores.",
     "schema": {"type": "object", "properties": {}}},
    {"name": "get_plan", "description": "Today's concept and the next days of the study plan.",
     "schema": {"type": "object", "properties": {"days_ahead": {"type": "integer"}}}},
    {"name": "get_practice_questions", "description": "Get practice questions with model answers for a skill (by name or id) to quiz the student.",
     "schema": {"type": "object", "properties": {"skill": {"type": "string"}, "count": {"type": "integer"}}, "required": ["skill"]}},
]


# ---------------------------------------------------------------- configuration
OPENROUTER_BASE = "https://openrouter.ai/api/v1"
OPENROUTER_FALLBACKS = ["openai/gpt-4o-mini", "google/gemini-2.0-flash-001", "meta-llama/llama-3.3-70b-instruct"]


def llm_config(conn):
    """Decide which AI to use. Settings page wins over environment (.env). Supports Anthropic, OpenAI, OpenRouter and any OpenAI-compatible server."""
    provider = (dbm.get_setting(conn, "llm_provider") or os.environ.get("LLM_PROVIDER", "auto")).lower()
    key = dbm.get_setting(conn, "llm_key") or ""
    model = dbm.get_setting(conn, "llm_model") or os.environ.get("LLM_MODEL", "")
    base = dbm.get_setting(conn, "llm_base") or ""
    a_key, o_key, r_key = os.environ.get("ANTHROPIC_API_KEY", ""), os.environ.get("OPENAI_API_KEY", ""), os.environ.get("OPENROUTER_API_KEY", "")
    if provider == "offline":
        return {"mode": "offline"}
    if provider == "auto":
        if key:
            provider = "anthropic" if key.startswith("sk-ant") else "openrouter" if key.startswith("sk-or-") else "openai"
        elif r_key:
            provider, key = "openrouter", r_key
        elif a_key:
            provider, key = "anthropic", a_key
        elif o_key:
            provider, key = "openai", o_key
        else:
            return {"mode": "offline"}
    elif not key:
        key = {"anthropic": a_key, "openrouter": r_key or o_key}.get(provider, o_key)
    if provider == "openai" and not key and (base or os.environ.get("OPENAI_BASE_URL")):
        key = "none"  # local servers such as Ollama accept any key
    if not key:
        return {"mode": "offline"}
    if provider == "anthropic":
        return {"mode": "llm", "provider": "anthropic", "key": key, "model": model or "claude-sonnet-5-5",
                "base": (base or os.environ.get("ANTHROPIC_BASE_URL") or "https://api.anthropic.com").rstrip("/")}
    if provider == "openrouter":
        return {"mode": "llm", "provider": "openai", "router": True, "key": key, "model": model or "openai/gpt-4o-mini",
                "base": (base or os.environ.get("OPENROUTER_BASE_URL") or OPENROUTER_BASE).rstrip("/")}
    return {"mode": "llm", "provider": "openai", "key": key, "model": model or "gpt-4o-mini",
            "base": (base or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")}


# ---------------------------------------------------------------- data helpers (shared by tools and offline tutor)
def _words(text):
    return [w for w in re.findall(r"[a-z0-9+#.]+", (text or "").lower()) if len(w) > 1]


STOP = set("the is are of to a an and or in on for with what how why do does can i me my you it this that be explain tell about give show".split())


def search_content(conn, query, limit=5):
    terms = [w for w in _words(query) if w not in STOP]
    if not terms:
        return []
    rows = conn.execute("""SELECT c.id,c.name,c.topics,c.lesson,s.id sid,s.name skill,p.name phase FROM concepts c
                           JOIN skills s ON s.id=c.skill_id JOIN phases p ON p.id=s.phase_id""").fetchall()
    scored = []
    for r in rows:
        name, topics, skill, lesson = r["name"].lower(), (r["topics"] or "").lower(), r["skill"].lower(), (r["lesson"] or "").lower()
        score = sum(5 * (t in name) + 3 * (t in topics) + 2 * (t in skill) + (t in lesson) for t in terms)
        if score:
            scored.append((score, r))
    scored.sort(key=lambda x: -x[0])
    out = [{"type": "concept", "concept_id": r["id"], "name": r["name"], "skill": r["skill"], "phase": r["phase"],
            "topics": r["topics"], "snippet": (r["lesson"] or "")[:300]} for _, r in scored[:limit]]
    irows = conn.execute("SELECT i.id,i.q,i.a,s.name skill FROM interviews i JOIN skills s ON s.id=i.skill_id").fetchall()
    iscored = sorted(((sum((t in (r["q"] + " " + r["a"]).lower()) * 2 for t in terms), r) for r in irows), key=lambda x: -x[0])
    out += [{"type": "interview", "skill": r["skill"], "question": r["q"], "answer": r["a"]} for s, r in iscored[:2] if s]
    return out


def get_concept(conn, cid):
    r = conn.execute("""SELECT c.*,s.name skill,s.id sid,s.primary_l,p.name phase FROM concepts c JOIN skills s ON s.id=c.skill_id
                        JOIN phases p ON p.id=s.phase_id WHERE c.id=?""", (cid,)).fetchone()
    if not r:
        return {"error": "concept not found"}
    sib = [x["name"] for x in conn.execute("SELECT name FROM concepts WHERE skill_id=? ORDER BY pos,id", (r["sid"],))]
    return {"concept_id": r["id"], "name": r["name"], "skill": r["skill"], "phase": r["phase"], "topics": r["topics"],
            "lesson": (r["lesson"] or "")[:2500], "concepts_in_skill_in_order": sib, "recommended_lecturer": r["primary_l"]}


def progress_summary(conn, user):
    start = parse_date(user["start_date"] or dbm.get_setting(conn, "start_date", "2026-11-21"))
    plan = build_plan(conn, start)
    prog = {r["day_key"]: r["mask"] for r in conn.execute("SELECT day_key,mask FROM progress WHERE user_id=?", (user["id"],))}
    done = lambda d: (prog.get(d["key"], 0) & 3) == 3
    today = date.today().isoformat()
    total = len(plan)
    per = {}
    for d in plan:
        a = per.setdefault(d["phase"], [0, 0])
        a[1] += 1
        a[0] += done(d)
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id,name FROM phases")}
    idx = next((d["i"] for d in plan if d["date"] >= today), len(plan) - 1)
    behind = sum(1 for d in plan if d["date"] < today and not done(d))
    st = 0
    for d in reversed(plan[:idx]):
        if done(d):
            st += 1
        else:
            break
    quiz = {r["name"]: r["best"] for r in conn.execute("SELECT s.name,q.best FROM quiz q JOIN skills s ON s.id=q.skill_id WHERE q.user_id=?", (user["id"],))}
    return {"plan": plan, "idx": idx, "done_days": sum(done(d) for d in plan), "total_days": total, "behind": behind, "streak": st,
            "per_phase": {names[k]: round(a[0] * 100 / a[1]) for k, a in per.items()}, "quiz_best": quiz}


def tool_my_progress(conn, user):
    s = progress_summary(conn, user)
    return {"overall_percent": round(s["done_days"] * 100 / max(1, s["total_days"])), "study_days_done": s["done_days"], "total_study_days": s["total_days"],
            "days_behind_schedule": s["behind"], "streak_days": s["streak"], "percent_by_phase": s["per_phase"], "quiz_best_scores": s["quiz_best"]}


def tool_plan(conn, user, days_ahead=3):
    s = progress_summary(conn, user)
    out = []
    for d in s["plan"][s["idx"]: s["idx"] + 1 + max(0, min(int(days_ahead or 3), 10))]:
        name = "Mini-project + DSA test" if d["proj"] else ("Buffer / revision day" if d["buffer"] else
               conn.execute("SELECT name FROM concepts WHERE id=?", (d["cid"],)).fetchone()["name"])
        out.append({"date": d["date"], "day_number": d["i"] + 1, "concept": name, "concept_id": d["cid"]})
    return {"today_and_next": out}


def tool_practice(conn, skill, count=3):
    count = max(1, min(int(count or 3), 6))
    row = None
    if str(skill).isdigit():
        row = conn.execute("SELECT id,name FROM skills WHERE id=?", (int(skill),)).fetchone()
    if not row:
        row = conn.execute("SELECT id,name FROM skills WHERE lower(name) LIKE ? ORDER BY length(name) LIMIT 1", (f"%{str(skill).lower()}%",)).fetchone()
    if not row:
        return {"error": "skill not found"}
    qs = [{"question": r["q"], "model_answer": r["a"]} for r in conn.execute("SELECT q,a FROM interviews WHERE skill_id=?", (row["id"],))]
    mc = [{"question": r["q"], "correct": r["correct"], "wrong_options": [w for w in (r["w1"], r["w2"], r["w3"]) if w]} for r in conn.execute("SELECT * FROM questions WHERE skill_id=?", (row["id"],))]
    random.shuffle(qs)
    random.shuffle(mc)
    return {"skill": row["name"], "interview_questions": qs[:count], "multiple_choice": mc[:count],
            "note": "Ask one question at a time and do not reveal the answer until the student tries."}


def run_tool(conn, user, name, args):
    try:
        if name == "search_content":
            return {"results": search_content(conn, args.get("query", ""))}
        if name == "get_concept":
            return get_concept(conn, int(args.get("concept_id", 0)))
        if name == "get_my_progress":
            return tool_my_progress(conn, user)
        if name == "get_plan":
            return tool_plan(conn, user, args.get("days_ahead", 3))
        if name == "get_practice_questions":
            return tool_practice(conn, args.get("skill", ""), args.get("count", 3))
    except Exception as e:  # tool errors go back to the model, not the user
        return {"error": str(e)}
    return {"error": "unknown tool"}


# ---------------------------------------------------------------- LLM mode
def _post(url, headers, body, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="ignore")[:300]
        raise RuntimeError(f"The AI service returned {e.code}: {detail}")
    except Exception as e:
        raise RuntimeError(f"Could not reach the AI service: {e}")


def system_prompt(conn, user, concept_id):
    ctx = ""
    if concept_id:
        c = get_concept(conn, int(concept_id))
        if "error" not in c:
            ctx = f"\nThe student is currently on this concept: {c['name']} (skill {c['skill']}, {c['phase']}). Topics: {c['topics'] or 'n/a'}."
    return ("You are the AI tutor inside a 39-week AI Full-Stack and Agentic AI learning tracker. The student, "
            f"{user['name']}, is preparing for product-company placements (Python, React, FastAPI, PostgreSQL, LLMs, RAG, LangGraph, MCP, Docker, AWS, DSA). "
            "Use the tools to look up course content and progress instead of guessing. Explain clearly with short examples, "
            "use code blocks for code, and keep answers focused. Reply in the language the student writes in (English or Hindi). "
            "When asked to quiz, ask one question at a time. Do not invent video links." + ctx)


def run_anthropic(cfg, conn, user, history, message, concept_id):
    msgs = [{"role": m["role"], "content": m["content"]} for m in history] + [{"role": "user", "content": message}]
    tools = [{"name": t["name"], "description": t["description"], "input_schema": t["schema"]} for t in TOOLS]
    used = []
    for _ in range(MAX_STEPS):
        r = _post(cfg["base"] + "/v1/messages", {"x-api-key": cfg["key"], "anthropic-version": "2023-06-01"},
                  {"model": cfg["model"], "max_tokens": 1200, "system": system_prompt(conn, user, concept_id), "messages": msgs, "tools": tools})
        blocks = r.get("content", [])
        calls = [b for b in blocks if b.get("type") == "tool_use"]
        if r.get("stop_reason") == "tool_use" and calls:
            msgs.append({"role": "assistant", "content": blocks})
            results = []
            for c in calls:
                used.append(c["name"])
                results.append({"type": "tool_result", "tool_use_id": c["id"], "content": json.dumps(run_tool(conn, user, c["name"], c.get("input") or {}))[:6000]})
            msgs.append({"role": "user", "content": results})
            continue
        return "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip() or "I could not produce an answer.", used
    return "I used too many tool steps without finishing. Please ask again more specifically.", used


def _chat_call(cfg, model, msgs, tools):
    """One OpenAI-style call. Raises RuntimeError with a readable reason. Retries without tools if the model does not support them."""
    headers = {"Authorization": "Bearer " + cfg["key"]}
    if cfg.get("router"):
        headers.update({"HTTP-Referer": "http://localhost:5000", "X-Title": "AI Full-Stack Tracker"})
    body = {"model": model, "messages": msgs, "max_tokens": 1500}
    if tools:
        body["tools"] = tools
    try:
        r = _post(cfg["base"] + "/chat/completions", headers, body)
    except RuntimeError as e:
        if tools and ("returned 400" in str(e) or "returned 404" in str(e)) and re.search(r"tool|function|support", str(e), re.I):
            body.pop("tools")
            r = _post(cfg["base"] + "/chat/completions", headers, body)
        else:
            raise
    if isinstance(r, dict) and r.get("error"):
        err = r["error"]
        raise RuntimeError("The AI service returned an error: " + (err.get("message") if isinstance(err, dict) else str(err))[:300])
    return r


def _text(content):
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return content or ""


def run_openai(cfg, conn, user, history, message, concept_id):
    msgs = [{"role": "system", "content": system_prompt(conn, user, concept_id)}] + \
           [{"role": m["role"], "content": m["content"]} for m in history] + [{"role": "user", "content": message}]
    tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["schema"]}} for t in TOOLS]
    models = [cfg["model"]] + ([m for m in OPENROUTER_FALLBACKS if m != cfg["model"]] if cfg.get("router") else [])
    used, last = [], None
    for model in models:
        try:
            for _ in range(MAX_STEPS):
                r = _chat_call(cfg, model, msgs, tools)
                msg = (r.get("choices") or [{}])[0].get("message", {})
                calls = msg.get("tool_calls") or []
                if calls:
                    msgs.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
                    for c in calls:
                        fn = c["function"]
                        used.append(fn["name"])
                        try:
                            args = json.loads(fn.get("arguments") or "{}")
                        except ValueError:
                            args = {}
                        msgs.append({"role": "tool", "tool_call_id": c["id"], "content": json.dumps(run_tool(conn, user, fn["name"], args))[:6000]})
                    continue
                cfg["model_used"] = model
                return _text(msg.get("content")).strip() or "I could not produce an answer.", used
            return "I used too many tool steps without finishing. Please ask again more specifically.", used
        except RuntimeError as e:
            last = e
            if not cfg.get("router") or re.search(r"returned (401|403)", str(e)):
                break  # a bad key will not be fixed by another model
    raise last


# ---------------------------------------------------------------- offline tutor
def offline_answer(conn, user, message, concept_id):
    m = message.lower()
    used = []
    if re.search(r"\b(progress|how am i|streak|behind)\b", m):
        p = tool_my_progress(conn, user)
        used.append("get_my_progress")
        lines = [f"You have finished **{p['study_days_done']} of {p['total_study_days']}** study days ({p['overall_percent']}%).",
                 f"Streak: **{p['streak_days']}** days. Days behind schedule: **{p['days_behind_schedule']}**."]
        if p["quiz_best_scores"]:
            lines.append("Best quiz scores: " + ", ".join(f"{k} {v}%" for k, v in p["quiz_best_scores"].items()))
        return "\n\n".join(lines), used
    if re.search(r"\b(today|plan|next|study|schedule|what should i)\b", m) and not re.search(r"\b(explain|what is|how does)\b", m):
        p = tool_plan(conn, user, 4)
        used.append("get_plan")
        rows = [f"- Day {d['day_number']} ({d['date']}): {d['concept']}" for d in p["today_and_next"]]
        return "Here is your plan:\n\n" + "\n".join(rows) + "\n\nOpen the concept from the Skills page to watch your video and tick your blocks.", used
    if re.search(r"\b(quiz|test me|practice|interview)\b", m):
        skill = None
        if concept_id:
            r = conn.execute("SELECT s.name FROM concepts c JOIN skills s ON s.id=c.skill_id WHERE c.id=?", (concept_id,)).fetchone()
            skill = r["name"] if r else None
        for s in conn.execute("SELECT name FROM skills"):
            if s["name"].lower() in m or any(w in m for w in _words(s["name"]) if len(w) > 3 and w not in STOP and w not in ("phase", "project", "basics", "engineering")):
                skill = s["name"]
                break
        if skill:
            q = tool_practice(conn, skill, 2)
            used.append("get_practice_questions")
            if "error" not in q and q["interview_questions"]:
                first = q["interview_questions"][0]
                return (f"Practice for **{q['skill']}**. Try answering this aloud first:\n\n**{first['question']}**\n\n"
                        f"Model answer (look after you try): {first['model_answer']}"), used
    hits = search_content(conn, message)
    used.append("search_content")
    if hits:
        top = [h for h in hits if h["type"] == "concept"][:2]
        iv = [h for h in hits if h["type"] == "interview"][:2]
        parts = []
        for h in iv:
            parts.append(f"**{h['question']}**\n{h['answer']}")
        for h in top:
            t = "\n".join("- " + x for x in dbm.split_topics(h["topics"])) if h["topics"] else ""
            parts.append(f"In your course this appears under **{h['skill']} > {h['name']}**." + (f" Topics covered:\n{t}" if t else "") + f"\n[Open the topic](#/topic/{h['concept_id']})")
        return "\n\n".join(parts) + "\n\n_Offline tutor: this answer comes from your course content. Ask the admin to add an AI key in Settings for full explanations._", used
    return ("I could not find that in your course content. Try asking about a skill or concept name, for example "
            "\"explain decorators\", \"quiz me on React\", \"what is my plan today?\" or \"how is my progress?\".\n\n"
            "_Offline tutor: add an AI key in Settings (admin) for open-ended answers._"), used


# ---------------------------------------------------------------- entry point
def ask(conn, user, message, concept_id=None):
    cfg = llm_config(conn)
    history = [dict(r) for r in conn.execute("SELECT role,content FROM chat WHERE user_id=? ORDER BY id DESC LIMIT 10", (user["id"],))][::-1]
    if cfg["mode"] == "llm":
        try:
            fn = run_anthropic if cfg["provider"] == "anthropic" else run_openai
            reply, used = fn(cfg, conn, user, history, message, concept_id)
            return {"reply": reply, "mode": f"AI ({cfg.get('model_used') or cfg['model']})", "tools": used}
        except RuntimeError as e:
            reply, used = offline_answer(conn, user, message, concept_id)
            return {"reply": f"{reply}\n\n_(AI service problem: {e})_", "mode": "Offline tutor", "tools": used}
    reply, used = offline_answer(conn, user, message, concept_id)
    return {"reply": reply, "mode": "Offline tutor", "tools": used}
