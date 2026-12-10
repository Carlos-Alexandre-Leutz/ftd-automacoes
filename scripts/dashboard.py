#!/usr/bin/env python3
"""Painel local do job de review. Abra http://127.0.0.1:8765

Somente leitura: lê runs/events.jsonl, runs/heartbeat.json e pergunta ao Docker o que está rodando.
Escuta apenas em 127.0.0.1 (não fica visível na rede).
"""
import json
import os
import subprocess
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "..", "runs")
PAGE = os.path.join(HERE, "dashboard.html")
PORT = int(os.environ.get("DASHBOARD_PORT", "8765"))
# se o agendador roda a cada 5 min, mais de 2 intervalos sem sinal = parado
STALE_AFTER = int(os.environ.get("HEARTBEAT_STALE_SECONDS", "600"))


def read_events():
    path = os.path.join(RUNS, "events.jsonl")
    out = []
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def heartbeat_age():
    try:
        return time.time() - json.load(open(os.path.join(RUNS, "heartbeat.json")))["epoch"]
    except (OSError, ValueError, KeyError):
        return None


def running_reviews():
    try:
        r = subprocess.run(["docker", "ps", "--filter", "name=vulcano-review-", "--format", "{{.Names}}|{{.Status}}"],
                           capture_output=True, text=True, timeout=5)
        if r.returncode != 0:
            return None
        rows = []
        for line in r.stdout.splitlines():
            name, status = line.split("|", 1)
            rows.append({"pr": name.removeprefix("vulcano-review-"), "status": status})
        return rows
    except (OSError, subprocess.SubprocessError):
        return None  # Docker indisponível


def status():
    age = heartbeat_age()
    docker = running_reviews()
    today = time.strftime("%Y-%m-%d")
    events = read_events()
    todays = [e for e in events if e["ts"].startswith(today)]
    if age is None:
        job = {"state": "nunca_iniciou", "label": "Nunca iniciou", "detail": "Nenhum sinal do agendador ainda."}
    elif age > STALE_AFTER:
        job = {"state": "parado", "label": "Parado", "detail": f"Último sinal há {int(age // 60)} min (computador desligado ou agendador parou)."}
    else:
        job = {"state": "ativo", "label": "Ativo", "detail": f"Último sinal há {int(age)} s."}
    errors = [e for e in todays if e["kind"] == "error"]
    return {
        "now": time.strftime("%Y-%m-%d %H:%M:%S"),
        "job": job,
        "docker": "ok" if docker is not None else "indisponivel",
        "running": docker or [],
        "today": {"checks": sum(e["kind"] == "check" for e in todays),
                  "reviews": sum(e["kind"] == "verdict" for e in todays),
                  "errors": len(errors)},
        "lastError": errors[-1] if errors else None,
        "events": todays[-60:][::-1],
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/status":
            self.send(200, json.dumps(status(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path in ("/", "/index.html"):
            self.send(200, open(PAGE, "rb").read(), "text/html; charset=utf-8")
        else:
            self.send(404, b"nao encontrado", "text/plain")


if __name__ == "__main__":
    print(f"Painel em http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
