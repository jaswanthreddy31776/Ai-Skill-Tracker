/* Admin pages: different operations from the student side (manage students, content, videos, problems, AI + reminder settings). */
const val = id => $("#" + id).value;
const chk = id => $("#" + id).checked;
const frm = (id, fn) => { $("#" + id).onsubmit = async e => { e.preventDefault(); await fn(e); }; };
const sel = (cur, opts) => opts.map(o => `<option ${o === cur ? "selected" : ""}>${o}</option>`).join("");

ROUTES["a/overview"] = async el => {
  const o = await GET("/api/admin/overview"), c = o.counts;
  el.innerHTML = `<div class="page-head"><div><h1>Admin overview</h1><p>Everything you change in Content or Problems shows up for students immediately.</p></div><a class="btn" href="/api/admin/export">Export content (JSON)</a></div>
  <div class="grid g4" style="margin-bottom:16px">${[["phases", "Phases"], ["skills", "Skills"], ["concepts", "Concepts"], ["questions", "Test questions"], ["interviews", "Interview Qs"], ["default_videos", "Recommended videos"]].map(([k, l]) => `<div class="stat"><b>${c[k]}</b><span class="small muted">${l}</span></div>`).join("")}
  <div class="stat"><b>${o.students.filter(s => s.role === "student").length}</b><span class="small muted">Students</span></div><div class="stat"><b>${o.average_percent}%</b><span class="small muted">Average progress</span></div></div>
  <div class="card"><div class="row between"><h3>Students</h3><a class="btn sm" href="#/a/students">Manage</a></div><div class="tbl"><table><thead><tr><th>Name</th><th>Progress</th><th>Quizzes</th><th>Avg quiz</th><th>Last active</th></tr></thead><tbody>
  ${o.students.filter(s => s.role === "student").map(s => `<tr><td><a href="#/a/student/${s.id}">${esc(s.name)}</a><div class="tiny muted">${esc(s.username)}</div></td><td style="min-width:140px"><div class="bar"><i style="width:${s.percent}%"></i></div><span class="tiny muted">${s.done}/${s.total} days · ${s.percent}%</span></td><td>${s.quizzes}</td><td>${s.quiz_avg ?? "–"}</td><td class="small">${esc(s.last_active || "never")}</td></tr>`).join("") || '<tr><td colspan="5" class="empty">No students yet.</td></tr>'}</tbody></table></div></div>`;
};

