// Entra no ambiente com o login e a senha do usuário e salva a sessão (cookies) para o teste.
// A senha NUNCA vai para o LLM: só este script a vê. Uso: node login.js <url> <login> <saida.json>  (senha em QA_PASSWORD)
const path = require('path');
const { chromium } = (() => { try { return require(path.join(__dirname, 'node_modules', 'playwright')); } catch (e) { return require(path.join(__dirname, '..', 'uitest', 'node_modules', 'playwright')); } })();
(async () => {
  const [url, login, out] = process.argv.slice(2);
  const browser = await chromium.launch({ headless: true, executablePath: process.env.QA_CHROME || undefined });
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 800 } });
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
  const pass = page.locator('input[type=password]:visible').first();
  if (await pass.count()) {
    const user = page.locator('input[type=email]:visible, input[name*=login i]:visible, input[name*=user i]:visible, input[name*=email i]:visible, input[type=text]:visible').first();
    await user.fill(login);
    await pass.fill(process.env.QA_PASSWORD || '');
    await Promise.all([page.waitForLoadState('networkidle', { timeout: 30000 }).catch(() => {}), pass.press('Enter')]);
    await page.waitForTimeout(1500);
    if (await page.locator('input[type=password]:visible').count()) { console.error('LOGIN_FALHOU'); process.exit(2); }
  }
  await ctx.storageState({ path: out });
  await browser.close();
})().catch(e => { console.error(String(e)); process.exit(1); });
