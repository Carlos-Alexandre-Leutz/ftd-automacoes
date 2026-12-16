// Repassa o sinal ao painel local. O token do painel é lido do próprio painel (só responde em 127.0.0.1).
const BASE = "http://127.0.0.1:8765";
let token = null;
async function refreshToken() { token = (await (await fetch(BASE + "/api/badges")).json()).token; }
async function post(msg) {
  const r = await fetch(BASE + "/api/teams/signal", { method: "POST", headers: { "X-Token": token, "Content-Type": "application/json" }, body: JSON.stringify(msg) });
  return r.status;
}
async function call(path, body) {
  if (!token) await refreshToken();
  let r = await fetch(BASE + path, { method: "POST", headers: { "X-Token": token, "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (r.status === 403) { await refreshToken(); r = await fetch(BASE + path, { method: "POST", headers: { "X-Token": token, "Content-Type": "application/json" }, body: JSON.stringify(body) }); }
  return r.json();
}

// --- Mensagens que o painel pede para enviar no Teams (ex.: bug liberado para a QA) ---
// O painel entrega cada mensagem uma única vez; a extensão abre a conversa numa aba própria, envia e fecha.
const getJob = async () => (await chrome.storage.session.get("job")).job || null;
async function finishJob(ok, error) {
  const j = await getJob(); if (!j) return;
  await chrome.storage.session.remove("job");
  chrome.alarms.clear("job-timeout");
  try { await call("/api/outbox/done", { id: j.id, ok, error }); } catch (e) { /* painel desligado: ele marca como falhou depois de 5 min */ }
  if (j.tabId) chrome.tabs.remove(j.tabId).catch(() => {});
}
async function poll() {
  if (await getJob()) return;
  let r; try { r = await call("/api/outbox/claim", {}); } catch (e) { return; }  // painel desligado
  const j = r && r.job;
  if (!j || !/^[^\s@]+@[^\s@]+$/.test(j.to)) return;
  const url = `https://teams.microsoft.com/l/chat/0/0?users=${encodeURIComponent(j.to)}&message=${encodeURIComponent(j.text)}`;
  const tab = await chrome.tabs.create({ url, active: false });
  await chrome.storage.session.set({ job: { ...j, tabId: tab.id } });
  chrome.alarms.create("job-timeout", { delayInMinutes: 2 });
}
chrome.alarms.create("outbox", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener((a) => { if (a.name === "outbox") poll(); else if (a.name === "job-timeout") finishJob(false, "o Teams não abriu a conversa a tempo"); });

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg.outboxJob) {  // a aba do Teams pergunta se é a aba que deve enviar
    poll();
    getJob().then((j) => reply(j && sender.tab && sender.tab.id === j.tabId ? { text: j.text } : {}));
    return true;
  }
  if (msg.outboxDone) { finishJob(!!msg.outboxDone.ok, msg.outboxDone.error); return; }
  if (msg.assist) {  // pedido da IA: só quando você clica; o resultado volta para a aba
    call("/api/assist", msg.assist).then(reply, (e) => reply({ ok: false, error: "painel desligado ou inacessível" }));
    return true;
  }
  if (msg.meeting) {
    call("/api/meeting/chunk", msg.meeting).then(reply, () => reply({ ok: false, error: "painel desligado" }));
    return true;
  }
  (async () => {
    try {
      if (!token) await refreshToken();
      if ((await post(msg)) === 403) { await refreshToken(); await post(msg); }  // o painel foi reiniciado: token novo
    } catch (e) { /* painel desligado: tenta no próximo sinal */ }
  })();
});
