// Repassa o sinal ao painel local. O token do painel é lido do próprio painel (só responde em 127.0.0.1).
const BASE = "http://127.0.0.1:8765";
let token = null;
async function refreshToken() { token = (await (await fetch(BASE + "/api/badges")).json()).token; }
async function post(msg) {
  const r = await fetch(BASE + "/api/teams/signal", { method: "POST", headers: { "X-Token": token, "Content-Type": "application/json" }, body: JSON.stringify(msg) });
  return r.status;
}
chrome.runtime.onMessage.addListener(async (msg) => {
  try {
    if (!token) await refreshToken();
    if ((await post(msg)) === 403) { await refreshToken(); await post(msg); }  // o painel foi reiniciado: token novo
  } catch (e) { /* painel desligado: tenta no próximo sinal */ }
});
