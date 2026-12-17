#!/usr/bin/env python3
"""FTD automações QA: tela local para testar itens (PBI ou Bug) no ambiente com o Copilot do próprio usuário.
Uso: python3 qa/server.py   ->  http://127.0.0.1:8790"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import api  # noqa: E402

PORT = int(os.environ.get("QA_PORT", "8790"))
HOSTS = {"127.0.0.1:%d" % PORT, "localhost:%d" % PORT}
# Site público que pode comandar este agente (além da própria tela local). QA_WEB_ORIGINS separa por vírgula.
WEB = {o.strip().rstrip("/") for o in os.environ.get("QA_WEB_ORIGINS", "https://carlos-alexandre-leutz.github.io").split(",") if o.strip()}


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
        code, body, ctype = api.get(p)
        self._send(code, body, ctype)

    def do_POST(self):
        if not self._ok(True):
            return self._send(403, {"erro": "origem"})
        n = int(self.headers.get("Content-Length") or 0)
        try:
            data = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"erro": "json"})
        code, body, ctype = api.post(self.path, data)
        self._send(code, body, ctype)


if __name__ == "__main__":
    print("FTD automações QA em http://127.0.0.1:%d" % PORT)
    api.engine.recuperar()
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