ROUTES["a/students"] = async el => {
  const o = await GET("/api/admin/overview");
  el.innerHTML = `<div class="page-head"><div><h1>Students &amp; accounts</h1></div></div><div class="two"><div class="card"><div class="tbl"><table><thead><tr><th>Account</th><th>Role</th><th>Progress</th><th></th></tr></thead><tbody>
  ${o.students.map(s => `<tr><td><b>${esc(s.name)}</b><div class="tiny muted">${esc(s.username)}</div></td><td><span class="pill ${s.role === "admin" ? "warn" : ""}">${s.role}</span></td><td>${s.role === "student" ? s.percent + "%" : "–"}</td><td><a class="btn sm" href="#/a/student/${s.id}">Open</a></td></tr>`).join("")}</tbody></table></div></div>
  <div class="card"><h3>Create account</h3><form class="form" id="cf"><label class="f">Name<input type="text" id="n_name" required></label><label class="f">Username<input type="text" id="n_user" required autocapitalize="none" pattern="[A-Za-z0-9_.\\-]{3,40}"></label>
  <label class="f">Password (6+)<input type="text" id="n_pw" minlength="6" required></label><label class="f">Role<select id="n_role"><option value="student">Student</option><option value="admin">Admin</option></select></label><button class="btn primary">Create</button></form></div></div>`;
  frm("cf", async () => { if (await act(() => POST("/api/admin/users", { name: val("n_name"), username: val("n_user"), password: val("n_pw"), role: val("n_role") }), "Account created")) ROUTES["a/students"](el); });
};
ROUTES["a/student"] = async (el, [id]) => {
  const r = await GET("/api/admin/users/" + id), u = r.user;
  el.innerHTML = `<div class="crumbs"><a href="#/a/students">Students</a>›<span>${esc(u.name)}</span></div><div class="page-head"><div><h1>${esc(u.name)}</h1><p>${esc(u.username)} · ${u.role}</p></div></div>
  <div class="grid g2"><div class="card"><h3>Progress by phase</h3><div class="stack">${r.phases.map(p => `<div><div class="row between small"><span>${esc(p.name)}</span><span class="mono">${p.done}/${p.total}</span></div><div class="bar good"><i style="width:${pct(p.done, p.total)}%"></i></div></div>`).join("")}</div></div>
  <div class="stack"><div class="card"><h3>Test scores</h3>${r.quiz.length ? `<table><tbody>${r.quiz.map(q => `<tr><td>${esc(q.name)}</td><td class="mono">best ${q.best}% · last ${q.last}% · ${q.n}×</td></tr>`).join("")}</tbody></table>` : '<div class="muted small">No tests taken yet.</div>'}</div>
  <div class="card"><h3>Videos this student saved</h3>${r.videos.length ? r.videos.map(v => `<div class="small"><b>${esc(v.concept)}</b>: <a href="${esc(v.url)}" target="_blank" rel="noopener noreferrer">${esc(v.title || v.url.slice(0, 50))}</a></div>`).join("") : '<div class="muted small">None.</div>'}</div>
  <div class="card"><h3>Manage account</h3><form class="form" id="uf"><label class="f">Name<input type="text" id="u_name" value="${esc(u.name)}"></label><label class="f">Plan start date<input type="date" id="u_start" value="${esc(u.start_date || "")}"></label><label class="f">New password (leave empty to keep)<input type="text" id="u_pw" minlength="6"></label>
  ${S.me.id != id ? `<label class="f">Role<select id="u_role">${["student", "admin"].map(x => `<option ${x === u.role ? "selected" : ""}>${x}</option>`).join("")}</select></label>` : ""}
  <div class="row"><button class="btn primary">Save</button>${S.me.id != id ? '<button type="button" class="btn danger" id="udel">Delete account</button>' : ""}</div></form></div></div></div>`;
  frm("uf", async () => { await act(() => PUT("/api/admin/users/" + id, { name: val("u_name"), start_date: val("u_start"), password: val("u_pw") || undefined, role: $("#u_role") ? val("u_role") : undefined }), "Saved"); });
  const del = $("#udel"); if (del) del.onclick = async () => { if (del.dataset.sure) { if (await act(() => DEL("/api/admin/users/" + id), "Account deleted")) location.hash = "#/a/students"; } else { del.dataset.sure = 1; del.textContent = "Click again to delete forever"; } };
};

