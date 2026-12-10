#!/usr/bin/env python3
"""Uma execução do job: o agendador (systemd timer) chama isto a cada poucos minutos.

1. manda o sinal de vida ao painel
2. lista PRs pendentes (você é revisor, não votou, não é seu, não é rascunho)
3. para cada PR novo ou com commit novo: roda os testes e gera o veredito (modo sombra: nada é postado)

Só uma execução por vez (flock). Estado em runs/seen.json.
"""
import fcntl
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import azdo  # noqa: E402
import events  # noqa: E402

RUNS = os.path.join(HERE, "..", "runs")
SEEN = os.path.join(RUNS, "seen.json")


def load_seen():
    try:
        return json.load(open(SEEN, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def main():
    os.makedirs(RUNS, exist_ok=True)
    lock = open(os.path.join(RUNS, "tick.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return  # outra execução ainda em andamento
    events.heartbeat()
    try:
        prs = azdo.pending_prs()
    except Exception as e:  # noqa: BLE001
        events.emit("error", None, f"Não consegui consultar o Azure DevOps: {e}")
        return
    seen = load_seen()
    novos = []
    for pr in prs:
        commit = azdo.pr_detail(pr["id"])["source"]
        if seen.get(str(pr["id"])) != commit:
            novos.append((pr, commit))
    for pr, commit in novos:
        pid = str(pr["id"])
        events.heartbeat()
        events.emit("start", pid, f"PR novo: {pr['title']} (de {pr['author']}, branch {pr['branch']} → {pr['target']})")
        sel = json.loads(subprocess.run([sys.executable, "-I", os.path.join(HERE, "select-tests.py"), pid],
                                        capture_output=True, text=True).stdout or "{}")
        out = os.path.join(RUNS, f"pr-{pid}")
        os.makedirs(out, exist_ok=True)
        json.dump(sel, open(os.path.join(out, "selection.json"), "w", encoding="utf-8"), ensure_ascii=False)
        events.emit("tests", pid, {"related": f"Testes do bloco: {len(sel.get('classes', []))} classe(s) ({', '.join(sel.get('classes', [])[:6])})",
                                   "full": "Código compartilhado: rodando a suíte inteira",
                                   "none": "Nenhum teste cobre os arquivos alterados: testes não rodados"}.get(sel.get("mode"), "Seleção de testes indisponível"))
        env = dict(os.environ)
        if sel.get("mode") == "related":
            env["TEST_FILTER"] = "|".join(sel["classes"])
        if sel.get("mode") == "none":
            open(os.path.join(out, "backend.log"), "w").write("SEM_TESTES_RELACIONADOS\n")
            t = subprocess.CompletedProcess([], 0)
        else:
            t = subprocess.run([os.path.join(HERE, "run-tests.sh"), pid, pr["branch"]], capture_output=True, text=True, env=env)
        if t.returncode != 0:
            events.emit("error", pid, f"Testes não rodaram (código {t.returncode}). Veja runs/pr-{pid}/backend.log")
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "review.py"), pid], capture_output=True, text=True)
        if r.returncode == 0:
            seen[pid] = commit  # só marca como visto se o veredito saiu
            json.dump(seen, open(SEEN, "w", encoding="utf-8"))


if __name__ == "__main__":
    main()
