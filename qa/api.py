"""Rotas do FTD automações QA, independentes de servidor: o agente avulso (server.py) e o painel FTD automações (scripts/dashboard.py) usam as mesmas."""
import mimetypes
import os

import engine
import store

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    with open(os.path.join(HERE, "versao.txt")) as _f:
        VERSAO = int(_f.read().strip())  # sobe a cada mudança do agente; o site compara e avisa para atualizar
except (OSError, ValueError):
    VERSAO = 1
CAMPOS = ("azure_pat", "copilot_token", "copilot_cmd", "modelo", "motor", "testplan_modo")


def get(p):
    """GET -> (código, corpo, tipo). Corpo dict vira JSON; bytes vai como está."""
    if p == "/api/versao":
        return 200, {"agente": "ftd-qa", "versao": VERSAO}, "application/json"
    if p == "/api/estado":
        cfg = store.public()
        if store.PAINEL:  # no painel: o que vem de Configurações aparece pronto na tela
            c = store.load()
            cfg.update(env_url=c.get("env_url", ""))
        return 200, {"faltas": engine.status(), "config": cfg, "painel": bool(store.PAINEL)}, "application/json"
    if p == "/api/runs":
        runs = store.list_runs()
        if store.PAINEL:  # no painel o site (tablet) recebe esta lista inteira pelo Firestore: só os 12 mais novos e o fim da conversa
            runs = runs[:12]
            for r in runs:
                r["chat"] = (r.get("chat") or [])[-60:]
        return 200, {"runs": runs}, "application/json"
    if p.startswith("/api/run/"):
        try:
            return 200, store.load_run(p.split("/")[3]), "application/json"
        except OSError:
            return 404, {"erro": "não encontrado"}, "application/json"
    if p.startswith("/api/rascunho/"):
        try:
            return 200, {"texto": engine.rascunho(store.load_run(p.split("/")[3]))}, "application/json"
        except (OSError, KeyError):
            return 404, {"erro": "não encontrado"}, "application/json"
    if p.startswith("/shot/"):
        _, _, rid, nome = p.split("/", 3)
        f = os.path.join(store.run_dir(rid), "shots", os.path.basename(nome))
        if os.path.isfile(f):
            with open(f, "rb") as fh:
                return 200, fh.read(), mimetypes.guess_type(f)[0] or "image/png"
    return 404, {"erro": "não encontrado"}, "application/json"


def post(p, data):
    """POST -> (código, corpo, tipo)."""
    j = "application/json"
    try:
        if p == "/api/config":
            campos = ("modelo", "testplan_modo") if store.PAINEL else CAMPOS  # no painel as credenciais ficam só em Configurações
            store.save({k: data[k] for k in campos if k in data})
            return 200, {"ok": True}, j
        if p == "/api/testar":
            for k in ("pbi_url", "env_url"):
                if not (data.get(k) or "").startswith(("http://", "https://")):
                    return 400, {"erro": "Informe o link do item e o do ambiente."}, j
            if engine.status():
                return 400, {"erro": "Falta configurar: " + ", ".join(engine.status())}, j
            return 200, {"ok": True, "id": engine.new_run(data)}, j
        if p.startswith("/api/chat/"):
            if not (data.get("text") or "").strip():
                return 400, {"erro": "Escreva o comando."}, j
            engine.conversar(p.split("/")[3], data["text"].strip(), bool(data.get("interrompe")))
            return 200, {"ok": True}, j
        if p == "/api/sair":
            if store.PAINEL:
                return 400, {"erro": "No painel as credenciais ficam em Configurações."}, j
            store.sair()
            return 200, {"ok": True}, j
        if p.startswith("/api/bug/"):
            _, _, _, rid, i, acao = p.split("/")
            if acao == "criar":
                b = engine.criar_bug(rid, int(i), data.get("titulo"), data.get("texto"))
                return 200, {"ok": True, "url": b["url"], "id": b["wid"]}, j
            engine.cancelar_bug(rid, int(i))
            return 200, {"ok": True}, j
        if p.startswith("/api/casos/"):
            engine.rodar(p.split("/")[3], data.get("casos"), bool(data.get("tudo")))
            return 200, {"ok": True}, j
        if p.startswith("/api/sugestao/"):
            engine.sugestao(p.split("/")[3], data.get("acao"), data.get("indices"))
            return 200, {"ok": True}, j
        if p.startswith("/api/externo/"):
            _, _, _, rid, i, acao = p.split("/")
            engine.externo(rid, int(i), acao, data.get("url"))
            return 200, {"ok": True}, j
        if p.startswith("/api/testplan/"):
            tp = engine.registrar_testplan(p.split("/")[3], data.get("resultados"))
            return 200, {"ok": True, "url": tp.get("url")}, j
        if p.startswith("/api/apagar/"):
            ids = None if p.split("/")[3] == "todos" else [str(i) for i in data.get("ids") or []]
            return 200, {"ok": True, "apagados": engine.apagar(ids)}, j
        if p.startswith("/api/parar/"):
            engine.parar(p.split("/")[3])
            return 200, {"ok": True}, j
        if p.startswith("/api/publicar/"):
            st = engine.publicar(p.split("/")[3], data.get("texto"))
            return 200, {"ok": True, "publicado": st["publicado"], "url": st.get("comentario_url")}, j
    except Exception as e:  # noqa: BLE001
        return 500, {"erro": str(e)[:400]}, j
    return 404, {"erro": "não encontrado"}, j
