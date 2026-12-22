#!/usr/bin/env python3
"""Painel local do job de review. Abra http://127.0.0.1:8765

Somente leitura: lê runs/events.jsonl, runs/heartbeat.json e pergunta ao Docker o que está rodando.
Escuta apenas em 127.0.0.1 (não fica visível na rede).
"""
import json
import glob
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
import sys
sys.path.insert(0, HERE)
import azdo  # noqa: E402
import events  # noqa: E402
import horometro  # noqa: E402
import teams  # noqa: E402
import config  # noqa: E402
import flags  # noqa: E402
import orcamento  # noqa: E402
import prsource  # noqa: E402
import resumo  # noqa: E402
import agenda  # noqa: E402
import notify  # noqa: E402
import webpush  # noqa: E402
import assist  # noqa: E402
import bugs  # noqa: E402
import entrega  # noqa: E402
import nuvem  # noqa: E402
import chat  # noqa: E402
import totp  # noqa: E402
import outbox  # noqa: E402
import qa_painel  # noqa: E402

TOKEN = secrets.token_urlsafe(24)  # só a página servida por este servidor o conhece (protege contra POST de outros sites)
RUNS = os.path.join(HERE, "..", "runs")
PAGE = os.path.join(HERE, "dashboard.html")
PORT = int(os.environ.get("DASHBOARD_PORT", "8765"))
# se o agendador roda a cada 5 min, mais de 2 intervalos sem sinal = parado
STALE_AFTER = int(os.environ.get("HEARTBEAT_STALE_SECONDS", "600"))


def read_events():
    path = os.path.join(RUNS, "events.jsonl")
    out = []
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def heartbeat_age():
    try:
        return time.time() - json.load(open(os.path.join(RUNS, "heartbeat.json")))["epoch"]
    except (OSError, ValueError, KeyError):
        return None


def running_reviews():
    try:
        r = subprocess.run(["docker", "ps", "--filter", "name=vulcano-review-", "--format", "{{.Names}}|{{.Status}}"],
                           capture_output=True, text=True, timeout=5)
        if r.returncode != 0:
            return None
        rows = []
        for line in r.stdout.splitlines():
            name, status = line.split("|", 1)
            rows.append({"pr": name.removeprefix("vulcano-review-"), "status": status})
        return rows
    except (OSError, subprocess.SubprocessError):
        return None  # Docker indisponível


_live = {}


def pr_live(pr):
    """Estado real do PR no Azure (aberto/mesclado/abandonado e o seu voto), com cache de 60 s."""
    c = _live.get(pr)
    if c and time.time() - c["at"] < 60:
        return c
    try:
        status, vote, _ = prsource.my_vote(pr)
        c = {"status": status, "vote": vote, "at": time.time()}
    except Exception:  # noqa: BLE001
        c = c or {"status": None, "vote": 0, "at": 0}
        c["at"] = time.time() - 50  # tenta de novo em ~10 s
    _live[pr] = c
    return c


