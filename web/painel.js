// Painel na web: lê o que o painel local (FTD automações) copiou para painel/<uid>/dados/<seção> e envia pedidos
// (aprovar, comentar, chat do bug...) para ctl/<uid>/fila/<hash da chave>, que o painel local executa e responde em `res`.
// Só o dono, logado, lê e escreve; as regras estão em firestore.rules.
import { initializeApp } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-app.js";
import { getAuth, onAuthStateChanged, signInWithPopup, GoogleAuthProvider, signOut } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-auth.js";
import { getFirestore, doc, getDoc, setDoc, updateDoc, deleteField, onSnapshot } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-firestore.js";
import { firebaseConfig } from "./firebase-config.js";

const auth = getAuth(initializeApp(firebaseConfig));
const db = getFirestore();
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const seguro = (u) => (/^https:\/\//.test(u || "") ? esc(u) : "");
const link = (u, t) => (seguro(u) ? `<a href="${seguro(u)}" target="_blank" rel="noopener noreferrer">${t}</a>` : t);

const dados = {};
const pendentes = new Map(); // id do pedido -> texto mostrado enquanto espera
let aba = "hoje", user = null, filaRef = null, cancelar = [], chatAberto = null, cancelaChat = null, batida = null;

const ABAS = [["hoje", "Hoje"], ["prs", "PRs"], ["bugs", "Bugs"], ["tarefas", "Tarefas"], ["reunioes", "Reuniões"], ["horo", "Horômetro"]];
const ESTADOS = ["To Do", "In Progress", "On Hold", "Done"];

const card = (cls, corpo) => `<div class="item card card-body py-2 ${cls}">${corpo}</div>`;
const vazio = (t) => `<div class="text-secondary">${t}</div>`;
const btn = (acao, args, texto, cls = "btn-outline-light") => `<button class="btn btn-sm ${cls}" data-acao="${acao}" ${Object.entries(args).map(([k, v]) => `data-${k}="${esc(v)}"`).join(" ")}>${texto}</button>`;

const RENDER = {
  hoje(d) {
    const h = d.hoje?.hoje || [], o = d.hoje?.ontem;
    let html = h.length ? h.map((i) => card(i.forte ? "forte" : "", link(i.link, esc(i.texto)))).join("") : vazio("Nada pendente para hoje.");
    if (o) {
      const lista = (t, a) => (a?.length ? `<div><strong>${t}:</strong> ${a.map((i) => esc(typeof i === "string" ? i : `#${i.id} ${i.texto}`)).join("; ")}</div>` : "");
      html += `<h2 class="h6 mt-3 text-secondary">O que fiz ontem (${esc(o.label)})</h2>` + card("", lista("Fechei", o.fechei) + lista("Continuei", o.continuei) + lista("Iniciei", o.iniciei) + lista("PRs", o.prs) + lista("Reuniões", o.reunioes));
    }
    return html;
  },
  prs(d) {
    const l = d.prs?.itens || [];
    return l.length ? l.map((p) => card(p.estado === "aprovado" || p.estado === "mesclado" ? "ok" : /manual|erro/.test(p.estado) ? "atencao" : "",
      `<div class="d-flex gap-2 flex-wrap"><strong>${link(p.link, "PR " + esc(p.pr))}</strong><span class="badge text-bg-secondary">${esc(p.estado)}</span></div>
       <div>${esc(p.titulo)}</div>
       ${p.veredito ? `<div class="small"><strong>${esc(p.veredito)}</strong> ${esc(p.porque)}</div>` : ""}
       ${(p.acoes || []).map((a) => `<div class="small">• ${esc(a)}</div>`).join("")}
       <div class="small text-secondary">${esc(p.acao)}</div>
       <details class="small mt-1"><summary>Etapas${p.comentario ? " e comentário sugerido" : ""}</summary>
         ${(p.etapas || []).map((e) => `<div>${e.estado === "feito" ? "✔" : e.estado === "falhou" ? "✖" : "…"} ${esc(e.nome)} <span class="text-secondary">${esc(e.texto)}</span></div>`).join("")}
         ${p.comentario ? `<pre class="mt-2 text-wrap" style="font: inherit">${esc(p.comentario)}</pre>` : ""}</details>
       <div class="d-flex gap-2 flex-wrap mt-2">${btn("aprovar", { pr: p.pr }, "Aprovar", "btn-success")}${btn("comentar", { pr: p.pr, texto: p.comentario || "" }, "Comentar")}${btn("rodar", { pr: p.pr }, "Rodar de novo")}</div>`)).join("") : vazio("Nenhum PR hoje.");
  },
  bugs(d) {
    const l = d.bugs?.itens || [];
    return l.length ? l.map((b) => card(/^[12]/.test(b.severidade || "") || b.prioridade === 1 ? "forte" : "",
      `<div class="d-flex gap-2 flex-wrap"><strong>${link(b.link, "Bug " + esc(b.id))}</strong><span class="badge text-bg-secondary">${esc(b.estado)}</span>
       ${b.andamento ? `<span class="badge text-bg-info">${esc(b.andamento)}${b.ocupado ? " …" : ""}</span>` : ""}${b.pr ? `<span class="badge text-bg-success">${link(b.prUrl, "PR " + esc(b.pr))} ${esc(b.prState || "")}</span>` : ""}</div>
       <div>${esc(b.titulo)}</div><div class="small text-secondary">Prioridade ${esc(b.prioridade ?? "-")} · Severidade ${esc(b.severidade ?? "-")}</div>
       ${b.resumo ? `<div class="small mt-1">${esc(b.resumo)}</div>` : ""}
       <details class="small mt-1"><summary>Passos</summary>${(b.passos || []).map((p) => `<div><span class="text-secondary">${esc(p.ts)}</span> ${esc(p.msg)}</div>`).join("")}</details>
       <div class="d-flex gap-2 flex-wrap mt-2">${b.fora ? "" : btn("bug-run", { id: b.id }, "Corrigir", "btn-primary")}${btn("chat", { id: b.id }, "Chat")}${btn("bug-validate", { id: b.id }, "Validar")}
       ${btn("bug-pr", { id: b.id }, "Abrir PR")}${btn("bug-qa", { id: b.id }, "Liberar para QA")}${btn("bug-stop", { id: b.id }, "Parar", "btn-outline-danger")}</div>`)).join("") : vazio("Nenhum bug seu.");
  },
  tarefas(d) {
    const l = d.tarefas?.itens || [];
    return l.length ? l.map((t) => card("", `<div class="d-flex gap-2 flex-wrap"><strong>${link(t.link, "#" + esc(t.id))}</strong><span class="badge text-bg-secondary">${esc(t.state)}</span><span class="small text-secondary">${esc(t.type)}</span></div>
       <div>${esc(t.title)}</div><div class="small text-secondary">Feito ${esc(t.completed ?? 0)} h · Falta ${esc(t.remaining ?? 0)} h</div>
       <div class="d-flex gap-2 flex-wrap mt-2"><select class="form-select form-select-sm w-auto" data-mover="${esc(t.id)}">${ESTADOS.map((e) => `<option ${e === t.state ? "selected" : ""}>${e}</option>`).join("")}</select>
       ${btn("horas", { id: t.id }, "Lançar horas")}</div>`)).join("") : vazio("Nenhuma tarefa na sprint.");
  },
  reunioes(d) {
    const l = d.reunioes?.itens || [], n = d.teams?.naoVistas;
    return (n ? card("atencao", `${esc(n)} mensagem(ns) do Teams não vista(s) (responda no computador)`) : "") +
      (l.length ? l.map((m) => card("", `<strong>${esc(m.inicio)}–${esc(m.fim)}</strong> ${esc(m.titulo)}`)).join("") : vazio("Sem reuniões hoje."));
  },
  horo(d) {
    const l = d.horo?.dias || [];
    return l.length ? l.map((x) => card(x.state ? "ok" : "", `<div class="d-flex gap-2"><strong>${esc(x.weekday)} ${esc(x.day)}</strong>${x.state ? `<span class="badge text-bg-success">${esc(x.state)}</span>` : ""}</div>
       <textarea class="form-control form-control-sm my-2" rows="4" data-horo="${esc(x.day)}">${esc(x.text)}</textarea>
       <div class="d-flex gap-2">${btn("horo-enviar", { day: x.day }, "Enviar ao Horômetro", "btn-primary")}${btn("horo-marcar", { day: x.day }, "Já preenchi")}</div>`)).join("") : vazio("Sem dias para mostrar.");
  },
};

function desenhar() {
  $("abas").innerHTML = ABAS.map(([k, t]) => `<li class="nav-item"><button class="nav-link ${k === aba ? "active" : ""}" data-aba="${k}">${t}</button></li>`).join("");
  // não apaga o que você está digitando
  if (document.activeElement?.matches?.("textarea, select")) return;
  $("lista").innerHTML = RENDER[aba](dados);
  const quando = Object.entries(dados._em || {}).filter(([k]) => k !== "res").map(([, v]) => v).sort().pop();
  $("atualizado").textContent = quando ? "Atualizado em " + quando.replace("T", " ").slice(0, 16) : "";
  $("pendentes").innerHTML = [...pendentes.values()].map((t) => `<div class="alert alert-info py-1 mb-1">⏳ ${esc(t)}…</div>`).join("");
}

// ---------- pedidos ----------
async function enviar(path, body, rotulo) {
  if (!filaRef) return aviso("Ainda conectando ao painel; tente de novo em instantes.", true);
  const id = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  pendentes.set(id, rotulo);
  desenhar();
  try {
    await updateDoc(filaRef, { [`itens.${id}`]: { path, body: JSON.stringify(body || {}), em: String(Date.now()) } });
  } catch {
    pendentes.delete(id);
    aviso("Não consegui enviar o pedido.", true);
    desenhar();
  }
}
function aviso(texto, erro) {
  const e = document.createElement("div");
  e.className = `alert alert-${erro ? "danger" : "success"} py-1 mb-1`;
  e.textContent = texto;
  $("avisos").append(e);
  setTimeout(() => e.remove(), erro ? 9000 : 4000);
}
function receberResultados(res) {
  for (const [id, r] of Object.entries(res || {})) {
    if (!pendentes.has(id)) continue;
    const rotulo = pendentes.get(id);
    pendentes.delete(id);
    aviso(r.ok ? `${rotulo}: feito${r.url ? " — " + r.url : ""}` : `${rotulo}: ${r.error || "falhou"}`, !r.ok);
    updateDoc(filaRef, { [`itens.${id}`]: deleteField() }).catch(() => {});
  }
  desenhar();
}
function pedirTexto(titulo, inicial, tipo = "textarea") {
  return new Promise((ok) => {
    const d = $("dlg");
    $("dlg-titulo").textContent = titulo;
    const campo = $("dlg-campo");
    campo.value = inicial || "";
    campo.rows = tipo === "textarea" ? 6 : 1;
    d.returnValue = "";
    d.onclose = () => ok(d.returnValue === "ok" ? campo.value.trim() : null);
    d.showModal();
  });
}
const post = (c, rotulo) => enviar(c.path, c.body, rotulo);

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-acao]");
  if (b) {
    const { acao, pr, id, day, texto } = b.dataset;
    if (acao === "aprovar" && confirm(`Aprovar o PR ${pr}?`)) post({ path: `/api/approve/${pr}` }, `Aprovar PR ${pr}`);
    else if (acao === "comentar") { const t = await pedirTexto(`Comentar no PR ${pr}`, texto); if (t) post({ path: `/api/comment/${pr}`, body: { text: t } }, `Comentar PR ${pr}`); }
    else if (acao === "rodar" && confirm(`Rodar tudo de novo no PR ${pr}?`)) post({ path: `/api/rerun/${pr}` }, `Rodar PR ${pr}`);
    else if (acao === "bug-run" && confirm(`Corrigir o bug ${id}?`)) post({ path: `/api/bug/run/${id}` }, `Corrigir bug ${id}`);
    else if (acao === "bug-validate") post({ path: `/api/bug/validate/${id}` }, `Validar bug ${id}`);
    else if (acao === "bug-pr" && confirm(`Abrir o PR do bug ${id}?`)) post({ path: `/api/bug/pr/${id}` }, `Abrir PR do bug ${id}`);
    else if (acao === "bug-qa" && confirm(`Liberar o bug ${id} para a QA?`)) post({ path: `/api/bug/qa/${id}` }, `Liberar bug ${id} para QA`);
    else if (acao === "bug-stop") post({ path: `/api/bug/stop/${id}` }, `Parar bug ${id}`);
    else if (acao === "chat") abrirChat(id);
    else if (acao === "horas") {
      const h = await pedirTexto(`Horas na tarefa ${id} (ex.: 1,5)`, "", "linha");
      if (h) { const n = await pedirTexto("Comentário (opcional)", ""); post({ path: `/api/hours/${id}`, body: { hours: Number(h.replace(",", ".")), note: n || "" } }, `Horas na tarefa ${id}`); }
    } else if (acao === "horo-enviar") {
      const t = document.querySelector(`[data-horo="${day}"]`)?.value || "";
      if (confirm(`Enviar o texto de ${day} ao Horômetro (fica pendente para você aceitar)?`)) post({ path: "/api/horometro/send", body: { day, text: t } }, `Horômetro ${day}`);
    } else if (acao === "horo-marcar") post({ path: "/api/horometro/mark", body: { day, on: true } }, `Marcar ${day} como preenchido`);
    return;
  }
  const a = e.target.closest("[data-aba]");
  if (a) { aba = a.dataset.aba; desenhar(); }
});
document.addEventListener("change", (e) => {
  const s = e.target.closest("[data-mover]");
  if (s) post({ path: `/api/move/${s.dataset.mover}`, body: { state: s.value } }, `Mover tarefa ${s.dataset.mover} para ${s.value}`);
  s?.blur();
});
document.addEventListener("focusout", () => setTimeout(desenhar, 300));
$("dlg-ok").onclick = () => $("dlg").close("ok");
$("dlg-cancelar").onclick = () => $("dlg").close("");

