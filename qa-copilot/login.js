// Entra no ambiente com o login e a senha do usuário e salva a sessão (cookies) para o teste.
// A senha NUNCA vai para o LLM: só este script a vê.
// Uso: node login.js <url> <login> <sessao.json> [manual]   (senha em QA_PASSWORD)
// A sessão salva é reaproveitada nas próximas vezes. Com "manual", abre o navegador e a pessoa entra sozinha
// (serve para captcha e segundo fator).
const path = require('path');
const fs = require('fs');
const { chromium } = (() => { try { return require(path.join(__dirname, 'node_modules', 'playwright')); } catch (e) { return require(path.join(__dirname, '..', 'uitest', 'node_modules', 'playwright')); } })();
(async () => {
  const [url, login, out, modo] = process.argv.slice(2);
  const manual = modo === 'manual';
  const abrir = async (comSessao) => {
    const br = await chromium.launch({ headless: !manual, executablePath: process.env.QA_CHROME || undefined });
    try { return { browser: br, ctx: await br.newContext({ viewport: { width: 1366, height: 800 }, storageState: comSessao ? out : undefined }) }; }
    catch (e) { await br.close().catch(() => {}); throw e; }
  };
  let aberto;
  // sessão guardada estragada (ou navegador que caiu ao carregá-la): tenta de novo sem ela, e o login é refeito
  try { aberto = await abrir(fs.existsSync(out)); } catch (e) { if (!fs.existsSync(out)) throw e; aberto = await abrir(false); }
  const { browser, ctx } = aberto;
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(1500);
  const pedeSenha = () => page.locator('input[type=password]:visible').count();
  if (await pedeSenha()) {
    if (manual) {
      // só vale como "entrou" quando nenhuma tela de senha aparece por 5 s seguidos (o envio do login e o segundo passo
      // trocam a página e, por instantes, não há campo de senha); espera até 3 minutos
      let sem = 0;
      for (let i = 0; i < 180 && sem < 5; i++) { await page.waitForTimeout(1000); sem = (await pedeSenha().catch(() => 1)) ? 0 : sem + 1; }
      if (sem >= 5) await page.waitForLoadState('networkidle', { timeout: 15000 }).catch(() => {});
    } else {
      const user = page.locator('input[name*=login i]:visible, input[type=email]:visible, input[name*=user i]:visible, input[name*=email i]:visible, input[type=text]:visible').first();
      await user.fill(login);
      await page.locator('input[type=password]:visible').first().fill(process.env.QA_PASSWORD || '');
      // o botão de entrar só habilita depois que o captcha invisível carrega: clicar nele (Enter não envia)
      const botao = page.locator('form:has(input[type=password]) button[type=submit], form:has(input[type=password]) input[type=submit]').first();
      await botao.waitFor({ state: 'visible', timeout: 15000 }).catch(() => {});
      for (let i = 0; i < 20 && await botao.isDisabled().catch(() => false); i++) await page.waitForTimeout(500);
      if (await botao.count() && !(await botao.isDisabled().catch(() => false))) await botao.click(); else await page.keyboard.press('Enter');
      await page.waitForLoadState('networkidle', { timeout: 30000 }).catch(() => {});
      await page.waitForTimeout(2000);
    }
    if (await pedeSenha()) { console.error((manual ? 'LOGIN_MANUAL_NAO_FEITO' : 'LOGIN_FALHOU') + ' ' + page.url()); await browser.close(); process.exit(2); }
  }
  fs.mkdirSync(path.dirname(out), { recursive: true });
  await ctx.storageState({ path: out });
  await browser.close();
})().catch(e => { console.error(String(e)); process.exit(1); });
