#!/usr/bin/env python3
"""Registro de eventos do job, lido pelo painel (dashboard.py).

Uso na linha de comando:
  events.py heartbeat                       o agendador chama a cada execução ("estou vivo")
  events.py emit <tipo> [pr] [mensagem]     tipos: check, start, tests, verdict, error, done

Tudo vai para runs/events.jsonl (uma linha JSON por evento) e runs/heartbeat.json.
"""
import json
import os
import sys
import time

RUNS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "runs")
EVENTS = os.path.join(RUNS, "events.jsonl")
HEARTBEAT = os.path.join(RUNS, "heartbeat.json")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def heartbeat():
    os.makedirs(RUNS, exist_ok=True)
    with open(HEARTBEAT, "w", encoding="utf-8") as f:
        json.dump({"ts": now(), "epoch": time.time()}, f)


def emit(kind, pr=None, msg="", detail=None):
    os.makedirs(RUNS, exist_ok=True)
    with open(EVENTS, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": now(), "kind": kind, "pr": pr, "msg": msg, **({"detail": detail} if detail else {})}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "heartbeat":
        heartbeat()
    elif cmd == "emit" and len(sys.argv) > 2:
        emit(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None, " ".join(sys.argv[4:]))
    else:
        sys.exit(__doc__)