/* ---------- content editor */
const mv = async (table, ids, id, dir) => { const i = ids.indexOf(id), j = i + dir; if (j < 0 || j >= ids.length) return; [ids[i], ids[j]] = [ids[j], ids[i]]; await act(() => POST("/api/admin/reorder", { table, ids })); };
ROUTES["a/content"] = async el => {
  await loadAdmin();
  const P = S.content.phases;
  const mainIds = P.filter(p => p.kind === "main").map(p => p.id);
  el.innerHTML = `<div class="page-head"><div><h1>Course content</h1><p>Phases → skills → concepts. Edit lessons, sub-concepts, recommended videos, tests and interview questions. Students see changes at once.</p></div></div>
  <div class="stack">${P.map((p, i) => `<details class="phase" style="--pc:${pcolor(i)}"><summary><div class="grow"><div class="eyebrow">${p.kind === "main" ? "Phase " + (i + 1) : "Placement track"}</div><h3>${esc(p.name)}</h3></div><span class="tiny muted">${p.skills.length} skills</span></summary><div class="body">
    <form class="form cols" data-phase="${p.id}"><label class="f">Name<input type="text" name="name" value="${esc(p.name)}"></label><label class="f">Goal<input type="text" name="goal" value="${esc(p.goal)}"></label><label class="f">Outcome<input type="text" name="outcome" value="${esc(p.outcome)}"></label><label class="f">Mini-project<input type="text" name="project" value="${esc(p.project)}"></label>
    <div class="row" style="align-self:end"><button class="btn sm primary">Save phase</button>${p.kind === "main" ? `<button type="button" class="btn sm" data-pmv="${p.id}:-1">↑</button><button type="button" class="btn sm" data-pmv="${p.id}:1">↓</button><button type="button" class="btn sm danger" data-pdel="${p.id}">Delete</button>` : ""}</div></form>
    ${p.skills.map(s => `<div class="item" style="flex-direction:column;align-items:stretch"><div class="row between"><b>${esc(s.name)}</b><span class="row"><a class="btn sm" href="#/a/skill/${s.id}">Edit skill, tests &amp; interview Qs (${s.nq}/${s.ni})</a></span></div>
      <div class="chips">${s.concepts.map(c => `<a class="chip" style="text-decoration:none;color:inherit" href="#/a/concept/${c.id}">${esc(c.name)}</a>`).join("")}<a class="chip" style="text-decoration:none;background:var(--accent-soft)" href="#/a/concept/new/${s.id}">+ concept</a></div></div>`).join("")}
    <form class="row" data-addskill="${p.id}"><input type="text" placeholder="New skill name" required style="max-width:300px"><button class="btn sm">Add skill</button></form></div></details>`).join("")}
  <form class="card row" id="addphase"><input type="text" id="np" placeholder="New phase name" required style="max-width:320px"><button class="btn primary">Add phase</button></form></div>`;
  $$("form[data-phase]", el).forEach(f => f.onsubmit = async e => { e.preventDefault(); await act(() => PUT("/api/admin/phases/" + f.dataset.phase, Object.fromEntries(new FormData(f))), "Phase saved"); });
  $$("[data-pmv]", el).forEach(b => b.onclick = async () => { const [id, d] = b.dataset.pmv.split(":").map(Number); await mv("phases", mainIds, id, d); ROUTES["a/content"](el); });
  $$("[data-pdel]", el).forEach(b => b.onclick = async () => { if (b.dataset.sure) { await act(() => DEL("/api/admin/phases/" + b.dataset.pdel), "Phase deleted"); ROUTES["a/content"](el); } else { b.dataset.sure = 1; b.textContent = "Sure? (deletes its skills)"; } });
  $$("form[data-addskill]", el).forEach(f => f.onsubmit = async e => { e.preventDefault(); if (await act(() => POST("/api/admin/skills", { phase_id: +f.dataset.addskill, name: f.querySelector("input").value }), "Skill added")) ROUTES["a/content"](el); });
  frm("addphase", async () => { if (await act(() => POST("/api/admin/phases", { name: val("np") }), "Phase added")) ROUTES["a/content"](el); });
};

