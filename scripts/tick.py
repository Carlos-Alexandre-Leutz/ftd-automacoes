#!/usr/bin/env python3
"""Uma execução do job: o agendador (systemd timer) chama isto a cada poucos minutos.

1. manda o sinal de vida ao painel
2. lista PRs pendentes (você é revisor, não votou, não é seu, não é rascunho)
3. para cada PR novo ou com commit novo: baixa a branch, roda os testes do bloco e gera o veredito
4. veredito "aprovar" -> aprova o PR. Qualquer outro -> NÃO comenta nem reprova no PR: só avisa no painel
   ("precisa de revisão manual", com o link e os motivos)

Opções (para teste): --only <id>  processa só esse PR;  --dry-run  nunca vota.
Só uma execução por vez (flock). Estado em runs/seen.json.
"""
import fcntl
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
import events  # noqa: E402
import orcamento  # noqa: E402
import flags  # noqa: E402
import notify  # noqa: E402
import prsource  # noqa: E402
import reunioes  # noqa: E402
import bugs  # noqa: E402
import entrega  # noqa: E402

RUNS = os.path.join(HERE, "..", "runs")
SEEN = os.path.join(RUNS, "seen.json")
AUTO_APPROVE = (azdo.ENV.get("AUTO_APPROVE") or os.environ.get("AUTO_APPROVE") or "1") == "1"
# o review automático de PRs (com testes em Docker) é específico do Vulcano: só roda se REVIEW_PRS=1 na configuração
REVIEW_PRS = (azdo.ENV.get("REVIEW_PRS") or os.environ.get("REVIEW_PRS") or "0") == "1"


def limpo(titulo):
    return re.sub(r"\[TEC[^\]]*\]\s*", "", titulo)


