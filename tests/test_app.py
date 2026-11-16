import json, os, sys, threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DISABLE_REMINDERS"] = "1"
import app as appmod, db as dbm, reminders  # noqa: E402

H = {"X-Requested-With": "fetch"}


@pytest.fixture(autouse=True)
def no_ambient_keys(monkeypatch):
    for k in ("OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY", "LLM_MODEL", "LLM_PROVIDER"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture()
def app(tmp_path):
    a = appmod.create_app(str(tmp_path / "t.db"))
    a.config["TESTING"] = True
    return a


def client(app, user, pw):
    c = app.test_client()
    assert c.post("/api/login", json={"username": user, "password": pw}, headers=H).status_code == 200
    return c


@pytest.fixture()
def stu(app): return client(app, "student", "student123")
@pytest.fixture()
def adm(app): return client(app, "admin", "admin123")


def test_roles_and_csrf(app, stu, adm):
    assert app.test_client().get("/api/content").status_code == 401
    assert stu.get("/api/admin/overview").status_code == 403
    assert adm.get("/api/admin/overview").status_code == 200
    assert stu.post("/api/progress", json={"updates": []}).status_code == 403  # missing header
    assert app.test_client().post("/api/login", json={"username": "student", "password": "bad"}, headers=H).status_code == 401


def test_plan_has_no_sundays_and_five_learning_days(stu):
    days = stu.get("/api/plan").get_json()["days"]
    from datetime import date
    assert all(date.fromisoformat(d["date"]).weekday() != 6 for d in days)
    assert days[0]["date"] == "2026-11-21"
    by_week = {}
    for d in days:
        by_week.setdefault(d["week"], []).append(d)
    assert all(len(v) == 6 and sum(x["proj"] for x in v) == 1 for v in by_week.values())


def test_progress_persists(stu):
    stu.post("/api/progress", json={"updates": [{"key": "c1:0", "mask": 3}]}, headers=H)
    assert stu.get("/api/plan").get_json()["progress"]["c1:0"] == 3
    assert stu.post("/api/progress", json={"updates": [{"key": "bad key", "mask": 3}]}, headers=H).status_code == 400


def test_day_adjustment_and_default(stu):
    assert stu.put("/api/dayplan/c1:0", json={"start": "06:00", "v": 60, "c": 120, "d": 60, "r": 0}, headers=H).status_code == 200
    p = stu.get("/api/plan").get_json()
    assert p["day_plans"]["c1:0"]["c"] == 120 and p["defaults"]["v"] == 90
    ics = stu.get("/api/calendar.ics").data.decode()
    assert "DTSTART:20261121T060000" in ics and "DTEND:20261121T100000" in ics
    assert "20261122T" not in ics  # Sunday never scheduled
    stu.delete("/api/dayplan/c1:0", headers=H)
    assert "c1:0" not in stu.get("/api/plan").get_json()["day_plans"]
    r = stu.put("/api/account", json={"defaults": {"start": "05:30", "v": 45}}, headers=H).get_json()
    assert r["user"]["defaults"]["start"] == "05:30" and r["user"]["defaults"]["c"] == 90
    assert stu.put("/api/dayplan/c1:0", json={"start": "25:00"}, headers=H).status_code == 400


def test_video_saved_and_editable(stu, adm):
    r = stu.post("/api/concept/1/videos", json={"url": "https://www.youtube.com/watch?v=rfscVS0vtbw&t=30", "title": "mine"}, headers=H).get_json()["video"]
    assert r["kind"] == "youtube" and r["embed"].endswith("rfscVS0vtbw?start=30")
    vids = stu.get("/api/concept/1").get_json()["videos"]
    assert vids[0]["id"] == r["id"] and vids[0]["owner"] == "me"
    stu.put(f"/api/videos/{r['id']}", json={"url": "https://youtu.be/kqtD5dpn9C8"}, headers=H)
    assert stu.get("/api/concept/1").get_json()["videos"][0]["embed"].endswith("kqtD5dpn9C8")
    a = adm.post("/api/concept/1/videos", json={"url": "https://example.com/v.mp4", "title": "rec"}, headers=H).get_json()["video"]
    assert a["owner"] == "admin" and a["kind"] == "file"
    assert stu.delete(f"/api/videos/{a['id']}", headers=H).status_code == 403  # students cannot touch admin videos
    assert stu.post("/api/concept/1/videos", json={"url": "javascript:alert(1)"}, headers=H).status_code == 400


def test_admin_edits_reflect_for_student(stu, adm):
    adm.put("/api/admin/concepts/1", json={"topics": "Alpha; Beta; Gamma", "name": "Renamed"}, headers=H)
    c = stu.get("/api/concept/1").get_json()["concept"]
    assert c["name"] == "Renamed" and c["topics"] == "Alpha; Beta; Gamma"
    new = adm.post("/api/admin/concepts", json={"skill_id": 1, "name": "Brand new", "topics": "x; y", "days": 2}, headers=H).get_json()["id"]
    assert any(cc["id"] == new for p in stu.get("/api/content").get_json()["phases"] for s in p["skills"] for cc in s["concepts"])
    days = stu.get("/api/plan").get_json()["days"]
    assert any(d["cid"] == new for d in days)


def test_quiz_and_interview(stu):
    q = stu.get("/api/quiz/1").get_json()
    assert q["items"]
    r = stu.post("/api/quiz/1/submit", json={"answers": {str(i["qid"]): "" for i in q["items"]}}, headers=H).get_json()
    assert r["percent"] == 0 and r["total"] == len(q["items"])
    iv = stu.get("/api/interview/random").get_json()["item"]
    assert stu.post(f"/api/interview/{iv['id']}/done", json={}, headers=H).status_code == 200


def test_problems_run(stu, adm):
    ps = stu.get("/api/problems").get_json()["problems"]
    assert len(ps) >= 40
    sol = stu.get("/api/problems/1/solution").get_json()["solution"]
    assert stu.post("/api/problems/1/run", json={"code": "def solve(*a):\n    return -1"}, headers=H).get_json()["passed"] is False
    assert stu.post("/api/problems/1/run", json={"code": sol}, headers=H).get_json()["passed"] is True
    assert 1 in stu.get("/api/summary").get_json()["solved"]
    assert "error" in stu.post("/api/problems/1/run", json={"code": "def nope(): pass"}, headers=H).get_json()
    loop = stu.post("/api/problems/1/run", json={"code": "def solve(*a):\n    while True: pass"}, headers=H).get_json()
    assert not loop.get("passed")
    n = adm.post("/api/admin/problems", json={"title": "Add", "skill_id": 1, "tests": [[[1, 2], 3]], "solution": "def solve(a,b): return a+b"}, headers=H).get_json()["id"]
    assert stu.get(f"/api/problems/{n}").get_json()["problem"]["ntests"] == 1
    assert adm.post("/api/admin/problems", json={"title": "Bad", "skill_id": 1, "tests": "nope"}, headers=H).status_code == 400


def test_student_cannot_use_admin_routes(stu):
    for m, u in [("post", "/api/admin/problems"), ("put", "/api/admin/concepts/1"), ("put", "/api/admin/settings"), ("post", "/api/admin/users")]:
        assert getattr(stu, m)(u, json={}, headers=H).status_code == 403


def test_settings_key_is_write_only(adm):
    adm.put("/api/admin/settings", json={"llm_key": "sk-secret", "telegram_token": "tok", "smtp_pass": "pw"}, headers=H)
    s = adm.get("/api/admin/settings").get_data(as_text=True)
    assert "sk-secret" not in s and "tok\"" not in s and "pw\"" not in s
    assert json.loads(s)["llm_key_set"] is True


# ---------------- reminders (mock ntfy server)
class Sink(BaseHTTPRequestHandler):
    got = []
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        Sink.got.append(json.loads(self.rfile.read(n)))
        self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
    def log_message(self, *a): pass


def serve(handler):
    s = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def test_reminder_lists_subconcepts_hours_and_skips_sunday(app, stu, adm):
    srv = serve(Sink); Sink.got.clear()
    adm.put("/api/admin/settings", json={"ntfy_server": f"http://127.0.0.1:{srv.server_port}"}, headers=H)
    stu.put("/api/account", json={"ntfy_topic": "unit-test-topic", "reminder_time": "06:30"}, headers=H)
    c = dbm.connect(dbm.DB_PATH)
    assert reminders.tick(c, datetime(2026, 11, 22, 9, 0)) == []          # Sunday
    assert reminders.tick(c, datetime(2026, 11, 21, 6, 0)) == []          # too early
    out = reminders.tick(c, datetime(2026, 11, 21, 6, 31))
    assert out and out[0][2] == {"ntfy": "ok"}
    msg = Sink.got[-1]
    assert msg["topic"] == "unit-test-topic"
    assert "Functions" in msg["title"] + msg["message"] and "positional, keyword and default arguments" in msg["message"]
    assert "4h 30m" in msg["message"] and "07:00" in msg["message"]
    assert reminders.tick(c, datetime(2026, 11, 21, 7, 0)) == []          # once per day
    n = reminders.tick(c, datetime(2026, 11, 21, 20, 5))                  # evening nudge since not done
    assert n and n[0][1] == "nudge"
    t = stu.post("/api/reminders/test", headers=H).get_json()
    assert t["results"] == {"ntfy": "ok"} and "Sub-concepts" in t["preview"] or "sub" in t["preview"].lower()
    srv.shutdown()


# ---------------- AI agent (mock Anthropic + OpenAI servers with a tool call)
def make_llm(kind):
    class LLM(BaseHTTPRequestHandler):
        seen = []
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0)); body = json.loads(self.rfile.read(n)); LLM.seen.append((self.path, body))
            if kind == "anthropic":
                has_result = any(isinstance(m["content"], list) and any(b.get("type") == "tool_result" for b in m["content"]) for m in body["messages"])
                out = {"content": [{"type": "text", "text": "Answer from the model."}], "stop_reason": "end_turn"} if has_result else \
                      {"content": [{"type": "tool_use", "id": "t1", "name": "search_content", "input": {"query": "recursion"}}], "stop_reason": "tool_use"}
            else:
                has_result = any(m["role"] == "tool" for m in body["messages"])
                msg = {"role": "assistant", "content": "Answer from the model."} if has_result else {"role": "assistant", "content": None, "tool_calls": [{"id": "t1", "type": "function", "function": {"name": "search_content", "arguments": "{\"query\":\"recursion\"}"}}]}
                out = {"choices": [{"message": msg}]}
            b = json.dumps(out).encode(); self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def log_message(self, *a): pass
    return LLM