ROUTES["a/skill"] = async (el, [id]) => {
  await loadAdmin();
  const s = S.content.phases.flatMap(p => p.skills).find(x => x.id == id); if (!s) throw new Error("Skill not found");
  const it = await GET(`/api/admin/skills/${id}/items`);
  const ids = s.concepts.map(c => c.id);
  el.innerHTML = `<div class="crumbs"><a href="#/a/content">Content</a>›<span>${esc(s.name)}</span></div><div class="page-head"><div><h1>${esc(s.name)}</h1></div></div>
  <div class="grid g2"><div class="stack"><div class="card"><h3>Skill details</h3><form class="form" id="sf"><label class="f">Name<input type="text" id="s_name" value="${esc(s.name)}"></label><label class="f">Primary lecturer / channel<input type="text" id="s_pri" value="${esc(s.primary)}"></label><label class="f">Backup lecturer<input type="text" id="s_bak" value="${esc(s.backup)}"></label><label class="f">Docs link<input type="text" id="s_docs" value="${esc(s.docs)}"></label>
    <div class="row"><button class="btn primary">Save</button><button type="button" class="btn danger" id="sdel">Delete skill</button></div></form></div>
  <div class="card"><h3>Concepts (study order)</h3><div class="stack">${s.concepts.map(c => `<div class="item"><span class="grow"><b>${esc(c.name)}</b><div class="meta">${c.days} day(s)</div></span><button class="btn sm" data-mv="${c.id}:-1">↑</button><button class="btn sm" data-mv="${c.id}:1">↓</button><a class="btn sm" href="#/a/concept/${c.id}">Edit</a></div>`).join("")}<a class="btn" href="#/a/concept/new/${id}">+ Add concept</a></div></div></div>
  <div class="stack"><div class="card"><h3>Test questions (${it.questions.length})</h3><div class="stack">${it.questions.map(q => `<details class="item" style="flex-direction:column;align-items:stretch"><summary style="cursor:pointer">${esc(q.q)}</summary><form class="form" data-q="${q.id}" style="margin-top:10px"><label class="f">Question<input type="text" name="q" value="${esc(q.q)}"></label><label class="f">Correct answer<input type="text" name="correct" value="${esc(q.correct)}"></label>${["w1", "w2", "w3"].map((w, i) => `<label class="f">Wrong option ${i + 1}<input type="text" name="${w}" value="${esc(q[w])}"></label>`).join("")}<div class="row"><button class="btn sm primary">Save</button><button type="button" class="btn sm danger" data-qdel="${q.id}">Delete</button></div></form></details>`).join("")}
    <form class="form" id="qf"><div class="eyebrow">Add question</div><input type="text" id="q_q" placeholder="Question" required><input type="text" id="q_c" placeholder="Correct answer" required><input type="text" id="q_1" placeholder="Wrong option 1" required><input type="text" id="q_2" placeholder="Wrong option 2"><input type="text" id="q_3" placeholder="Wrong option 3"><button class="btn primary sm" style="align-self:start">Add question</button></form></div></div>
  <div class="card"><h3>Interview questions (${it.interviews.length})</h3><div class="stack">${it.interviews.map(q => `<details class="item" style="flex-direction:column;align-items:stretch"><summary style="cursor:pointer">${esc(q.q)}</summary><form class="form" data-i="${q.id}" style="margin-top:10px"><label class="f">Question<input type="text" name="q" value="${esc(q.q)}"></label><label class="f">Model answer<textarea name="a">${esc(q.a)}</textarea></label><div class="row"><button class="btn sm primary">Save</button><button type="button" class="btn sm danger" data-idel="${q.id}">Delete</button></div></form></details>`).join("")}
    <form class="form" id="if"><div class="eyebrow">Add interview question</div><input type="text" id="i_q" placeholder="Question" required><textarea id="i_a" placeholder="Model answer" required></textarea><button class="btn primary sm" style="align-self:start">Add</button></form></div></div></div></div>`;
  const back = () => ROUTES["a/skill"](el, [id]);
  frm("sf", async () => { if (await act(() => PUT("/api/admin/skills/" + id, { name: val("s_name"), primary: val("s_pri"), backup: val("s_bak"), docs: val("s_docs") }), "Skill saved")) await loadAdmin(); });
  $("#sdel").onclick = async e => { if (e.target.dataset.sure) { if (await act(() => DEL("/api/admin/skills/" + id), "Skill deleted")) location.hash = "#/a/content"; } else { e.target.dataset.sure = 1; e.target.textContent = "Sure? Click again"; } };
  $$("[data-mv]", el).forEach(b => b.onclick = async () => { const [c, d] = b.dataset.mv.split(":").map(Number); await mv("concepts", ids, c, d); back(); });
  $$("form[data-q]", el).forEach(f => f.onsubmit = async e => { e.preventDefault(); const d = Object.fromEntries(new FormData(f)); await act(() => PUT("/api/admin/questions/" + f.dataset.q, { q: d.q, correct: d.correct, wrong: [d.w1, d.w2, d.w3] }), "Saved"); });
  $$("[data-qdel]", el).forEach(b => b.onclick = async () => { await act(() => DEL("/api/admin/questions/" + b.dataset.qdel), "Deleted"); back(); });
  $$("form[data-i]", el).forEach(f => f.onsubmit = async e => { e.preventDefault(); await act(() => PUT("/api/admin/interviews/" + f.dataset.i, Object.fromEntries(new FormData(f))), "Saved"); });
  $$("[data-idel]", el).forEach(b => b.onclick = async () => { await act(() => DEL("/api/admin/interviews/" + b.dataset.idel), "Deleted"); back(); });
  frm("qf", async () => { if (await act(() => POST("/api/admin/questions", { skill_id: +id, q: val("q_q"), correct: val("q_c"), wrong: [val("q_1"), val("q_2"), val("q_3")] }), "Question added")) back(); });
  frm("if", async () => { if (await act(() => POST("/api/admin/interviews", { skill_id: +id, q: val("i_q"), a: val("i_a") }), "Added")) back(); });
};

