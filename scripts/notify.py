#!/usr/bin/env python3
"""Aviso no desktop (notificação + som). Uso: notify.py "Título" "Mensagem" """
import os
import subprocess
import sys

SOUND = "/usr/share/sounds/freedesktop/stereo/message-new-instant.oga"


def send(title, body="", sound=True):
    try:
        subprocess.run(["notify-send", "-a", "FTD automações", "-i", "dialog-information", title, body], timeout=5)
        if sound and os.path.exists(SOUND):
            subprocess.Popen(["pw-play", SOUND], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        pass  # aviso é só um extra: nunca derruba o job


if __name__ == "__main__":
    send(sys.argv[1] if len(sys.argv) > 1 else "FTD automações", sys.argv[2] if len(sys.argv) > 2 else "")
