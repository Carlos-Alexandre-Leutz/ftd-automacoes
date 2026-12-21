#!/usr/bin/env python3
"""Conversas do Teams com mensagem nova, guardadas em runs/teams.json.

Quem alimenta é o teams_listener.py (lê as notificações do Teams que aparecem no seu desktop).
O painel lê, marca como visto, e o listener manda UM lembrete se uma conversa ficar 5 min sem ser vista.
"""
import fcntl
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "..", "runs")
STORE = os.path.join(RUNS, "teams.json")
LOCK = os.path.join(RUNS, "teams.lock")
TEAMS_URL = "https://teams.cloud.microsoft/"


def _with_lock(fn):
    os.makedirs(RUNS, exist_ok=True)
    with open(LOCK, "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            data = json.load(open(STORE, encoding="utf-8"))
        except (OSError, ValueError):
            data = {"items": {}, "captured": 0}
        out = fn(data)
        tmp = STORE + ".tmp"
        json.dump(data, open(tmp, "w", encoding="utf-8"), ensure_ascii=False)
        os.replace(tmp, STORE)
        return out


def key_of(who):
    return re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-") or "conversa"


def add(who, text, now=None):
    """Registra uma mensagem nova: a conversa fica não vista e a contagem sobe."""
    now = now or time.time()

    def go(d):
        d["captured"] = d.get("captured", 0) + 1
        k = key_of(who)
        it = d["items"].get(k)
        if not it or it["seen"]:
            it = {"id": k, "who": who, "count": 0, "since": now, "seen": False, "reminded": False}
        it.update(who=who, last=text[:400], at=now, seen=False)
        it["count"] += 1
        d["items"][k] = it
    _with_lock(go)


VELHA_HORAS = 12  # não vista há mais que isso = você já viu (o Teams novo não manda contagem no título, então nada marca como visto)


def _velhas_vistas(d):
    corte = time.time() - VELHA_HORAS * 3600
    for it in d["items"].values():
        if not it["seen"] and it["at"] < corte:
            it.update(seen=True, count=0)
    return dict(d)


def list_items():
    d = _with_lock(_velhas_vistas)
    items = sorted(d["items"].values(), key=lambda i: i["at"], reverse=True)
    cutoff = time.time() - 3 * 86400  # some da lista o que é visto e antigo
    return {"items": [i for i in items if not i["seen"] or i["at"] > cutoff][:30], "captured": d.get("captured", 0),
            "unseen": sum(not i["seen"] for i in items), "url": TEAMS_URL}


def mark_seen(key=None):
    def go(d):
        for k, it in d["items"].items():
            if key in (None, k):
                it.update(seen=True, count=0)
    _with_lock(go)


def due_reminders(now=None):
    """Conversas não vistas há 5 min e ainda sem lembrete (marca como lembradas: só UM lembrete)."""
    now = now or time.time()
    import azdo
    after = azdo.minutes("TEAMS_REMIND_MINUTES", 5) * 60

    def go(d):
        due = [it for it in d["items"].values() if not it["seen"] and not it["reminded"] and now - it["since"] >= after]
        for it in due:
            it["reminded"] = True
        return due
    return _with_lock(go)


def signal(unread, focused, title):
    """Sinal da extensão do Chrome: 0 não lidas = tudo visto; aba em foco no chat de alguém = essa conversa vista."""
    def go(d):
        d["bridge"] = {"at": time.time(), "unread": unread, "focused": bool(focused), "title": str(title)[:80]}
        # o Teams novo (teams.cloud.microsoft) não põe "(N)" no título: sem esse prefixo, 0 não quer dizer "tudo lido"
        tem_contagem = bool(re.match(r"\s*\(\d+\)", str(title)))
        words = lambda s: [w for w in re.split(r"\W+", s.lower()) if len(w) > 2]  # noqa: E731
        for it in d["items"].values():
            if it["seen"]:
                continue
            aberto = focused and words(it["who"]) and all(w in title.lower() for w in words(it["who"]))
            if (unread == 0 and tem_contagem) or aberto:
                it.update(seen=True, count=0)
    _with_lock(go)


def bridge_age():
    """Segundos desde o último sinal da extensão (None se nunca veio)."""
    d = _with_lock(lambda d: dict(d))
    return None if not d.get("bridge") else time.time() - d["bridge"]["at"]