ROUTES["a/concept"] = async (el, [id, sid]) => {
  const isNew = id === "new";
  let c = { name: "", days: 1, topics: "", lesson: "" }, vids = [];
  if (!isNew) { c = (await GET("/api/admin/concepts/" + id)).concept; vids = (await GET("/api/concept/" + id)).videos.filter(v => v.owner === "admin"); sid = c.skill_id; }
  el.innerHTML = `<div class="crumbs"><a href="#/a/content">Content</a>›<a href="#/a/skill/${sid}">Skill</a>›<span>${isNew ? "New concept" : esc(c.name)}</span></div><div class="page-head"><div><h1>${isNew ? "New concept" : esc(c.name)}</h1></div></div>
  <div class="grid g2"><div class="card"><h3>Concept</h3><form class="form" id="cf"><label class="f">Name<input type="text" id="c_name" value="${esc(c.name)}" required></label><label class="f">Days to study<input type="number" min="1" max="10" id="c_days" value="${c.days}"></label>
    <label class="f">Sub-concepts (separate with semicolons; these appear in the daily reminder)<textarea id="c_topics" rows="3">${esc(c.topics)}</textarea></label>
    <label class="f">Lesson (Markdown)${isNew ? " — leave empty to auto-generate from the sub-concepts" : ""}<textarea id="c_lesson" rows="16" style="font-family:var(--f-mono);font-size:13px">${esc(c.lesson)}</textarea></label>
    <div class="row"><button class="btn primary">${isNew ? "Create concept" : "Save concept"}</button>${isNew ? "" : '<button type="button" class="btn danger" id="cdel">Delete</button><a class="btn" href="#/a/problems">Problems</a>'}</div></form></div>
  <div class="stack">${isNew ? '<div class="note">Save the concept first, then you can add recommended videos.</div>' : `<div class="card"><h3>Recommended videos (shown to all students)</h3><div class="stack" id="vl">${vids.map(v => `<div class="item" data-v="${v.id}"><span class="grow"><b>${esc(v.title || "Untitled")}</b><div class="meta">${esc(v.url)}</div></span><button class="btn sm" data-vedit="${v.id}">Edit</button><button class="btn sm danger" data-vdel="${v.id}">Delete</button></div>`).join("") || '<div class="muted small">None yet.</div>'}</div>
    <form class="form" id="vf" style="margin-top:12px"><div class="eyebrow" id="vft">Add recommended video</div><input type="url" id="v_url" placeholder="https://youtube.com/watch?v=…" required><input type="text" id="v_title" placeholder="Title"><div class="row"><button class="btn primary sm">Save</button><button type="button" class="btn sm hide" id="vc">Cancel</button></div></form></div>`}</div></div>`;
  frm("cf", async () => {
    const body = { name: val("c_name"), days: +val("c_days") || 1, topics: val("c_topics"), lesson: val("c_lesson") };
    if (isNew) { const r = await act(() => POST("/api/admin/concepts", { ...body, skill_id: +sid }), "Concept created"); if (r) location.hash = "#/a/concept/" + r.id; }
    else await act(() => PUT("/api/admin/concepts/" + id, body), "Saved. Students see it now");
  });
  if (isNew) return;
  $("#cdel").onclick = async e => { if (e.target.dataset.sure) { if (await act(() => DEL("/api/admin/concepts/" + id), "Deleted")) location.hash = "#/a/skill/" + sid; } else { e.target.dataset.sure = 1; e.target.textContent = "Sure? Click again"; } };
  let editing = null;
  $$("[data-vedit]", el).forEach(b => b.onclick = () => { editing = vids.find(v => v.id == b.dataset.vedit); $("#v_url").value = editing.url; $("#v_title").value = editing.title; $("#vft").textContent = "Edit video"; $("#vc").classList.remove("hide"); });
  $("#vc").onclick = () => { editing = null; $("#vf").reset(); $("#vft").textContent = "Add recommended video"; $("#vc").classList.add("hide"); };
  $$("[data-vdel]", el).forEach(b => b.onclick = async () => { await act(() => DEL("/api/videos/" + b.dataset.vdel), "Removed"); ROUTES["a/concept"](el, [id]); });
  frm("vf", async () => { const body = { url: val("v_url"), title: val("v_title") }; if (await act(() => editing ? PUT("/api/videos/" + editing.id, body) : POST(`/api/concept/${id}/videos`, body), "Video saved")) ROUTES["a/concept"](el, [id]); });
};

