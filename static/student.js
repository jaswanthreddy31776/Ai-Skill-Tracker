/* Student pages */
function dayTitle(d, cm) {
  if (d.proj) return "Mini-project + DSA test";
  if (d.buffer) return "Revision & catch-up day";
  return cm[d.cid]?.name || "Study";
}
function blockLabels(d) {
  if (d.proj) return { v: "Plan and design the mini-project", c: "Build it and push to GitHub", d: "DSA test (timed)", r: "Write the README and explain it aloud" };
  if (d.buffer) return { v: "Finish any unwatched videos", c: "Redo the hardest coding tasks", d: "DSA and placement practice", r: "Revise notes and interview answers" };
  return { v: "Watch the lecture for this concept", c: "Code everything yourself, no copy-paste", d: "Solve DSA / placement problems", r: "Revise notes, push to GitHub" };
}

/* ================= TODAY ================= */
ROUTES.today = async (el, args) => {
  await loadStudent();
  const cm = conceptMap(), today = iso(new Date());
  const first = S.plan[0], last = S.plan[S.plan.length - 1];
  let date = args[0] && /^\d{4}-\d{2}-\d{2}$/.test(args[0]) ? args[0] : today;
  const wd = (parseISO(date).getDay() + 6) % 7;
  const d = S.byDate[date];
  const doneCount = S.plan.filter(dayDone).length;
  let html = `<div class="page-head"><div><h1>${date === today ? "Today" : fmtDate(date)}</h1><p>${fmtDate(date)} · ${S.plan.length ? `${doneCount} of ${S.plan.length} study days complete (${pct(doneCount, S.plan.length)}%)` : ""}</p></div>
    <div class="row"><a class="btn sm" href="#/today/${iso(new Date(parseISO(date).getTime() - 864e5))}">← Prev</a><a class="btn sm" href="#/today">Today</a><a class="btn sm" href="#/today/${iso(new Date(parseISO(date).getTime() + 864e5))}">Next →</a></div></div>`;
  for (const a of S.summary.announcements || []) html += `<div class="note" style="margin-bottom:12px"><b>${esc(a.author)}:</b> ${esc(a.text)}</div>`;
  let main = "";
  if (wd === 6) {
    const nxt = S.plan.find(x => x.date > date);
    main = `<div class="hero rest"><div class="eyebrow">Sunday</div><h1>No schedule today. Rest.</h1><p style="margin:0">Sunday is free: no study blocks and no reminder. Sleep, exercise, meet people. Your next study day is ${nxt ? fmtDate(nxt.date) : "—"}.</p>
      ${nxt ? `<div style="margin-top:14px"><a class="btn primary" href="#/today/${nxt.date}">See ${fmtDate(nxt.date)}</a></div>` : ""}</div>`;
    el.innerHTML = html + main + weekStrip(date, today) ; return;
  }
  if (!d) {
    if (first && date < first.date) main = `<div class="hero"><div class="eyebrow">Before day 1</div><h1>Your plan starts on ${fmtDate(first.date)}</h1><p style="margin:0">Until then, look around the roadmap and add your video links.</p><div style="margin-top:14px"><a class="btn primary" href="#/today/${first.date}">Preview day 1</a></div></div>`;
    else if (last && date > last.date) main = `<div class="hero"><div class="eyebrow">Plan finished</div><h1>You reached the end of the roadmap</h1><p style="margin:0">Keep doing mock interviews and polish your portfolio.</p></div>`;
    else main = `<div class="card empty">No plan for this date.</div>`;
    el.innerHTML = html + main; return;
  }
  const cfg = dayCfg(d.key), sl = slots(cfg), lab = blockLabels(d), m = maskOf(d.key);
  const c = d.cid ? cm[d.cid] : null, ph = (S.content.phases.find(p => p.id === d.phase) || {});
  const placement = d.pcid ? cm[d.pcid] : null;
  const title = dayTitle(d, cm);
  const done = dayDone(d);
  main = `<div class="two"><div class="stack">
    <div class="hero ${d.proj ? "mini" : ""}"><div class="eyebrow">Day ${d.i + 1} of ${S.plan.length} · ${esc(ph.name || "")} · Week ${d.wip + 1}</div>
      <h1>${esc(title)}${c && d.n > 1 ? ` <span class="small" style="opacity:.8">(part ${d.k + 1} of ${d.n})</span>` : ""}</h1>
      ${c ? `<div class="small" style="opacity:.9;margin-bottom:8px">${esc(c.skill.name)} · learn these sub-concepts today:</div><div class="chips">${subs(c.topics).map(t => `<span class="chip sub">${esc(t)}</span>`).join("")}</div>`
        : d.proj ? `<p style="margin:0">Project: ${esc(ph.project || "Build something small with this week's skills")}. Then take a DSA test.</p>` : `<p style="margin:0">No new topic. Catch up, revise and strengthen weak areas.</p>`}
      <div class="row" style="margin-top:14px"><b class="mono" style="font-size:18px">${hm(totalMin(cfg))} today</b><span class="small" style="opacity:.85">${sl.length ? sl[0].from + " – " + sl[sl.length - 1].to : "no blocks"}</span>
        ${c ? `<a class="btn primary" href="#/topic/${c.id}">Open lesson, video &amp; practice →</a>` : ""}</div></div>
    ${placement ? `<div class="card"><div class="eyebrow">Placement track (inside your DSA block)</div><h3><a href="#/topic/${placement.id}" style="text-decoration:none">${esc(placement.name)}</a></h3><div class="small muted">${esc(placement.skill.name)} — one topic per week</div></div>` : ""}
    <div class="card"><div class="row between"><h3>Today's study blocks</h3>${done ? '<span class="pill good">Day complete</span>' : '<span class="pill warn">In progress</span>'}</div>
      <div class="stack">${sl.map(s => `<label class="slot ${m & s.bit ? "done" : ""}"><input type="checkbox" class="chk-in" data-bit="${s.bit}" ${m & s.bit ? "checked" : ""} style="width:20px;height:20px;accent-color:var(--good)">
        <span><b>${esc(s.label)} · ${s.minutes} min</b><span class="small muted">${esc(lab[s.k])}</span></span><span class="t">${s.from}–${s.to}</span></label>`).join("") || '<div class="empty">All blocks are set to 0 minutes.</div>'}</div>
      <p class="tiny muted" style="margin:10px 0 0">A day counts as complete when Video and Coding are ticked.</p></div>
    ${c ? probsCard() : ""}
  </div><div class="stack">
    <div class="card"><h3>Adjust today's timing</h3><p class="small muted" style="margin-top:0">Change when you start and how long each block is. Applies only to ${fmtDate(date)}.</p>
      <div class="form" id="adj"><label class="f">Start time<input type="time" id="a_start" value="${cfg.start}"></label>
      <div class="row">${BLOCKS.map(([k, l]) => `<label class="f" style="width:calc(50% - 5px)">${l.split(" ")[0]} (min)<input class="mins" style="width:100%!important" type="number" min="0" max="480" step="5" id="a_${k}" value="${cfg[k]}"></label>`).join("")}</div>
      <div class="row"><span class="mono small" id="a_tot"></span></div>
      <div class="row"><button class="btn primary sm" id="a_save">Save for this day</button><button class="btn sm" id="a_def">Make default for all days</button><button class="btn sm" id="a_reset">Reset day</button></div></div></div>
    ${weekStrip(date, today)}
    ${catchUp(today, d)}
  </div></div>`;
  el.innerHTML = html + main;
  if (c) loadToday(c.id);
  $$(".chk-in", el).forEach(i => i.onchange = async () => { try { const was = dayDone(d); await setBits(d.key, +i.dataset.bit, i.checked); if (!was && dayDone(d)) { confetti(); toast("Day complete! Great work 🎉"); } ROUTES.today(el, args.length ? args : []); } catch (e) { i.checked = !i.checked; } });
  const read = () => ({ start: $("#a_start").value || "07:00", ...Object.fromEntries(BLOCKS.map(([k]) => [k, Math.max(0, Math.min(480, +$("#a_" + k).value || 0))])) });
  const tot = () => { const r = read(); $("#a_tot").textContent = "Total: " + hm(totalMin(r)); };
  $$("#adj input").forEach(i => i.oninput = tot); tot();
  $("#a_save").onclick = async () => { if (await act(() => PUT("/api/dayplan/" + d.key, read()), "Saved for this day")) { S.dayPlans[d.key] = read(); ROUTES.today(el, args); } };
  $("#a_reset").onclick = async () => { if (await act(() => DEL("/api/dayplan/" + d.key), "Back to your default")) { delete S.dayPlans[d.key]; ROUTES.today(el, args); } };
  $("#a_def").onclick = async () => { const r = await act(() => PUT("/api/account", { defaults: read() }), "Saved as your default day"); if (r) { S.defaults = r.user.defaults; ROUTES.today(el, args); } };
};
function probsCard() {
  return `<div class="card"><h3>Practice today</h3><div class="stack" id="pl"><div class="muted small">Loading…</div></div></div>`;
}
async function loadToday(cid) {
  try {
    const r = await GET("/api/concept/" + cid), box = $("#pl"); if (!box) return;
    box.innerHTML = r.problems.length ? r.problems.slice(0, 4).map(probItem).join("") : '<div class="muted small">No coding problems linked to this concept yet. Ask your admin to add some.</div>';
  } catch (e) { /* ignore */ }
}
function probItem(p) {
  return `<a class="item" href="#/problem/${p.id}"><span class="tick ${p.solved ? "on" : ""}">${p.solved ? "✓" : ""}</span><span class="grow"><b>${esc(p.title)}</b></span><span class="small diff-${p.difficulty}">${p.difficulty}</span></a>`;
}
function weekStrip(date, today) {
  const d0 = parseISO(date), mon = new Date(d0.getTime() - ((d0.getDay() + 6) % 7) * 864e5);
  const cm = conceptMap();
  return `<div class="card"><h3>This week</h3><div class="week">${Array.from({ length: 7 }, (_, i) => {
    const dt = iso(new Date(mon.getTime() + i * 864e5)), x = S.byDate[dt];
    if (i === 6) return `<a class="sun" href="#/today/${dt}"><b>Sun</b><span>Rest</span></a>`;
    return `<a class="${dt === today ? "today" : ""} ${x && dayDone(x) ? "done" : ""}" href="#/today/${dt}"><b>${DAYS[i]}</b><span>${x ? (x.proj ? "Project" : x.buffer ? "Revise" : esc((cm[x.cid]?.name || "").split(/[:,&]/)[0])) : "–"}</span><span class="mono">${x ? hm(totalMin(dayCfg(x.key))).replace(" ", "") : ""}</span></a>`;
  }).join("")}</div></div>`;
}
function catchUp(today, cur) {
  const late = S.plan.filter(x => x.date < today && !dayDone(x) && x !== cur).slice(-5);
  if (!late.length) return "";
  const cm = conceptMap();
  return `<div class="card"><h3>Catch up</h3><div class="stack">${late.map(x => `<a class="item" href="#/today/${x.date}"><span class="grow"><b>${esc(dayTitle(x, cm))}</b><div class="meta">${fmtDate(x.date)}</div></span><span class="pill warn">Not done</span></a>`).join("")}</div></div>`;
}