@pytest.mark.parametrize("kind", ["anthropic", "openai"])
def test_ai_tool_loop(app, stu, adm, kind):
    handler = make_llm(kind); srv = serve(handler)
    base = f"http://127.0.0.1:{srv.server_port}" + ("/v1" if kind == "openai" else "")
    adm.put("/api/admin/settings", json={"llm_provider": kind, "llm_key": "k", "llm_base": base}, headers=H)
    r = stu.post("/api/chat", json={"message": "Explain recursion", "concept_id": 1}, headers=H).get_json()
    assert r["mode"].startswith("AI") and r["reply"] == "Answer from the model." and "search_content" in r["tools"]
    assert len(handler.seen) == 2
    assert len(stu.get("/api/chat").get_json()["messages"]) == 2
    srv.shutdown()


def test_ai_offline_fallback(stu):
    r = stu.post("/api/chat", json={"message": "what is recursion"}, headers=H).get_json()
    assert r["mode"] == "Offline tutor" and r["reply"]


def test_openrouter_via_env_with_fallback_model(app, stu, monkeypatch):
    seen = []

    class OR(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0)); body = json.loads(self.rfile.read(n))
            seen.append((self.path, self.headers.get("Authorization"), self.headers.get("HTTP-Referer"), body["model"], "tools" in body))
            if body["model"] == "bad/model":
                out, code = {"error": {"message": "No endpoints found for bad/model"}}, 404
            else:
                has = any(m["role"] == "tool" for m in body["messages"])
                msg = {"role": "assistant", "content": "Hello from OpenRouter"} if has else {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "get_plan", "arguments": "{}"}}]}
                out, code = {"choices": [{"message": msg}]}, 200
            b = json.dumps(out).encode(); self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def log_message(self, *a): pass
    srv = serve(OR)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-test")
    monkeypatch.setenv("OPENROUTER_BASE_URL", f"http://127.0.0.1:{srv.server_port}/api/v1")
    monkeypatch.setenv("LLM_MODEL", "bad/model")
    r = stu.post("/api/chat", json={"message": "what is my plan today?"}, headers=H).get_json()
    assert r["reply"] == "Hello from OpenRouter" and r["mode"] == "AI (openai/gpt-4o-mini)" and "get_plan" in r["tools"]
    assert seen[0][0] == "/api/v1/chat/completions" and seen[0][1] == "Bearer sk-or-v1-test" and seen[0][2]
    assert seen[0][3] == "bad/model" and seen[-1][3] == "openai/gpt-4o-mini"
    srv.shutdown()


def test_bad_key_shows_reason_and_falls_back(app, stu, monkeypatch):
    class Deny(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            b = b'{"error":{"message":"No auth credentials found"}}'; self.send_response(401); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def log_message(self, *a): pass
    srv = serve(Deny)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-bad"); monkeypatch.setenv("OPENROUTER_BASE_URL", f"http://127.0.0.1:{srv.server_port}")
    r = stu.post("/api/chat", json={"message": "what is recursion"}, headers=H).get_json()
    assert r["mode"] == "Offline tutor" and "401" in r["reply"]
    srv.shutdown()
