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

// --- Envio pedido pelo painel: só a aba aberta pela extensão para essa mensagem age; as outras só avisam que existem ---
let enviando = false;
async function enviarPedido(texto) {
  const t0 = Date.now(), vazio = (ed) => !ed.innerText.replace(/\s/g, "");
  let ed = null;
  while (Date.now() - t0 < 60000 && !(ed = $('[data-tid="ckeditor"]'))) await new Promise((r) => setTimeout(r, 500));
  if (!ed) return chrome.runtime.sendMessage({ outboxDone: { ok: false, error: "caixa de mensagem do Teams não apareceu (entre no Teams no Chrome)" } });
  await new Promise((r) => setTimeout(r, 2500));  // o Teams preenche o texto do link logo depois de abrir
  if (vazio(ed)) { ed.focus(); document.execCommand("insertText", false, texto); await new Promise((r) => setTimeout(r, 500)); }
  const botao = $('[data-tid="newMessageCommands-send"]');
  if (botao) botao.click();
  else { ed.focus(); ed.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true })); }
  for (let i = 0; i < 16; i++) {  // enviou de fato quando a caixa esvazia
    await new Promise((r) => setTimeout(r, 500));
    if (vazio(ed)) return chrome.runtime.sendMessage({ outboxDone: { ok: true } });
  }
  chrome.runtime.sendMessage({ outboxDone: { ok: false, error: "não consegui apertar enviar: confira no Teams" } });
}
setInterval(() => {
  if (enviando) return;
  try { chrome.runtime.sendMessage({ outboxJob: true }, (r) => { if (r && r.text && !enviando) { enviando = true; enviarPedido(r.text); } }); } catch (e) { /* extensão recarregada */ }
}, 3000);