/* ================= ROADMAP ================= */
ROUTES.roadmap = async el => {
  await loadStudent();
  const total = S.plan.length, done = S.plan.filter(dayDone).length, weeks = new Set(S.plan.map(d => d.week)).size;
  const today = iso(new Date()); const cur = S.plan.find(d => d.date >= today) || S.plan[S.plan.length - 1];
  const kv = (await GET("/api/guide"));
  el.innerHTML = `<div class="page-head"><div><h1>Roadmap</h1><p>The overall flow: ${weeks} weeks, ${S.content.phases.filter(p => p.kind === "main").length} phases, one placement track running alongside.</p></div></div>
  <div class="grid g4" style="margin-bottom:16px"><div class="stat"><b>${pct(done, total)}%</b><span class="small muted">overall</span></div><div class="stat"><b>${done}/${total}</b><span class="small muted">study days done</span></div>
  <div class="stat"><b>${cur ? cur.week + 1 : "–"}/${weeks}</b><span class="small muted">current week</span></div><div class="stat"><b>${S.plan[0] ? fmtDate(S.plan[0].date) : ""}</b><span class="small muted">start date</span></div></div>
  <div class="card" style="margin-bottom:16px"><h3>${weeks}-week map</h3><div class="weeks">${Array.from({ length: weeks }, (_, w) => { const ds = S.plan.filter(d => d.week === w), p = ds[0]; const idx = S.content.phases.findIndex(x => x.id === p?.phase); const full = ds.length && ds.every(dayDone); return `<i class="${full ? "on" : ""}" style="--pc:${pcolor(idx)}" title="Week ${w + 1}: ${esc(S.content.phases[idx]?.name || "")}">${w + 1}</i>`; }).join("")}</div>
  <p class="tiny muted" style="margin:8px 0 0">Coloured box = week fully done.</p></div>
  <div class="stack">${S.content.phases.filter(p => p.kind === "main").map((p, i) => {
    const ds = S.plan.filter(d => d.phase === p.id), dn = ds.filter(dayDone).length, wk = new Set(ds.map(d => d.week)).size;
    const cmap = conceptMap(); const concepts = p.skills.flatMap(s => s.concepts);
    return `<details class="phase" style="--pc:${pcolor(i)}" ${cur && cur.phase === p.id ? "open" : ""}><summary><div class="grow"><div class="eyebrow">Phase ${i + 1} · ${wk} weeks</div><h3>${esc(p.name)}</h3>
      <div class="bar good" style="margin-top:8px"><i style="width:${pct(dn, ds.length)}%"></i></div></div><span class="mono">${pct(dn, ds.length)}%</span></summary>
      <div class="body"><div class="small"><b>Goal:</b> ${esc(p.goal || p.outcome || "")}</div>${p.project ? `<div class="small"><b>Mini-project:</b> ${esc(p.project)}</div>` : ""}
      ${p.skills.map(s => `<div class="item" style="flex-direction:column;align-items:stretch;gap:6px"><div class="row between"><b>${esc(s.name)}</b><span class="tiny muted">${s.concepts.length} concepts</span></div><div class="chips">${s.concepts.map(c => `<a class="chip" style="text-decoration:none;color:inherit;${conceptDone(c.id, c.days) ? "background:var(--good-soft)" : ""}" href="#/topic/${c.id}">${conceptDone(c.id, c.days) ? "✓ " : ""}${esc(c.name)}</a>`).join("")}</div></div>`).join("")}</div></details>`;
  }).join("")}
  ${S.content.phases.filter(p => p.kind !== "main").map(p => `<details class="phase" style="--pc:var(--c9)"><summary><div class="grow"><div class="eyebrow">Parallel track · 60 min of every DSA block</div><h3>${esc(p.name)}</h3></div></summary><div class="body">${p.skills.map(s => `<div class="item" style="flex-direction:column;align-items:stretch"><b>${esc(s.name)}</b><div class="chips">${s.concepts.map(c => `<a class="chip" style="text-decoration:none;color:inherit" href="#/topic/${c.id}">${esc(c.name)}</a>`).join("")}</div></div>`).join("")}</div></details>`).join("")}</div>
  ${(kv.PORT || []).length ? `<div class="card" style="margin-top:16px"><h3>Portfolio projects to finish</h3><div class="grid g2">${kv.PORT.map(p => `<div class="item" style="flex-direction:column;align-items:flex-start;gap:2px"><b>${esc(p[0])}</b><span class="small muted">${esc(p[1])}</span><span class="pill ${p[2] === "Essential" ? "acc" : ""}">${esc(p[2])}</span></div>`).join("")}</div></div>` : ""}`;
};