def tela_live(pr):
    """Andamento do teste na tela (cenário N de M, ações, última atividade) e se parece travado; None quando não está rodando."""
    try:
        v = json.load(open(os.path.join(RUNS, f"pr-{pr}", "ui-live.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if v.get("fim") or not v.get("total"):
        return None
    idade = int(time.time() - v.get("ultima", time.time()))
    return {"atual": v.get("atual", 0), "total": v["total"], "nome": v.get("nome", ""), "acoes": v.get("acoes", 0), "idade": idade,
            "travado": idade > int(v.get("stall", 180)) // 2, "minutos": int((time.time() - v.get("inicio", time.time())) // 60)}


def etapas(steps, state):
    """Checklist do que já rodou neste PR, lido das mensagens do job: [{nome, estado: feito|falhou|pendente, texto}]."""
    def achar(*prefixos):
        return next((s for s in reversed(steps) if s["msg"].startswith(prefixos)), None)
    E = []
    def add(nome, s, ok_texto=None):
        if not s:
            E.append({"nome": nome, "estado": "pendente", "texto": ""})
        else:
            E.append({"nome": nome, "estado": "falhou" if s["kind"] in ("fail", "error") else "feito", "texto": ok_texto or s["msg"][:140]})
    t = achar("Tarefa lida", "PR sem tarefa")
    add("Ler a tarefa (PBI/bug)", t)
    rq = achar("Requisitos:")
    m = re.match(r"Requisitos: (\d+) de (\d+)", rq["msg"]) if rq else None
    if m:
        ok, n = int(m.group(1)), int(m.group(2))
        E.append({"nome": "Regras de negócio", "estado": "feito" if ok == n else "falhou", "texto": f"{n} encontrada(s): {ok} passaram, {n - ok} não passaram"})
    else:
        E.append({"nome": "Regras de negócio", "estado": "pendente", "texto": ""})
    add("Testes do back-end (só o que mudou)", achar("Testes:", "Nenhum teste cobre", "Testes quebraram", "Testes não executados"))
    add("Testes do front-end (só o que mudou)", achar("Testes do front"))
    add("Teste na tela (clicando)", achar("Teste na tela"))
    add("Resultado", achar("Veredito"))
    return E


def group_by_pr(events, running):
    """Um grupo por PR (na ordem em que apareceram); eventos sem PR só entram se forem erro."""
    groups, order = {}, []
    for e in events:
        if not e.get("pr") or e["pr"] in ("0", "base", "99") or str(e["pr"]).startswith("bug-"):  # bugs têm tela própria
            continue
        g = groups.setdefault(e["pr"], {"pr": e["pr"], "steps": [], "history": []})
        if e["kind"] == "reset":  # "Rodar tudo de novo": o que havia vira histórico curto e a execução começa do zero
            if g["steps"]:
                resumo = [s for s in g["steps"] if s["kind"] in ("ok", "fail", "error", "approved", "manual", "verdict")]
                g["history"].append({"ts": g["steps"][0]["ts"], "itens": [f"{s['ts'][11:16]} {re.sub(r' [|] https://\S+$', '', s['msg'])[:140]}" for s in resumo[-8:]]})
            g["oldtitle"] = next((s["msg"] for s in g["steps"] if s["kind"] == "start" and not s["msg"].startswith("Rodando")), g.get("oldtitle"))
            g["steps"] = []
            if e["pr"] not in order:
                order.append(e["pr"])
            continue
        g["steps"].append({"ts": e["ts"], "kind": e["kind"], "msg": e["msg"], "detail": e.get("detail")})
        if e["pr"] not in order:
            order.append(e["pr"])
    out = []
    for pr in reversed(order):
        g = groups[pr]
        last = g["steps"][-1]["kind"] if g["steps"] else "step"
        g["state"] = "rodando" if pr in running else {"approved": "aprovado", "manual": "revisão manual", "verdict": "veredito", "error": "erro"}.get(last, "em andamento")
        live = pr_live(pr)
        if pr not in running:
            if live["status"] == "completed":
                g["state"] = "mesclado"
            elif live["status"] == "abandoned":
                g["state"] = "abandonado"
            elif live["status"] == "active" and live["vote"] >= 10:
                g["state"] = "aprovado"
        g["link"] = next((m.group(1) for s in g["steps"] for m in [re.search(r"\| (https://\S+)$", s["msg"])] if m), None)
        why = next((re.sub(r"\s*\| https://\S+$", "", s["msg"]) for s in reversed(g["steps"]) if s["kind"] in ("manual", "error")), None)
        g["acao"] = {"rodando": "Aguarde: o review está rodando.",
                     "mesclado": "Nada a fazer: PR já aprovado e mesclado.",
                     "abandonado": "Nada a fazer: PR abandonado.",
                     "aprovado": "Nada a fazer: PR aprovado."}.get(g["state"]) or why or (g.get("curto") or {}).get("acao") or "Aguarde a conclusão."
        g["etapas"] = etapas(g["steps"], g["state"])
        g["tela"] = tela_live(pr)
        g["title"] = next((s["msg"] for s in g["steps"] if s["kind"] == "start"), g.get("oldtitle") or f"PR {pr}")
        vp = os.path.join(RUNS, f"pr-{pr}", "verdict.md")
        g["verdict"] = open(vp, encoding="utf-8").read()[:8000] if os.path.exists(vp) else None
        jp = os.path.join(RUNS, f"pr-{pr}", "verdict.json")
        try:
            g["curto"] = json.load(open(jp, encoding="utf-8")).get("curto")
        except (OSError, ValueError):
            g["curto"] = None
        lp = os.path.join(RUNS, f"pr-{pr}", "backend.log")
        g["testLog"] = open(lp, encoding="utf-8", errors="replace").read()[-3000:] if os.path.exists(lp) else None
        out.append(g)
    return out


_tasks = {"at": 0, "data": None, "error": None}


def my_tasks():
    """Meus itens da sprint atual no Azure Boards, com cache de 60 s."""
    if time.time() - _tasks["at"] < 60 and (_tasks["data"] is not None or _tasks["error"]):
        return _tasks
    try:
        _tasks.update(data=azdo.sprint_board(), error=None)
    except Exception as e:  # noqa: BLE001
        msg = "sem permissão: o token precisa de Work Items (Read)" if "401" in str(e) or "403" in str(e) else str(e)
        _tasks.update(data=_tasks["data"], error=msg)
    _tasks["at"] = time.time()
    return _tasks


_assigned = {"at": 0, "ids": []}
SEEN_TASKS = os.path.join(RUNS, "tasks-seen.json")


def assigned_ids():
    if time.time() - _assigned["at"] > 60:
        try:
            _assigned.update(ids=azdo.assigned_open(), at=time.time())
        except Exception:  # noqa: BLE001
            _assigned["at"] = time.time() - 50
    return _assigned["ids"]


def new_task_ids():
    """Itens que apareceram para mim desde a última vez que você abriu 'Minhas tarefas' (a 1ª leitura só marca o que já existe)."""
    ids = assigned_ids()
    try:
        seen = set(json.load(open(SEEN_TASKS, encoding="utf-8")))
    except (OSError, ValueError):
        if ids:
            json.dump(ids, open(SEEN_TASKS, "w", encoding="utf-8"))
        return []
    return [i for i in ids if i not in seen]


_meus = {"at": 0, "prs": [], "error": None}


def meus_prs():
    """PRs abertos que eu criei, com o último resultado do teste e se está rodando agora. Não rodam sozinhos: só pelo botão (Rodar de novo)."""
    if time.time() - _meus["at"] > 60:
        try:
            _meus.update(prs=prsource.mine(), error=None)
        except Exception as e:  # noqa: BLE001
            _meus.update(error=str(e)[:200])
        _meus["at"] = time.time()
    out = []
    for p in _meus["prs"]:
        pid = str(p["id"])
        try:
            v = json.load(open(os.path.join(RUNS, f"pr-{pid}", "verdict.json"), encoding="utf-8"))
            ultimo = {"final": v.get("final"), "titulo": (v.get("curto") or {}).get("titulo", ""), "acao": (v.get("curto") or {}).get("acao", "")}
        except (OSError, ValueError):
            ultimo = None
        rodando = subprocess.run(["pgrep", "-f", f"tick.py --only {pid}$"], capture_output=True).returncode == 0
        out.append({**p, "id": pid, "link": prsource.link(pid), "ultimo": ultimo, "rodando": rodando})
    return {"prs": out, "error": _meus["error"]}


def unread_prs():
    """PRs que avisei (novo / revisão manual) e você ainda não abriu no painel, e que seguem abertos."""
    sent, read, out = notify._load("notify.json"), notify._load("read.json"), []
    for pr, info in sent.items():
        if pr in read or time.time() - info.get("at", 0) > 86400 or info.get("kind") == "aprovado":
            continue
        if pr_live(pr)["status"] == "active":
            out.append(pr)
    return out


_days = {"at": 0, "data": []}


def horometro_days():
    """Hoje e os 3 dias úteis anteriores, com o texto que iria ao Horômetro e se já foi enviado (cache de 2 min)."""
    from datetime import date, timedelta
    if time.time() - _days["at"] < 55 and _days["data"]:
        return _days["data"]
    sent, out, d = horometro.enviados(), [], date.today()
    while len(out) < 4:
        if d.weekday() < 5:
            day = d.isoformat()
            try:
                text = horometro.montar(day)["text"]
            except Exception as e:  # noqa: BLE001
                text = ""
            out.append({"day": day, "weekday": ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"][d.weekday()],
                        "today": d == date.today(), "text": text, "state": sent.get(day)})
        d -= timedelta(days=1)
    _days.update(at=time.time(), data=out)
    return out


_resumo = {"at": 0, "data": None}


def resumo_dia():
    """Resumo do topo da Home (cache de 1 min). Os PRs para revisar vêm do que o painel já sabe."""
    if time.time() - _resumo["at"] < 60 and _resumo["data"]:
        return _resumo["data"]
    prs = []
    try:
        for g in group_by_pr(read_events_today(), []):
            if g["state"] in ("revisão manual", "erro", "veredito", "em andamento") and g["state"] not in ("mesclado", "abandonado"):
                prs.append((prsource.label(g["pr"]), g["title"].replace("PR novo: ", ""), g["link"]))
    except Exception:  # noqa: BLE001
        pass
    data = {"hoje": resumo.hoje(prs), "ontem": resumo.ontem()}
    _resumo.update(at=time.time(), data=data)
    return data


def read_events_today():
    today = time.strftime("%Y-%m-%d")
    return [e for e in read_events() if e["ts"].startswith(today)]


def status():
    age = heartbeat_age()
    docker = running_reviews()
    today = time.strftime("%Y-%m-%d")
    events = read_events()
    todays = [e for e in events if e["ts"].startswith(today)]
    if age is None:
        job = {"state": "nunca_iniciou", "label": "Nunca iniciou", "detail": "Nenhum sinal do agendador ainda."}
    elif age > STALE_AFTER:
        job = {"state": "parado", "label": "Parado", "detail": f"Último sinal há {int(age // 60)} min (computador desligado ou agendador parou)."}
    else:
        job = {"state": "ativo", "label": "Ativo", "detail": f"Último sinal há {int(age)} s."}
    errors = [e for e in todays if e["kind"] == "error"]
    running = [r["pr"] for r in (docker or [])]
    prs = group_by_pr(todays, running)
    return {
        "now": time.strftime("%Y-%m-%d %H:%M:%S"),
        "job": job,
        "docker": "ok" if docker is not None else "indisponivel",
        "today": {"prs": len(prs), "approved": sum(g["state"] == "aprovado" for g in prs),
                  "manual": sum(g["state"] in ("revisão manual", "erro") for g in prs), "errors": len(errors)},
        "prs": prs,
        "flags": flags.load(),
        "token": TOKEN,
        "systemErrors": [e for e in errors if not e.get("pr")][-5:],
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        m = re.fullmatch(r"/api/(approve|comment|read|move|hours|rerun)/((?:bb-)?\d+)", self.path)
        bm = re.fullmatch(r"/api/bug/(run|pr|chat|testar|resultado|stop|read)/(\d+)", self.path)
        cm = re.fullmatch(r"/api/chat/(new|config|\d+/(?:send|stop|delete))", self.path)
        hm = self.path in ("/api/totp/setup", "/api/totp/confirm", "/api/horometro/send", "/api/teams/seen", "/api/tasks/seen", "/api/config/save", "/api/config/test", "/api/flags", "/api/entrega", "/api/orcamento", "/api/teams/signal", "/api/horometro/mark", "/api/assist", "/api/meeting/chunk", "/api/outbox/claim", "/api/outbox/done", "/api/painel/reiniciar")
        host_ok = self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
        origin = self.headers.get("Origin")
        origin_ok = origin is None or origin in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}") \
            or (self.path in ("/api/teams/signal", "/api/assist", "/api/meeting/chunk", "/api/outbox/claim", "/api/outbox/done") and origin.startswith("chrome-extension://"))
        qm = self.path.startswith("/api/qa/")
        if not ((m or hm or bm or cm or qm) and host_ok and origin_ok) or self.headers.get("X-Token") != TOKEN:
            return self.send(403, b'{"ok":false,"error":"requisicao recusada"}', "application/json")
        if qm:
            return self.qa_resposta(*qa_painel.post(self.path, json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")))
        if hm:
            return self.simple_post()
        if cm:
            return self.chat_action(cm.group(1))
        if bm:
            return self.bug_action(bm.group(1), int(bm.group(2)))
        action, pr = m.group(1), m.group(2)
        if action == "read":  # você abriu o PR no painel: cancela o lembrete
            notify.mark_read(pr)
            return self.send(200, b'{"ok":true}', "application/json")
        if action in ("move", "hours"):
            return self.task_action(action, int(pr))
        if action == "rerun":  # roda tudo de novo: testes, tarefa, tela e relatório (fora do cgroup do painel)
            # para uma execução deste PR que ainda esteja rodando, para recomeçar do zero
            for pat in (f"tick.py --only {pr}$", f"prui.py {pr}$", f"review.py {pr}$", f"run-tests.sh {pr} "):
                subprocess.run(["pkill", "-f", pat], capture_output=True)
            cmd = ["sh", "-c", 'sleep 2; exec "$0" "$@"', sys.executable, os.path.join(HERE, "tick.py"), "--only", pr]
            if shutil.which("systemd-run"):
                cmd = ["systemd-run", "--user", "--scope", "--quiet", *cmd]
            subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            rd = os.path.join(RUNS, f"pr-{pr}")
            for f in ("verdict.json", "verdict.md", "ui.json", "front.json", "analysis.json", "ui-live.json", "backend.log"):  # resultado antigo não pode aparecer durante a nova execução
                try:
                    os.remove(os.path.join(rd, f))
                except OSError:
                    pass
            events.emit("reset", pr, "Rodando de novo (pedido pelo painel)")
            return self.send(200, b'{"ok":true}', "application/json")
        link = prsource.link(pr)
        try:
            state, vote, _ = prsource.my_vote(pr)
            if state != "active":
                raise RuntimeError(f"o PR não está aberto (status: {state})")
            if action == "approve":
                if vote not in (0, -5):  # -5 = o próprio painel/você pediu alterações; aprovar depois é permitido
                    raise RuntimeError("você já votou neste PR")
                if prsource.is_mine(pr):
                    raise RuntimeError("este PR é seu: não dá para aprovar o próprio PR")
                prsource.approve(pr)
                events.emit("approved", pr, f"Aprovado manualmente pelo painel | {link}")
            else:
                n = int(self.headers.get("Content-Length") or 0)
                text = (json.loads(self.rfile.read(min(n, 20000)) or b"{}").get("text") or "").strip()
                if not text:
                    raise RuntimeError("o comentário está vazio")
                prsource.comment(pr, text[:4000])
                events.emit("commented", pr, f"Comentário postado no PR pelo painel | {link}")
            body = {"ok": True}
        except Exception as e:  # noqa: BLE001
            msg = "sem permissão: o token precisa de Code (Read & write) e Pull Request Threads (Read & write)" if "403" in str(e) or "401" in str(e) else str(e)
            events.emit("error", pr, f"Falha ao {'aprovar' if action == 'approve' else 'comentar'} pelo painel: {msg} | {link}")
            body = {"ok": False, "error": msg}
        self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def chat_action(self, rota):
        """Chat: new (nova conversa), <id>/send (mensagem), <id>/stop (para o Claude), <id>/delete (apaga a conversa)."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(min(n, 3_000_000)) or b"{}")
            if rota == "config":
                chat.configurar(data.get("dias"))
                body = {"ok": True}
            elif rota == "new":
                body = {"ok": True, "id": chat.novo(data.get("escopo"))}
            else:
                cid, acao = rota.split("/")
                if acao == "send":
                    chat.enviar(cid, str(data.get("text") or ""), data.get("images") if isinstance(data.get("images"), list) else None)
                elif acao == "delete":
                    chat.apagar(cid)
                else:
                    chat.parar(cid)
                body = {"ok": True}
        except Exception as e:  # noqa: BLE001
            body = {"ok": False, "error": str(e)}
        self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def simple_post(self):
        """POSTs sem número no caminho: horômetro, 'visto' do Teams e 'vistas' das tarefas."""
        if self.path.startswith("/api/totp/"):  # só pela tela local (não está em PEDIDOS_OK)
            try:
                n = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(min(n, 500)) or b"{}")
                body = {"ok": True, **(totp.iniciar() if self.path.endswith("/setup") else {"recuperacao": totp.confirmar(data.get("code"))})}
            except Exception as e:  # noqa: BLE001
                body = {"ok": False, "error": str(e)}
            return self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        if self.path == "/api/horometro/send":
            return self.horometro_send()
        if self.path == "/api/orcamento":  # cota, passo e pausa do limite de 5 h (só pela tela local)
            try:
                data = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 500)) or b"{}")
                orcamento.salvar(data)
                body = {"ok": True, "orcamento": orcamento.vista()}
            except Exception as e:  # noqa: BLE001
                body = {"ok": False, "error": str(e)}
            return self.send(200, json.dumps(body).encode(), "application/json")
        if self.path == "/api/entrega":  # liga/desliga a entrega automática (só pela tela local)
            try:
                data = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 500)) or b"{}")
                body = {"ok": True, **entrega.alterar(data)}
            except Exception as e:  # noqa: BLE001
                body = {"ok": False, "error": str(e)}
            return self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        if self.path == "/api/painel/reiniciar":  # botão do menu (local e site): responde e reinicia 4 s depois, para o resultado chegar à nuvem
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            threading.Timer(4, lambda: subprocess.Popen(["systemctl", "--user", "restart", "ftd-dashboard"], start_new_session=True)).start()
            return self.send(200, b'{"ok":true}', "application/json")
        if self.path == "/api/flags":  # chaves da tela /prs (só pela tela local)
            try:
                data = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 500)) or b"{}")
                body = {"ok": True, "flags": flags.save(data)}
            except Exception as e:  # noqa: BLE001
                body = {"ok": False, "error": str(e)}
            return self.send(200, json.dumps(body).encode(), "application/json")
        if self.path.startswith("/api/config/"):
            try:
                n = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(min(n, 50000)) or b"{}")
                if self.path.endswith("/save"):
                    config.save(data.get("values") or {})
                    if (data.get("connection") or "").strip():
                        config.save_connection(data["connection"])
                    body = {"ok": True}
                else:
                    body = {"ok": True, "checks": config.test(str(data.get("section")))}
            except Exception as e:  # noqa: BLE001
                body = {"ok": False, "error": str(e)}
            return self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        if self.path == "/api/horometro/mark":
            n = int(self.headers.get("Content-Length") or 0)
            s = json.loads(self.rfile.read(min(n, 500)) or b"{}")
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(s.get("day"))):
                done = horometro.enviados(); done[s["day"]] = "manual" if s.get("on", True) else None
                json.dump({k: v for k, v in done.items() if v}, open(horometro.SENT, "w", encoding="utf-8"))
                _days["at"] = 0
        elif self.path == "/api/outbox/claim":
            return self.send(200, json.dumps({"job": outbox.claim()}, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path == "/api/outbox/done":
            n = int(self.headers.get("Content-Length") or 0)
            d = json.loads(self.rfile.read(min(n, 2000)) or b"{}")
            outbox.done(str(d.get("id")), bool(d.get("ok")), str(d.get("error") or ""))
        elif self.path in ("/api/assist", "/api/meeting/chunk"):
            n = int(self.headers.get("Content-Length") or 0)
            d = json.loads(self.rfile.read(min(n, 200000)) or b"{}")
            try:
                if self.path == "/api/assist":
                    body = {"ok": True, "resultado": assist.run(str(d.get("modo")), d.get("mensagens"), str(d.get("dica") or ""), str(d.get("chat") or ""))}
                else:
                    body = {"ok": True, **assist.meeting_chunk(str(d.get("reuniao")), str(d.get("titulo") or ""), d.get("linhas"), bool(d.get("final")))}
            except Exception as e:  # noqa: BLE001
                body = {"ok": False, "error": str(e)}
            return self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path == "/api/teams/signal":
            n = int(self.headers.get("Content-Length") or 0)
            s = json.loads(self.rfile.read(min(n, 2000)) or b"{}")
            teams.signal(int(s.get("unread") or 0), bool(s.get("focused")), str(s.get("title") or ""))
        elif self.path == "/api/teams/seen":
            n = int(self.headers.get("Content-Length") or 0)
            teams.mark_seen((json.loads(self.rfile.read(min(n, 2000)) or b"{}")).get("id"))
        else:
            json.dump(assigned_ids(), open(SEEN_TASKS, "w", encoding="utf-8"))
        self.send(200, b'{"ok":true}', "application/json")

    def horometro_send(self):
        """Deixa o texto do dia (já editado por você) pendente no Horômetro."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(min(n, 20000)) or b"{}")
            horometro.enviar(str(data.get("day") or ""), data.get("text"))
            done = horometro.enviados(); done[str(data["day"])] = "enviado"
            json.dump(done, open(horometro.SENT, "w", encoding="utf-8"))
            body = {"ok": True}
        except Exception as e:  # noqa: BLE001
            body = {"ok": False, "error": str(e)}
        self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def bug_action(self, action, wid):
        """Ações da tela Bugs: run (sem destino: põe em andamento e cria a tarefa; com destino: escolhe o repositório e corrige), chat (comando para o Claude),
        testar (modo manual ou copilot), resultado (passou ou não), stop, read e pr (criar o PR, só com o teste aprovado)."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(min(n, 20000)) or b"{}")
            if action != "stop" and wid not in {b["id"] for b in azdo.assigned_details() if b["type"] == "Bug"} and action in ("run", "chat", "testar"):
                raise RuntimeError("este bug não está atribuído a você")
            body = {"ok": True}
            if action == "run":
                if data.get("destino") in ("azure", "bitbucket"):
                    bugs.spawn(wid, "run", data["destino"])
                else:
                    bugs.spawn(wid, "preparar")
            elif action == "testar":
                if data.get("modo") not in ("manual", "copilot"):
                    raise RuntimeError("escolha o modo do teste")
                bugs.spawn(wid, "testar", data["modo"])
            elif action == "resultado":
                bugs.resultado(wid, bool(data.get("passou")), str(data.get("texto") or "")[:2000])
                if not data.get("passou"):
                    bugs.spawn(wid, "turn")  # volta para a correção com o que você escreveu
            elif action == "chat":
                text = str(data.get("text") or "").strip()[:4000]
                if not text:
                    raise RuntimeError("escreva a mensagem")
                bugs.chat_add(wid, "user", text)
                bugs.mark_read(wid)
                if not (bugs.busy(wid) and bugs.send_to_claude(wid, text, bool(data.get("interrupt")))):
                    if bugs.busy(wid):  # está em outra etapa (testes, teste na tela, preparo): interrompe e segue o seu comando
                        bugs.chat_add(wid, "tool", "Interrompi a etapa em andamento para seguir o seu comando.")
                        bugs.stop(wid)
                        time.sleep(1)
                    bugs.spawn(wid, "turn")
            elif action == "stop":
                bugs.stop(wid)
            elif action == "read":
                bugs.mark_read(wid)
            else:
                body = {"ok": True, "url": bugs.open_pr(wid)}
        except Exception as e:  # noqa: BLE001
            msg = "sem permissão no Bitbucket: o token precisa de write:pullrequest" if "403" in str(e) or "401" in str(e) else str(e)
            body = {"ok": False, "error": msg}
        self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def task_action(self, action, wid):
        """Mover tarefa de coluna ou registrar horas (e comentário) no Azure Boards."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(min(n, 20000)) or b"{}")
            if action == "move":
                state = str(data.get("state") or "").strip()
                if state not in ("To Do", "In Progress", "On Hold", "Done"):
                    raise RuntimeError("estado inválido")
                azdo.move_item(wid, state, float(data.get("hours") or 0) or None)
            else:
                hours = float(data.get("hours") or 0)
                if not 0 < hours <= 24:
                    raise RuntimeError("informe entre 0,1 e 24 horas")
                azdo.log_hours(wid, hours, (data.get("note") or "").strip()[:4000] or None)
            _tasks["at"] = 0  # força recarregar o quadro
            body = {"ok": True}
        except Exception as e:  # noqa: BLE001
            msg = "sem permissão: o token precisa de Work Items (Read & write)" if "401" in str(e) or "403" in str(e) else str(e)
            body = {"ok": False, "error": msg}
        self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def qa_resposta(self, code, body, ctype):
        self.send(code, body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode(), ctype + "; charset=utf-8" if ctype.startswith("text") or ctype == "application/json" else ctype)

    def do_GET(self):
        if self.path == "/api/myprs":
            return self.send(200, json.dumps(meus_prs(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
        if self.path == "/qa":  # FTD automações QA (o mesmo código de qa/)
            return self.send(200, qa_painel.pagina(), "text/html; charset=utf-8")
        if self.path.startswith("/api/qa/"):
            return self.qa_resposta(*qa_painel.get(self.path))
        if self.path == "/api/orcamento":
            self.send(200, json.dumps(orcamento.vista(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path == "/api/status":
            self.send(200, json.dumps(status(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path == "/api/tasks":
            t = my_tasks()
            self.send(200, json.dumps({**(t["data"] or {"sprints": [], "items": []}), "error": t["error"], "token": TOKEN, "newIds": new_task_ids()}, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path == "/api/chat":
            self.send(200, json.dumps(chat.lista(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif re.fullmatch(r"/api/chat/\d+", self.path):
            try:
                body = chat.conversa(self.path.rsplit("/", 1)[1])
            except Exception as e:  # noqa: BLE001
                body = {"error": str(e), "messages": []}
            self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path == "/api/totp/status":
            self.send(200, json.dumps({"configurado": totp.configurado()}).encode(), "application/json")
        elif self.path == "/chat":
            self.send(200, open(os.path.join(HERE, "chat.html"), "rb").read(), "text/html; charset=utf-8")
        elif self.path == "/api/config":
            self.send(200, json.dumps(config.public(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path == "/api/links":
            self.send(200, json.dumps(config.links(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path.startswith("/api/meetings"):
            q = dict(x.split("=", 1) for x in self.path.partition("?")[2].split("&") if "=" in x)
            day = q.get("date") or time.strftime("%Y-%m-%d")
            try:
                body = {"day": day, "meetings": agenda.meetings(day, azdo.ENV.get("AGENDA_ICS_URL")), "configured": bool(azdo.ENV.get("AGENDA_ICS_URL"))}
            except Exception as e:  # noqa: BLE001
                body = {"day": day, "meetings": [], "configured": bool(azdo.ENV.get("AGENDA_ICS_URL")), "error": str(e)}
            self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path == "/extensao-chrome.zip":  # extensão do Chrome (ponte do Teams) para baixar em Configurações
            import io, zipfile
            pasta = os.path.join(os.path.dirname(HERE), "extensao-chrome")
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                for nome in sorted(os.listdir(pasta)):
                    if os.path.isfile(os.path.join(pasta, nome)):
                        z.write(os.path.join(pasta, nome), "extensao-chrome/" + nome)
            self.send(200, buf.getvalue(), "application/zip", {"Content-Disposition": 'attachment; filename="extensao-chrome.zip"'})
        elif self.path == "/api/entrega":
            try:
                body = entrega.vista()
            except Exception as e:  # noqa: BLE001
                body = {"error": str(e)}
            self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path in ("/configuracoes", "/reunioes", "/entrega"):
            self.send(200, open(os.path.join(HERE, self.path[1:] + ".html"), "rb").read(), "text/html; charset=utf-8")
        elif self.path == "/api/teams":
            self.send(200, json.dumps({**teams.list_items(), "bridge": teams.bridge_age()}, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path == "/api/meeting/list":
            self.send(200, json.dumps(assist.meeting_list(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path == "/api/badges":
            self.send(200, json.dumps({"prs": len(unread_prs()), "tasks": len(new_task_ids()), "teams": teams.list_items()["unseen"], "token": TOKEN}).encode(), "application/json")
        elif self.path == "/nav.js":
            self.send(200, open(os.path.join(HERE, "nav.js"), "rb").read(), "text/javascript; charset=utf-8")
        elif self.path == "/api/pushkey":
            self.send(200, json.dumps({"key": webpush.chave_publica()}).encode(), "application/json")
        elif self.path == "/api/resumo":
            try:
                body = resumo_dia()
            except Exception as e:  # noqa: BLE001
                body = {"hoje": [], "ontem": None, "error": str(e)}
            self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path == "/api/horometro/days":
            self.send(200, json.dumps(horometro_days(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path.startswith("/api/horometro"):
            q = dict(x.split("=", 1) for x in self.path.partition("?")[2].split("&") if "=" in x)
            day = q.get("date") or time.strftime("%Y-%m-%d")
            try:
                body = {**horometro.montar(day), "configured": bool(horometro.load_conf()), "agenda": bool(azdo.ENV.get("AGENDA_ICS_URL")),
                        "sent": horometro.enviados().get(day)}
            except Exception as e:  # noqa: BLE001
                body = {"error": str(e)}
            self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif re.fullmatch(r"/api/item/\d+", self.path):
            try:
                body = azdo.item_detail(int(self.path.rsplit("/", 1)[1]))
            except Exception as e:  # noqa: BLE001
                body = {"error": str(e)}
            self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif re.fullmatch(r"/api/bug/shot/\d+/[\w.-]+\.(png|jpe?g)", self.path):
            _, _, _, _, wid, name = self.path.split("/")
            p = os.path.join(RUNS, f"bug-{int(wid)}", "ui", name)
            self.send(200, open(p, "rb").read(), "image/png") if os.path.exists(p) else self.send(404, b"", "text/plain")
        elif re.fullmatch(r"/api/bug/chat/\d+", self.path):
            wid = int(self.path.rsplit("/", 1)[1])
            self.send(200, json.dumps({"messages": bugs.chat_read(wid), "busy": bugs.busy(wid)}, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path.split("?")[0] == "/api/bugs":
            try:
                body = {"bugs": bugs.list_bugs("atualizar=1" in self.path), "base": bugs.base_branch(), "bitbucket": bugs.bitbucket.configured(), "token": TOKEN}
            except Exception as e:  # noqa: BLE001
                body = {"bugs": [], "error": str(e), "token": TOKEN}
            self.send(200, json.dumps(body, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif self.path == "/bugs":
            self.send(200, open(os.path.join(HERE, "bugs.html"), "rb").read(), "text/html; charset=utf-8")
        elif self.path == "/tarefas":
            self.send(200, open(os.path.join(HERE, "tarefas.html"), "rb").read(), "text/html; charset=utf-8")
        elif self.path == "/prs":
            self.send(200, open(PAGE, "rb").read(), "text/html; charset=utf-8")
        elif self.path in ("/", "/index.html", "/home"):
            self.send(200, open(os.path.join(HERE, "home.html"), "rb").read(), "text/html; charset=utf-8")
        else:
            self.send(404, b"nao encontrado", "text/plain")


# O site usa as MESMAS telas do painel local (scripts/*.html + web/shim.js). Cada rota GET abaixo é publicada com a resposta
# idêntica à da tela local; se mudar esta lista, mude PUBLICADOS em web/shim.js.
PUBLICAR = ("/api/status", "/api/tasks", "/api/bugs", "/api/links", "/api/teams", "/api/meeting/list", "/api/badges", "/api/resumo",
            "/api/horometro/days", "/api/chat", "/api/qa/runs", "/api/qa/estado", "/api/myprs", "/api/orcamento", "/api/pushkey")
# Rotas que o site pode acionar. Fora daqui (configurações, extensão, IA do Teams) nada passa.
PEDIDOS_OK = (r"/api/(approve|comment|read|move|hours|rerun)/(?:bb-)?\d+", r"/api/bug/(run|pr|chat|testar|resultado|stop|read)/\d+",
              r"/api/horometro/(send|mark)", r"/api/flags", r"/api/painel/reiniciar", r"/api/orcamento", r"/api/tasks/seen", r"/api/teams/seen", r"/api/chat/(new|config|\d+/(send|stop|delete))",
              r"/api/qa/(testar|(casos|chat|parar|publicar)/[\d-]+|bug/[\d-]+/\d+/(criar|cancelar))")
# Pedem o código do app autenticador (totp.py) quando vêm do site SÓ as ações que alteram código: corrigir o bug (o Claude edita o código),
# mandar comando a essa correção e abrir o PR dela. Todo o resto (aprovar, comentar, QA, horas, chaves...) passa sem código.
PRIVILEGIADOS = (r"/api/bug/(run|pr|chat|testar|resultado)/\d+",)
# Leituras sob demanda (o site pede quando precisa; com parâmetros que não dá para publicar antes).
LEITURAS_OK = (r"/api/chat/\d+", r"/api/item/\d+", r"/api/horometro\?date=\d{4}-\d{2}-\d{2}", r"/api/meetings\?date=\d{4}-\d{2}-\d{2}", r"/api/bug/chat/\d+", r"/api/qa/rascunho/[\d-]+")
MAX_SECAO = 190_000


def _chamar(metodo, path, body=None):
    """Chama o próprio painel (127.0.0.1) como a tela local faria. Devolve o JSON da resposta."""
    import urllib.request
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=metodo, headers={"X-Token": TOKEN, "Content-Type": "application/json"},
                                 data=(body or "{}")[:20000].encode() if metodo == "POST" else None)
    return json.load(urllib.request.urlopen(req, timeout=90))


def _sem_token(v):
    """O token do painel local nunca sai do computador."""
    if isinstance(v, dict):
        return {k: ("" if k == "token" else _sem_token(x)) for k, x in v.items()}
    if isinstance(v, list):
        return [_sem_token(x) for x in v]
    return v


def _cabe(dados):
    """A seção precisa caber no limite do Firestore: tira os campos mais pesados (log de teste, depois o relatório completo)."""
    for campo in (None, "testLog", "verdict"):
        if campo and isinstance(dados, dict):
            for g in dados.get("prs", []):
                g[campo] = None
        if len(json.dumps(dados, ensure_ascii=False)) <= MAX_SECAO:
            return dados
    return {"error": "dados grandes demais para o site"}


def ler_publicavel(path):
    return _cabe(_sem_token(_chamar("GET", path)))


def rotas_publicaveis():
    """As rotas fixas + o chat de cada bug da lista + as reuniões de hoje."""
    rotas = list(PUBLICAR) + ["/api/meetings?date=" + time.strftime("%Y-%m-%d")]
    try:
        rotas += [f"/api/chat/{c['id']}" for c in chat.lista()["conversas"][:8]]
    except Exception:  # noqa: BLE001
        pass
    try:
        rotas += [f"/api/bug/chat/{b['id']}" for b in bugs.list_bugs()]
    except Exception:  # noqa: BLE001
        pass
    return rotas


def publicar_tudo():
    for rota in rotas_publicaveis():
        try:
            nuvem.enviar_secao(nuvem.secao_de(rota), ler_publicavel(rota))
        except Exception:  # noqa: BLE001 - uma rota com problema não impede as outras
            pass


def executar_pedido(it):
    """Roda um pedido do site. POST = botão da tela; GET = leitura sob demanda (o resultado vai para a seção da rota)."""
    metodo, path = (it.get("m") or "POST").upper(), it.get("path", "")
    try:
        if metodo == "GET":
            if not any(re.fullmatch(p, path) for p in LEITURAS_OK):
                return {"ok": False, "error": "leitura não permitida pelo site"}
            sec = nuvem.secao_de(path)
            nuvem._ultimo.pop(sec, None)  # o site pediu: grava mesmo se igual ao que já estava lá
            nuvem.enviar_secao(sec, ler_publicavel(path))
            return {"ok": True, "secao": sec}
        if not any(re.fullmatch(p, path) for p in PEDIDOS_OK):
            return {"ok": False, "error": "ação não permitida pelo site"}
        if any(re.fullmatch(p, path) for p in PRIVILEGIADOS) and not totp.liberado():
            if not totp.configurado():
                return {"ok": False, "error": "Configure o segundo fator no computador (Configurações > Segundo fator) para usar esta ação pelo site."}
            try:
                if not it.get("otp"):
                    return {"ok": False, "otp": True, "error": "Digite o código do app autenticador."}
                totp.liberar(it["otp"])
            except RuntimeError as e:
                return {"ok": False, "otp": True, "error": str(e)}
        r = _chamar("POST", path, it.get("body"))
        return {"ok": bool(r.get("ok")), "error": r.get("error"), "body": json.dumps(_sem_token(r), ensure_ascii=False)[:20000]}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e)[:300]}


def atualizar_caches():
    for c in (_tasks, _resumo, _days, _assigned):
        c["at"] = 0


def nuvem_loop():
    """Lê os pedidos do site e publica o que mudou. Com o site fechado confere a cada 15 s (poucas leituras); com o site aberto
    (sinal de vida nos últimos 3 min) a cada 5 s, publica a cada 15 s e avisa que o computador está vivo a cada 60 s."""
    ultimo = vivo = visto_ant = 0
    while True:
        espera = 30
        try:
            azdo.reload()
            if nuvem.ligado(azdo.ENV):
                fila = nuvem.ler_fila()
                ativo = time.time() * 1000 - fila["visto"] < 180_000
                if fila.get("pushes") is not None and fila["pushes"] != webpush.inscricoes():
                    webpush.guardar(fila["pushes"])  # aparelhos que ativaram os avisos no site
                espera = 5 if ativo else 15
                res = {}
                for pid, it in nuvem.pendentes(fila):
                    agora = time.strftime("%Y-%m-%dT%H:%M:%S")
                    if nuvem.expirado(it):
                        res[pid] = {"ok": False, "error": "o pedido ficou velho demais (computador desligado?) e não foi executado", "em": agora}
                    else:
                        res[pid] = {**executar_pedido(it), "em": agora}
                    nuvem.marcar_feitos([pid])
                # Site recém-aberto (ou voltou à aba): o sinal anterior é velho (o site renova a cada 60 s) → refaz as consultas e publica já
                abriu = fila["visto"] != visto_ant and fila["visto"] - visto_ant > 90_000 and ativo
                visto_ant = fila["visto"]
                if res or abriu:
                    atualizar_caches()
                if res or abriu or time.time() - ultimo >= (15 if ativo else 60):
                    publicar_tudo()
                    ultimo = time.time()
                if res:
                    nuvem.gravar_resultados(res)
                if ativo and chat.algum_ocupado():  # resposta do Claude em andamento: publica o chat já, sem esperar os 15 s
                    for rota in ["/api/chat"] + [f"/api/chat/{c['id']}" for c in chat.lista()["conversas"][:3]]:
                        nuvem.enviar_secao(nuvem.secao_de(rota), ler_publicavel(rota))
                if ativo and time.time() - vivo >= 60:
                    nuvem._ultimo.pop("vivo", None)
                    nuvem.enviar_secao("vivo", {"em": time.strftime("%Y-%m-%dT%H:%M:%S")})
                    vivo = time.time()
        except Exception:  # noqa: BLE001
            pass
        _dormir(espera)


# O que muda no computador (mensagem do Teams, bug, PR, teste do QA, chat) vai para o site na hora: vigia os arquivos de estado
# (1 s) e publica só as seções afetadas, sem esperar o ciclo de 15/60 s. Só grava o que mudou (hash em nuvem.py).
def _grupos():
    r = os.path.join(HERE, "..", "runs")
    return [
        ([os.path.join(r, "teams.json")], ["/api/teams", "/api/badges", "/api/resumo", "/api/status"]),
        ([os.path.join(r, "bug-*", "*.json"), os.path.join(r, "bug-*", "chat.jsonl"), os.path.join(r, "bug-known.json"), os.path.join(r, "bug-read.json")],
         ["/api/bugs", "/api/badges", "/api/status"]),
        ([os.path.join(r, "pr-*", "*.json"), os.path.join(r, "seen.json"), os.path.join(r, "read.json")], ["/api/status", "/api/myprs", "/api/badges"]),
        ([os.path.join(r, "qa", "runs", "*", "*.json"), os.path.join(r, "qa", "runs", "*", "*.jsonl")], ["/api/qa/runs", "/api/qa/estado"]),
        ([os.path.join(r, "chat", "*", "*"), os.path.join(r, "chat", "*.json")], ["/api/chat"]),
        ([os.path.join(r, "tasks-seen.json")], ["/api/tasks", "/api/badges"]),
        ([os.path.join(r, "orcamento.json")], ["/api/orcamento"]),
    ]


def _assinatura(padroes):
    n = m = 0
    for p in padroes:
        for f in glob.glob(p):
            try:
                st = os.stat(f)
            except OSError:
                continue
            n += 1
            m = max(m, st.st_mtime_ns)
    return (n, m)


def _dormir(espera):
    grupos = _grupos()
    visto = [_assinatura(g[0]) for g in grupos]
    fim = time.time() + espera
    ult = [0.0] * len(grupos)
    while time.time() < fim:
        time.sleep(1)
        rotas = []
        for i, (padroes, publicar) in enumerate(grupos):
            sig = _assinatura(padroes)
            if sig != visto[i] and time.time() - ult[i] >= 3:  # no máximo uma publicação a cada 3 s por grupo (teste do QA grava toda hora)
                visto[i] = sig
                ult[i] = time.time()
                rotas += [r for r in publicar if r not in rotas]
        if not rotas:
            continue
        try:
            if nuvem.ligado(azdo.ENV):
                atualizar_caches()
                if "/api/chat" in rotas:
                    rotas += [f"/api/chat/{c['id']}" for c in chat.lista()["conversas"][:8]]
                if "/api/bugs" in rotas:
                    rotas += [f"/api/bug/chat/{b['id']}" for b in bugs.list_bugs()]
                for rota in rotas:
                    try:
                        nuvem.enviar_secao(nuvem.secao_de(rota), ler_publicavel(rota))
                    except Exception:  # noqa: BLE001 - uma rota com problema não impede as outras
                        pass
        except Exception:  # noqa: BLE001
            pass


def aquecer():
    """Mantém prontas as consultas lentas (tarefas e texto do Horômetro) para a Home abrir na hora."""
    import threading

    def loop():
        while True:
            for fn in (my_tasks, horometro_days, new_task_ids, resumo_dia):
                try:
                    fn()
                except Exception:  # noqa: BLE001
                    pass
            time.sleep(60)
    threading.Thread(target=loop, daemon=True).start()


if __name__ == "__main__":
    aquecer()
    import threading
    threading.Thread(target=nuvem_loop, daemon=True).start()
    print(f"Painel em http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