// ---------- chat do bug (a seção só é lida enquanto o chat está aberto) ----------
function abrirChat(id) {
  chatAberto = id;
  $("chat-titulo").textContent = `Chat do bug ${id}`;
  $("chat-msgs").innerHTML = "";
  $("chat").showModal();
  cancelaChat?.();
  cancelaChat = onSnapshot(doc(db, "painel", user.uid, "dados", `bugchat${id}`), (snap) => {
    const v = snap.data();
    let c = { msgs: [] };
    try { c = v ? JSON.parse(v.json) : c; } catch { /* mantém vazio */ }
    $("chat-msgs").innerHTML = c.msgs.map((m) => `<div class="chat-msg ${m.role === "user" ? "eu" : "bot"}"><small class="text-secondary">${esc(m.ts)} ${m.role === "user" ? "você" : esc(m.role)}</small><br>${esc(m.text)}</div>`).join("") + (c.ocupado ? `<div class="text-secondary small">Claude está trabalhando…</div>` : "");
    $("chat-msgs").scrollTop = 1e9;
  });
}
$("chat-fechar").onclick = () => { $("chat").close(); cancelaChat?.(); cancelaChat = null; chatAberto = null; };
$("chat-form").onsubmit = (e) => {
  e.preventDefault();
  const t = $("chat-texto").value.trim();
  if (!t || !chatAberto) return;
  post({ path: `/api/bug/chat/${chatAberto}`, body: { text: t, interrupt: $("chat-interromper").checked } }, `Mensagem no bug ${chatAberto}`);
  $("chat-texto").value = "";
};