/* ================= SKILLS ================= */
ROUTES.skills = async el => {
  await loadStudent();
  el.innerHTML = `<div class="page-head"><div><h1>Skills &amp; concepts</h1><p>Every skill breaks into concepts. Open a concept for the lesson, your video, practice problems and the flow.</p></div><div style="min-width:240px"><input type="text" id="q" placeholder="Search a concept or sub-concept…"></div></div><div class="stack" id="tree"></div>`;
  const draw = () => {
    const q = $("#q").value.trim().toLowerCase();
    $("#tree").innerHTML = S.content.phases.map((p, i) => {
      const sk = p.skills.map(s => {
        const cs = s.concepts.filter(c => !q || (c.name + " " + c.topics + " " + s.name).toLowerCase().includes(q)); if (!cs.length) return "";
        const dn = cs.filter(c => conceptDone(c.id, c.days)).length, best = S.summary.quiz?.[s.id]?.best;
        return `<details class="skill" ${q ? "open" : ""}><summary><span><b>${esc(s.name)}</b> <span class="tiny muted">${dn}/${cs.length} done</span></span><span class="row">${s.nq ? `<a class="btn sm" href="#/test/${s.id}">Test${best != null ? ` · best ${best}%` : ""}</a>` : ""}${s.ni ? `<a class="btn sm" href="#/interview/${s.id}">Interview Q</a>` : ""}</span></summary>
          <div class="cl">${cs.map(c => `<a class="crow" href="#/topic/${c.id}"><span class="tick ${conceptDone(c.id, c.days) ? "on" : ""}">${conceptDone(c.id, c.days) ? "✓" : ""}</span><span class="grow"><b>${esc(c.name)}</b><div class="tiny muted">${esc(subs(c.topics).slice(0, 4).join(" · "))}</div></span>${c.videos ? '<span class="pill acc">video</span>' : ""}<span class="tiny muted">${c.days}d</span></a>`).join("")}</div></details>`;
      }).join("");
      return sk ? `<details class="phase" style="--pc:${pcolor(i)}" ${q || i === 0 ? "open" : ""}><summary><div class="grow"><div class="eyebrow">${p.kind === "main" ? "Phase " + (i + 1) : "Placement track"}</div><h3>${esc(p.name)}</h3></div></summary><div class="body">${sk}</div></details>` : "";
    }).join("") || '<div class="empty">Nothing matches.</div>';
  };
  $("#q").oninput = debounce(draw, 150); draw();
};