// --- IA no Teams: só lê o chat quando você clica; nunca envia nada ---
const $ = (s, r = document) => r.querySelector(s);
function lerChat() {
  const out = []; let autor = "", hora = "";
  for (const it of document.querySelectorAll('[data-tid="chat-pane-item"]')) {
    const msg = $('[data-tid="chat-pane-message"]', it); if (!msg) continue;
    const a = $('[data-tid="message-author-name"]', it); if (a) autor = a.textContent.trim();
    const t = $("time[datetime]", it); if (t) hora = t.getAttribute("datetime");
    const body = $('[id^="content-"]', msg); const texto = body ? body.innerText.trim() : "";
    if (texto) out.push({ autor, hora, texto });
  }
  return out.slice(-40);
}
function esc(s) { return String(s).replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c])); }
function lista(t, a) { return a && a.length ? `<b>${t}</b><ul>${a.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""; }
const css = document.createElement("style");
css.textContent = `#ftd-ia{position:fixed;z-index:99999;font:13px system-ui,sans-serif;color:#222}
#ftd-ia .bola{width:44px;height:44px;border-radius:50%;background:#5b5fc7;color:#fff;border:0;font-size:20px;cursor:grab;box-shadow:0 2px 8px #0005;user-select:none;touch-action:none}
#ftd-ia .painel{position:absolute;bottom:52px;right:0;width:min(340px,calc(100vw - 16px))}
#ftd-ia .b{background:#5b5fc7;color:#fff;border:0;border-radius:16px;padding:6px 12px;cursor:pointer;margin:4px 0 0 6px}
#ftd-ia .b:disabled{opacity:.5}#ftd-ia .box{background:#fff;border:1px solid #ccc;border-radius:8px;padding:10px;margin-bottom:6px;max-height:50vh;overflow:auto;box-shadow:0 2px 10px #0003}
#ftd-ia .barra{background:#fff;border:1px solid #ccc;border-radius:8px;padding:8px;box-shadow:0 2px 10px #0003;text-align:right}
#ftd-ia textarea{width:100%;height:110px;box-sizing:border-box}#ftd-ia input{width:100%;box-sizing:border-box;padding:4px}#ftd-ia ul{margin:2px 0 6px 18px;padding:0}`;
document.documentElement.appendChild(css);
const ui = document.createElement("div"); ui.id = "ftd-ia";
ui.innerHTML = '<div class="painel" hidden><div class="box" hidden></div><div class="barra"><input placeholder="O que responder? (opcional)"><button class="b" data-m="resumo">Resumir</button><button class="b" data-m="resposta">Sugerir resposta</button></div></div><button class="bola" title="IA no Teams (arraste para mover)">✦</button>';
document.documentElement.appendChild(ui);
// posição da bolinha: lembrada entre aberturas
try { const p = JSON.parse(localStorage.getItem("ftd-ia-pos") || "null"); if (p) { ui.style.left = p.x + "px"; ui.style.top = p.y + "px"; } } catch (e) { /* sem posição salva */ }
if (!ui.style.left) { ui.style.right = "20px"; ui.style.bottom = "170px"; }
// mantém a bolinha visível quando a janela/tela muda de tamanho (ex.: monitor menor)
function encaixar() {
  if (!ui.style.left) return;
  const r = ui.getBoundingClientRect();
  const x = Math.max(0, Math.min(innerWidth - 44, r.left)), y = Math.max(0, Math.min(innerHeight - 44, r.top));
  ui.style.left = x + "px"; ui.style.top = y + "px";
}
encaixar();
addEventListener("resize", encaixar);
setInterval(encaixar, 2000);
const painel = $(".painel", ui), bola = $(".bola", ui);
let arrasto = null;
bola.addEventListener("pointerdown", (e) => { const r = ui.getBoundingClientRect(); arrasto = { dx: e.clientX - r.left, dy: e.clientY - r.top, x0: e.clientX, y0: e.clientY, moveu: false }; bola.setPointerCapture(e.pointerId); });
bola.addEventListener("pointermove", (e) => {
  if (!arrasto) return;
  if (Math.abs(e.clientX - arrasto.x0) + Math.abs(e.clientY - arrasto.y0) > 4) arrasto.moveu = true;
  if (!arrasto.moveu) return;
  const x = Math.max(0, Math.min(innerWidth - 44, e.clientX - arrasto.dx)), y = Math.max(0, Math.min(innerHeight - 44, e.clientY - arrasto.dy));
  ui.style.right = ui.style.bottom = "auto"; ui.style.left = x + "px"; ui.style.top = y + "px";
});
bola.addEventListener("pointerup", () => {
  if (arrasto && !arrasto.moveu) painel.hidden = !painel.hidden;
  else try { localStorage.setItem("ftd-ia-pos", JSON.stringify({ x: parseInt(ui.style.left, 10), y: parseInt(ui.style.top, 10) })); } catch (e) { /* ok */ }
  arrasto = null;
});
const box = $(".box", ui);
function mostrar(html) { box.hidden = false; box.innerHTML = html + '<div style="text-align:right"><a href="#" data-x>fechar</a></div>'; $("[data-x]", box).onclick = (e) => { e.preventDefault(); box.hidden = true; }; }
ui.addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-m]"); if (!btn) return;
  const msgs = lerChat();
  if (!msgs.length) return mostrar("Não encontrei mensagens neste chat.");
  const tit = $('[data-tid="chat-title"]');
  btn.disabled = true; mostrar("Pensando… (até ~30 s)");
  try {
    chrome.runtime.sendMessage({ assist: { modo: btn.dataset.m, mensagens: msgs, dica: $("input", ui).value, chat: tit ? tit.textContent.trim() : "" } }, (r) => {
      btn.disabled = false;
      if (!r || !r.ok) return mostrar("Erro: " + esc((r && r.error) || "sem resposta do painel"));
      const x = r.resultado;
      if (btn.dataset.m === "resumo") return mostrar(`<p>${esc(x.resumo)}</p>${lista("Para mim", x.para_mim)}${lista("Pendências", x.pendencias)}${lista("Decisões", x.decisoes)}`);
      mostrar(`<textarea>${esc(x.resposta)}</textarea><button class="b" data-a="copiar">Copiar</button><button class="b" data-a="campo">Colocar no campo</button><div style="font-size:11px">Nada é enviado: revise e envie você.</div>`);
      const ta = $("textarea", box);
      $('[data-a="copiar"]', box).onclick = () => navigator.clipboard.writeText(ta.value);
      $('[data-a="campo"]', box).onclick = () => { const ed = $('[data-tid="ckeditor"]'); if (ed) { ed.focus(); document.execCommand("insertText", false, ta.value); } };
    });
  } catch (err) { btn.disabled = false; mostrar("Extensão recarregada: atualize a aba (F5)."); }
});