// ---------- login e ligação com o painel local ----------
async function sinalDeVida() {
  if (document.visibilityState === "visible" && filaRef) setDoc(filaRef, { visto: String(Date.now()) }, { merge: true }).catch(() => {});
}
$("entrar").onclick = () => signInWithPopup(auth, new GoogleAuthProvider());
$("sair").onclick = () => signOut(auth);
document.addEventListener("visibilitychange", sinalDeVida);

onAuthStateChanged(auth, async (u) => {
  user = u;
  cancelar.forEach((f) => f());
  cancelar = [];
  clearInterval(batida);
  filaRef = null;
  for (const k of Object.keys(dados)) delete dados[k];
  $("entrar").classList.toggle("d-none", !!u);
  $("sair").classList.toggle("d-none", !u);
  $("conteudo").classList.toggle("d-none", !u);
  $("aviso").classList.toggle("d-none", !!u);
  if (!u) return;
  dados._em = {};
  const falha = () => { $("aviso").classList.remove("d-none"); $("aviso").textContent = "Sem permissão para ler o painel. As regras novas do Firestore já foram publicadas?"; };
  for (const s of ["prs", "bugs", "tarefas", "hoje", "reunioes", "teams", "horo", "res"]) {
    cancelar.push(onSnapshot(doc(db, "painel", u.uid, "dados", s), (snap) => {
      const v = snap.data();
      try { dados[s] = v ? JSON.parse(v.json) : null; dados._em[s] = v?.em || ""; } catch { dados[s] = null; }
      if (s === "res") receberResultados(dados.res); else desenhar();
    }, falha));
  }
  try {
    const api = await getDoc(doc(db, "users", u.uid, "config", "api"));
    if (api.exists()) {
      filaRef = doc(db, "ctl", u.uid, "fila", api.data().hash);
      await setDoc(filaRef, { visto: String(Date.now()) }, { merge: true });
      batida = setInterval(sinalDeVida, 60000);
    } else $("aviso").classList.remove("d-none"), $("aviso").textContent = "Gere a conexão no Horômetro (Conectar IA > Gerar conexão) para poder comandar o painel daqui.";
  } catch { falha(); }
  desenhar();
});