/* ================= TOPIC ================= */
ROUTES.topic = async (el, [id]) => {
  const r = await GET("/api/concept/" + id);
  S.ctx = +id;
  const { concept: c, skill: s, phase: p, flow } = r;
  const cm = S.content ? conceptMap() : {};
  const keys = conceptKeys(c.id, c.days), isDone = keys.every(k => (maskOf(k) & 3) === 3);
  const idx = flow.concepts.findIndex(x => x.id === c.id), prev = flow.concepts[idx - 1], next = flow.concepts[idx + 1];
  let vsel = 0;
  const vids = r.videos;
  el.innerHTML = `<div class="crumbs"><a href="#/skills">Skills</a>›<span>${esc(p.name)}</span>›<span>${esc(s.name)}</span></div>
  <div class="page-head"><div><h1>${esc(c.name)}</h1><p>${c.days} day${c.days > 1 ? "s" : ""} · ${flow.concepts.length} concepts in ${esc(s.name)}</p></div>
    <div class="row"><button class="btn ${isDone ? "" : "good"}" id="markdone">${isDone ? "✓ Completed (undo)" : "Mark concept complete"}</button><button class="btn" id="askai">✦ Ask AI about this</button></div></div>
  <div class="two"><div class="stack">
    <div class="card"><h3>What's inside this concept</h3><div class="chips">${subs(c.topics).map(t => `<span class="chip sub">${esc(t)}</span>`).join("") || '<span class="muted small">No sub-concepts listed.</span>'}</div></div>
    <div class="card"><div class="row between"><h3>Video lecture</h3><span class="tiny muted">Your video is saved here and shows every time you open this page</span></div>
      <div id="vwrap"></div>
      <div class="sep"></div><div id="vlist" class="vlist"></div>
      <form id="vform" class="form" style="margin-top:12px"><div class="eyebrow" id="vtitle">Add the video you are watching</div>
        <input type="url" id="vurl" placeholder="Paste a YouTube / video link (https://…)" required><input type="text" id="vname" placeholder="Title (optional, e.g. Corey Schafer – Functions)" maxlength="120">
        <div class="row"><button class="btn primary sm" id="vsave">Save video</button><button class="btn sm hide" type="button" id="vcancel">Cancel edit</button></div></form>
      ${s.primary || s.backup ? `<p class="tiny muted" style="margin:10px 0 0">Suggested channels: ${esc([s.primary, s.backup].filter(Boolean).join(" · "))}${s.docs ? ` · <a href="${esc(s.docs)}" target="_blank" rel="noopener">docs</a>` : ""}</p>` : ""}</div>
    <div class="card"><h3>Lesson</h3><div class="md">${md(c.lesson || "")}</div></div>
    <div class="card"><h3>My notes</h3><textarea id="note" placeholder="Your own notes for this concept (saved automatically)…" maxlength="20000">${esc(r.note)}</textarea><div class="tiny muted" id="nstat" style="margin-top:4px">&nbsp;</div></div>
    <div class="card"><div class="row between"><h3>Practice problems</h3><a class="btn sm" href="#/practice">All problems</a></div><div class="stack">${r.problems.length ? r.problems.map(probItem).join("") : '<div class="muted small">No problems linked yet.</div>'}</div></div>
  </div>
  <div class="stack">
    <div class="card"><h3>Overall flow</h3>
      <div class="eyebrow">Phases</div><div class="phase-route" style="margin:6px 0 14px">${flow.phases.filter(x => x.kind === "main").map((x, i) => `<a class="${x.id === p.id ? "here" : ""}" href="#/roadmap">${i + 1}. ${esc(x.name)}</a>`).join("")}</div>
      <div class="eyebrow">Skills in this phase</div><div class="phase-route" style="margin:6px 0 14px">${flow.skills.map(x => `<span class="${x.id === s.id ? "pill acc" : "pill"}">${esc(x.name)}</span>`).join("")}</div>
      <div class="eyebrow" style="margin-bottom:8px">${esc(s.name)}: step by step</div>
      <div class="flowbox">${flow.concepts.map((x, i) => { const dn = conceptDone(x.id, x.days); return `<div class="fstep ${x.id === c.id ? "here" : ""} ${dn ? "done" : ""}"><span class="dot">${dn ? "✓" : i + 1}</span><a href="#/topic/${x.id}">${esc(x.name)}</a></div>`; }).join("")}</div>
      <div class="row between" style="margin-top:6px">${prev ? `<a class="btn sm" href="#/topic/${prev.id}">← ${esc(prev.name.slice(0, 22))}</a>` : "<span></span>"}${next ? `<a class="btn sm" href="#/topic/${next.id}">${esc(next.name.slice(0, 22))} →</a>` : ""}</div></div>
    <div class="card"><h3>Check yourself</h3><div class="stack">
      ${s.nq ? `<a class="item" href="#/test/${s.id}"><span class="grow"><b>${esc(s.name)} test</b><div class="meta">${s.nq} questions${s.best != null ? " · best " + s.best + "%" : ""}</div></span>→</a>` : ""}
      <a class="item" href="#/interview/${s.id}"><span class="grow"><b>Interview questions</b><div class="meta">${r.interviews.length} questions with model answers</div></span>→</a></div></div>
    ${p.project ? `<div class="card"><h3>Phase project</h3><p class="small" style="margin:0">${esc(p.project)}</p></div>` : ""}
  </div></div>`;
  $("#askai").onclick = () => { const d = $("#drawer"); if (d && !d.firstChild) openChat(); };
  $("#markdone").onclick = async () => {
    try { for (const k of keys) await setBits(k, 3, !isDone); toast(isDone ? "Marked as not done" : "Concept complete. Nice work!"); ROUTES.topic(el, [id]); } catch (e) { /* toast shown */ }
  };
  /* video player: shows the first saved video, my own first */
  let editing = null;
  const drawVideos = () => {
    const w = $("#vwrap"), cur = vids[vsel];
    if (!cur) { w.innerHTML = '<div class="empty" style="border:1px dashed var(--line);border-radius:12px">No video saved for this concept yet.<br>Paste the link of the lecture you are watching below.</div>'; }
    else if (cur.kind === "youtube") w.innerHTML = `<div class="player"><iframe src="${esc(cur.embed)}" title="${esc(cur.title || c.name)}" allow="accelerometer; encrypted-media; picture-in-picture; fullscreen" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe></div>`;
    else if (cur.kind === "file") w.innerHTML = `<div class="player"><video controls src="${esc(cur.embed)}"></video></div>`;
    else w.innerHTML = `<div class="note">This site cannot be played inside the page. <a href="${esc(cur.url)}" target="_blank" rel="noopener noreferrer">Open the video in a new tab →</a></div>`;
    $("#vlist").innerHTML = vids.map((v, i) => `<div class="vitem ${i === vsel ? "on" : ""}" data-i="${i}"><span class="grow"><b>${esc(v.title || v.url.slice(0, 50))}</b><div class="tiny muted">${v.owner === "me" ? "Saved by you" : v.owner === "admin" ? "Recommended" : "Other student"} · ${esc(v.url.replace(/^https?:\/\//, "").slice(0, 46))}</div></span>
      ${v.can_edit ? `<button class="btn sm" data-edit="${i}">Change link</button><button class="btn sm danger" data-del="${i}">Remove</button>` : ""}</div>`).join("");
    $$(".vitem", el).forEach(n => n.onclick = ev => { if (ev.target.closest("button")) return; vsel = +n.dataset.i; drawVideos(); });
    $$("[data-edit]", el).forEach(b => b.onclick = () => { editing = vids[+b.dataset.edit]; $("#vurl").value = editing.url; $("#vname").value = editing.title; $("#vtitle").textContent = "Change this video's link"; $("#vcancel").classList.remove("hide"); $("#vurl").focus(); });
    $$("[data-del]", el).forEach(b => b.onclick = async () => { const v = vids[+b.dataset.del]; if (await act(() => DEL("/api/videos/" + v.id), "Video removed")) { vids.splice(+b.dataset.del, 1); vsel = 0; drawVideos(); } });
  };
  $("#vcancel").onclick = () => { editing = null; $("#vform").reset(); $("#vtitle").textContent = "Add the video you are watching"; $("#vcancel").classList.add("hide"); };
  $("#vform").onsubmit = async ev => {
    ev.preventDefault(); const body = { url: $("#vurl").value.trim(), title: $("#vname").value.trim() };
    const res = await act(() => editing ? PUT("/api/videos/" + editing.id, body) : POST(`/api/concept/${c.id}/videos`, body), editing ? "Video link updated" : "Video saved");
    if (!res) return;
    if (editing) { Object.assign(vids.find(v => v.id === editing.id), res.video); } else { const first = vids.findIndex(v => v.owner !== "me"); vids.splice(first < 0 ? vids.length : first, 0, res.video); vsel = first < 0 ? vids.length - 1 : first; }
    $("#vcancel").onclick(); drawVideos();
  };
  drawVideos();
  const save = debounce(async () => { try { await PUT(`/api/concept/${c.id}/note`, { text: $("#note").value }); $("#nstat").textContent = "Saved"; } catch (e) { $("#nstat").textContent = "Could not save"; } }, 700);
  $("#note").oninput = () => { $("#nstat").textContent = "Saving…"; save(); };
};

