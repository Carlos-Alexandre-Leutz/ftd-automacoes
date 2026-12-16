"""Motor do FTD automações QA: lê a PBI, entra no ambiente, o LLM do Copilot do usuário testa na tela, gera o relatório."""
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import threading
import time
import urllib.parse

import azure
import store

HERE = os.path.dirname(os.path.abspath(__file__))
UITEST = HERE if os.path.isdir(os.path.join(HERE, "node_modules", "playwright")) else os.path.join(HERE, "..", "uitest")
_lock = threading.Lock()

PROMPT = """Você é um QA de software. Teste NA TELA, no ambiente {env}, se a PBI abaixo foi atendida.
O navegador já está logado. Use as ferramentas do navegador (playwright): leia a tela por snapshot (texto) e tire prints com browser_take_screenshot
(filename curto, ex.: 01-lista.png) nos passos que provam cada critério. Não saia de {env}. Não altere nem apague dados reais além do necessário para o teste.

PBI {id} ({tipo}): {titulo}
Descrição:
{descricao}
Critérios de aceite:
{criterios}
Passos para reproduzir (se for bug):
{repro}
Comentários recentes:
{comentarios}

Ao terminar, responda SÓ com um bloco ```json com:
{{"veredito": "aprovado" | "reprovado" | "inconclusivo", "resumo": "2 a 3 frases",
 "criterios": [{{"criterio": "texto", "ok": true|false|null, "evidencia": "o que viu na tela", "print": "arquivo.png ou vazio"}}],
 "problemas": ["o que está errado ou não deu para testar"]}}
Seja honesto: se não conseguiu testar algo, use null e "inconclusivo"."""


def node():
    if os.environ.get("QA_NODE") and os.path.exists(os.environ["QA_NODE"]):
        return os.environ["QA_NODE"]
    return shutil.which("node") if shutil.which("node") and _major(shutil.which("node")) >= 18 else _nvm_node()


def _major(p):
    try:
        return int(subprocess.check_output([p, "-v"], text=True).strip().lstrip("v").split(".")[0])
    except Exception:
        return 0


def _nvm_node():
    c = sorted(glob.glob(os.path.expanduser("~/.nvm/versions/node/*/bin/node")), key=lambda p: _major(p))
    if not c or _major(c[-1]) < 18:
        raise RuntimeError("Node 18+ não encontrado (necessário para o navegador automático).")
    return c[-1]


def chrome():
    for n in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        if shutil.which(n):
            return shutil.which(n)
    return None


def status():
    """O que falta para o sistema rodar (mostrado na tela)."""
    cfg = store.load()
    faltas = []
    if not cfg.get("azure_pat"):
        faltas.append("Token do Azure DevOps")
    if not cfg.get("copilot_token"):
        faltas.append("Token do GitHub Copilot")
    if not copilot_cmd(cfg):
        faltas.append("Copilot CLI instalado (npm i -g @github/copilot)")
    if not os.path.isdir(os.path.join(UITEST, "node_modules", "playwright")):
        faltas.append("Playwright (cd uitest && npm install)")
    return faltas


def copilot_cmd(cfg):
    """Comando do Copilot CLI como lista. O instalado pelo agente roda direto pelo Node (igual no Linux e no Windows, sem .cmd)."""
    if cfg.get("copilot_cmd"):
        return shlex.split(cfg["copilot_cmd"], posix=os.name != "nt")
    loader = os.path.join(HERE, "node_modules", "@github", "copilot", "npm-loader.js")
    if os.path.exists(loader):
        return [node(), loader]
    w = shutil.which("copilot")
    return [w] if w else None


def new_run(data):
    rid = time.strftime("%Y%m%d-%H%M%S")
    d = store.run_dir(rid)
    os.makedirs(os.path.join(d, "shots"), exist_ok=True)
    st = {"id": rid, "status": "na_fila", "pbi_url": data["pbi_url"], "env_url": data["env_url"], "log": [],
          "criado": time.strftime("%Y-%m-%d %H:%M:%S")}
    store.save_run(st)
    threading.Thread(target=_guard, args=(rid, data), daemon=True).start()
    return rid


def _log(st, msg):
    st["log"].append(time.strftime("%H:%M:%S ") + msg)
    store.save_run(st)


def _guard(rid, data):
    st = store.load_run(rid)
    with _lock:  # um teste por vez
        try:
            _run(st, data)
        except Exception as e:
            st["status"] = "erro"
            st["erro"] = str(e)[:500]
            _log(st, "erro: " + str(e)[:300])


