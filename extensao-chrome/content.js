// Roda dentro da aba do Teams. Lê só o título da aba, que mostra "(N)" quando há mensagens não lidas.
let last = "";
function tick(force) {
  const m = document.title.match(/^\((\d+)\)/);
  const s = { unread: m ? parseInt(m[1], 10) : 0, focused: document.hasFocus() && !document.hidden, title: document.title.slice(0, 200) };
  const key = JSON.stringify(s);
  if (force || key !== last) {
    last = key;
    try { chrome.runtime.sendMessage(s); } catch (e) { /* extensão recarregada */ }
  }
}
setInterval(() => tick(false), 2000);
setInterval(() => tick(true), 30000);
tick(true);