/* ================= PRACTICE ================= */
ROUTES.practice = async el => {
  const r = await GET("/api/problems");
  const skills = [...new Map(r.problems.map(p => [p.skill_id, p.skill])).entries()];
  const solved = r.problems.filter(p => p.solved).length;
  el.innerHTML = `<div class="page-head"><div><h1>Coding practice</h1><p>${solved} of ${r.problems.length} solved. Write Python in the editor and run it against test cases.</p></div></div>
  <div class="card" style="margin-bottom:16px"><div class="row"><div class="grow"><div class="bar good"><i style="width:${pct(solved, r.problems.length)}%"></i></div></div><b class="mono">${pct(solved, r.problems.length)}%</b></div>
  <div class="form cols" style="margin-top:12px"><label class="f">Skill<select id="fs"><option value="">All skills</option>${skills.map(([i, n]) => `<option value="${i}">${esc(n)}</option>`).join("")}</select></label>
  <label class="f">Difficulty<select id="fd"><option value="">Any</option><option>Easy</option><option>Medium</option><option>Hard</option></select></label>
  <label class="f">Status<select id="fx"><option value="">All</option><option value="0">Not solved</option><option value="1">Solved</option></select></label></div></div>
  <div class="stack" id="plist"></div>`;
  const draw = () => {
    const fs = $("#fs").value, fd = $("#fd").value, fx = $("#fx").value;
    const rows = r.problems.filter(p => (!fs || p.skill_id == fs) && (!fd || p.difficulty === fd) && (fx === "" || (fx === "1") === p.solved));
    $("#plist").innerHTML = rows.map(p => `<a class="item" href="#/problem/${p.id}"><span class="tick ${p.solved ? "on" : ""}">${p.solved ? "✓" : ""}</span><span class="grow"><b>${esc(p.title)}</b><div class="meta">${esc(p.skill)}${p.concept ? " · " + esc(p.concept) : ""}</div></span><span class="small diff-${p.difficulty}">${p.difficulty}</span></a>`).join("") || '<div class="empty">No problems match.</div>';
  };
  ["fs", "fd", "fx"].forEach(i => $("#" + i).onchange = draw); draw();
};