/* ---------- problems */
ROUTES["a/problems"] = async el => {
  const r = await GET("/api/problems");
  el.innerHTML = `<div class="page-head"><div><h1>Practice problems</h1><p>${r.problems.length} problems. Students run their code against the test cases you define.</p></div><a class="btn primary" href="#/a/problem/new">+ New problem</a></div>
  <div class="card tbl"><table><thead><tr><th>Title</th><th>Skill / concept</th><th>Level</th><th></th></tr></thead><tbody>${r.problems.map(p => `<tr><td><b>${esc(p.title)}</b></td><td class="small">${esc(p.skill)}${p.concept ? " · " + esc(p.concept) : ""}</td><td class="diff-${p.difficulty}">${p.difficulty}</td><td><a class="btn sm" href="#/a/problem/${p.id}">Edit</a></td></tr>`).join("")}</tbody></table></div>`;
};
ROUTES["a/problem"] = async (el, [id]) => {
  await loadAdmin();
  const isNew = id === "new";
  const p = isNew ? { title: "", difficulty: "Easy", statement: "", fn: "solve", starter: "def solve():\n    pass\n", solution: "", link: "", tests: [], skill_id: "", concept_id: "" } : (await GET("/api/admin/problems/" + id)).problem;
  const skills = S.content.phases.flatMap(x => x.skills);
  el.innerHTML = `<div class="crumbs"><a href="#/a/problems">Problems</a>›<span>${isNew ? "New" : esc(p.title)}</span></div><div class="page-head"><h1>${isNew ? "New problem" : "Edit problem"}</h1></div>
  <form class="card form" id="pf"><div class="form cols"><label class="f">Title<input type="text" id="p_t" value="${esc(p.title)}" required></label><label class="f">Skill<select id="p_s">${skills.map(s => `<option value="${s.id}" ${s.id == p.skill_id ? "selected" : ""}>${esc(s.name)}</option>`).join("")}</select></label>
  <label class="f">Concept (optional)<select id="p_c"><option value="">— skill level —</option>${skills.flatMap(s => s.concepts.map(c => `<option value="${c.id}" data-s="${s.id}" ${c.id == p.concept_id ? "selected" : ""}>${esc(s.name)} › ${esc(c.name)}</option>`)).join("")}</select></label>
  <label class="f">Difficulty<select id="p_d">${sel(p.difficulty, ["Easy", "Medium", "Hard"])}</select></label><label class="f">Function name<input type="text" id="p_f" value="${esc(p.fn)}"></label><label class="f">External link (LeetCode etc.)<input type="url" id="p_l" value="${esc(p.link)}"></label></div>
  <label class="f">Statement (Markdown)<textarea id="p_st" rows="8">${esc(p.statement)}</textarea></label>
  <label class="f">Starter code<textarea id="p_sc" rows="5" style="font-family:var(--f-mono)">${esc(p.starter)}</textarea></label>
  <label class="f">Reference solution<textarea id="p_so" rows="6" style="font-family:var(--f-mono)">${esc(p.solution)}</textarea></label>
  <label class="f">Test cases (JSON: a list of [arguments, expected], e.g. [[[2,3],5],[[1,1],2]])<textarea id="p_te" rows="6" style="font-family:var(--f-mono)">${esc(JSON.stringify(p.tests))}</textarea></label>
  <div class="row"><button class="btn primary">${isNew ? "Create" : "Save"}</button>${isNew ? "" : '<button type="button" class="btn danger" id="pdel">Delete</button>'}</div></form>`;
  frm("pf", async () => {
    const b = { title: val("p_t"), skill_id: +val("p_s"), concept_id: val("p_c") || null, difficulty: val("p_d"), fn: val("p_f"), link: val("p_l"), statement: val("p_st"), starter: val("p_sc"), solution: val("p_so"), tests: val("p_te") };
    const opt = $("#p_c").selectedOptions[0]; if (opt && opt.dataset.s && opt.dataset.s !== String(b.skill_id)) { toast("That concept belongs to a different skill", true); return; }
    const r = await act(() => isNew ? POST("/api/admin/problems", b) : PUT("/api/admin/problems/" + id, b), "Saved");
    if (r && isNew) location.hash = "#/a/problem/" + r.id;
  });
  const d = $("#pdel"); if (d) d.onclick = async () => { if (d.dataset.sure) { if (await act(() => DEL("/api/admin/problems/" + id), "Deleted")) location.hash = "#/a/problems"; } else { d.dataset.sure = 1; d.textContent = "Sure? Click again"; } };
};

