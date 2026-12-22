#!/usr/bin/env python3
"""Avisos do job: notificação urgente no desktop + som, e UM lembrete se você não abrir o PR.

Uso: notify.py "Título" "Mensagem"
Estado: runs/notify.json (quando avisei cada PR) e runs/read.json (quando você abriu o PR no painel).
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "..", "runs")
SOUNDS = "/usr/share/sounds/freedesktop/stereo/"


def _after():
    """Segundos até o lembrete de um PR não aberto (Configurações > Avisos)."""
    try:
        import azdo
        return azdo.minutes("PR_REMIND_MINUTES", 5) * 60
    except Exception:  # noqa: BLE001
        return 300


def _play(name, times):
    path = name if name.startswith("/") else SOUNDS + name + ".oga"
    if not os.path.exists(path):
        return
    cmd = " ; ".join([f"pw-play '{path}'"] * times)
    subprocess.Popen(["sh", "-c", cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def teams_sound():
    """Som das mensagens do Teams: o arquivo escolhido em Configurações (TEAMS_SOUND) ou o aviso de mensagem do sistema."""
    try:
        import azdo
        custom = os.path.expanduser(azdo.ENV.get("TEAMS_SOUND") or "")
    except Exception:  # noqa: BLE001
        custom = ""
    return custom if custom and os.path.exists(custom) else "message-new-instant"


def tocar_teams(times=1):
    _play(teams_sound(), times)


def send(title, body="", kind="novo"):
    """kind: novo / manual / lembrete (alarme, 2x), aprovado (som curto de conclusão) ou reuniao (toque de chamada, 3x) ou teams (som de mensagem, 2x)."""
    try:
        # urgência 'critical' aparece mesmo com 'Não perturbe' e fica na tela até você fechar
        subprocess.run(["notify-send", "-a", "FTD automações", "-u", "critical", "-i", "appointment-soon" if kind == "reuniao" else "dialog-information", title, body], timeout=5)
        if kind == "aprovado":
            _play("complete", 1)
        elif kind == "reuniao":
            _play("phone-incoming-call", 3)  # toque diferente do alarme dos PRs, 3 vezes
        elif kind == "teams":
            tocar_teams(2)
        elif kind.startswith("bug_"):  # sons só dos bugs, diferentes dos de PR, reunião e Teams
            _play({"bug_novo": "bell", "bug_inicio": "service-login", "bug_fim": "window-attention", "bug_lembrete": "dialog-warning"}.get(kind, "bell"),
                  1 if kind == "bug_inicio" else 2)
        else:
            _play("alarm-clock-elapsed", 2)
    except (OSError, subprocess.SubprocessError):
        pass  # aviso é só um extra: nunca derruba o job
    try:  # também no celular (site instalado na Tela de Início); quem não ativou os avisos não recebe nada
        import webpush
        webpush.enviar(title, body)
    except Exception:  # noqa: BLE001
        pass


def _load(name):
    try:
        return json.load(open(os.path.join(RUNS, name), encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(name, data):
    os.makedirs(RUNS, exist_ok=True)
    json.dump(data, open(os.path.join(RUNS, name), "w", encoding="utf-8"))


def pr_event(pr, kind, title, body=""):
    """Avisa e guarda quando avisou (para o lembrete)."""
    send(title, body, kind)
    state = _load("notify.json")
    state[str(pr)] = {"at": time.time(), "kind": kind, "reminded": False}
    _save("notify.json", state)


def mark_read(pr):
    read = _load("read.json")
    read[str(pr)] = time.time()
    _save("read.json", read)


def remind_due(still_pending):
    """Um único lembrete por PR que precisa de revisão manual e que você não abriu em 5 minutos."""
    state, read, changed = _load("notify.json"), _load("read.json"), False
    for pr, s in state.items():
        if s["kind"] != "manual" or s["reminded"] or time.time() - s["at"] < _after():
            continue
        if read.get(pr, 0) >= s["at"]:
            s["reminded"], changed = True, True   # você já olhou: não precisa lembrar
            continue
        s["reminded"], changed = True, True        # marca antes: nunca mais de um lembrete
        if still_pending(pr):
            send(f"Lembrete: PR {pr} ainda espera sua revisão", "Este é o único lembrete.", "lembrete")
    if changed:
        _save("notify.json", state)


if __name__ == "__main__":
    send(sys.argv[1] if len(sys.argv) > 1 else "FTD automações", sys.argv[2] if len(sys.argv) > 2 else "")
