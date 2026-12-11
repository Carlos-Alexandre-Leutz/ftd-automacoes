#!/usr/bin/env python3
"""Avisa 5 minutos antes de cada reunião do calendário (.ics), uma vez por reunião, com som próprio.

Chamado a cada minuto pelo tick.py. Estado em runs/reunioes.json.
"""
import json
import os
import sys
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import agenda  # noqa: E402
import azdo  # noqa: E402
import notify  # noqa: E402

STATE = os.path.join(HERE, "..", "runs", "reunioes.json")


def avisar(now=None, state_path=STATE):
    url = azdo.ENV.get("AGENDA_ICS_URL")
    if not url:
        return
    now = now or datetime.now()
    antes = azdo.minutes("MEETING_ALERT_MINUTES", 5)
    try:
        state = json.load(open(state_path, encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    day = now.strftime("%Y-%m-%d")
    state = {k: v for k, v in state.items() if k.startswith(day)}  # só o dia de hoje
    for m in agenda.meetings(day, url):
        key = f"{day} {m['inicio']} {m['titulo']}"
        start = datetime.strptime(f"{day} {m['inicio']}", "%Y-%m-%d %H:%M")
        falta = (start - now).total_seconds() / 60
        if key in state or not 0 < falta <= antes:
            continue
        state[key] = True
        quanto = max(1, round(falta))
        notify.send(f"Reunião em {quanto} min", f"{m['titulo']} às {m['inicio']}", "reuniao")
    os.makedirs(os.path.dirname(state_path), exist_ok=True)
    json.dump(state, open(state_path, "w", encoding="utf-8"))


if __name__ == "__main__":
    avisar()
