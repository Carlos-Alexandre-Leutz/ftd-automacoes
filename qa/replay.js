// Roda um script de caso de teste salvo (função async (page) => ...) sem IA: reteste barato de um caso que já passou.
// Uso: node replay.js '<json: uitest, cdp, state, chrome, scriptFile, timeout>'. Imprime uma linha "@@RES@@{...}".
const fs = require('fs');
(async () => {
  const a = JSON.parse(process.argv[2]);
  const { chromium } = require(require.resolve('playwright-core', { paths: [a.uitest] }));
  let browser, page;
  try {
    let ctx;
    if (a.cdp) { browser = await chromium.connectOverCDP(a.cdp); ctx = browser.contexts()[0]; }  // mesma janela do login
    else {
      browser = await chromium.launch({ headless: true, executablePath: a.chrome || undefined });
      ctx = await browser.newContext({ storageState: a.state, viewport: { width: 1366, height: 800 } });
    }
    page = await ctx.newPage();
    const fn = eval('(' + fs.readFileSync(a.scriptFile, 'utf8') + ')');
    const res = await Promise.race([fn(page), new Promise((_, rj) => setTimeout(() => rj(new Error('tempo esgotado')), a.timeout))]);
    console.log('@@RES@@' + JSON.stringify({ ok: true, res }));
  } catch (e) {
    console.log('@@RES@@' + JSON.stringify({ ok: false, erro: String((e && e.message) || e).slice(0, 300) }));
  } finally {
    try { if (page) await page.close(); } catch (e) {}
    try { if (!a.cdp && browser) await browser.close(); } catch (e) {}  // no CDP não fecha: é a janela da pessoa
    process.exit(0);
  }
})();
