// Abre uma página numa nova aba da janela do teste (já aberta, por CDP) para a pessoa entrar numa ferramenta externa (ex.: e-mail).
// Uso: node abrir.js <porta-cdp> <url>
const path = require('path');
const { chromium } = (() => { try { return require(path.join(__dirname, 'node_modules', 'playwright')); } catch (e) { return require(path.join(__dirname, '..', 'uitest', 'node_modules', 'playwright')); } })();
(async () => {
  const [porta, url] = process.argv.slice(2);
  const browser = await chromium.connectOverCDP('http://127.0.0.1:' + porta);
  const page = await browser.contexts()[0].newPage();
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 }).catch(() => {});
  await page.bringToFront();
  process.exit(0);  // só solta a conexão: a janela continua aberta
})().catch(e => { console.error(String(e)); process.exit(1); });
