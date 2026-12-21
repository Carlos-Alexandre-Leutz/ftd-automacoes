#!/usr/bin/env node
// Driver de navegador do teste na tela dos PRs: um Chrome headless logado UMA vez, comandos curtos e saída pequena.
//
//   node uidrive.js serve <pasta> <url> <login> <senha>   sobe o Chrome, entra no Vulcano local e fica escutando em 127.0.0.1
//   node uidrive.js <pasta> <comando> [args...]           manda um comando para o Chrome aberto e imprime a resposta
//
// Comandos: ir <caminho|url> | js <código> | texto [seletor] | clicar <seletor> | digitar <seletor> <texto> | esperar <ms> | foto <nome> | url | parar
// Só navega na origem do Vulcano local (qualquer outra é bloqueada). Toda resposta é cortada em MAX caracteres para não encher o contexto do modelo.
const fs = require('fs');
const path = require('path');
const http = require('http');
const crypto = require('crypto');

const MAX = 3000;
const corta = (s) => { s = String(s); return s.length > MAX ? s.slice(0, MAX) + `\n[cortado: ${s.length} caracteres]` : s; };

async function servir(pasta, base, login, senha) {
  const { chromium } = require('playwright-core');
  const origem = new URL(base).origin;
  const browser = await chromium.launch({ executablePath: process.env.UI_CHROME || '/usr/bin/google-chrome', headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 800 } });
  await ctx.route('**/*', (r) => {
    const u = r.request().url();
    return (u.startsWith(origem) || u.startsWith('data:') || u.startsWith('blob:')) ? r.continue() : r.abort();
  });
  const page = await ctx.newPage();
  page.setDefaultTimeout(8000);
  await page.goto(base + '/auth', { waitUntil: 'domcontentloaded' });
  await page.locator('input[type=text]').first().fill(login);
  await page.locator('input[type=password]').first().fill(senha);
  await Promise.all([page.waitForLoadState('load').catch(() => {}), page.keyboard.press('Enter')]);
  await page.waitForTimeout(1500);
  if (/\/auth/.test(page.url())) throw new Error('login não entrou (Não Permitido ou senha errada)');

  const assentar = () => page.waitForLoadState('networkidle', { timeout: 6000 }).catch(() => {});
  const token = crypto.randomBytes(12).toString('hex');
  const comandos = {
    async ir([alvo]) {
      await page.goto(/^https?:/.test(alvo) ? alvo : base + (alvo.startsWith('/') ? '' : '/') + alvo, { waitUntil: 'domcontentloaded' });
      await assentar();
      return `${page.url()} | ${await page.title()}`;
    },
    async js(args) {
      const codigo = args.join(' ');
      let r;
      try { r = await page.evaluate(`(async()=>(${codigo}))()`); }
      catch (e) {
        if (!/SyntaxError|Unexpected|Illegal/i.test(String(e.message))) throw e;
        r = await page.evaluate(`(async()=>{${codigo}})()`);  // aceita também um bloco de comandos com return
      }
      return r === undefined ? 'undefined' : JSON.stringify(r, null, 1);
    },
    async texto([sel]) { return await page.locator(sel || 'body').first().innerText(); },
    async clicar([sel]) { await page.locator(sel).first().click(); await assentar(); return `clicado | ${page.url()}`; },
    async digitar([sel, ...t]) { await page.locator(sel).first().fill(t.join(' ')); return 'digitado'; },
    async esperar([ms]) { await page.waitForTimeout(Math.min(+ms || 1000, 5000)); return 'ok'; },
    async foto([nome]) {
      const f = (nome || 'tela').replace(/[^\w.-]/g, '').replace(/\.png$/, '') + '.png';
      await page.screenshot({ path: path.join(pasta, f) });
      return `salvo ${f}`;
    },
    async url() { return page.url(); },
  };
  const srv = http.createServer((req, res) => {
    let corpo = '';
    req.on('data', (d) => { corpo += d; });
    req.on('end', async () => {
      const fim = (c, t) => { res.writeHead(c, { 'content-type': 'text/plain; charset=utf-8' }); res.end(corta(t)); };
      try {
        if (req.headers['x-token'] !== token) return fim(403, 'token inválido');
        const { cmd, args } = JSON.parse(corpo);
        if (cmd === 'parar') { fim(200, 'parando'); setTimeout(async () => { await browser.close(); process.exit(0); }, 100); return; }
        if (!comandos[cmd]) return fim(400, `comando desconhecido: ${cmd}. Use: ${Object.keys(comandos).join(', ')}, parar`);
        fim(200, await comandos[cmd](args || []));
      } catch (e) { fim(200, 'ERRO: ' + String(e.message).split('\n')[0]); }
    });
  });
  srv.listen(0, '127.0.0.1', () => {
    fs.writeFileSync(path.join(pasta, 'driver.json'), JSON.stringify({ port: srv.address().port, token }));
  });
  setTimeout(async () => { await browser.close().catch(() => {}); process.exit(0); }, 20 * 60 * 1000).unref();  // nunca fica órfão
}

function cliente(pasta, cmd, args) {
  let d;
  try { d = JSON.parse(fs.readFileSync(path.join(pasta, 'driver.json'), 'utf8')); } catch (e) { console.log('ERRO: navegador não está aberto'); process.exit(1); }
  const req = http.request({ host: '127.0.0.1', port: d.port, method: 'POST', headers: { 'x-token': d.token } }, (r) => { r.pipe(process.stdout); });
  req.on('error', () => { console.log('ERRO: navegador não responde'); process.exit(1); });
  req.end(JSON.stringify({ cmd, args }));
}

const [a, b, ...resto] = process.argv.slice(2);
if (a === 'serve') {
  servir(b, resto[0], resto[1], resto[2]).catch((e) => { fs.writeFileSync(path.join(b, 'driver-erro.txt'), String(e.message)); process.exit(2); });
} else if (a && b) cliente(a, b, resto);
else { console.log(fs.readFileSync(__filename, 'utf8').split('\n').slice(1, 9).join('\n')); }
