// Abre o navegador (sempre visível) para a pessoa entrar sozinha e salva a sessão (cookies) para o teste.
// Nenhuma senha passa por aqui nem pelo LLM: a pessoa digita direto no site do ambiente (serve também para captcha e segundo fator).
// Uso: node login.js <url> <sessao.json> [porta-cdp]
// Com porta-cdp: abre o Chrome COMO UM NAVEGADOR NORMAL (sem as flags de automação do Playwright, por isso o login do Google/e-mail
// não é bloqueado como "navegador não seguro"), com um perfil próprio guardado (QA_PERFIL: os logins ficam salvos entre testes).
// A janela FICA ABERTA depois do login (imprime LOGIN_OK): o teste se conecta a ela por CDP e a pessoa acompanha tudo na tela.
// Sem porta-cdp (QA_HEADLESS): abre uma janela do Playwright, salva a sessão e fecha sozinha.
const path = require('path');
const fs = require('fs');
const { spawn } = require('child_process');
const { chromium } = (() => { try { return require(path.join(__dirname, 'node_modules', 'playwright')); } catch (e) { return require(path.join(__dirname, '..', 'uitest', 'node_modules', 'playwright')); } })();
const dorme = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const [url, out, porta] = process.argv.slice(2);
  let browser, ctx, page, filho;
  if (porta) {
    const perfil = process.env.QA_PERFIL || path.join(path.dirname(out), 'perfil-chrome');
    fs.mkdirSync(perfil, { recursive: true });
    filho = spawn(process.env.QA_CHROME || chromium.executablePath(), ['--remote-debugging-port=' + porta, '--user-data-dir=' + perfil,
      '--no-first-run', '--no-default-browser-check', '--window-size=1366,900', url], { stdio: 'ignore' });
    const mata = () => { try { filho.kill(); } catch (e) {} };
    process.on('exit', mata); process.on('SIGTERM', () => { mata(); process.exit(0); });
    filho.on('exit', () => process.exit(0));  // a pessoa fechou a janela
    for (let i = 0; i < 60 && !browser; i++) { try { browser = await chromium.connectOverCDP('http://127.0.0.1:' + porta); } catch (e) { await dorme(500); } }
    if (!browser) throw new Error('Não consegui conectar ao navegador aberto.');
    ctx = browser.contexts()[0];
    page = ctx.pages()[0] || await ctx.newPage();
  } else {
    browser = await chromium.launch({ headless: false, executablePath: process.env.QA_CHROME || undefined });
    ctx = await browser.newContext({ viewport: { width: 1366, height: 800 }, storageState: fs.existsSync(out) ? out : undefined });
    page = await ctx.newPage();
  }
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(1500);
  const pedeSenha = () => page.locator('input[type=password]:visible').count();
  if (await pedeSenha()) {
    for (let i = 0; i < 180 && await pedeSenha(); i++) await page.waitForTimeout(1000);
    if (await pedeSenha()) { console.error('LOGIN_MANUAL_NAO_FEITO'); if (!porta) await browser.close(); process.exit(2); }
    await page.waitForLoadState('networkidle', { timeout: 15000 }).catch(() => {});
  }
  fs.mkdirSync(path.dirname(out), { recursive: true });
  await ctx.storageState({ path: out });
  if (!porta) { await browser.close(); return; }
  console.log('LOGIN_OK');
  await new Promise(() => {});  // fica aberta até a pessoa fechar a janela ou o QA encerrar este processo
})().catch(e => { console.error(String(e)); process.exit(1); });
