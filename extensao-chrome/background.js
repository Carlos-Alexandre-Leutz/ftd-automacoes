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
chrome.runtime.onMessage.addListener((msg, _s, reply) => {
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
