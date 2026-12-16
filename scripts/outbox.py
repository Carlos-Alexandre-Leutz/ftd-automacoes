#!/usr/bin/env python3
"""Fila de mensagens do Teams que o painel pede e a extensão do Chrome envia (runs/teams-outbox.json).

O painel só enfileira; quem envia é a extensão, na sua sessão do Teams. Cada mensagem é entregue uma única vez:
se a extensão pegar e não confirmar em 5 minutos, vira "falhou" (nunca reenvia sozinha, para não duplicar).
"""
import json
import os
import threading
import time
import uuid

RUNS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "runs")
PATH = os.path.join(RUNS, "teams-outbox.json")
_lock = threading.Lock()
STUCK = 300


def _load():
    try:
        return json.load(open(PATH, encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(items):
    os.makedirs(RUNS, exist_ok=True)
    json.dump(items[-200:], open(PATH + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(PATH + ".tmp", PATH)


def add(to, text, ref=None):
    with _lock:
        items = _load()
        j = {"id": uuid.uuid4().hex[:12], "to": to, "text": text, "ref": ref, "status": "pendente", "at": time.time()}
        _save(items + [j])
        return j["id"]


def claim():
    """Próxima mensagem pendente (marca como 'enviando'); None se não houver."""
    with _lock:
        items = _load()
        for j in items:
            if j["status"] == "enviando" and time.time() - j.get("claimed", 0) > STUCK:
                j.update(status="falhou", error="a extensão não confirmou o envio: confira no Teams")
        job = next((j for j in items if j["status"] == "pendente"), None)
        if job:
            job.update(status="enviando", claimed=time.time())
        _save(items)
        return {k: job[k] for k in ("id", "to", "text")} if job else None


def done(job_id, ok, error=None):
    with _lock:
        items = _load()
        for j in items:
            if j["id"] == job_id and j["status"] == "enviando":
                j.update(status="enviado" if ok else "falhou", error=None if ok else (error or "falhou")[:200], done=time.time())
        _save(items)


def status(job_id):
    j = next((j for j in _load() if j["id"] == job_id), None)
    return {"status": j["status"], "error": j.get("error")} if j else None