/* ---------- announcements */
ROUTES["a/announce"] = async el => {
  const s = await GET("/api/summary").catch(() => ({ announcements: [] }));
  el.innerHTML = `<div class="page-head"><div><h1>Announcements</h1><p>Shown at the top of every student's Today page.</p></div></div><div class="grid g2"><div class="card"><h3>New announcement</h3><form class="form" id="af"><textarea id="a_t" maxlength="500" required placeholder="e.g. Mock interview on Saturday 6 pm. Finish your DSA test before that."></textarea><button class="btn primary" style="align-self:start">Post</button></form></div>
  <div class="card"><h3>Recent</h3><div class="stack">${(s.announcements || []).map(a => `<div class="item"><span class="grow">${esc(a.text)}<div class="meta">${esc(a.author)} · ${esc(a.created_at)}</div></span><button class="btn sm danger" data-d="${a.id}">Delete</button></div>`).join("") || '<div class="muted small">None.</div>'}</div></div></div>`;
  frm("af", async () => { if (await act(() => POST("/api/admin/announce", { text: val("a_t") }), "Posted")) ROUTES["a/announce"](el); });
  $$("[data-d]", el).forEach(b => b.onclick = async () => { await act(() => DEL("/api/admin/announce/" + b.dataset.d)); ROUTES["a/announce"](el); });
};