def _run(st, data):
    cfg = store.load()
    d = store.run_dir(st["id"])
    org, proj, wid = azure.parse_link(data["pbi_url"])
    st.update(status="rodando", org=org, projeto=proj, wid=wid)
    _log(st, "Lendo a PBI %d no Azure" % wid)
    p = azure.pbi(cfg["azure_pat"], org, proj, wid)
    st["pbi"] = p
    origin = urllib.parse.urlsplit(data["env_url"])
    origin = "%s://%s" % (origin.scheme, origin.netloc)
    env = dict(os.environ, QA_PASSWORD=data.get("senha") or "", QA_CHROME=chrome() or "")
    host = urllib.parse.urlsplit(data["env_url"]).netloc.replace(":", "_")
    state = os.path.join(store.DIR, "sessoes", host + ".json")  # reaproveitada nos próximos testes
    _log(st, "Entrando no ambiente como " + (data.get("login") or "(sem login)"))
    r = subprocess.run([node(), os.path.join(HERE, "login.js"), data["env_url"], data.get("login") or "", state] + (["manual"] if data.get("manual") else []),
                       env=env, capture_output=True, text=True, timeout=300 if data.get("manual") else 120)
    if r.returncode == 2:
        raise RuntimeError("Não consegui entrar no ambiente. Se o login e a senha estão certos, o ambiente deve exigir captcha ou segundo fator: marque 'Entrar eu mesmo no navegador' e tente de novo." if not data.get("manual") else "O login não foi concluído a tempo (3 minutos).")
    if r.returncode:
        raise RuntimeError("Falha ao abrir o ambiente: " + (r.stderr or r.stdout)[-300:])
    mcp = {"mcpServers": {"playwright": {"command": node(), "args": [
        os.path.join(UITEST, "node_modules", ".bin", "playwright-mcp"), "--headless", "--isolated",
        "--storage-state", state, "--allowed-origins", origin, "--viewport-size", "1366x800",
        "--output-dir", os.path.join(d, "shots")] + (["--executable-path", chrome()] if chrome() else ["--browser", "chromium"])}}}
    mcp_path = os.path.join(d, "mcp.json")
    store.write_private(mcp_path, json.dumps(mcp))
    prompt = PROMPT.format(env=data["env_url"], id=wid, tipo=p["tipo"], titulo=p["titulo"], descricao=p["descricao"] or "(vazia)",
                           criterios=p["criterios"] or "(sem critérios: use a descrição)", repro=p["repro"] or "(n/a)",
                           comentarios="\n".join("- " + c for c in p["comentarios"]) or "(nenhum)")
    cmd = copilot_cmd(cfg) + ["-p", prompt, "--additional-mcp-config", "@" + mcp_path, "--allow-tool", "playwright",
           "--no-color", "-s"] + (["--model", cfg["modelo"]] if cfg.get("modelo") else [])
    _log(st, "Copilot testando na tela (pode levar alguns minutos)")
    env = dict(os.environ, COPILOT_GITHUB_TOKEN=cfg["copilot_token"], GH_TOKEN=cfg["copilot_token"])
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=1800, cwd=d)
    saida = r.stdout or ""
    store.write_private(os.path.join(d, "copilot.txt"), saida + "\n--- stderr ---\n" + (r.stderr or ""))
    res = _parse(saida)
    if not res:
        raise RuntimeError("O Copilot não devolveu um resultado legível. Veja copilot.txt da execução. " + (r.stderr or "")[-200:])
    st["resultado"] = res
    st["prints"] = sorted(os.path.basename(x) for x in glob.glob(os.path.join(d, "shots", "*.png")))
    st["status"] = "pronto"
    _log(st, "Veredito: " + str(res.get("veredito")))


def _parse(txt):
    blocos = re.findall(r"```json\s*(\{.*?\})\s*```", txt, re.S) or re.findall(r"(\{[^{}]*\"veredito\".*\})", txt, re.S)
    for b in reversed(blocos):
        try:
            j = json.loads(b)
            if j.get("veredito") in ("aprovado", "reprovado", "inconclusivo"):
                return j
        except ValueError:
            pass
    return None


def relatorio_html(st, anexos):
    r, esc = st["resultado"], __import__("html").escape
    ic = {True: "✅", False: "❌", None: "⚠️"}
    v = {"aprovado": "✅ Aprovado", "reprovado": "❌ Reprovado", "inconclusivo": "⚠️ Inconclusivo"}[r["veredito"]]
    h = ["<h3>Avaliação de QA (automática): %s</h3>" % v, "<p>%s</p>" % esc(r.get("resumo", "")),
         "<p><b>Ambiente:</b> %s</p>" % esc(st["env_url"]), "<ul>"]
    for c in r.get("criterios", []):
        li = "<li>%s <b>%s</b><br>%s" % (ic.get(c.get("ok"), "⚠️"), esc(str(c.get("criterio", ""))), esc(str(c.get("evidencia", ""))))
        if anexos.get(c.get("print")):
            li += '<br><img src="%s" style="max-width:600px">' % anexos[c["print"]]
        h.append(li + "</li>")
    h.append("</ul>")
    if r.get("problemas"):
        h.append("<p><b>Pontos de atenção:</b></p><ul>" + "".join("<li>%s</li>" % esc(str(x)) for x in r["problemas"]) + "</ul>")
    h.append("<p><i>Gerado pelo FTD automações QA. Revisado e publicado por uma pessoa.</i></p>")
    return "".join(h)


def publicar(rid):
    st = store.load_run(rid)
    if st.get("status") != "pronto":
        raise RuntimeError("Este teste ainda não terminou.")
    cfg, d = store.load(), store.run_dir(rid)
    anexos = {}
    for n in st.get("prints", []):
        with open(os.path.join(d, "shots", n), "rb") as f:
            anexos[n] = azure.attach(cfg["azure_pat"], st["org"], st["projeto"], "qa-%s-%s" % (rid, n), f.read())
    azure.comment(cfg["azure_pat"], st["org"], st["projeto"], st["wid"], relatorio_html(st, anexos))
    st["publicado"] = time.strftime("%Y-%m-%d %H:%M:%S")
    store.save_run(st)
    return st