ROUTES.problem = async (el, [id]) => {
  const r = await GET("/api/problems/" + id), p = r.problem;
  el.innerHTML = `<div class="crumbs"><a href="#/practice">Practice</a>›<span>${esc(p.title)}</span></div>
  <div class="page-head"><div><h1>${esc(p.title)}</h1><p><span class="diff-${p.difficulty}">${p.difficulty}</span> · ${p.ntests} test cases · function <span class="kbd">${esc(p.fn)}</span> ${p.solved ? '· <span class="pill good">Solved</span>' : ""}</p></div>
    <div class="row">${p.link ? `<a class="btn sm" href="${esc(p.link)}" target="_blank" rel="noopener noreferrer">Open on LeetCode ↗</a>` : ""}<button class="btn sm" id="mark">${p.solved ? "Mark unsolved" : "Mark solved"}</button></div></div>
  <div class="two rev"><div class="card"><h3>Problem</h3><div class="md">${md(p.statement)}</div></div>
  <div class="stack"><div class="card"><div class="row between"><h3>Your solution</h3><button class="btn sm" id="reset">Reset to starter</button></div>
    <textarea class="code" id="code" spellcheck="false" autocapitalize="off" autocomplete="off">${esc(p.code || p.starter)}</textarea>
    <div class="row" style="margin-top:10px"><button class="btn primary" id="run" ${r.runner ? "" : "disabled"}>▶ Run tests</button><button class="btn" id="sol">Show reference solution</button></div>
    ${r.runner ? "" : '<div class="note warn" style="margin-top:10px">The code runner is switched off on this server, so you can write code here but not run it. Run it in your own editor, then tick “Mark solved”.</div>'}
    <div id="out" style="margin-top:12px"></div></div></div></div>`;
  const ta = $("#code");
  ta.addEventListener("keydown", e => { if (e.key === "Tab") { e.preventDefault(); const s = ta.selectionStart; ta.setRangeText("    ", s, ta.selectionEnd, "end"); } });
  $("#reset").onclick = () => { ta.value = p.starter; };
  $("#mark").onclick = async () => { if (await act(() => POST(`/api/problems/${id}/solved`, { solved: !p.solved }))) ROUTES.problem(el, [id]); };
  $("#run").onclick = async () => {
    const out = $("#out"); out.innerHTML = '<div class="muted small">Running…</div>'; $("#run").disabled = true;
    try {
      const x = await POST(`/api/problems/${id}/run`, { code: ta.value });
      if (x.error) out.innerHTML = `<div class="note bad"><b>Error:</b> <span class="mono">${esc(x.error)}</span></div>`;
      else out.innerHTML = `<div class="note ${x.passed ? "good" : "warn"}" style="margin-bottom:8px"><b>${x.passed ? "All tests passed. 🎉" : x.results.filter(t => t.ok).length + " of " + x.results.length + " tests passed"}</b></div>
        <div class="res">${x.results.map(t => `<div class="${t.ok ? "ok" : "no"}">${t.ok ? "✓" : "✗"} input ${esc(t.args)}<br>${t.ok ? "" : `expected ${esc(t.expected)}<br>got ${esc(t.got)}`}</div>`).join("")}${x.stdout ? `<div>print output:<br>${esc(x.stdout)}</div>` : ""}</div>`;
      if (x.passed) toast("Solved! Saved to your progress.");
    } catch (e) { out.innerHTML = `<div class="note bad">${esc(e.message)}</div>`; }
    $("#run").disabled = false;
  };
  $("#sol").onclick = async () => {
    const x = await act(() => GET(`/api/problems/${id}/solution`)); if (!x) return;
    $("#out").innerHTML = `<div class="eyebrow">Reference solution</div><pre class="mono" style="background:var(--code);color:var(--code-ink);padding:12px;border-radius:10px;overflow:auto;font-size:13px">${esc(x.solution || "No reference solution.")}</pre>`;
  };
};

/* ================= TESTS ================= */
ROUTES.tests = async el => {
  await loadStudent();
  const skills = S.content.phases.flatMap(p => p.skills.filter(s => s.nq).map(s => ({ ...s, ph: p })));
  const all = Object.values(S.summary.quiz || {}).filter(q => q.n);
  el.innerHTML = `<div class="page-head"><div><h1>Tests</h1><p>One multiple-choice test per skill. Your best score is saved.</p></div><a class="btn primary" href="#/test/mix">Mixed test · 10 random questions</a></div>
  <div class="grid g3">${skills.map(s => { const q = S.summary.quiz?.[s.id]; return `<a class="item" href="#/test/${s.id}" style="flex-direction:column;align-items:flex-start;gap:4px"><div class="eyebrow">${esc(s.ph.name)}</div><b>${esc(s.name)}</b><div class="row"><span class="small muted">${s.nq} questions</span>${q ? `<span class="pill ${q.best >= 70 ? "good" : "warn"}">best ${q.best}%</span>` : '<span class="pill">not taken</span>'}</div></a>`; }).join("")}</div>`;
};
ROUTES.test = async (el, [id]) => {
  const t = await GET("/api/quiz/" + id); const ans = {};
  const draw = () => {
    el.innerHTML = `<div class="crumbs"><a href="#/tests">Tests</a>›<span>${esc(t.title)}</span></div><div class="page-head"><div><h1>${esc(t.title)}</h1><p>${t.items.length} questions · <span id="cnt">0</span> answered</p></div></div>
    <div class="stack">${t.items.map((q, i) => `<div class="card"><div class="eyebrow">${i + 1} of ${t.items.length} · ${esc(q.skill)}</div><h3 style="margin:6px 0 4px">${esc(q.q)}</h3>${q.options.map(o => `<button class="opt ${ans[q.qid] === o ? "sel" : ""}" data-q="${q.qid}" data-o="${esc(o)}">${esc(o)}</button>`).join("")}</div>`).join("")}
    <button class="btn primary" id="submit" style="align-self:flex-start">Submit test</button></div>`;
    $("#cnt").textContent = Object.keys(ans).length;
    $$(".opt", el).forEach(b => b.onclick = () => { ans[b.dataset.q] = b.dataset.o; const y = window.scrollY; draw(); window.scrollTo(0, y); });
    $("#submit").onclick = async () => {
      if (Object.keys(ans).length < t.items.length && !confirmed) { confirmed = true; $("#submit").textContent = "Some are unanswered. Click again to submit anyway"; return; }
      t.items.forEach(q => { if (!(q.qid in ans)) ans[q.qid] = ""; });
      const r = await act(() => POST(`/api/quiz/${id}/submit`, { answers: ans })); if (!r) return;
      el.innerHTML = `<div class="hero ${r.percent >= 70 ? "rest" : "mini"}"><div class="eyebrow">Result</div><h1>${r.right} / ${r.total} · ${r.percent}%</h1><p style="margin:0">Best score so far: ${r.best}%. ${r.percent >= 70 ? "Solid. Move on." : "Review the answers below and retry."}</p></div>
      <div class="stack" style="margin-top:16px">${r.review.length ? `<h3>Review your mistakes</h3>` + r.review.map(x => `<div class="card"><b>${esc(x.q)}</b><div class="small" style="margin-top:6px;color:var(--bad)">Your answer: ${esc(x.mine || "—")}</div><div class="small" style="color:var(--good)">Correct: ${esc(x.correct)}</div></div>`).join("") : '<div class="card empty">Perfect score. No mistakes to review.</div>'}
      <div class="row"><a class="btn primary" href="#/test/${id}" onclick="setTimeout(route,0)">Retake</a><a class="btn" href="#/tests">All tests</a></div></div>`;
    };
  };
  let confirmed = false; draw();
};