def load_seen():
    try:
        return json.load(open(SEEN, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def comentar_sozinho(pid, verdict, link):
    """Chave 'Comentar e bloquear sozinho' (tela /prs): posta o comentário sugerido e, se o veredito é alterar, vota 'solicitar alterações'.
    Nunca em PR seu, PR fechado, voto de aprovação já dado ou commit que já recebeu comentário."""
    texto = (verdict["curto"].get("comentario") or "").strip()
    if not texto:
        return
    postado = os.path.join(RUNS, f"pr-{pid}", "posted.json")
    try:
        if json.load(open(postado, encoding="utf-8")).get("commit") == verdict.get("commit"):
            return
    except (OSError, ValueError):
        pass
    try:
        if prsource.is_mine(pid):
            return
        status, vote, source = prsource.my_vote(pid)
        if status != "active" or vote > 0 or source != verdict.get("commit"):
            return
        prsource.comment(pid, texto[:4000])
        json.dump({"commit": verdict.get("commit")}, open(postado, "w", encoding="utf-8"))
        events.emit("commented", pid, f"Comentário postado automaticamente no PR | {link}")
        if verdict["final"] == "alterar":
            prsource.request_changes(pid)
            events.emit("commented", pid, f"Voto 'solicitar alterações' dado automaticamente | {link}")
    except Exception as e:  # noqa: BLE001
        events.emit("error", pid, f"Não consegui comentar/bloquear o PR sozinho ({e}). O token precisa de Code e Pull Request Threads (Read & write) | {link}")


def conclude(pid, commit, dry_run):
    """Aplica o veredito: aprova ou manda para revisão manual (sem escrever nada no PR)."""
    verdict = json.load(open(os.path.join(RUNS, f"pr-{pid}", "verdict.json"), encoding="utf-8"))
    link = prsource.link(pid)
    if verdict["final"] != "aprovar":
        if not dry_run:
            notify.pr_event(pid, "manual", f"{prsource.label(pid)} precisa de revisão manual", verdict["curto"]["acao"][:140])
        events.emit("manual", pid, f"{verdict['curto']['acao']} | {link}")
        if not dry_run and flags.get("comentar_sozinho"):
            comentar_sozinho(pid, verdict, link)
        return
    try:
        meu = prsource.is_mine(pid)
    except Exception as e:  # noqa: BLE001 - sem saber de quem é o PR, não vota
        events.emit("manual", pid, f"Veredito: aprovar, mas não consegui confirmar de quem é o PR ({e}): não votei | {link}")
        return
    if meu:  # PR meu: o painel só mostra o relatório, nunca vota no próprio PR
        events.emit("manual", pid, f"Veredito: aprovar. É um PR seu: não voto no próprio PR | {link}")
        return
    if dry_run or not prsource.auto_approve(pid):
        events.emit("manual", pid, f"Veredito: aprovar (aprovação automática desligada neste teste) | {link}")
        return
    # confirma que nada mudou desde a análise antes de votar
    status, vote, source = prsource.my_vote(pid)
    if status != "active" or vote not in (0, -5) or source != verdict.get("commit"):
        events.emit("manual", pid, f"PR mudou durante a análise (status {status}, commit novo ou já votado): revisar manualmente | {link}")
        return
    try:
        prsource.approve(pid)
        events.emit("approved", pid, f"Aprovado automaticamente | {link}")
        notify.pr_event(pid, "aprovado", f"{prsource.label(pid)} aprovado automaticamente", verdict["curto"]["porque"])
    except Exception as e:  # noqa: BLE001
        events.emit("error", pid, f"Não consegui aprovar ({e}). O token precisa de Code (Read & write). Revisar manualmente | {link}")


def process(pr, commit, dry_run):
    pid = str(pr["id"])
    events.heartbeat()
    if not dry_run:
        notify.pr_event(pid, "novo", "Novo PR para revisar", f"{prsource.label(pid)}: {limpo(pr['title'])[:120]}")
    events.emit("start", pid, f"PR novo: {pr['title']} (de {pr['author']}, branch {pr['branch']} → {pr['target']}) | {prsource.link(pid)}")
    out = os.path.join(RUNS, f"pr-{pid}")
    os.makedirs(out, exist_ok=True)
    for f in ("analysis.json", "ui.json", "ui-live.json", "front.json", "verdict.json"):  # nada de execução anterior pode entrar nesta
        try:
            os.remove(os.path.join(out, f))
        except OSError:
            pass
    env = prsource.env_for(pid)
    # 1. a tarefa (PBI/bug) e as regras de negócio, pela API
    r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "review.py"), pid, "--analise"], capture_output=True, text=True, env=env)
    if r.returncode != 0:
        return False  # review.py já registrou o erro; tenta de novo no próximo ciclo
    # 2. testes do back, só do que mudou
    events.emit("step", pid, "Testes do back-end: iniciou")
    sel = json.loads(subprocess.run([sys.executable, "-I", os.path.join(HERE, "select-tests.py"), pid],
                                    capture_output=True, text=True, env=env).stdout or "{}")
    json.dump(sel, open(os.path.join(out, "selection.json"), "w", encoding="utf-8"), ensure_ascii=False)
    if sel.get("mode") != "none":
        events.emit("step", pid, {"related": f"Testes do bloco escolhidos: {len(sel.get('classes', []))} classe(s)",
                                  "full": "Código compartilhado: vai rodar a suíte inteira"}.get(sel.get("mode"), "Seleção de testes indisponível"))
    if sel.get("mode") == "related":
        env["TEST_FILTER"] = "|".join(sel["classes"])
    if sel.get("mode") == "none":
        open(os.path.join(out, "backend.log"), "w").write("SEM_TESTES_RELACIONADOS\n")
        t = subprocess.CompletedProcess([], 0)
    else:
        t = subprocess.run([os.path.join(HERE, "run-tests.sh"), pid, pr["branch"]], capture_output=True, text=True, env=env)
    if t.returncode != 0:
        events.emit("error", pid, f"Testes não rodaram (código {t.returncode}). Veja runs/pr-{pid}/backend.log")
    import review
    review.emit_tests(pid, review.test_summary(pid))
    # 3. testes do front e teste na tela (prui.py), depois o veredito
    subprocess.run([sys.executable, "-I", os.path.join(HERE, "prui.py"), pid], capture_output=True, text=True, env=prsource.env_for(pid))
    r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "review.py"), pid], capture_output=True, text=True, env=prsource.env_for(pid))
    if r.returncode != 0:
        return False
    vp = os.path.join(out, "verdict.json")
    v = json.load(open(vp, encoding="utf-8"))
    v["commit"] = commit
    json.dump(v, open(vp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    conclude(pid, commit, dry_run)
    return True


def sinal_de_vida():
    """Enquanto este processo está vivo (teste na tela longo, Docker...), o painel não pode achar que o agendador parou."""
    while True:
        time.sleep(60)
        try:
            events.heartbeat()
        except OSError:
            pass


def main():
    threading.Thread(target=sinal_de_vida, daemon=True).start()
    dry_run = "--dry-run" in sys.argv
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    os.makedirs(RUNS, exist_ok=True)
    if not dry_run and not only:
        try:  # lembrete roda antes do lock: não espera um review longo terminar
            def ainda_pendente(pid):
                status, vote, _ = prsource.my_vote(pid)
                return status == "active" and vote == 0
            notify.remind_due(ainda_pendente)
        except Exception:  # noqa: BLE001
            pass
    if not dry_run and not only:
        try:  # avisa 5 min antes das reuniões (também antes do lock)
            reunioes.avisar()
        except Exception:  # noqa: BLE001 - agenda fora do ar não pode atrapalhar os PRs
            pass
    if not dry_run and not only:
        try:  # entrega automática da PBI (tela /entrega): desligada até você ligar
            entrega.rodar()
        except Exception:  # noqa: BLE001
            pass
    if not dry_run and not only:
        try:  # bug novo atribuído a você: cria a branch e tenta corrigir sozinho (BUG_AUTO=0 desliga)
            bugs.watch()
            bugs.lembretes()
            if not orcamento.bloqueado():  # limite de 5 h: bug novo espera
                bugs.auto_start()
        except Exception:  # noqa: BLE001
            pass
    scan = os.path.join(RUNS, "last-scan.json")
    if REVIEW_PRS and not only and not dry_run:
        try:  # intervalo entre buscas de PRs novos (Configurações > Avisos); o job em si roda a cada minuto
            if time.time() - json.load(open(scan))["at"] < azdo.minutes("PR_CHECK_MINUTES", 1) * 60 - 5:
                events.heartbeat()
                return
        except (OSError, ValueError, KeyError):
            pass
        json.dump({"at": time.time()}, open(scan, "w"))
    if not REVIEW_PRS and not only:
        events.heartbeat()
        return  # review de PRs desligado: este job só cuida dos avisos de reunião e lembretes
    lock = open(os.path.join(RUNS, "tick.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | (0 if only else fcntl.LOCK_NB))  # --only (rodar de novo) espera a vez; o ciclo normal desiste
    except OSError:
        return  # outra execução ainda em andamento
    events.heartbeat()
    try:
        if only:
            d = prsource.detail(only)
            prs = [{"id": only, "title": d["title"], "author": "(teste)", "branch": d["branch"], "target": d["target"]}]
        else:
            prs = prsource.pending()
    except Exception as e:  # noqa: BLE001
        events.emit("error", None, f"Não consegui consultar o Azure DevOps: {e}")
        return
    seen = load_seen()
    for pr in prs:
        commit = prsource.detail(str(pr["id"]))["source"]
        if not only and seen.get(str(pr["id"])) == commit:
            continue
        if not dry_run and orcamento.bloqueado():  # limite de 5 h (cota): o PR fica pendente e entra sozinho quando liberar
            events.heartbeat()
            return
        with orcamento.rodando("pr-" + str(pr["id"])):
            ok = process(pr, commit, dry_run)
        if ok and not only:
            seen[str(pr["id"])] = commit  # só marca como visto se o veredito saiu
            json.dump(seen, open(SEEN, "w", encoding="utf-8"))


if __name__ == "__main__":
    main()
