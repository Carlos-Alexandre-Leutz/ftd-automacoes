// Abre o navegador (sempre visível) para a pessoa entrar sozinha e salva a sessão (cookies) para o teste.
// Nenhuma senha passa por aqui nem pelo LLM: a pessoa digita direto no site do ambiente (serve também para captcha e segundo fator).
// Uso: node login.js <url> <sessao.json> [porta-cdp]
// Com porta-cdp, a janela FICA ABERTA depois do login (imprime LOGIN_OK): o teste se conecta a ela por CDP e a pessoa acompanha tudo na tela.
// A sessão salva é reaproveitada nas próximas vezes: se ela ainda vale, a janela abre e fecha sozinha.
const path = require('path');
const fs = require('fs');
const { chromium } = (() => { try { return require(path.join(__dirname, 'node_modules', 'playwright')); } catch (e) { return require(path.join(__dirname, '..', 'uitest', 'node_modules', 'playwright')); } })();
(async () => {
  const [url, out, porta] = process.argv.slice(2);
  const browser = await chromium.launch({ headless: false, executablePath: process.env.QA_CHROME || undefined, args: porta ? ['--remote-debugging-port=' + porta] : [] });
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 800 }, storageState: fs.existsSync(out) ? out : undefined });
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(1500);
  const pedeSenha = () => page.locator('input[type=password]:visible').count();
  if (await pedeSenha()) {
    for (let i = 0; i < 180 && await pedeSenha(); i++) await page.waitForTimeout(1000);
    if (await pedeSenha()) { console.error('LOGIN_MANUAL_NAO_FEITO'); await browser.close(); process.exit(2); }
    await page.waitForLoadState('networkidle', { timeout: 15000 }).catch(() => {});
  }
  fs.mkdirSync(path.dirname(out), { recursive: true });
  await ctx.storageState({ path: out });
  if (!porta) { await browser.close(); return; }
  console.log('LOGIN_OK');
  await new Promise(r => browser.on('disconnected', r));  // fica aberta até a pessoa fechar ou o QA encerrar este processo
  process.exit(0);
})().catch(e => { console.error(String(e)); process.exit(1); });
