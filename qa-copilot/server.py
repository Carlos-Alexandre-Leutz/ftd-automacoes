#!/usr/bin/env python3
"""FTD automações QA Copilot: tela local para testar itens (PBI ou Bug) no ambiente com o Copilot do próprio usuário.
Uso: python3 qa-copilot/server.py   ->  http://127.0.0.1:8791"""
import json
import mimetypes
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    with open(os.path.join(HERE, "versao.txt")) as _f:
        VERSAO = int(_f.read().strip())  # sobe a cada mudança do agente; o site compara e avisa para atualizar
except (OSError, ValueError):
    VERSAO = 1
import engine  # noqa: E402
import store  # noqa: E402

PORT = int(os.environ.get("QA_PORT", "8791"))
HOSTS = {"127.0.0.1:%d" % PORT, "localhost:%d" % PORT}
# Site público que pode comandar este agente (além da própria tela local). QA_WEB_ORIGINS separa por vírgula.
WEB = {o.strip().rstrip("/") for o in os.environ.get("QA_WEB_ORIGINS", "https://carlos-alexandre-leutz.github.io").split(",") if o.strip()}
CAMPOS = ("azure_pat", "copilot_token", "copilot_cmd", "modelo", "motor")


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8" if ctype.startswith("text") or ctype == "application/json" else ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        o = self.headers.get("Origin")
        if o in WEB:
            self.send_header("Access-Control-Allow-Origin", o)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(b)

    def _ok(self, post):
        if self.headers.get("Host") not in HOSTS:  # barra DNS rebinding
            return False
        o = self.headers.get("Origin")
        return not (post and o and o not in WEB and o.split("://", 1)[-1] not in HOSTS)

    def do_OPTIONS(self):  # preflight do site (inclui o aviso de rede local do Chrome)
        o = self.headers.get("Origin")
        if self.headers.get("Host") not in HOSTS or o not in WEB:
            return self._send(403, {"erro": "origem"})
        self.send_response(204)
        for k, v in (("Access-Control-Allow-Origin", o), ("Access-Control-Allow-Methods", "GET, POST"),
                     ("Access-Control-Allow-Headers", "Content-Type"), ("Access-Control-Allow-Private-Network", "true"),
                     ("Access-Control-Max-Age", "600"), ("Vary", "Origin")):
            self.send_header(k, v)
        self.end_headers()

    def do_GET(self):
        if not self._ok(False):
            return self._send(403, {"erro": "host"})
        p = self.path.split("?")[0]
        if p == "/":
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html")
        if p == "/api/versao":
            return self._send(200, {"agente": "ftd-qa-copilot", "versao": VERSAO})
        if p == "/api/estado":
            return self._send(200, {"faltas": engine.status(), "config": store.public()})
        if p == "/api/runs":
            return self._send(200, {"runs": store.list_runs()})
        if p.startswith("/api/run/"):
            try:
                return self._send(200, store.load_run(p.split("/")[3]))
            except OSError:
                return self._send(404, {"erro": "não encontrado"})
        if p.startswith("/api/rascunho/"):
            try:
                return self._send(200, {"texto": engine.rascunho(store.load_run(p.split("/")[3]))})
            except (OSError, KeyError):
                return self._send(404, {"erro": "não encontrado"})
        if p.startswith("/shot/"):
            _, _, rid, nome = p.split("/", 3)
            f = os.path.join(store.run_dir(rid), "shots", os.path.basename(nome))
            if os.path.isfile(f):
                with open(f, "rb") as fh:
                    return self._send(200, fh.read(), mimetypes.guess_type(f)[0] or "image/png")
        self._send(404, {"erro": "não encontrado"})

    def do_POST(self):
        if not self._ok(True):
            return self._send(403, {"erro": "origem"})
        n = int(self.headers.get("Content-Length") or 0)
        try:
            data = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"erro": "json"})
        p = self.path
        try:
            if p == "/api/config":
                store.save({k: data[k] for k in CAMPOS if k in data})
                return self._send(200, {"ok": True})
            if p == "/api/testar":
                for k in ("pbi_url", "env_url"):
                    if not (data.get(k) or "").startswith(("http://", "https://")):
                        return self._send(400, {"erro": "Informe o link do item e o do ambiente."})
                data.update(manual=True, login="", senha="")  # login sempre manual: nenhuma senha passa pelo QA
                if engine.status():
                    return self._send(400, {"erro": "Falta configurar: " + ", ".join(engine.status())})
                return self._send(200, {"id": engine.new_run(data)})
            if p.startswith("/api/chat/"):
                if not (data.get("text") or "").strip():
                    return self._send(400, {"erro": "Escreva o comando."})
                engine.conversar(p.split("/")[3], data["text"].strip(), bool(data.get("interrompe")))
                return self._send(200, {"ok": True})
            if p == "/api/sair":
                store.sair()
                return self._send(200, {"ok": True})
            if p.startswith("/api/bug/"):
                _, _, _, rid, i, acao = p.split("/")
                if acao == "criar":
                    b = engine.criar_bug(rid, int(i), data.get("titulo"), data.get("texto"))
                    return self._send(200, {"ok": True, "url": b["url"], "id": b["wid"]})
                engine.cancelar_bug(rid, int(i))
                return self._send(200, {"ok": True})
            if p.startswith("/api/casos/"):
                engine.rodar(p.split("/")[3], data.get("casos"))
                return self._send(200, {"ok": True})
            if p.startswith("/api/refazer/"):
                engine.refazer(p.split("/")[3], bool(data.get("ampliar")))
                return self._send(200, {"ok": True})
            if p.startswith("/api/parar/"):
                engine.parar(p.split("/")[3])
                return self._send(200, {"ok": True})
            if p.startswith("/api/publicar/"):
                st = engine.publicar(p.split("/")[3], data.get("texto"))
                return self._send(200, {"ok": True, "publicado": st["publicado"], "url": st.get("comentario_url")})
        except Exception as e:
            return self._send(500, {"erro": str(e)[:400]})
        self._send(404, {"erro": "não encontrado"})


if __name__ == "__main__":
    print("FTD automações QA Copilot em http://127.0.0.1:%d" % PORT)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
