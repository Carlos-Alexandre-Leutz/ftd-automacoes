#!/usr/bin/env python3
"""Resumo do dia para o topo da Home: o que fazer hoje e o que foi feito ontem (para a daily). Sem IA: só regras.

Hoje: bugs (urgentes primeiro), tarefas em andamento, PRs para revisar, mensagens do Teams sem ver,
preparação para cada reunião que ainda falta. Ontem: tarefas iniciadas/continuadas/fechadas, PRs e reuniões.
"""
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import agenda  # noqa: E402
import azdo  # noqa: E402
import horometro  # noqa: E402
import teams  # noqa: E402

PROG = re.compile(r"progress|desenvolvimento", re.I)
PAUSA = re.compile(r"almo[cç]o|lunch|intervalo", re.I)


def limpo(t):
    return re.sub(r"\s+", " ", re.sub(r"\[TEC[^\]]*\]\s*", "", t or "")).strip()


def urgente(it):
    sev = str(it.get("severity") or "")
    return it.get("priority") == 1 or sev.startswith(("1", "2"))


def recente(it, dias):
    """Ignora item parado há muito tempo (ex.: tarefa antiga que ficou aberta)."""
    try:
        from datetime import datetime, timezone
        return (datetime.now(timezone.utc) - datetime.fromisoformat(it["changed"].replace("Z", "+00:00"))).days <= dias
    except Exception:  # noqa: BLE001
        return True


def hoje(prs_revisar, now=None):
    """Lista ordenada do que fazer hoje. `prs_revisar`: [(rótulo, título, link)] vindos do painel."""
    now = now or time.strftime("%H:%M")
    out = []
    itens = [i for i in azdo.assigned_details() if recente(i, 120 if i["type"] == "Bug" else 45)]
    for it in sorted((i for i in itens if i["type"] == "Bug"), key=lambda i: (not urgente(i), i["id"])):
        out.append({"tipo": "bug", "forte": urgente(it), "texto": ("URGENTE: priorizar o bug " if urgente(it) else "Priorizar o bug ") + f"#{it['id']} {limpo(it['title'])}", "link": it["link"]})
    for it in itens:
        if it["type"] != "Bug" and PROG.search(it["state"] or ""):
            out.append({"tipo": "tarefa", "texto": f"Continuar a tarefa #{it['id']} {limpo(it['title'])}", "link": it["link"]})
    for rot, titulo, link in prs_revisar:
        out.append({"tipo": "pr", "texto": f"Revisar {rot}: {limpo(titulo)[:90]}", "link": link})
    try:
        for i in teams.list_items()["items"]:
            if not i["seen"]:
                out.append({"tipo": "teams", "texto": f"Responder {i['who']} no Teams", "link": teams.TEAMS_URL})
    except Exception:  # noqa: BLE001
        pass
    try:
        for m in agenda.meetings(time.strftime("%Y-%m-%d"), azdo.ENV.get("AGENDA_ICS_URL")):
            if m["fim"] > now and not PAUSA.search(m["titulo"]):
                daily = bool(re.search(r"daily", m["titulo"], re.I))
                out.append({"tipo": "reuniao", "texto": f"Preparar-se para a reunião {m['titulo']} às {m['inicio']}" + (" (leve o resumo de ontem abaixo)" if daily else ""),
                            "link": m.get("link")})
    except Exception:  # noqa: BLE001
        pass
    for it in itens:
        if it["type"] != "Bug" and re.fullmatch(r"to do|new|planejado", (it["state"] or ""), re.I) and len([o for o in out if o["tipo"] == "tarefa"]) < 1:
            out.append({"tipo": "tarefa", "texto": f"Começar a tarefa #{it['id']} {limpo(it['title'])}", "link": it["link"]})
            break
    return out


def ontem():
    """O que foi feito no último dia útil: o que falar na daily."""
    day = horometro.dia_anterior()
    a = azdo.day_activity(day)
    item = lambda t: {"id": t["id"], "texto": limpo(t["title"]), "link": None}  # noqa: E731
    try:
        reun = [m for m in agenda.meetings(day, azdo.ENV.get("AGENDA_ICS_URL")) if not PAUSA.search(m["titulo"])]
    except Exception:  # noqa: BLE001
        reun = []
    nomes = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
    from datetime import date
    d = date.fromisoformat(day)
    return {"day": day, "label": f"{nomes[d.weekday()]}, {d.strftime('%d/%m')}",
            "fechei": [item(t) for t in a["fechei"]], "continuei": [item(t) for t in a["continuei"]], "iniciei": [item(t) for t in a["iniciei"]],
            "prs": horometro.prs_do_dia(day), "reunioes": [f"{m['titulo']} ({m['inicio']})" for m in reun]}
