// Faz as telas do painel local (scripts/*.html, as MESMAS) funcionarem no site: no lugar de falar com o painel em
// 127.0.0.1, `fetch("/api/...")` lê a cópia que o painel do computador mantém no Firestore e, nos botões (POST),
// manda um pedido que o computador executa. No computador local este arquivo não faz nada.
// Lista de rotas publicadas: PUBLICAR em scripts/dashboard.py (mantenha igual a PUBLICADOS abaixo).
(() => {
  if (/^(127\.0\.0\.1|localhost)$/.test(location.hostname)) return;
  window.FTD_WEB = true;
  const realFetch = window.fetch.bind(window);
  const SDK = "https://www.gstatic.com/firebasejs/10.12.2/";
  const PUBLICADOS = [/^\/api\/(status|tasks|bugs|links|teams|badges|resumo|orcamento|pushkey)$/, /^\/api\/meeting\/list$/, /^\/api\/horometro\/days$/, /^\/api\/chat$/, /^\/api\/chat\/\d+$/, /^\/api\/bug\/chat\/\d+$/, /^\/api\/qa\/(runs|estado)$/, /^\/api\/myprs$/];
  const secaoDe = (p) => p.toLowerCase().replace(/[^a-z0-9]/g, "_").replace(/_+/g, "_").replace(/^_|_$/g, "");
  const hojeISO = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { "Content-Type": "application/json" } });
  const SEM_DADO = { error: "O computador ainda não enviou esta informação (está ligado e com o painel rodando?)" };

  let ready, fb, uid, filaRef, db, pronto = false;
  // Última cópia de cada seção no navegador: a tela abre na hora com o que viu da última vez e atualiza assim que o Firebase responde.
  const lerCache = (sec) => { try { const v = localStorage.getItem("ftd:" + sec); return v === null ? undefined : JSON.parse(v); } catch { return undefined; } };
  const gravarCache = (sec, d) => { try { localStorage.setItem("ftd:" + sec, JSON.stringify(d)); } catch { /* cheio ou bloqueado */ } };
  const limparCache = () => { try { Object.keys(localStorage).filter((k) => k.startsWith("ftd:")).forEach((k) => localStorage.removeItem(k)); } catch { /* ok */ } };
  const pendentes = new Map(); // id do pedido -> resolve
  const secoes = new Map(); // seção -> { data, first }
  const emMemoria = new Map(); // leitura sob demanda -> { at, data }

  function tela(html) {
    let e = document.getElementById("ftd-web");
    if (!e) {
      e = document.createElement("div");
      e.id = "ftd-web";
      e.style.cssText = "position:fixed;inset:0;z-index:99999;display:flex;align-items:center;justify-content:center;background:var(--bg,#111);color:var(--text,#eee);font:16px system-ui,sans-serif;text-align:center;padding:24px";
      document.documentElement.append(e);
    }
    e.innerHTML = html;
    return e;
  }

  async function iniciar() {
    tela("Conectando…");
    const [app, auth, fs, cfg] = await Promise.all([import(SDK + "firebase-app.js"), import(SDK + "firebase-auth.js"), import(SDK + "firebase-firestore.js"), import("./firebase-config.js")]);
    fb = { ...fs, ...auth };
    const a = auth.getAuth(app.initializeApp(cfg.firebaseConfig));
    db = fs.getFirestore();
    const user = await new Promise((ok) => auth.onAuthStateChanged(a, (u) => {
      if (u) return ok(u);
      tela(`<div><h1 style="font-size:20px">FTD automações</h1><p>Entre com a conta Google do Horômetro para ver o painel do seu computador.</p><button id="ftd-entrar" style="font:inherit;padding:10px 18px;border-radius:8px;border:0;background:#5b5fc7;color:#fff">Entrar com Google</button></div>`)
        .querySelector("#ftd-entrar").onclick = () => auth.signInWithPopup(a, new auth.GoogleAuthProvider());
    }));
    uid = user.uid;
    document.getElementById("ftd-web")?.remove();
    const api = await fs.getDoc(fs.doc(db, "users", uid, "config", "api"));
    if (!api.exists()) { tela("Gere a conexão no Horômetro (Conectar IA &gt; Gerar conexão) e cole no painel do computador."); throw new Error("sem conexão"); }
    filaRef = fs.doc(db, "ctl", uid, "fila", api.data().hash);
    const vida = () => document.visibilityState === "visible" && fs.setDoc(filaRef, { visto: String(Date.now()) }, { merge: true }).catch(() => {});
    await vida();
    setInterval(vida, 60000);
    document.addEventListener("visibilitychange", vida);
    ouvirResultados();
    faixa();
    if ("Notification" in window && Notification.permission === "granted") inscrever(false).catch(() => {}); // renova a inscrição sem perguntar
    pronto = true;
  }

  // ---- avisos no celular (push): o computador envia (scripts/webpush.py); aqui o aparelho se inscreve. iPhone: só com o site na Tela de Início.
  const b64 = (u) => Uint8Array.from(atob((u + "=".repeat((4 - (u.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
  async function inscrever(pedir) {
    if (!("serviceWorker" in navigator) || !("PushManager" in window)) throw new Error("Este navegador não recebe avisos. No iPhone, abra pelo ícone da Tela de Início.");
    if (Notification.permission === "default" && pedir) await Notification.requestPermission();
    if (Notification.permission !== "granted") throw new Error("Avisos não permitidos. Ajustes do iPhone > Notificações > FTD.");
    const reg = await navigator.serviceWorker.register("sw.js");
    await navigator.serviceWorker.ready;
    const { key } = await (await fetch("/api/pushkey")).json();
    const sub = (await reg.pushManager.getSubscription()) || (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64(key) }));
    const id = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(sub.endpoint)))).slice(0, 8).map((x) => x.toString(16).padStart(2, "0")).join("");
    await fb.setDoc(filaRef, { pushes: { [id]: JSON.stringify(sub.toJSON()) } }, { merge: true });
    return true;
  }
  window.FTD_PUSH = { ativar: () => inscrever(true), estado: () => ("Notification" in window ? Notification.permission : "indisponivel") };

  function ouvirResultados() {
    fb.onSnapshot(fb.doc(db, "painel", uid, "dados", "res"), (snap) => {
      const v = snap.data();
      let res = {};
      try { res = v ? JSON.parse(v.json) : {}; } catch { /* vazio */ }
      for (const [id, r] of Object.entries(res)) {
        const ok = pendentes.get(id);
        if (!ok) continue;
        pendentes.delete(id);
        ok(r);
        fb.updateDoc(filaRef, { [`itens.${id}`]: fb.deleteField() }).catch(() => {});
      }
    });
  }

  function faixa() {
    const f = document.createElement("div");
    f.className = "ftd-faixa";
    f.style.cssText = "position:fixed;left:8px;bottom:8px;z-index:25;font:12px system-ui,sans-serif;padding:4px 10px;border-radius:99px;background:var(--card,#222);color:var(--muted,#aaa);border:1px solid var(--line,#444)";
    document.body.append(f);
    let em = 0;
    const t = document.createElement("span");
    t.className = "t";
    f.prepend(t);
    const pinta = () => { const m = Math.round((Date.now() - em) / 60000); t.textContent = !em ? "Conectando ao computador…" : m < 3 ? "● Computador online" : `○ Computador sem sinal há ${m} min`; f.title = t.textContent; f.style.color = em && m < 3 ? "#4caf50" : "#e0a030"; };
    fb.onSnapshot(fb.doc(db, "painel", uid, "dados", "vivo"), (s) => { try { em = new Date(JSON.parse(s.data().json).em).getTime(); } catch { em = 0; } pinta(); });
    setInterval(pinta, 30000);
    const sair = document.createElement("a");
    sair.textContent = " · sair";
    sair.href = "#";
    const deslogar = () => fb.signOut(fb.getAuth()).then(() => { limparCache(); location.reload(); });
    window.FTD_SAIR = deslogar;
    sair.onclick = (e) => { e.preventDefault(); deslogar(); };
    f.append(sair);
  }

  function secao(sec) {
    let e = secoes.get(sec);
    if (!e) {
      e = { data: null };
      e.first = new Promise((ok) => fb.onSnapshot(fb.doc(db, "painel", uid, "dados", sec), (snap) => {
        const v = snap.data();
        try { e.data = v ? JSON.parse(v.json) : null; } catch { e.data = null; }
        if (e.data !== null) gravarCache(sec, e.data);
        ok();
      }, () => ok()));
      secoes.set(sec, e);
    }
    return e;
  }

  function pedir(m, path, body, otp) {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    return new Promise((ok) => {
      const timer = setTimeout(() => { pendentes.delete(id); ok({ ok: false, error: "O computador não respondeu (desligado ou painel parado?)." }); }, 120000);
      pendentes.set(id, (r) => { clearTimeout(timer); ok(r); });
      fb.updateDoc(filaRef, { [`itens.${id}`]: { m, path, body: JSON.stringify(body || {}), em: String(Date.now()), otp: otp || "" } })
        .catch(() => { clearTimeout(timer); pendentes.delete(id); ok({ ok: false, error: "Não consegui enviar o pedido ao computador." }); });
    });
  }

  function pedirCodigo(msg) {
    return new Promise((ok) => {
      const e = tela(`<div style="max-width:340px"><h1 style="font-size:18px">Código de segurança</h1><p>${msg || "Digite o código do app autenticador."}</p>
        <input id="ftd-cod" inputmode="numeric" autocomplete="one-time-code" maxlength="8" style="font:22px monospace;text-align:center;width:100%;padding:8px;border-radius:8px;border:1px solid #666;background:transparent;color:inherit">
        <p><button id="ftd-ok" style="font:inherit;padding:8px 16px;border-radius:8px;border:0;background:#5b5fc7;color:#fff">Confirmar</button>
        <button id="ftd-x" style="font:inherit;padding:8px 16px;border-radius:8px;border:1px solid #666;background:transparent;color:inherit">Cancelar</button></p></div>`);
      const fim = (v) => { e.remove(); ok(v); };
      e.querySelector("#ftd-ok").onclick = () => fim(e.querySelector("#ftd-cod").value.trim());
      e.querySelector("#ftd-x").onclick = () => fim("");
      e.querySelector("#ftd-cod").focus();
    });
  }

  async function api(metodo, u, init) {
    const chave = u.pathname + u.search;
    if (metodo === "POST") {
      await ready;
      let body = {};
      try { body = init?.body ? JSON.parse(init.body) : {}; } catch { /* sem corpo */ }
      let r = await pedir("POST", chave, body);
      while (r.otp) { // ação que mexe em algo: o computador pede o código do app autenticador
        const cod = await pedirCodigo(r.error);
        if (!cod) break;
        r = await pedir("POST", chave, body, cod);
      }
      try { return json(r.body ? JSON.parse(r.body) : { ok: r.ok, error: r.error }); } catch { return json({ ok: r.ok, error: r.error }); }
    }
    const publicado = PUBLICADOS.some((p) => p.test(u.pathname) && !u.search) || (u.pathname === "/api/meetings" && u.search === "?date=" + hojeISO());
    const sec = secaoDe(chave);
    if (publicado && !pronto) { // ainda conectando: mostra o que já tinha visto (e a conexão continua em segundo plano)
      const c = lerCache(sec);
      if (c !== undefined && c !== null) return json(c);
    }
    await ready;
    if (publicado) {
      const e = secao(sec);
      await e.first;
      return e.data === null ? json(SEM_DADO, 503) : json(e.data);
    }
    const m = emMemoria.get(chave);
    if (m && Date.now() - m.at < 45000) return json(m.data);
    const r = await pedir("GET", chave);
    if (!r.ok) return json({ error: r.error || "falhou" }, 502);
    const snap = await fb.getDocFromServer(fb.doc(db, "painel", uid, "dados", r.secao || sec));
    const data = JSON.parse(snap.data().json);
    emMemoria.set(chave, { at: Date.now(), data });
    return json(data);
  }

  ready = iniciar();
  ready.catch(() => {});
  window.fetch = (input, init) => {
    const u = new URL(typeof input === "string" ? input : input.url, location.href);
    if (!u.pathname.startsWith("/api/")) return realFetch(input, init);
    return api(((init && init.method) || "GET").toUpperCase(), u, init);
  };
})();