/* ================= INTERVIEW ================= */
ROUTES.interview = async (el, [sid]) => {
  await loadStudent();
  const kv = await GET("/api/guide");
  const skills = S.content.phases.flatMap(p => p.skills.filter(s => s.ni));
  const head = `<div class="page-head"><div><h1>Interview questions</h1><p>Say each answer out loud first, then check the model answer.</p></div><label class="f" style="min-width:240px">Skill<select id="sk"><option value="">Random question</option>${skills.map(s => `<option value="${s.id}" ${s.id == sid ? "selected" : ""}>${esc(s.name)} (${s.ni})</option>`).join("")}</select></label></div>`;
  el.innerHTML = head + '<div id="ibody"></div>';
  $("#sk").onchange = e => { location.hash = "#/interview" + (e.target.value ? "/" + e.target.value : ""); };
  const body = $("#ibody");
  if (sid) {
    const r = await GET(`/api/skill/${sid}/interview`);
    body.innerHTML = `<div class="stack">${r.items.map(i => `<details class="card"><summary style="cursor:pointer;display:flex;gap:10px;align-items:center"><span class="tick ${i.done ? "on" : ""}">${i.done ? "✓" : ""}</span><b>${esc(i.q)}</b></summary><div class="md" style="margin-top:10px">${md(i.a)}</div><label class="chk" style="margin-top:10px"><input type="checkbox" data-i="${i.id}" ${i.done ? "checked" : ""}> I can explain this</label></details>`).join("") || '<div class="empty">No questions for this skill.</div>'}</div>`;
    $$("input[data-i]", body).forEach(c => c.onchange = () => act(() => POST(`/api/interview/${c.dataset.i}/done`, { on: c.checked })));
  } else {
    const show = async () => {
      const r = await GET("/api/interview/random");
      body.innerHTML = r.item ? `<div class="card"><div class="eyebrow">${esc(r.item.skill)}</div><h2 style="margin:6px 0 14px">${esc(r.item.q)}</h2><div id="ans" class="hide"><div class="md">${md(r.item.a)}</div></div>
        <div class="row" style="margin-top:12px"><button class="btn primary" id="rev">Show model answer</button><button class="btn good hide" id="got">I got it · next</button><button class="btn" id="skip">Skip</button></div></div>` : '<div class="card empty">You explained every question. Amazing!</div>';
      if (!r.item) return;
      $("#rev").onclick = () => { $("#ans").classList.remove("hide"); $("#got").classList.remove("hide"); $("#rev").classList.add("hide"); };
      $("#got").onclick = async () => { await act(() => POST(`/api/interview/${r.item.id}/done`, { on: true })); show(); };
      $("#skip").onclick = show;
    };
    await show();
  }
  if (kv.PROJQ?.length) el.insertAdjacentHTML("beforeend", `<div class="card" style="margin-top:16px"><h3>Project defence questions</h3><p class="small muted" style="margin-top:0">Interviewers ask these about every project on your resume.</p><div class="stack">${kv.PROJQ.map(q => `<details class="item" style="flex-direction:column;align-items:stretch"><summary style="cursor:pointer"><b>${esc(q[0])}</b></summary><div class="small muted" style="margin-top:6px">${esc(q[1])}</div></details>`).join("")}</div></div>`);
};

/* ================= AI TUTOR ================= */
ROUTES.ai = async el => {
  el.innerHTML = `<div class="page-head"><div><h1>AI Tutor</h1><p>Ask anything: explain a concept, quiz you, review your approach, plan the week. It can look up your lessons and progress.</p></div></div>
  <div class="card"><div id="aibox"></div></div>
  <div class="chips" style="margin-top:12px">${["Explain recursion with an example", "What should I study next?", "Quiz me on the concept I'm learning", "How am I doing this week?"].map(q => `<button class="chip" style="border:0;cursor:pointer" data-q="${esc(q)}">${esc(q)}</button>`).join("")}</div>`;
  chatUI($("#aibox"), {});
  $$("[data-q]", el).forEach(b => b.onclick = () => { $("#chatq").value = b.dataset.q; $("#chatf").requestSubmit(); });
};

/* ================= GUIDE ================= */
ROUTES.guide = async el => {
  const k = await GET("/api/guide");
  const list = (t, a) => a?.length ? `<div class="card"><h3>${t}</h3><ul style="margin:0;padding-left:20px">${a.map(x => `<li>${esc(Array.isArray(x) ? x.join(" — ") : x)}</li>`).join("")}</ul></div>` : "";
  el.innerHTML = `<div class="page-head"><div><h1>Study guide</h1><p>How to study, what to prioritise, where to find good lectures.</p></div></div>
  <div class="grid g2">
    <div class="card"><h3>Your daily time</h3><div class="stack">${(k.BLOCKS || []).map(b => `<div class="row between"><span><b>${esc(b[1])}</b><div class="small muted">${esc(b[2])}</div></span><span class="mono">${b[3]} min</span></div>`).join("")}</div><p class="small muted" style="margin-bottom:0">Monday to Saturday. <b>Sunday has no schedule.</b> You can change these minutes any day from the Today page.</p></div>
    ${list("The method for every concept", k.METHOD)}${list("Rules to avoid overload", k.RULES)}${list("Target companies", k.TARGETS)}${list("Weekly pattern", k.WEEKPAT)}
    ${(k.TIERS || []).length ? `<div class="card"><h3>What to master</h3><div class="stack">${k.TIERS.map(t => `<div><b>${esc(t[0])}</b><div class="small muted">${esc(t[1])}</div></div>`).join("")}</div></div>` : ""}
    ${(k.BOOKMARKS || []).length ? `<div class="card"><h3>Good channels &amp; sites</h3><div class="stack">${k.BOOKMARKS.map(b => `<a class="item" href="${esc(b[2])}" target="_blank" rel="noopener noreferrer"><span class="grow"><b>${esc(b[0])}</b><div class="meta">${esc(b[1])}</div></span>↗</a>`).join("")}</div></div>` : ""}
  </div>`;
};

