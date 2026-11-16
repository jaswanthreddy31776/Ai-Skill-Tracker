/* Core: helpers, API client, router, shell, login, chat drawer. Student pages are in student.js, admin pages in admin.js. */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const S = { me: null, content: null, plan: [], progress: {}, dayPlans: {}, defaults: { start: "07:00", v: 90, c: 90, d: 60, r: 30 }, summary: {}, ctx: null };
const ROUTES = {};
const COLORS = ["--c1", "--c2", "--c3", "--c4", "--c5", "--c6", "--c7", "--c8", "--c9", "--c10"];
const pcolor = i => `var(${COLORS[(i || 0) % COLORS.length]})`;

async function api(method, url, body) {
  const r = await fetch(url, { method, credentials: "same-origin", headers: { "X-Requested-With": "fetch", "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
  let d = {};
  try { d = await r.json(); } catch (e) { /* not JSON */ }
  if (!r.ok) {
    if (r.status === 401 && S.me && !url.includes("/login")) { S.me = null; render(); }
    throw new Error(d.error || ("Something went wrong (" + r.status + ")"));
  }
  return d;
}
const GET = u => api("GET", u), POST = (u, b) => api("POST", u, b || {}), PUT = (u, b) => api("PUT", u, b || {}), DEL = u => api("DELETE", u);

let toastTimer;
function toast(msg, bad) {
  const t = $("#toast");
  t.textContent = msg; t.className = "show" + (bad ? " bad" : "");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.className = "", bad ? 4500 : 2200);
}
const fail = e => toast(e.message || String(e), true);
async function act(fn, ok) { try { const r = await fn(); if (ok) toast(ok); return r; } catch (e) { fail(e); return null; } }

/* ---------- small helpers */
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const parseISO = s => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const fmtDate = s => { const d = parseISO(s); return `${DAYS[(d.getDay() + 6) % 7]} ${d.getDate()} ${d.toLocaleString("en", { month: "short" })}`; };
const hm = m => { const h = Math.floor(m / 60), r = m % 60; return r ? `${h}h ${String(r).padStart(2, "0")}m` : `${h}h`; };
const pct = (a, b) => b ? Math.round(a * 100 / b) : 0;
const lsGet = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
const lsSet = (k, v) => { try { localStorage.setItem(k, v); } catch (e) { /* ignore */ } };
const subs = t => String(t || "").split(/;\s*/).map(x => x.trim()).filter(Boolean);
function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }

/* ---------- tiny, safe markdown (input is escaped first) */
function inline(s) {
  return esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<i>$2</i>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
}
function md(src) {
  const lines = String(src || "").replace(/\r/g, "").split("\n"); const out = []; let list = null, code = null, para = [];
  const flush = () => { if (para.length) { out.push("<p>" + inline(para.join(" ")) + "</p>"); para = []; } };
  const endList = () => { if (list) { out.push(`</${list}>`); list = null; } };
  for (const ln of lines) {
    if (code !== null) { if (ln.startsWith("```")) { out.push("<pre><code>" + esc(code.join("\n")) + "</code></pre>"); code = null; } else code.push(ln); continue; }
    if (ln.startsWith("```")) { flush(); endList(); code = []; continue; }
    let m;
    if ((m = ln.match(/^(#{1,4})\s+(.*)/))) { flush(); endList(); out.push(`<h${m[1].length}>${inline(m[2])}</h${m[1].length}>`); }
    else if ((m = ln.match(/^\s*[-*]\s+(.*)/))) { flush(); if (list !== "ul") { endList(); out.push("<ul>"); list = "ul"; } out.push("<li>" + inline(m[1]) + "</li>"); }
    else if ((m = ln.match(/^\s*\d+[.)]\s+(.*)/))) { flush(); if (list !== "ol") { endList(); out.push("<ol>"); list = "ol"; } out.push("<li>" + inline(m[1]) + "</li>"); }
    else if ((m = ln.match(/^>\s?(.*)/))) { flush(); endList(); out.push("<blockquote>" + inline(m[1]) + "</blockquote>"); }
    else if (!ln.trim()) { flush(); endList(); }
    else { endList(); para.push(ln.trim()); }
  }
  if (code !== null) out.push("<pre><code>" + esc(code.join("\n")) + "</code></pre>");
  flush(); endList();
  return out.join("\n");
}

/* ---------- time slots (mirrors schedule.py) */
const BLOCKS = [["v", "Video learning", 1], ["c", "Hands-on coding", 2], ["d", "DSA & placement practice", 4], ["r", "Revision", 8]];
function dayCfg(key) {
  const o = S.dayPlans[key] || {}, c = { ...S.defaults };
  for (const k of ["start", "v", "c", "d", "r"]) if (o[k] !== null && o[k] !== undefined && o[k] !== "") c[k] = o[k];
  return c;
}
function slots(cfg) {
  let [h, m] = cfg.start.split(":").map(Number), t = h * 60 + m; const out = [];
  const f = x => `${String(Math.floor(x / 60) % 24).padStart(2, "0")}:${String(x % 60).padStart(2, "0")}`;
  for (const [k, label, bit] of BLOCKS) { const n = +cfg[k] || 0; if (n) { out.push({ k, label, bit, minutes: n, from: f(t), to: f(t + n) }); t += n; } }
  return out;
}
const totalMin = cfg => BLOCKS.reduce((a, b) => a + (+cfg[b[0]] || 0), 0);

/* ---------- progress helpers (a day is done when video+coding bits are set; same rule as the server) */
const maskOf = k => S.progress[k] || 0;
const dayDone = d => d && (maskOf(d.key) & 3) === 3;
async function setBits(key, bits, on) {
  const m = on ? (maskOf(key) | bits) : (maskOf(key) & ~bits);
  const before = maskOf(key);
  if (m) S.progress[key] = m; else delete S.progress[key];
  try { await POST("/api/progress", { updates: [{ key, mask: m }] }); } catch (e) { if (before) S.progress[key] = before; else delete S.progress[key]; fail(e); throw e; }
}
function conceptKeys(cid, days) { return Array.from({ length: Math.max(1, days || 1) }, (_, k) => `c${cid}:${k}`); }
function conceptDone(cid, days) { return conceptKeys(cid, days).every(k => (maskOf(k) & 3) === 3); }
const conceptMap = () => { const m = {}; (S.content?.phases || []).forEach((p, pi) => p.skills.forEach(s => s.concepts.forEach(c => { m[c.id] = { ...c, skill: s, phase: p, pi }; }))); return m; };

/* ---------- flowchart (boxes joined by animated arrows) */
const ARROW = on => `<svg class="fa ${on ? "on" : ""}" viewBox="0 0 40 16" aria-hidden="true"><path class="ln" d="M1 8H31"/><path class="hd" d="M29 2l10 6-10 6z"/></svg>`;
function flowchart(nodes, { v, grid } = {}) {
  return `<div class="fc ${v ? "v" : ""} ${grid ? "g" : ""}">${nodes.map((n, i) => {
    const tag = n.href ? "a" : "div", href = n.href ? ` href="${esc(n.href)}"` : "";
    return `<div class="fcw"><${tag} class="fn ${n.state || ""}"${href}><b>${esc(n.label)}</b>${n.sub ? `<small>${esc(n.sub)}</small>` : ""}</${tag}>${i < nodes.length - 1 ? ARROW(n.state === "done") : ""}</div>`;
  }).join("")}</div>`;
}
function animateNumbers(root) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  $$(".stat b", root).forEach(b => {
    const m = b.textContent.match(/^(\d+)(.*)$/); if (!m) return;
    const end = +m[1], rest = m[2], t0 = performance.now();
    const step = t => { const k = Math.min(1, (t - t0) / 800); b.textContent = Math.round(end * (1 - Math.pow(1 - k, 3))) + rest; if (k < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step);
  });
}
function confetti() {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const em = ["🎉", "✨", "⭐", "🎊", "💫", "🚀"];
  for (let i = 0; i < 28; i++) {
    const e = document.createElement("span"); e.className = "confetti"; e.textContent = em[i % em.length];
    e.style.left = Math.random() * 100 + "vw"; e.style.animationDelay = Math.random() * .5 + "s"; e.style.fontSize = 16 + Math.random() * 16 + "px";
    document.body.appendChild(e); setTimeout(() => e.remove(), 3200);
  }
}

/* ---------- data loading */
async function loadStudent() {
  const [content, plan, summary] = await Promise.all([GET("/api/content"), GET("/api/plan"), GET("/api/summary")]);
  S.content = content; S.plan = plan.days; S.progress = plan.progress; S.dayPlans = plan.day_plans || {}; S.defaults = plan.defaults; S.summary = summary;
  S.byDate = Object.fromEntries(plan.days.map(d => [d.date, d]));
}
async function loadAdmin() { S.content = await GET("/api/content"); }

/* ---------- shell */
const STUDENT_NAV = [["today", "Today"], ["roadmap", "Roadmap"], ["skills", "Skills"], ["practice", "Practice"], ["tests", "Tests"], ["interview", "Interview"], ["ai", "AI Tutor"], ["guide", "Guide"], ["account", "Account"]];
const ADMIN_NAV = [["a/overview", "Overview"], ["a/students", "Students"], ["a/content", "Content"], ["a/problems", "Problems"], ["a/announce", "Announcements"], ["a/settings", "Settings"]];

function route() {
  const parts = (location.hash.replace(/^#\/?/, "") || "").split("/").filter(Boolean);
  const admin = S.me.role === "admin";
  let key = parts[0] === "a" ? "a/" + (parts[1] || "overview") : (parts[0] || (admin ? "a/overview" : "today"));
  let args = parts[0] === "a" ? parts.slice(2) : parts.slice(1);
  if (admin !== key.startsWith("a/")) { key = admin ? "a/overview" : "today"; args = []; }
  const nav = admin ? ADMIN_NAV : STUDENT_NAV;
  const base = key.startsWith("topic") ? "skills" : key.startsWith("problem") ? "practice" : key.startsWith("test") ? "tests" : key.startsWith("a/student") && key !== "a/students" ? "a/students" : key;
  $$(".nav a").forEach(a => a.classList.toggle("on", a.dataset.k === base));
  const el = $("#view");
  el.innerHTML = '<div class="empty">Loading…</div>';
  el.classList.add("enter"); clearTimeout(window._enterT);
  const fn = ROUTES[key] || ROUTES[key.replace(/s?$/, "")] || ROUTES[admin ? "a/overview" : "today"];
  window.scrollTo(0, 0);
  S.ctx = null;
  Promise.resolve(fn(el, args)).then(() => animateNumbers(el)).catch(e => { el.innerHTML = `<div class="card note bad">${esc(e.message)}</div>`; })
    .finally(() => { window._enterT = setTimeout(() => el.classList.remove("enter"), 1200); });
}

function render() {
  const app = $("#app");
  if (!S.me) { renderLogin(app); return; }
  const admin = S.me.role === "admin";
  const nav = admin ? ADMIN_NAV : STUDENT_NAV;
  app.innerHTML = `<header class="top"><div class="wrap">
      <div class="top-row"><a class="brand" href="#/"><span class="logo">⚡</span><span>AI Full-Stack Tracker</span></a>
        <div class="row"><span class="role-tag ${admin ? "admin" : ""}">${admin ? "Admin" : "Student"}</span><span class="small muted hide-sm">${esc(S.me.name)}</span>
          <button class="btn sm" id="theme" title="Switch light / dark">Theme</button><button class="btn sm" id="logout">Sign out</button></div></div>
      <nav class="nav">${nav.map(([k, t]) => `<a href="#/${k}" data-k="${k}">${t}</a>`).join("")}</nav></div></header>
    <main class="wrap"><div id="view"></div></main>
    ${admin ? "" : '<button class="fab" id="fab">✦ Ask AI</button><div id="drawer"></div>'}`;
  $("#logout").onclick = async () => { await act(() => POST("/api/logout")); S.me = null; location.hash = ""; render(); };
  $("#theme").onclick = () => { const r = document.documentElement; const dark = r.dataset.theme ? r.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches; r.dataset.theme = dark ? "light" : "dark"; lsSet("theme", r.dataset.theme); };
  if (!admin) $("#fab").onclick = () => openChat();
  route();
}

function renderLogin(app) {
  let mode = "in";
  const draw = () => {
    app.innerHTML = `<div class="login"><div class="card">
      <div class="row"><span class="logo">⚡</span><b style="font-family:var(--f-display);font-size:18px">AI Full-Stack Tracker</b></div>
      <h1>${mode === "in" ? "Welcome back" : "Create your account"}</h1>
      <p class="muted" style="margin:0">Your 39-week plan, lessons, videos, practice and AI tutor in one place.</p>
      <div class="tabs"><button data-m="in" class="${mode === "in" ? "on" : ""}">Sign in</button><button data-m="up" class="${mode === "up" ? "on" : ""}">Create account</button></div>
      <form class="form" id="lf">
        ${mode === "up" ? '<label class="f">Your name<input type="text" name="name" autocomplete="name" required></label>' : ""}
        <label class="f">Username<input type="text" name="username" autocomplete="username" required autocapitalize="none"></label>
        <label class="f">Password<input type="password" name="password" autocomplete="${mode === "in" ? "current-password" : "new-password"}" required minlength="${mode === "in" ? 1 : 6}"></label>
        <div class="note warn hide" id="err"></div>
        <button class="btn primary" style="justify-content:center">${mode === "in" ? "Sign in" : "Create account"}</button>
      </form>
      <p class="tiny muted" style="margin:14px 0 0">First run? Demo logins are <span class="kbd">student / student123</span> and <span class="kbd">admin / admin123</span>. Change them after signing in.</p>
    </div></div>`;
    $$(".tabs button", app).forEach(b => b.onclick = () => { mode = b.dataset.m; draw(); });
    $("#lf").onsubmit = async ev => {
      ev.preventDefault();
      const d = Object.fromEntries(new FormData(ev.target));
      try {
        const r = await POST(mode === "in" ? "/api/login" : "/api/register", d);
        S.me = r.user; await afterLogin();
      } catch (e) { const er = $("#err"); er.textContent = e.message; er.classList.remove("hide"); }
    };
  };
  draw();
}

async function afterLogin() {
  try { if (S.me.role === "admin") await loadAdmin(); else await loadStudent(); } catch (e) { fail(e); }
  if (!location.hash || location.hash === "#/") location.hash = S.me.role === "admin" ? "#/a/overview" : "#/today";
  render();
}

/* ---------- AI chat (drawer + page) */
function chatUI(el, { ctx, compact } = {}) {
  el.innerHTML = `<div class="stack"><div class="chat" id="chatlog"></div>
    <form class="row" id="chatf" style="flex-wrap:nowrap"><input type="text" id="chatq" placeholder="Ask anything about this topic or your plan…" maxlength="2000" autocomplete="off"><button class="btn primary">Send</button></form>
    <div class="row between"><span class="tiny muted" id="chatmode"></span><button class="btn sm" id="chatclear" type="button">Clear chat</button></div></div>`;
  const log = $("#chatlog", el);
  const add = (role, text) => { const d = document.createElement("div"); d.className = "msg " + role; d.innerHTML = role === "assistant" ? `<div class="md">${md(text)}</div>` : esc(text); log.appendChild(d); log.scrollTop = log.scrollHeight; return d; };
  GET("/api/chat").then(r => {
    r.messages.forEach(m => add(m.role, m.content));
    if (!r.messages.length) add("assistant", "Hi! I'm your tutor. Ask me to explain a concept, quiz you, debug your code idea, or tell you what to study next." + (ctx ? " I can see which topic you have open." : ""));
    $("#chatmode", el).textContent = r.mode === "llm" ? "Connected to a language model" : "Offline tutor (answers from your course content). Ask your admin to add an AI key for full answers.";
  }).catch(fail);
  $("#chatf", el).onsubmit = async ev => {
    ev.preventDefault();
    const q = $("#chatq", el), text = q.value.trim(); if (!text) return;
    q.value = ""; add("user", text); const wait = add("assistant", "Thinking…");
    try {
      const r = await POST("/api/chat", { message: text, concept_id: ctx || S.ctx });
      wait.innerHTML = `<div class="md">${md(r.reply)}</div>`;
      if (r.tools?.length) wait.insertAdjacentHTML("beforeend", `<div class="tiny muted" style="margin-top:6px">Looked up: ${esc(r.tools.join(", "))}</div>`);
    } catch (e) { wait.remove(); fail(e); }
    log.scrollTop = log.scrollHeight;
  };
  $("#chatclear", el).onclick = async () => { await act(() => DEL("/api/chat")); chatUI(el, { ctx, compact }); };
}
function openChat() {
  const dr = $("#drawer");
  if (dr.firstChild) { dr.innerHTML = ""; return; }
  dr.innerHTML = '<div class="drawer"><div class="row between"><b>✦ AI Tutor</b><button class="btn sm" id="dclose">Close</button></div><div id="dbody"></div></div>';
  $("#dclose").onclick = () => dr.innerHTML = "";
  chatUI($("#dbody"), { compact: true });
}

/* ---------- boot */
async function boot() {
  const t = lsGet("theme"); if (t) document.documentElement.dataset.theme = t;
  window.addEventListener("hashchange", () => { if (S.me) { const d = $("#drawer"); if (d) d.innerHTML = ""; route(); } });
  try { const r = await GET("/api/me"); S.me = r.user; } catch (e) { S.me = null; }
  if (S.me) await afterLogin(); else render();
}
