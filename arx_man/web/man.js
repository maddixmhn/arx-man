(() => {
  "use strict";
  const $ = (id) => document.getElementById(id), GB = 1e9; let lang = "en", S = null, busy = false; try { lang = localStorage.lang || (navigator.language.startsWith("fa") ? "fa" : "en"); } catch { /* private window */ }
  const W = () => WORDS[lang], num = (v, d = 0) => Number(v).toLocaleString(lang === "fa" ? "fa-IR" : "en", { maximumFractionDigits: d }), size = (b) => (lang === "fa" ? `${num(b / GB, b < 10 * GB ? 1 : 0)} گیگابایت` : `${num(b / GB, b < 10 * GB ? 1 : 0)} GB`);
  /* Every element is made from text, never from HTML, so a model or a repository name can never put code on this page. */
  const el = (tag, props = {}, ...kids) => { const e = document.createElement(tag); for (const [k, v] of Object.entries(props)) k in e && k !== "list" ? (e[k] = v) : e.setAttribute(k, v); e.append(...kids.filter((k) => k != null && k !== false)); return e; }, put = (id, ...kids) => $(id).replaceChildren(...kids.filter(Boolean));
  const toast = (t) => { $("toast").textContent = t; $("toast").classList.add("on"); clearTimeout(toast.t); toast.t = setTimeout(() => $("toast").classList.remove("on"), 4200); };
  async function api(path, data) { let r; try { r = await fetch("/api/" + path, data ? { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(data) } : {}); } catch { throw new Error(W().offline); } const j = await r.json().catch(() => ({ error: r.statusText })); if (!r.ok) throw new Error(j.error || r.statusText); return j; }
  async function* live(path, data) { const r = await fetch("/api/" + path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(data) }), d = r.body.getReader(), t = new TextDecoder(); let b = ""; for (;;) { const { value, done } = await d.read(); if (done) return; b += t.decode(value, { stream: true }); const l = b.split("\n"); b = l.pop(); for (const x of l) if (x) yield JSON.parse(x); } }
  const guard = (f) => async (...a) => { try { await f(...a); } catch (e) { toast(e.message); } };
  const button = (text, f, quiet = 1) => el("button", { type: "button", className: quiet ? "quiet" : "go", textContent: text, onclick: guard(f) });

  /* No model runner yet: on ARX OS one button installs it, elsewhere the words say where to get it. */
  function norunner() {
    const say = el("p", {}, el("b", { textContent: W().norunner + " " }), S.setup ? W().setup2 : W().norunner2), box = el("div", { className: "offer" }, say);
    if (S.setup) box.append(button(W().setup, async () => { const note = el("p", { className: "dim", textContent: W().loading }); box.replaceChildren(say, note); for await (const m of live("setup", {})) { if (m.error) { note.textContent = m.error; note.className = ""; return; } if (m.status) note.textContent = m.status; } await load(); hello(); }, 0));
    return box;
  }
  function install(name, box, after) { return guard(async () => {
    const bar = el("i"), note = el("p", { className: "dim" }), hold = el("div", { className: "bar" }, bar); box.replaceChildren(note, hold); note.textContent = `${W().loading} ${name}`; let top = {};
    for await (const m of live("pull", { name, use: true })) { if (m.error) { note.textContent = m.error; hold.remove(); return; } if (m.total) { top[m.total] = m.done; const all = Object.keys(top).reduce((a, k) => a + +k, 0), done = Object.values(top).reduce((a, b) => a + b, 0); bar.style.width = done / all * 100 + "%"; note.textContent = `${W().loading} ${name}: ${size(done)} / ${size(all)}`; } }
    toast(`${W().readyModel}: ${name}`); await load(); after?.();
  }); }

  function hello() {
    const m = S.machine, can = S.settings.model || S.settings.providers.length, g = m.gpus[0]; document.body.classList.toggle("talking", !!$("talkrows").childElementCount);
    if (can) return put("hello", el("h1", { textContent: W().ready }), el("p", { textContent: W().ready2 }));
    const offer = el("div", { className: "offer", role: "status" }), needs = el("div", { className: "needs" }, ...Object.entries(W().needs).map(([id, [a, b]]) => el("button", { type: "button", onclick: guard(async (e) => {
      needs.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", x === e.currentTarget)); const r = await api("suggest?need=" + id), x = r.best;
      if (!x) return offer.replaceChildren(el("p", { textContent: W().nofit })); offer.replaceChildren(el("p", { textContent: W().offer(x.name, size(x.size), num(x.speed), W().place[x.place]) }), button(W().bring, (ev) => install(x.name, offer, hello)(ev), 0));
    }) }, el("b", { textContent: a }), el("span", { textContent: b }))));
    put("hello", el("h1", { textContent: W().hi }), el("p", { textContent: W().hi2({ cpu: m.cpu, ram: size(m.memory), disk: size(m.disk), card: g ? W().card(g.name, size(g.memory)) : W().nocard }) }), S.runner ? needs : norunner(), S.runner && offer);
  }

  const bottom = () => { const l = $("talkrows"); l.scrollTop = l.scrollHeight; }, add = (e) => { $("talkrows").append(e); document.body.classList.add("talking"); bottom(); return e; }, bubble = (who, text) => add(el("div", { className: who, textContent: text, dir: "auto" }));
  async function say(text) {
    busy = true; bubble("me", text); let out = null; Fort.think = 1; const wait = bubble("man wait", "");
    try {
      for await (const e of live("say", { text })) {
        if (e.by) { $("foot").textContent = W().by(e.by, e.model); Fort.gate = e.by === "This computer" ? 0 : 1; out = null; }
        if (e.text) { wait.remove(); out ||= bubble("man", ""); out.textContent += e.text; Fort.word = 1; bottom(); }
        if (e.ask) { wait.remove(); const a = e.args, box = add(el("div", { className: "askbox", role: "alertdialog", ariaLabel: W().may[e.tool] }, el("p", { textContent: W().may[e.tool] }), a.why && el("span", { textContent: a.why, dir: "auto" }), el("pre", { textContent: a.command || a.target || a.path + (a.text != null ? "\n\n" + a.text : "") }), el("div", {}, ...[[W().yes, true], [W().no, false]].map(([t, yes]) => button(t, async () => { box.remove(); add(wait); await api("allow", { id: e.ask, yes }); }, !yes))))); box.querySelector(".go").focus(); bottom(); }
        if (e.did) { add(el("details", { className: "step" }, el("summary", { textContent: W().did[e.did] + (e.ok ? "" : ", " + (e.result === "not allowed" ? W().notallowed : W().failed)) }), el("pre", { textContent: e.result }))); add(wait); out = null; }
        if (e.error) { wait.remove(); add(el("p", { className: "bad", textContent: e.error, dir: "auto" })); }
      }
    } catch (e) { add(el("p", { className: "bad", textContent: e.message })); }
    wait.remove(); Fort.think = 0; busy = false; bottom(); load().catch(() => {});
  }

  const fitText = (f) => (!f ? "" : f.ok ? W().fits(W().place[f.place]) : W().toobig);
  function mine() {
    if (!S.runner) return put("mine", norunner()); if (!S.installed.length) return put("mine", el("p", { className: "dim", textContent: W().none }));
    put("mine", ...S.installed.map((m) => { const on = m.name === S.settings.model || m.name === S.settings.model + ":latest", note = el("small", { textContent: size(m.size) }); let sure = false; return el("div", { className: "row" }, el("div", {}, el("b", { textContent: m.name, dir: "ltr" }), note), el("span", { textContent: on ? W().used : "" }), el("div", {}, !on && button(W().use, async () => { await api("use", { model: m.name }); await load(); }), button(W().measure, async (e) => { e.target.disabled = true; try { const r = await api("measure", { name: m.name }); note.textContent = `${size(m.size)}, ${W().speed(num(r.speed, 1))}`; } finally { e.target.disabled = false; } }), button(W().remove, async (e) => { if (!sure) { sure = true; e.target.textContent = W().sure; return; } await api("remove", { name: m.name }); await load(); }))); }));
  }
  const find = guard(async () => {
    put("found", el("p", { className: "dim", textContent: "…" })); const l = await api("search?q=" + encodeURIComponent($("q").value)); if (!l.length) return put("found", el("p", { textContent: W().nothing }));
    put("found", ...l.map((m) => { const more = el("div", { className: "files", hidden: true }); return el("div", { className: "row" + (m.fit && !m.fit.ok ? " no" : "") }, el("div", {}, el("b", { textContent: m.id, dir: "ltr" }), el("small", { textContent: [m.params && num(m.params / 1e9, 1) + "B", fitText(m.fit), m.gated && W().locked].filter(Boolean).join(", ") })), el("span", { className: "dim", textContent: "↓ " + num(m.downloads) }), el("div", {}, button(W().files, async () => {
      if (!more.hidden) { more.hidden = true; return; } const f = await api("files?repo=" + encodeURIComponent(m.id)); more.hidden = false; const ok = f.files.filter((x) => x.fit.ok);
      more.replaceChildren(el("p", { className: "dim", textContent: `${W().licence}: ${f.license}` }), ...(f.files.length ? (ok.length ? ok : f.files).map((x) => { const box = el("div", {}); box.append(el("div", { className: "row" + (x.fit.ok ? "" : " no") }, el("div", {}, el("b", { textContent: x.kind, dir: "ltr" }), el("small", { textContent: fitText(x.fit) })), el("span", { textContent: size(x.size) }), el("div", {}, x.fit.ok && S.runner && button(W().bring, (e) => install(x.pull, box)(e), x.pull !== f.best)))); return box; }) : [el("p", { textContent: W().nofiles })]));
    })), more); }));
  });
  function keys() {
    document.querySelectorAll("[name=first]").forEach((r) => { r.checked = r.value === S.settings.first; }); const l = S.settings.providers;
    put("services", ...(l.length ? l.map((p, i) => el("li", { className: "row" }, el("div", {}, el("b", { textContent: p.name }), el("small", { textContent: `${p.model}, ${W().keycount(num(p.keys.length))} (${p.keys.join(" ")})`, dir: "auto" })), el("span"), el("div", {}, i > 0 && button(W().up, async () => { await api("provider", { id: p.id, up: true }); await load(); }), button(W().remove, async (e) => { if (e.target.dataset.s) { await api("provider", { id: p.id, remove: true }); await load(); } else { e.target.dataset.s = 1; e.target.textContent = W().sure; } })))) : [el("li", { className: "dim", textContent: W().nokeys })]));
    const was = $("pid").value; put("pid", ...Object.entries(S.presets).map(([k, v]) => el("option", { value: k, textContent: v })), el("option", { value: "", textContent: W().own })); $("pid").value = was || "openrouter"; $("add").classList.toggle("free", !$("pid").value);
  }
  const copy = {
    en: {
      title: "ARX Man updates", enable: "Allow daily checks on GitHub", disable: "Turn off checks",
      check: "Check now", download: "Download and verify", install: "Install update", rollback: "Restore previous version",
      current: "No newer release.", available: "Update available.", ready: "SHA-256 verified.",
      offline: "Cannot reach GitHub. Check your connection.", invalid: "Invalid release or damaged file.",
      checksum: "Wrong SHA-256. Download discarded.", refused: "Permission denied or installation cancelled.",
      unknown: "Unknown installation. Use the original installer.", failed: "Installation failed. Check file access and system tools.",
      folder: "Installation replaces this folder’s program files and keeps the previous version.",
      system: "The system will ask for permission and install the package.", restart: "Quit ARX Man and start it again.",
      wait: "Working…", cached: "Last check"
    },
    fa: {
      title: "به‌روزرسانی ARX Man", enable: "اجازهٔ بررسی روزانه در گیت‌هاب", disable: "توقف بررسی‌ها",
      check: "اکنون بررسی کن", download: "دانلود و بررسی فایل", install: "نصب نسخهٔ تازه", rollback: "بازگرداندن نسخهٔ قبلی",
      current: "نسخهٔ جدیدتری منتشر نشده است.", available: "نسخهٔ تازه در دسترس است.", ready: "کد SHA-256 تأیید شد.",
      offline: "اتصال به گیت‌هاب برقرار نشد. اینترنت را بررسی کنید.", invalid: "اطلاعات نسخه نامعتبر است یا فایل آسیب دیده است.",
      checksum: "کد SHA-256 مطابقت ندارد. فایل کنار گذاشته شد.", refused: "دسترسی رد شد یا نصب لغو شد.",
      unknown: "روش نصب مشخص نیست. از نصب‌کنندهٔ اصلی استفاده کنید.", failed: "نصب انجام نشد. دسترسی به فایل‌ها و ابزارهای سیستم را بررسی کنید.",
      folder: "فایل‌های برنامه در همین پوشه جایگزین می‌شوند و نسخهٔ قبلی می‌ماند.",
      system: "سیستم برای نصب بسته از شما اجازه می‌گیرد.", restart: "از ARX Man خارج شوید و آن را دوباره اجرا کنید.",
      wait: "در حال انجام…", cached: "آخرین بررسی"
    }
  };
  let updateState = {}, updating = false;
  async function update(action) {
    if (updating) return;
    updating = true;
    drawUpdate();
    try { updateState = await api("update", { action }); }
    catch (e) { toast(e.message); }
    finally { updating = false; drawUpdate(); }
  }
  function drawUpdate() {
    const u = updateState, t = copy[lang], line = textContent => el("p", {textContent});
    const button = action => el("button", {type:"button", className:"go", textContent:t[action], onclick:() => update(action)});
    const items = [el("h2", {textContent:t.title})];
    if (updating) items.push(line(t.wait));
    else if (u.status === "restart") items.push(line(t.restart));
    else {
      items.push(button(u.enabled ? "disable" : "enable"));
      if (u.enabled) {
        items.push(button("check"));
        if (u.last) items.push(line(t.cached + " · " + new Date(u.last * 1000).toLocaleString(lang)));
        if (u.status) items.push(line(t[u.status]));
        if (u.offer) {
          items.push(el("p", {dir:"ltr", lang:"en", textContent:u.offer.tag + "\n" + u.offer.notes}));
          if (u.kind !== "unknown") items.push(line(u.kind === "folder" ? t.folder : t.system), button(u.ready ? "install" : "download"));
        }
        if (u.kind === "unknown" && u.status !== "unknown") items.push(line(t.unknown));
      }
      if (u.rollback) items.push(button("rollback"));
    }
    put("updates", ...items);
  }
  update("auto");
  setInterval(() => { if (updateState.enabled && Date.now()/1000 - (updateState.last || 0) >= 86400) update("auto"); }, 60000);
  function computer() {
    const m = S.machine, f = (a, b, c) => el("div", {}, el("dt", { textContent: a }), el("dd", {}, b, el("small", { textContent: c || "" }))); put("facts", f(W().mem, size(m.memory), W().free(size(m.memoryFree))), f(W().load, num(m.load * 100) + "%", W().cores(num(m.cores))), f(W().gpu, m.gpus[0] ? size(m.gpus[0].memory) : "—", m.gpus[0]?.name || W().nocard), f(W().disk, size(m.disk)), f(W().runner, S.runner ? W().on : W().off), f(W().proc, "", m.cpu));
    put("log", ...(S.log.length ? S.log.slice(0, 20).map((r) => el("div", { className: "row" + (r.ok ? "" : " no") }, el("div", {}, el("b", { textContent: r.name === "This computer" && lang === "fa" ? "همین رایانه" : r.name }), el("small", { textContent: r.model, dir: "ltr" })), el("span", { textContent: r.ok ? `${num(r.ms)} ms` : r.why }), el("div", {}, el("small", { textContent: new Date(r.at * 1000).toLocaleTimeString(lang === "fa" ? "fa-IR" : "en-GB") })))) : [el("p", { className: "dim", textContent: W().nolog })]));
  }
  function paint() { drawUpdate(); document.documentElement.lang = lang; document.documentElement.dir = lang === "fa" ? "rtl" : "ltr"; document.querySelectorAll("[data-t]").forEach((e) => { e.textContent = W()[e.dataset.t]; }); $("text").placeholder = W().ask; $("lang").textContent = W().lang; if (!S) return; Fort.load = Math.min(1, 1 - S.machine.memoryFree / S.machine.memory); Fort.model = S.settings.model ? 1 : 0; if (!busy && !$("hello").querySelector(".bar")) hello(); mine(); keys(); computer(); }
  async function load() { S = await api("state"); paint(); }
  function view() { const v = ["talk", "models", "keys", "computer"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "talk"; document.body.dataset.view = v; document.querySelectorAll("nav a").forEach((a) => a.toggleAttribute("aria-current", a.hash === "#" + v)); document.querySelector("nav a[aria-current]")?.setAttribute("aria-current", "page"); if (v === "models" && !$("found").childElementCount) find(); if (S) load().catch(() => {}); }

  $("say").onsubmit = (e) => { e.preventDefault(); const t = $("text").value.trim(); if (!t || busy) return; $("text").value = ""; $("text").style.height = ""; say(t); };
  $("text").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("say").requestSubmit(); } }; $("text").oninput = (e) => { e.target.style.height = "auto"; e.target.style.height = e.target.scrollHeight + "px"; };
  $("find").onsubmit = (e) => { e.preventDefault(); find(); }; $("pid").onchange = () => $("add").classList.toggle("free", !$("pid").value);
  $("first").onchange = guard(async (e) => { await api("use", { first: e.target.value }); toast(W().saved); await load(); });
  $("add").onsubmit = (e) => { e.preventDefault(); guard(async () => { await api("provider", { id: $("pid").value || $("pname").value, name: $("pname").value, url: $("purl").value, model: $("pmodel").value, key: $("pkey").value }); $("pkey").value = ""; toast(W().saved); await load(); })(); };
  $("show").onclick = guard(async () => { const r = await api("apikey"); put("one", el("code", { textContent: r.url }), el("code", { textContent: r.key })); });
  $("lang").onclick = () => { lang = lang === "fa" ? "en" : "fa"; try { localStorage.lang = lang; } catch { /* not kept */ } paint(); };
  addEventListener("hashchange", view); paint(); view(); load().then(() => { S.talk.forEach((t) => bubble(t.role === "user" ? "me" : "man", t.content)); hello(); $("text").focus(); }).catch((e) => toast(e.message)); setInterval(() => { if (!document.hidden && !busy) api("state").then((s) => { S = s; Fort.load = 1 - s.machine.memoryFree / s.machine.memory; if (document.body.dataset.view === "computer") computer(); }).catch(() => {}); }, 8000);
})();