/* ---------- settings */
ROUTES["a/settings"] = async el => {
  const s = await GET("/api/admin/settings");
  el.innerHTML = `<div class="page-head"><div><h1>Settings</h1></div></div><div class="grid g2">
  <div class="stack"><div class="card"><h3>Plan &amp; sign-up</h3><form class="form" id="gf"><label class="f">Default plan start date<input type="date" id="g_start" value="${esc(s.start_date)}"></label><label class="chk"><input type="checkbox" id="g_signup" ${s.allow_signup ? "checked" : ""}><span>Allow students to create their own accounts</span></label><button class="btn primary" style="align-self:start">Save</button></form></div>
  <div class="card"><h3>AI tutor (language model)</h3><p class="small muted" style="margin-top:0">Current mode: <b>${s.active_mode === "llm" ? "connected · " + esc(s.active_model) : "offline tutor (no key)"}</b>${s.env_key ? " · key found in environment" : ""}. The key is stored on the server and never shown again.</p>
  <form class="form" id="lf"><label class="f">Provider<select id="l_p">${sel(s.llm_provider, ["auto", "openrouter", "anthropic", "openai"])}</select></label><label class="f">API key ${s.llm_key_set ? "(a key is saved; type to replace)" : ""}<input type="password" id="l_k" autocomplete="off" placeholder="sk-…"></label>
  <label class="f">Model (blank = default; OpenRouter example: openai/gpt-4o-mini)<input type="text" id="l_m" value="${esc(s.llm_model)}"></label><label class="f">Base URL (OpenAI-compatible only, e.g. a local server)<input type="text" id="l_b" value="${esc(s.llm_base)}"></label>
  <div class="row"><button class="btn primary">Save</button><button type="button" class="btn" id="l_test">Test the AI</button>${s.llm_key_set ? '<button type="button" class="btn danger" id="l_clear">Remove saved key</button>' : ""}</div><div id="l_out"></div></form></div></div>
  <div class="stack"><div class="card"><h3>Reminder delivery</h3><p class="small muted" style="margin-top:0">Students pick their own channels on their Account page. ntfy works with no setup. Telegram and email need the details below.</p>
  <form class="form" id="rf"><label class="f">ntfy server<input type="text" id="r_ntfy" value="${esc(s.ntfy_server)}"></label>
  <label class="f">Telegram bot token ${s.telegram_token_set ? "(saved; type to replace)" : ""}<input type="password" id="r_tg" autocomplete="off"></label>
  <div class="form cols"><label class="f">SMTP host<input type="text" id="r_sh" value="${esc(s.smtp_host)}"></label><label class="f">SMTP port<input type="text" id="r_sp" value="${esc(s.smtp_port)}"></label><label class="f">SMTP user<input type="text" id="r_su" value="${esc(s.smtp_user)}"></label><label class="f">SMTP password ${s.smtp_pass_set ? "(saved)" : ""}<input type="password" id="r_sw" autocomplete="off"></label></div>
  <label class="f">From address<input type="text" id="r_sf" value="${esc(s.smtp_from)}"></label><button class="btn primary" style="align-self:start">Save</button></form></div>
  <div class="card"><h3>Code runner</h3><p class="small" style="margin:0">${s.runner ? '<span class="pill good">On</span> Practice problems can be run in the browser.' : '<span class="pill warn">Off</span> Set the environment variable ENABLE_CODE_RUNNER=1 to turn it on.'} Student code runs on this machine with time and memory limits, but it is <b>not a hardened sandbox</b>. Only enable it for people you trust, or run the app inside Docker.</p></div></div></div>`;
  frm("gf", async () => { await act(() => PUT("/api/admin/settings", { start_date: val("g_start"), allow_signup: chk("g_signup") }), "Saved"); });
  const saveL = () => PUT("/api/admin/settings", { llm_provider: val("l_p"), llm_model: val("l_m"), llm_base: val("l_b"), llm_key: val("l_k") || undefined });
  frm("lf", async () => { if (await act(saveL, "Saved")) ROUTES["a/settings"](el); });
  $("#l_test").onclick = async () => { if (!await act(saveL)) return; $("#l_out").innerHTML = '<div class="muted small">Asking…</div>'; try { const r = await POST("/api/admin/ai-test"); $("#l_out").innerHTML = `<div class="note ${r.mode === "llm" ? "good" : "warn"}"><b>${r.mode === "llm" ? "Connected" : "Offline fallback"}</b><div class="md">${md(r.reply)}</div></div>`; } catch (e) { $("#l_out").innerHTML = `<div class="note bad">${esc(e.message)}</div>`; } };
  const cl = $("#l_clear"); if (cl) cl.onclick = async () => { await act(() => PUT("/api/admin/settings", { clear_llm_key: true }), "Key removed"); ROUTES["a/settings"](el); };
  frm("rf", async () => { if (await act(() => PUT("/api/admin/settings", { ntfy_server: val("r_ntfy"), telegram_token: val("r_tg") || undefined, smtp_host: val("r_sh"), smtp_port: val("r_sp"), smtp_user: val("r_su"), smtp_pass: val("r_sw") || undefined, smtp_from: val("r_sf") }), "Saved")) ROUTES["a/settings"](el); });
};
