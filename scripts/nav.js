// Menu superior (PRs, Minhas tarefas, Links) + bolinhas de novidade + caixa do Teams no canto inferior direito.
// Carregado pelas duas páginas; atualiza sozinho, sem recarregar a tela.
(() => {
  const LINKS = [
    ["Horômetro", "https://carlos-alexandre-leutz.github.io/pontoeletronico/index.html"],
    ["Board da sprint", "https://dev.azure.com/ftd-educacao/FTD/_sprints/taskboard/Projeto%20-%20Squad%20Editorial"],
    ["PRs no Azure", "https://dev.azure.com/ftd-educacao/Vulcano/_git/Vulcano/pullrequests?_a=active"],
    ["Teams", "https://teams.cloud.microsoft/"],
    ["Outlook · e-mail", "https://outlook.cloud.microsoft/mail/"],
    ["Outlook · calendário", "https://outlook.cloud.microsoft/calendar/"],
  ];
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const here = location.pathname.startsWith("/tarefas") ? "tarefas" : "prs";
  let token = "";

  const css = document.createElement("style");
  css.textContent = `
  #top { position:sticky; top:0; z-index:20; background:var(--card); border-bottom:1px solid var(--line) }
  #top .in { max-width:1200px; margin:0 auto; padding:8px 16px; display:flex; align-items:center; gap:6px; flex-wrap:wrap }
  #top .brand { font-weight:700; margin-right:14px }
  #top a.tab { text-decoration:none; color:var(--muted); padding:6px 12px; border-radius:8px; display:inline-flex; gap:8px; align-items:center }
  #top a.tab.on { color:var(--text); background:var(--bg); font-weight:600 }
  #top .bd { background:var(--bad); color:#fff; font-size:11px; font-weight:700; min-width:18px; height:18px; line-height:18px; text-align:center; border-radius:99px; padding:0 5px }
  #top .sp { flex:1 }
  #top details { position:relative } #top summary { cursor:pointer; list-style:none; color:var(--muted); padding:6px 12px; border:1px solid var(--line); border-radius:8px }
  #top summary::-webkit-details-marker { display:none } #top summary::before { content:none }
  #top .pop { position:absolute; right:0; top:110%; min-width:210px; background:var(--card); border:1px solid var(--line); border-radius:10px; padding:6px; box-shadow:0 8px 24px rgba(0,0,0,.35) }
  #top .pop a { display:block; padding:7px 10px; border-radius:6px; text-decoration:none; color:var(--text) } #top .pop a:hover { background:var(--bg) }
  #tm { position:fixed; right:18px; bottom:18px; z-index:30; font:14px/1.4 system-ui,sans-serif }
  #tm .fab { width:54px; height:54px; border-radius:50%; border:0; background:#5b5fc7; color:#fff; cursor:pointer; box-shadow:0 4px 16px rgba(0,0,0,.4); position:relative; display:flex; align-items:center; justify-content:center }
  #tm .fab .bd { position:absolute; top:-4px; right:-4px; background:var(--bad); color:#fff; font-size:12px; font-weight:700; min-width:20px; height:20px; line-height:20px; border-radius:99px; text-align:center; padding:0 5px }
  #tm .box { position:absolute; right:0; bottom:66px; width:min(360px,calc(100vw - 36px)); max-height:60vh; overflow:auto; background:var(--card); color:var(--text); border:1px solid var(--line); border-radius:12px; box-shadow:0 8px 28px rgba(0,0,0,.45) }
  #tm .hd { display:flex; align-items:center; gap:8px; padding:10px 12px; border-bottom:1px solid var(--line); font-weight:600 }
  #tm .hd span { flex:1 } #tm .hd a, #tm .hd button { color:var(--muted); font-size:12px; background:none; border:0; cursor:pointer; text-decoration:underline; padding:0; font:inherit; font-size:12px }
  #tm .cv { padding:10px 12px; border-bottom:1px solid var(--line) } #tm .cv:last-child { border-bottom:0 } #tm .cv.old { opacity:.55 }
  #tm .cv b { display:flex; gap:8px; align-items:baseline } #tm .cv b small { color:var(--muted); font-weight:400; margin-left:auto }
  #tm .cv p { margin:4px 0 6px; color:var(--muted); overflow-wrap:anywhere; white-space:pre-line }
  #tm .cv .ac { display:flex; gap:12px; font-size:12px } #tm .cv .ac a, #tm .cv .ac button { color:#8a8ee8; background:none; border:0; cursor:pointer; text-decoration:none; padding:0; font:inherit; font-size:12px }
  #tm .em { padding:14px 12px; color:var(--muted) }
  #tm .toast { position:absolute; right:0; bottom:66px; width:min(320px,calc(100vw - 36px)); background:var(--card); color:var(--text); border:1px solid var(--line); border-left:4px solid #5b5fc7; border-radius:10px; padding:10px 12px; box-shadow:0 8px 28px rgba(0,0,0,.45); cursor:pointer }
  #tm .toast p { margin:4px 0 0; color:var(--muted); overflow-wrap:anywhere }`;
  document.head.appendChild(css);

  const top = document.createElement("header");
  top.id = "top";
  top.innerHTML = `<div class="in"><span class="brand">FTD automações</span>
    <a class="tab ${here === "prs" ? "on" : ""}" href="/">PRs <span class="bd" id="bd-prs" hidden></span></a>
    <a class="tab ${here === "tarefas" ? "on" : ""}" href="/tarefas">Minhas tarefas <span class="bd" id="bd-tasks" hidden></span></a>
    <span class="sp"></span>
    <details><summary>Links ▾</summary><div class="pop">${LINKS.map(([n, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(n)} ↗</a>`).join("")}</div></details></div>`;
  document.body.prepend(top);
  document.addEventListener("click", e => { const d = top.querySelector("details"); if (d.open && !d.contains(e.target)) d.open = false; });

  const tm = document.createElement("div");
  tm.id = "tm";
  tm.innerHTML = `<div class="box" id="tm-box" hidden></div><div class="toast" id="tm-toast" hidden></div>
    <button class="fab" id="tm-fab" title="Mensagens do Teams" aria-label="Mensagens do Teams">
      <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16v11H9l-5 4z"/><path d="M9 9h6M12 9v5"/></svg>
      <span class="bd" id="tm-bd" hidden></span></button>`;
  document.body.appendChild(tm);

  const set = (id, n) => { const e = document.getElementById(id); e.hidden = !n; e.textContent = n > 99 ? "99+" : n; };
  const ago = t => { const m = Math.max(0, Math.round((Date.now() / 1000 - t) / 60)); return m < 1 ? "agora" : m < 60 ? `há ${m} min` : `há ${Math.round(m / 60)} h`; };
  const post = (p, b) => fetch(p, { method: "POST", headers: { "X-Token": token, "Content-Type": "application/json" }, body: JSON.stringify(b || {}) });

  async function badges() {
    try { const r = await (await fetch("/api/badges")).json(); token = r.token; set("bd-prs", r.prs); set("bd-tasks", r.tasks); } catch (e) { /* painel reiniciando */ }
  }

  let data = null, lastAt = null;
  const box = document.getElementById("tm-box"), toast = document.getElementById("tm-toast");
  function paint() {
    set("tm-bd", data.unseen);
    box.innerHTML = `<div class="hd"><span>Teams · ${data.unseen ? data.unseen + " com mensagem nova" : "sem mensagens novas"}</span>
        ${data.unseen ? '<button data-all>marcar tudo como visto</button>' : ""}<a href="${esc(data.url)}" target="_blank" rel="noopener">abrir Teams ↗</a></div>` +
      (data.items.length ? data.items.map(i => `<div class="cv ${i.seen ? "old" : ""}"><b>${esc(i.who)}${i.count > 1 ? ` <small style="margin:0">(${i.count})</small>` : ""}<small>${ago(i.at)}</small></b>
        <p>${esc(i.last)}</p><div class="ac"><a href="${esc(data.url)}" target="_blank" rel="noopener" data-open="${esc(i.id)}">Abrir no Teams ↗</a>${i.seen ? "" : `<button data-seen="${esc(i.id)}">Visto</button>`}</div></div>`).join("")
        : `<div class="em">${data.captured ? "Nada por aqui." : "Ainda não recebi nenhuma notificação do Teams. Deixe o Teams aberto no Chrome com as notificações permitidas."}</div>`);
  }
  async function teams() {
    try {
      data = await (await fetch("/api/teams")).json();
      const fresh = data.items.filter(i => !i.seen && lastAt !== null && i.at > lastAt);
      if (data.items.length) lastAt = Math.max(lastAt ?? 0, ...data.items.map(i => i.at)); else if (lastAt === null) lastAt = 0;
      if (fresh.length && box.hidden) {
        const f = fresh[0]; toast.innerHTML = `<b>${esc(f.who)}</b><p>${esc(f.last)}</p>`; toast.hidden = false;
        clearTimeout(toast._t); toast._t = setTimeout(() => (toast.hidden = true), 9000);
      }
      paint();
    } catch (e) { /* painel reiniciando */ }
  }
  document.getElementById("tm-fab").onclick = () => { box.hidden = !box.hidden; toast.hidden = true; };
  toast.onclick = () => { box.hidden = false; toast.hidden = true; };
  box.addEventListener("click", async e => {
    const s = e.target.closest("[data-seen]"), o = e.target.closest("[data-open]"), a = e.target.closest("[data-all]");
    if (s) { await post("/api/teams/seen", { id: s.dataset.seen }); teams(); }
    if (o) { await post("/api/teams/seen", { id: o.dataset.open }); setTimeout(teams, 300); }
    if (a) { await post("/api/teams/seen", {}); teams(); }
  });

  badges(); teams(); setInterval(badges, 8000); setInterval(teams, 5000);
})();