/* ================= ACCOUNT ================= */
ROUTES.account = async el => {
  const { user: u } = await GET("/api/me"); S.me = { ...S.me, ...u };
  const d = u.defaults;
  el.innerHTML = `<div class="page-head"><div><h1>Account &amp; reminders</h1><p>Get a daily push on your phone telling you what to learn and its sub-concepts.</p></div></div>
  <div class="grid g2">
  <div class="card"><h3>Phone reminders</h3>
    <form class="form" id="rf">
      <label class="chk"><input type="checkbox" id="r_on" ${u.reminders_on ? "checked" : ""}><span><b>Send me daily reminders</b><div class="small muted">Monday to Saturday only. Never on Sunday.</div></span></label>
      <div class="form cols"><label class="f">Morning reminder<input type="time" id="r_time" value="${esc(u.reminder_time || "06:30")}"></label><label class="f">Evening nudge (only if not done)<input type="time" id="r_nudge" value="${esc(u.nudge_time || "20:00")}"></label></div>
      <label class="f">ntfy topic (easiest, free)<input type="text" id="r_ntfy" value="${esc(u.ntfy_topic)}" placeholder="e.g. jaswanth-study-8431" maxlength="64"></label>
      <div class="note small"><b>Phone setup (2 minutes):</b> install the free <b>ntfy</b> app (Android / iPhone) → tap “+” → subscribe to the same topic name you typed above. Pick a long, hard-to-guess name because anyone who knows it can read it.</div>
      <div class="form cols"><label class="f">Telegram chat id (optional)<input type="text" id="r_tg" value="${esc(u.telegram_chat)}" placeholder="123456789"></label><label class="f">Email (optional)<input type="email" id="r_mail" value="${esc(u.email)}"></label></div>
      <div class="row"><button class="btn primary">Save reminders</button><button type="button" class="btn" id="r_test">Send a test now</button></div>
      <div class="small muted">Reminders are sent by this server, so it must be running (ideally on an always-on machine). Telegram and email also need admin setup under Settings.</div>
      <div id="r_out"></div></form></div>
  <div class="stack"><div class="card"><h3>Default study day</h3><p class="small muted" style="margin-top:0">Used for every day unless you adjust a day on the Today page.</p>
    <form class="form" id="df"><label class="f">Start time<input type="time" id="d_start" value="${d.start}"></label><div class="form cols">${BLOCKS.map(([k, l]) => `<label class="f">${l} (min)<input type="number" min="0" max="480" step="5" id="d_${k}" value="${d[k]}"></label>`).join("")}</div>
    <div class="mono small" id="d_tot"></div><button class="btn primary">Save default</button></form></div>
  <div class="card"><h3>Calendar alarms (works without the server)</h3><p class="small muted" style="margin-top:0">Download the whole plan as a calendar file. Import it into Google / Apple / Outlook calendar and your phone alarms for every study day, with your adjusted times, and no Sundays.</p><a class="btn" href="/api/calendar.ics">Download study-plan.ics</a></div>
  <div class="card"><h3>Profile</h3><form class="form" id="pf"><label class="f">Name<input type="text" id="p_name" value="${esc(u.name)}" maxlength="80"></label><label class="f">Plan start date<input type="date" id="p_start" value="${esc(u.start_date || S.plan[0]?.date || "")}"></label><button class="btn primary">Save profile</button></form></div>
  <div class="card"><h3>Change password</h3><form class="form" id="wf"><label class="f">Current password<input type="password" id="w_old" autocomplete="current-password" required></label><label class="f">New password (6+ characters)<input type="password" id="w_new" minlength="6" autocomplete="new-password" required></label><button class="btn primary">Change password</button></form></div></div></div>`;
  const dtot = () => { $("#d_tot").textContent = "Total: " + hm(BLOCKS.reduce((a, [k]) => a + (+$("#d_" + k).value || 0), 0)) + " per day"; };
  $$("#df input").forEach(i => i.oninput = dtot); dtot();
  const saveRem = () => PUT("/api/account", { reminders_on: $("#r_on").checked, reminder_time: $("#r_time").value, nudge_time: $("#r_nudge").value, ntfy_topic: $("#r_ntfy").value.trim(), telegram_chat: $("#r_tg").value.trim(), email: $("#r_mail").value.trim() });
  $("#rf").onsubmit = async e => { e.preventDefault(); await act(saveRem, "Reminder settings saved"); };
  $("#r_test").onclick = async () => {
    if (!await act(saveRem)) return;
    try { const r = await POST("/api/reminders/test"); $("#r_out").innerHTML = `<div class="note ${Object.values(r.results).every(v => v === "ok") ? "good" : "warn"}">${Object.entries(r.results).map(([k, v]) => `<b>${esc(k)}</b>: ${v === "ok" ? "sent ✓" : esc(v)}`).join("<br>")}</div><pre class="small" style="white-space:pre-wrap;background:var(--surface2);padding:10px;border-radius:10px">${esc(r.preview)}</pre>`; }
    catch (e) { $("#r_out").innerHTML = `<div class="note bad">${esc(e.message)}</div>`; }
  };
  $("#df").onsubmit = async e => { e.preventDefault(); const r = await act(() => PUT("/api/account", { defaults: { start: $("#d_start").value || "07:00", ...Object.fromEntries(BLOCKS.map(([k]) => [k, Math.max(0, Math.min(480, +$("#d_" + k).value || 0))])) } }), "Default day saved"); if (r) S.defaults = r.user.defaults; };
  $("#pf").onsubmit = async e => { e.preventDefault(); const r = await act(() => PUT("/api/account", { name: $("#p_name").value, start_date: $("#p_start").value }), "Profile saved"); if (r) { S.me = { ...S.me, ...r.user }; $(".top .muted.small")?.replaceChildren(S.me.name); } };
  $("#wf").onsubmit = async e => { e.preventDefault(); if (await act(() => POST("/api/password", { old: $("#w_old").value, new: $("#w_new").value }), "Password changed")) e.target.reset(); };
};
