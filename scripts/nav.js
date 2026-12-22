// Menu superior (PRs, Minhas tarefas, Links) + bolinhas de novidade + caixa do Teams no canto inferior direito.
// Carregado pelas duas páginas; atualiza sozinho, sem recarregar a tela.
(() => {
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  // Links relativos: a mesma tela funciona no painel local (/prs) e no site (.../prs, GitHub Pages).
  const pagina = location.pathname.split("/").pop().replace(/\.html$/, "");
  const here = ["prs", "tarefas", "bugs", "qa", "chat", "reunioes", "entrega", "configuracoes"].find(p => pagina === p || (p === "qa" && pagina === "qa-painel")) || "home";
  const TABS = [["home", "./", "Home", ""], ["prs", "prs", "PRs", "bd-prs"], ["tarefas", "tarefas", "Minhas tarefas", "bd-tasks"], ["bugs", "bugs", "Bugs", ""], ["qa", window.FTD_WEB ? "qa-painel" : "qa", "QA", ""], ["chat", "chat", "Chat", ""], ["reunioes", "reunioes", "Reuniões de hoje", ""], ["entrega", "entrega", "Entrega", ""], ["configuracoes", "configuracoes", "Configurações", ""]]
    .filter(t => !(window.FTD_WEB && t[0] === "configuracoes")); // no site as configurações (segredos) não existem
  let token = "";

  const css = document.createElement("style");
  css.textContent = `
  #top { position:sticky; top:0; z-index:20; background:var(--card); border-bottom:1px solid var(--line) }
  #top .in { max-width:1200px; margin:0 auto; padding:8px 16px; display:flex; align-items:center; gap:6px; flex-wrap:wrap }
  #top .brand { font-weight:700; margin-right:14px }
  #top a.tab { text-decoration:none; color:var(--muted); padding:6px 12px; border-radius:8px; display:inline-flex; gap:8px; align-items:center }
  #top a.tab.on { color:var(--text); background:var(--bg); font-weight:600 }
  #top .bd { background:var(--bad); color:#fff; font-size:11px; font-weight:700; min-width:18px; height:18px; line-height:18px; text-align:center; border-radius:99px; padding:0 5px }
  #top .lks { border-top:1px solid var(--line); background:var(--bg) }
  #top .lks .in { padding:5px 16px; font-size:13px; gap:14px } #top .lks span { color:var(--muted) }
  #top .lks a { color:var(--text); text-decoration:none; opacity:.85 } #top .lks a:hover { opacity:1; text-decoration:underline }
  #top .lim { margin-left:auto; position:relative }
  #top #reinicia { margin-left:auto; background:var(--bg); color:var(--text); border:1px solid var(--line); border-radius:10px; padding:5px 10px; cursor:pointer; font:inherit; font-size:13px } #top .lim:not([hidden]) ~ #reinicia { margin-left:0 } #top #reinicia:disabled { opacity:.6; cursor:wait }
  #top .lim > button { background:var(--bg); color:var(--text); border:1px solid var(--line); border-radius:10px; padding:5px 10px; cursor:pointer; font:inherit; font-size:13px; display:flex; align-items:center; gap:8px }
  #top .lim .bar { width:110px; height:10px; border-radius:99px; background:var(--line); overflow:hidden; display:flex } #top .lim .bar i { display:block; height:100%; flex:none }
  #top .lim .a, #top .lim .dot.a { background:#238636 } #top .lim .l, #top .lim .dot.l { background:#56d364 } #top .lim .o, #top .lim .dot.o { background:#d29922 } #top .lim .r, #top .lim .dot.r { background:#d2992266 }
  #top .lim .dot { display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:6px }
  #top .lim.bad > button { border-color:var(--bad) }
  #top .lim .pop { position:absolute; right:0; top:42px; width:min(340px,calc(100vw - 32px)); background:var(--card); color:var(--text); border:1px solid var(--line); border-radius:12px; box-shadow:0 8px 28px rgba(0,0,0,.45); padding:12px; font-size:13px; z-index:40 }
  #top .lim .pop label { display:flex; align-items:center; justify-content:space-between; gap:8px; margin-top:8px } #top .lim .pop input[type=number] { width:70px }
  #top .lim .pop .muted { color:var(--muted) }
  #top #tabs { display:contents } #top #burger { display:none }
  #sairmenu { display:none; color:var(--muted); padding:12px; text-decoration:none }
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
  #tm .toast p { margin:4px 0 0; color:var(--muted); overflow-wrap:anywhere }
  @media (max-width:700px) {
    #top .in { padding:8px 12px; gap:4px } #top .brand { flex:1; margin:0 }
    #top #burger { display:block; width:40px; height:40px; background:var(--bg); color:var(--text); border:1px solid var(--line); border-radius:10px; font-size:22px; line-height:1; cursor:pointer; padding:0 }
    #top #tabs, #top .lim, #top #reinicia, #top .lks { display:none }
    #top.open #tabs { display:flex; flex-direction:column; width:100%; margin-top:6px }
    #top.open #tabs a.tab { padding:12px; font-size:16px }
    #top.open .lim { display:block; width:100%; margin:6px 0 0 } #top.open .lim[hidden] { display:none }
    #top.open .lim > button { width:100%; flex-wrap:wrap; font-size:12px } #top.open .lim .bar { width:80px }
    #top.open #reinicia { display:block; width:100%; margin:6px 0 0; padding:10px } #top.open .lim:not([hidden]) ~ #reinicia { margin:6px 0 0 }
    #top.open .lks { display:block } #top .lks .in { gap:6px 14px; flex-wrap:wrap }
    #top.open #sairmenu { display:block }
    #tm { right:60px; top:8px; bottom:auto }
    #tm .fab { width:40px; height:40px } #tm .fab svg { width:22px; height:22px }
    #tm .box, #tm .toast { top:48px; bottom:auto; right:-48px; width:min(360px,calc(100vw - 24px)) }
    .ftd-faixa { left:auto !important; bottom:auto !important; top:20px; right:112px; padding:0 !important; border:0 !important; background:none !important; font-size:16px !important }
    .ftd-faixa .t, .ftd-faixa a { display:none } .ftd-faixa::before { content:"●" }
  }`;
  document.head.appendChild(css);

  const top = document.createElement("header");
  top.id = "top";
  top.innerHTML = `<div class="in"><span class="brand">FTD automações</span><button id="burger" aria-label="Menu" aria-expanded="false">☰</button><nav id="tabs">
    ${TABS.map(([k, href, nome, bd]) => `<a class="tab ${here === k ? "on" : ""}" href="${href}">${nome} ${bd ? `<span class="bd" id="${bd}" hidden></span>` : ""}</a>`).join("")}${window.FTD_WEB ? '<a class="tab" id="avisomenu" href="#">🔔 Avisos no celular</a><a id="sairmenu" href="#">Sair</a>' : ""}</nav>
    <div class="lim" id="lim" hidden><button id="lim-b" title="Limite de 5 h do plano do Claude (clique para ajustar)"></button><div class="pop" id="lim-p" hidden></div></div><button id="reinicia" title="Reiniciar o painel (no computador)">↻ Reiniciar painel</button></div>
    <div class="lks"><div class="in" id="lks"><span>Atalhos:</span></div></div>`;
  document.body.prepend(top);
  const burger = document.getElementById("burger");
  burger.onclick = () => burger.setAttribute("aria-expanded", top.classList.toggle("open"));
  const av = document.getElementById("avisomenu");
  if (av) {
    const rot = () => { av.textContent = window.FTD_PUSH && window.FTD_PUSH.estado() === "granted" ? "🔔 Avisos ligados" : "🔔 Ativar avisos no celular"; };
    rot(); setTimeout(rot, 3000);
    av.onclick = async e => { e.preventDefault(); try { await window.FTD_PUSH.ativar(); alert("Avisos ligados neste aparelho."); } catch (x) { alert(x.message || x); } rot(); };
  }
  const sm = document.getElementById("sairmenu");
  if (sm) sm.onclick = e => { e.preventDefault(); window.FTD_SAIR && window.FTD_SAIR(); };
  fetch("/api/links").then(r => r.json()).then(ls => {
    document.getElementById("lks").insertAdjacentHTML("beforeend", ls.map(([n, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(n)} ↗</a>`).join(""));
  }).catch(() => {});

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

  document.getElementById("reinicia").onclick = async e => {
    if (!confirm("Reiniciar o painel agora? Respostas e testes em andamento no computador são interrompidos.")) return;
    const b = e.currentTarget; b.disabled = true; b.textContent = "Reiniciando…";
    try { const r = await (await post("/api/painel/reiniciar")).json(); if (r.ok === false) throw new Error(r.error || "recusado"); } catch (err) { b.disabled = false; b.textContent = "↻ Reiniciar painel"; return alert("Não reiniciou: " + err.message); }
    const t0 = Date.now(); // local: espera o painel voltar; site: o computador leva alguns segundos para voltar a publicar
    (function espera() { setTimeout(async () => { try { if (Date.now() - t0 > (window.FTD_WEB ? 20000 : 60000) || (!window.FTD_WEB && Date.now() - t0 > 7000 && (await fetch("/api/badges")).ok)) return location.reload(); } catch (x) { /* ainda fora */ } espera(); }, 1500); })();
  };

  async function badges() {
    try { const r = await (await fetch("/api/badges")).json(); token = r.token; set("bd-prs", r.prs); set("bd-tasks", r.tasks); } catch (e) { /* painel reiniciando */ }
  }

  let data = null, lastAt = null;
  const box = document.getElementById("tm-box"), toast = document.getElementById("tm-toast");
  function paint() {
    set("tm-bd", data.unseen);
    box.innerHTML = `<div class="hd"><span>Teams · ${data.unseen ? data.unseen + " com mensagem nova" : "sem mensagens novas"}</span>
        ${data.unseen ? '<button data-all>marcar tudo como visto</button>' : ""}<a href="${esc(data.url)}" target="_blank" rel="noopener">abrir Teams ↗</a><button data-close title="Fechar" aria-label="Fechar" style="text-decoration:none;font-size:20px;line-height:1;margin-left:4px">×</button></div>` +
      (data.items.length ? data.items.map(i => `<div class="cv ${i.seen ? "old" : ""}"><b>${esc(i.who)}${i.count > 1 ? ` <small style="margin:0">(${i.count})</small>` : ""}<small>${ago(i.at)}</small></b>
        <p>${esc(i.last)}</p><div class="ac"><a href="${esc(data.url)}" target="_blank" rel="noopener" data-open="${esc(i.id)}">Abrir no Teams ↗</a>${i.seen ? "" : `<button data-seen="${esc(i.id)}">Visto</button>`}</div></div>`).join("")
        : `<div class="em">${data.captured ? "Nada por aqui." : "Ainda não recebi nenhuma notificação do Teams. Deixe o Teams aberto no Chrome com as notificações permitidas."}</div>`)
      + (hidden() ? `<div class="em" style="border-top:1px solid var(--line);font-size:12px">Para ler o texto aqui, ative a prévia no Teams: <b>Configurações → Notificações → Mostrar prévia da mensagem</b>.</div>` : "");
  }
  const hidden = () => data.items.some(i => i.last.startsWith("Nova mensagem ("));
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
    if (e.target.closest("[data-close]")) { box.hidden = true; return; }
    const s = e.target.closest("[data-seen]"), o = e.target.closest("[data-open]"), a = e.target.closest("[data-all]");
    if (s) { await post("/api/teams/seen", { id: s.dataset.seen }); teams(); }
    if (o) { await post("/api/teams/seen", { id: o.dataset.open }); setTimeout(teams, 300); }
    if (a) { await post("/api/teams/seen", {}); teams(); }
  });

  document.addEventListener("keydown", e => { if (e.key === "Escape") box.hidden = true; });
  document.addEventListener("click", e => { if (!box.hidden && !tm.contains(e.target)) box.hidden = true; });
  badges(); teams(); setInterval(badges, 8000); setInterval(teams, 5000);

  // ---- limite de 5 h do plano do Claude (painel local e site): % usada, janela, e ajustes das automações
  const hm = t => new Date(t * 1000).toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  const resta = t => { const m = Math.max(0, Math.round((t * 1000 - Date.now()) / 60000)); return `${Math.floor(m / 60)}h${String(m % 60).padStart(2, "0")}`; };
  let lim = null;
  const limBox = document.getElementById("lim"), limBtn = document.getElementById("lim-b"), limPop = document.getElementById("lim-p");
  function limPaint() {
    if (!lim || lim.pct == null) { limBtn.textContent = "Limite 5 h: sem leitura"; limBox.hidden = false; limBox.className = "lim warn"; limPop.innerHTML = `<b>Sem leitura do plano</b><p class="muted">${esc(lim && lim.erro || "")}</p>`; return; }
    const c = lim.config, f1 = v => (Math.round(v * 10) / 10).toString().replace(".", ",");
    limBox.hidden = false;
    limBox.className = "lim " + (lim.bloqueio ? "bad" : lim.livre_ftd <= 5 ? "warn" : "");
    const w = [lim.auto_gasto, lim.livre_ftd, lim.fora_gasto], rest = Math.max(0, 100 - w[0] - w[1] - w[2]);
    const bar = `<span class="bar"><i class="a" style="width:${w[0]}%" title="FTD automações já gastou"></i><i class="l" style="width:${w[1]}%" title="Ainda livre para o FTD automações"></i><i class="o" style="width:${w[2]}%" title="Seu uso fora do FTD"></i><i class="r" style="width:${rest}%" title="Reservado para você: o FTD não toca"></i></span>`;
    limBtn.innerHTML = `<span>FTD: <b>${lim.estimado ? "~" : ""}${f1(lim.auto_gasto)}%</b> de ${c.cota}% · livre <b>${f1(lim.livre_ftd)}%</b></span>${bar}<span class="muted">plano ${Math.round(lim.pct)}% · ${lim.fim ? `${hm(lim.inicio)}–${hm(lim.fim)} · renova em ${resta(lim.fim)}` : "janela nova começa no próximo uso"}</span>${c.pausado ? "<b>⏸</b>" : ""}`;
    if (limPop.hidden || !limPop.contains(document.activeElement)) limPop.innerHTML = `<b>Limite de 5 horas do plano</b>
      <div class="muted">${lim.fim ? `Janela de ${hm(lim.inicio)} até ${hm(lim.fim)} (renova em ${resta(lim.fim)}).` : "A janela anterior acabou; a nova começa no próximo uso do Claude."} Plano todo: ${f1(lim.pct)}% usado, ${f1(lim.livre)}% livre.${lim.semana != null ? ` Semana: ${Math.round(lim.semana)}%.` : ""}</div>
      <div style="margin-top:8px"><span class="dot a"></span><b>FTD automações gastou ${f1(lim.auto_gasto)}%</b> de uma cota de ${c.cota}%${lim.ativos ? ` · ${lim.ativos} rodando agora` : ""}.</div>
      <div><span class="dot l"></span>Ainda pode gastar: <b>${f1(lim.livre_ftd)}%</b></div>
      <div><span class="dot o"></span>Você gastou por fora: <b>${f1(lim.fora_gasto)}%</b></div>
      <div><span class="dot r"></span>Reservado para você (o FTD não toca): <b>${f1(lim.reservado)}%</b></div>
      ${lim.erro || lim.leitura_ha > 600 ? `<div class="muted" style="margin-top:6px">Leitura do plano de há ${Math.round((lim.leitura_ha || 0) / 60)} min${lim.erro ? " (" + esc(lim.erro) + ")" : ""}: entre leituras o FTD é contado pelos tokens (~).</div>` : ""}
      ${lim.bloqueio ? `<div style="margin-top:6px;color:var(--bad)">⛔ ${esc(lim.bloqueio)}</div>` : '<div class="muted" style="margin-top:6px">FTD automações liberado.</div>'}
      <label>Cota do FTD automações (% do limite de 5 h)<input type="number" id="lim-cota" min="0" max="100" value="${c.cota}"></label>
      <label>Avisar a cada (%)<input type="number" id="lim-passo" min="1" max="100" value="${c.passo}"></label>
      <label>Pausar o FTD automações<input type="checkbox" id="lim-pausa" ${c.pausado ? "checked" : ""}></label>
      <div style="margin-top:8px"><button id="lim-salvar">Salvar</button> <span class="muted" id="lim-msg"></span></div>`;
  }
  async function limLer() { try { const r = await fetch("/api/orcamento"); if (!r.ok) return; lim = await r.json(); limPaint(); } catch (e) { /* site ou painel reiniciando: some */ } }
  limBtn.onclick = () => { limPop.hidden = !limPop.hidden; };
  limPop.addEventListener("click", async e => {
    if (e.target.id !== "lim-salvar") return;
    const n = id => Number(document.getElementById(id).value);
    try {
      const r = await (await post("/api/orcamento", { cota: n("lim-cota"), passo: n("lim-passo"), pausado: document.getElementById("lim-pausa").checked })).json();
      document.getElementById("lim-msg").textContent = r.ok ? "Salvo." : "Não salvou: " + r.error;
      if (r.ok) { lim = r.orcamento; limPaint(); }
    } catch (err) { document.getElementById("lim-msg").textContent = "Falha de conexão."; }
  });
  limLer(); setInterval(limLer, 60000);
})();
