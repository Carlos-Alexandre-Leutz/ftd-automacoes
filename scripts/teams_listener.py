#!/usr/bin/env python3
"""Escuta as notificações do Teams (aberto no Chrome) no desktop e alimenta o painel.

Só LÊ as notificações que o seu próprio desktop já mostra (D-Bus da sua sessão): não usa login nem API do Teams.
Também manda UM lembrete se uma conversa ficar 5 min sem ser vista no painel.
Cada notificação do Chrome/Teams fica em runs/notif-raw.jsonl (últimas 100) para ajustar o filtro se preciso.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import azdo  # noqa: E402
import notify  # noqa: E402
import teams  # noqa: E402

RAW = os.path.join(teams.RUNS, "notif-raw.jsonl")
APP = re.compile(r"chrome|chromium|brave|edge|teams", re.I)
IS_TEAMS = re.compile(azdo.ENV.get("TEAMS_MATCH") or r"teams|microsoft", re.I)
ORIGEM = re.compile(r"^.*(teams\.cloud\.microsoft|teams\.microsoft\.com|teams\.live\.com).*$", re.I | re.M)
MATCH = ["busctl", "--user", "monitor", "--json=short", "--match",
         "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"]
_last = {}


def guardar_cru(rec):
    try:
        lines = open(RAW, encoding="utf-8").read().splitlines()[-99:]
    except OSError:
        lines = []
    open(RAW, "w", encoding="utf-8").write("\n".join(lines + [json.dumps(rec, ensure_ascii=False)]) + "\n")


def tratar(msg):
    p = msg.get("payload", {}).get("data") or []
    if msg.get("member") != "Notify" or len(p) < 5:
        return
    app, summary, body = str(p[0]), str(p[3]), str(p[4])
    if msg.get("destination") != "org.freedesktop.Notifications" and not str(msg.get("destination", "")).startswith(":"):
        return
    if not APP.search(app):
        return
    k = (app, summary, body)
    if _last.get(k, 0) > time.time() - 3:  # o mesmo aviso passa duas vezes pelo barramento
        return
    _last.clear(); _last[k] = time.time()
    os.makedirs(teams.RUNS, exist_ok=True)
    guardar_cru({"ts": time.strftime("%H:%M:%S"), "app": app, "summary": summary, "body": body})
    if not IS_TEAMS.search(f"{app} {summary} {body}"):
        return
    texto = ORIGEM.sub("", body).strip() or body.strip()
    if re.search(r"preview hidden|pr[eé]-?visualiza[cç][aã]o.*ocult|ocult.*pr[eé]", texto, re.I):
        texto = "Nova mensagem (o Teams esconde a prévia nas notificações)"
    teams.add(summary.strip() or "Teams", texto)
    try:
        import webpush
        webpush.enviar(f"Teams · {summary.strip() or 'mensagem'}", texto)
    except Exception:  # noqa: BLE001
        pass
    notify.tocar_teams(1)  # o Chrome já mostra o aviso; aqui entra só o som do Teams


def lembretes():
    while True:
        try:
            for it in teams.due_reminders():
                notify.send("Mensagem no Teams sem resposta", f"{it['who']}: {it.get('last', '')[:120]}", "teams")
        except Exception as e:  # noqa: BLE001
            print("lembrete:", e, file=sys.stderr)
        time.sleep(30)


def main():
    threading.Thread(target=lembretes, daemon=True).start()
    while True:
        try:
            proc = subprocess.Popen(MATCH, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            for line in proc.stdout:
                try:
                    tratar(json.loads(line))
                except (ValueError, KeyError, IndexError) as e:
                    print("ignorado:", e, file=sys.stderr)
        except OSError as e:
            print("busctl:", e, file=sys.stderr)
        time.sleep(5)  # a sessão reiniciou ou o monitor caiu: tenta de novo


if __name__ == "__main__":
    main()
