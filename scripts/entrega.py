#!/usr/bin/env python3
"""Entrega automática de uma PBI em tarefas diárias (tela /entrega). Ver docs/entrega.md.

Fluxo (tarefas em ordem; a seguinte emenda assim que a anterior é concluída):
  início do dia   tarefa -> In Progress
  fim do dia      push da branch da tarefa + PR para a branch da PBI; tarefa -> On Hold com comentário
  2 aprovações    merge do PR na branch da PBI; tarefa -> Done com as horas
  logo em seguida próxima tarefa -> In Progress (o PR dela só a partir do dia seguinte)
  depois das de código: tarefa de review/testes (In Progress no início do dia, Done no fim, sem PR)
  por fim         PR da branch da PBI para develop e para homolog; PBI -> Deploy HML

Horários com variação sorteada por dia (janelas no plano). Estado e plano em ~/.config/ftd-automacoes/entrega.json
(fora do git). Chaves: "ativo" (liga o relógio) e "simular" (só registra o que faria, sem mexer em nada).
O job de 1 minuto (tick.py) chama rodar(); cada chamada faz no máximo uma ação.
"""
import fcntl
import json
import os
import random
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import azdo  # noqa: E402
import bitbucket  # noqa: E402

FILE = os.path.expanduser("~/.config/ftd-automacoes/entrega.json")
LOCK = FILE + ".lock"
ORG_LINK = "https://dev.azure.com/ftd-educacao/FTD/_workitems/edit/"

PLANO_PADRAO = {
    "pbi": 228218,
    "pbi_branch": "pbi/228218-tec-refatoracao-componente-filtros-vue2-para-vue3",
    "base_hml": "homolog", "base_dev": "develop",
    "repo": "~/code/vulcano", "remote": "bitbucket",
    "aprovacoes": 2,
    "revisores": ["Rodolfo", "Bonetti"],  # nomes (parte basta); entram como revisores dos PRs, sem obrigar a aprovação deles
    "janela_inicio": ["08:30", "09:30"], "janela_pr": ["17:00", "17:45"],
    "folgas": ["2026-12-25", "2027-01-01"],
    "estado_final_pbi": "Deploy HML",
    "passos": [
        {"id": 483079, "tipo": "codigo", "horas": 7, "branch": "task/483079-remover-vue2-ci-deploy",
         "solucao": "Remove do CI/deploy (deploy.php, Jenkinsfile e build_plugins.sh) a compilação do pacote Vue 2 (`plugins/`)."},
        {"id": 483080, "tipo": "codigo", "horas": 7, "branch": "task/483080-remover-pasta-plugins-vue2",
         "solucao": "Remove a pasta `plugins/` (Vue 2, código sem uso) e as referências a ela: filtro.js no BaseController, Assets service e webpack.mix.js."},
        {"id": 483081, "tipo": "codigo", "horas": 4, "branch": "task/483081-limpar-docs-config-vue2",
         "solucao": "Limpa documentação e configurações restantes do Vue 2 (README, sonar, jest, .gitignore)."},
        {"id": 483085, "tipo": "review", "horas": 2},
    ],
}


class Precisa(Exception):
    """Algo que só você resolve (conflito, permissão...): a automação para e avisa no painel."""


# ---------- estado ----------
def carregar():
    try:
        e = json.load(open(FILE, encoding="utf-8"))
    except (OSError, ValueError):
        e = {}
    e.setdefault("plano", json.loads(json.dumps(PLANO_PADRAO)))
    e.setdefault("ativo", False)
    e.setdefault("simular", True)
    e.setdefault("passos", {})
    e.setdefault("final", {"fase": "pendente"})
    e.setdefault("dias", {})
    e.setdefault("eventos", [])
    e.setdefault("simulado", [])
    return e


def salvar(e):
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    tmp = FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(e, f, ensure_ascii=False, indent=1)
    os.replace(tmp, FILE)


def registrar(e, tipo, msg, link=None, passo=None, h=None):
    """tipo: tarefa, pr, merge, final, simulado, erro, info. h = frase em 1ª pessoa para o texto do Horômetro."""
    e["eventos"].append({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "tipo": tipo, "msg": msg, **({"link": link} if link else {}), **({"passo": passo} if passo else {}), **({"h": h} if h else {})})
    del e["eventos"][:-400]


def hhmm(txt):
    h, m = txt.split(":")
    return int(h) * 60 + int(m)


def fmt(minutos):
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


def dia_util(dia, plano):
    return time.strptime(dia, "%Y-%m-%d").tm_wday < 5 and dia not in plano.get("folgas", [])


def horarios(e, dia):
    """Horários sorteados do dia (início e PR), guardados para não mudarem a cada minuto."""
    d = e["dias"].get(dia)
    if not d:
        p = e["plano"]
        d = e["dias"][dia] = {"inicio": random.randint(hhmm(p["janela_inicio"][0]), hhmm(p["janela_inicio"][1])),
                              "pr": random.randint(hhmm(p["janela_pr"][0]), hhmm(p["janela_pr"][1]))}
        for velho in sorted(e["dias"])[:-30]:
            del e["dias"][velho]
    return d


# ---------- git ----------
def _git(plano, *args, cwd=None):
    r = subprocess.run(["git", *args], cwd=cwd or os.path.expanduser(plano["repo"]), capture_output=True, text=True, timeout=300)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args[:2])}: {(r.stderr or r.stdout).strip()[:300]}")
    return r.stdout.strip()


def _enviar(plano, branch):
    """Envia a branch ao Bitbucket (sem force: se a remota divergiu, o git recusa e vira erro)."""
    rem = plano["remote"]
    _git(plano, "fetch", rem)
    _git(plano, "rev-parse", "--verify", f"refs/heads/{branch}")
    _git(plano, "push", rem, f"refs/heads/{branch}:refs/heads/{branch}")


# ---------- Azure ----------
def titulo(wid):
    return azdo.get(f"{azdo.BASE}/_apis/wit/workitems/{wid}", {"fields": "System.Title", "api-version": "7.1"})["fields"]["System.Title"]


def descricao_pr(wid, solucao):
    return bitbucket.descricao_template(ORG_LINK + str(wid), solucao)


# ---------- ações ----------
def _acao(e, chave, texto, fn):
    """Executa fn (ou, em simulação, só registra uma vez por dia o que faria). Devolve True se executou."""
    if e["simular"]:
        k = f"{time.strftime('%Y-%m-%d')}|{chave}"
        if k not in e["simulado"]:
            e["simulado"].append(k)
            del e["simulado"][:-200]
            registrar(e, "simulado", "Simulação: faria agora — " + texto)
        return False
    fn()
    return True


def iniciar(e, passo, st, agora):
    wid = passo["id"]

    def fazer():
        azdo.move_item(wid, "In Progress")
        st.update(fase="em_andamento", inicio=agora, inicio_dia=time.strftime("%Y-%m-%d"))
        registrar(e, "tarefa", f"Tarefa {wid} movida para In Progress", ORG_LINK + str(wid), wid)
    return _acao(e, f"ini{wid}", f"mover a tarefa {wid} para In Progress", fazer)


def abrir_pr(e, passo, st):
    wid, plano = passo["id"], e["plano"]

    def fazer():
        pbi, branch = plano["pbi_branch"], passo["branch"]
        rem = plano["remote"]
        _git(plano, "fetch", rem)
        try:
            _git(plano, "ls-remote", "--exit-code", "--heads", rem, pbi)
        except RuntimeError:
            _enviar(plano, pbi)  # a branch da PBI ainda não existe no Bitbucket
        if int(_git(plano, "rev-list", "--count", f"{rem}/{pbi}..refs/heads/{branch}") or 0) == 0:
            raise Precisa(f"a branch {branch} não tem commits novos em relação a {pbi}")
        _enviar(plano, branch)
        achado = bitbucket.find_open_pr(branch, pbi)
        tit = titulo(wid)
        st["titulo"] = tit
        pid, link = achado or bitbucket.create_pr(f"{tit} [{wid}]", branch, pbi, descricao_pr(wid, passo["solucao"]), plano.get("revisores", ()), close_source_branch=False)
        e.pop("imediato", None)
        st.update(fase="pr_criado", pr=pid, pr_link=link, pr_em=time.strftime("%Y-%m-%dT%H:%M:%S"))
        registrar(e, "pr", f"PR #{pid} criado: {passo['branch']} → {pbi}", link, wid, h=f"Abri o PR #{pid} da tarefa {tit}")
        salvar(e)
        try:
            azdo.move_item(wid, "On Hold")
            azdo.add_comment(wid, f"PR {link} — aguardando aprovação")
        except Exception as ex:  # noqa: BLE001 - o PR já existe; só a tarefa fica para ajustar
            registrar(e, "erro", f"PR criado, mas não consegui colocar a tarefa {wid} em On Hold ({ex})", None, wid)
    return _acao(e, f"pr{wid}", f"enviar a branch {passo['branch']}, abrir o PR para a branch da PBI e colocar a tarefa {wid} em On Hold", fazer)


def concluir(e, passo, st):
    wid = passo["id"]
    azdo.move_item(wid, "Done", passo["horas"])  # primeiro o Done: se ele falhar, a nova tentativa não soma horas de novo
    azdo.log_hours(wid, passo["horas"])
    st.update(fase="feito", feito_em=time.strftime("%Y-%m-%dT%H:%M:%S"))
    registrar(e, "tarefa", f"Tarefa {wid} concluída (Done) com {passo['horas']:g} h", ORG_LINK + str(wid), wid)


def checar_pr(e, passo, st, agora):
    """A cada 5 min: PR com as aprovações pedidas é mesclado e a tarefa vai para Done."""
    if agora - st.get("checado", 0) < 300:
        return False
    st["checado"] = agora
    pid, plano = st["pr"], e["plano"]
    estado, n, nomes = bitbucket.approvals(pid)
    st["aprovacoes"] = n
    if estado == "DECLINED" or estado == "SUPERSEDED":
        raise Precisa(f"o PR #{pid} foi recusado/substituído: veja {st['pr_link']}")
    if estado == "MERGED":
        registrar(e, "merge", f"PR #{pid} já estava mesclado", st["pr_link"], passo["id"])
        concluir(e, passo, st)
        return True
    if n < plano["aprovacoes"]:
        return False

    def fazer():
        try:
            bitbucket.merge(pid)
        except Exception as ex:  # noqa: BLE001
            raise Precisa(f"não consegui mesclar o PR #{pid} ({ex}). Confira conflitos, permissão do token (write:pullrequest) ou restrições da branch: {st['pr_link']}")
        registrar(e, "merge", f"PR #{pid} mesclado na branch da PBI ({n} aprovações: {', '.join(nomes)})", st["pr_link"], passo["id"], h=f"Mesclei o PR #{pid} na branch da PBI")
        concluir(e, passo, st)
    return _acao(e, f"mg{pid}", f"mesclar o PR #{pid} ({n} aprovações) e dar Done na tarefa {passo['id']}", fazer)


def finalizar(e):
    plano, f = e["plano"], e["final"]

    def fazer():
        pbi, wid = plano["pbi_branch"], plano["pbi"]
        t = f"{titulo(wid)} [{wid}]"
        sol = "Remoção total do Vue 2 do Vulcano (CI/deploy, pasta `plugins/`, referências, documentação e configurações)."
        _enviar(plano, pbi)
        d = bitbucket.find_open_pr(pbi, plano["base_dev"]) or bitbucket.create_pr(t, pbi, plano["base_dev"], descricao_pr(wid, sol), plano.get("revisores", ()), close_source_branch=False)
        registrar(e, "final", f"PR #{d[0]} para {plano['base_dev']} criado", d[1], h=f"Abri o PR #{d[0]} da PBI {wid} para {plano['base_dev']}")
        h = bitbucket.find_open_pr(pbi, plano["base_hml"]) or bitbucket.create_pr(t, pbi, plano["base_hml"], descricao_pr(wid, sol), plano.get("revisores", ()), close_source_branch=False)
        registrar(e, "final", f"PR #{h[0]} para {plano['base_hml']} criado", h[1], h=f"Abri o PR #{h[0]} da PBI {wid} para {plano['base_hml']}")
        f.update(fase="feito", pr_dev=d[0], pr_dev_link=d[1], pr_hml=h[0], pr_hml_link=h[1])
        salvar(e)
        azdo.move_item(wid, plano["estado_final_pbi"])
        registrar(e, "final", f"PBI {wid} movida para {plano['estado_final_pbi']}", ORG_LINK + str(wid))
    return _acao(e, "final", "abrir os PRs (a mesma branch da PBI) para develop e homolog e mover a PBI para " + plano["estado_final_pbi"], fazer)


def rodar(agora_ts=None):
    """Uma passada do relógio (chamada pelo tick a cada minuto). Faz no máximo uma ação."""
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    lock = open(LOCK, "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return
    e = carregar()
    try:
        if not e["ativo"] or e.get("bloqueio") or time.time() < e.get("tentar_apos", 0):
            return
        if not (azdo.configured() and bitbucket.configured()):
            return
        agora = agora_ts or time.time()
        lt = time.localtime(agora)
        hoje, minuto, plano = time.strftime("%Y-%m-%d", lt), lt.tm_hour * 60 + lt.tm_min, e["plano"]
        if not dia_util(hoje, plano) or hoje in e.get("pulados", []):
            return
        h = horarios(e, hoje)
        passos = plano["passos"]
        for i, passo in enumerate(passos):
            st = e["passos"].setdefault(str(passo["id"]), {"fase": "pendente"})
            if st["fase"] == "feito":
                continue
            ant = e["passos"].get(str(passos[i - 1]["id"]), {}) if i else {"fase": "feito", "inicio_dia": ""}
            if st["fase"] == "pendente":
                if i == 0:  # a 1ª tarefa segue o calendário e a janela da manhã
                    pode = e.get("imediato") or (h["inicio"] <= minuto < 20 * 60 and hoje >= e.get("agenda", {}).get(str(passo["id"]), ""))
                else:  # as seguintes emendam: anterior concluída hoje começa na hora; em outro dia, na janela da manhã
                    pode = ant.get("fase") == "feito" and minuto < 20 * 60 and (ant.get("feito_em", "")[:10] == hoje or h["inicio"] <= minuto)
                if pode:
                    iniciar(e, passo, st, agora)
            elif st["fase"] == "em_andamento":
                # começou no mesmo dia em que a anterior foi concluída: o PR (ou o Done da review) fica para outro dia
                emendada = i > 0 and ant.get("feito_em", "")[:10] == st.get("inicio_dia")
                if emendada and hoje <= st.get("inicio_dia", ""):
                    pass
                elif (e.get("imediato") and i == 0) or (minuto >= h["pr"] and agora - st.get("inicio", 0) >= 7200):
                    if passo["tipo"] == "review":
                        if _acao(e, f"rev{passo['id']}", f"dar Done na tarefa de review {passo['id']} com {passo['horas']:g} h", lambda: concluir(e, passo, st)):
                            pass
                    else:
                        abrir_pr(e, passo, st)
            elif st["fase"] == "pr_criado":
                checar_pr(e, passo, st, agora)
            break
        else:  # todos os passos feitos
            if e["final"]["fase"] != "feito" and minuto >= h["pr"]:
                finalizar(e)
    except Precisa as ex:
        e["bloqueio"] = str(ex)
        registrar(e, "erro", "Parei e preciso de você: " + str(ex))
        try:
            import notify
            notify.send("Entrega automática parou", str(ex)[:200], "manual")
        except Exception:  # noqa: BLE001
            pass
    except Exception as ex:  # noqa: BLE001 - rede/API fora do ar: tenta de novo em 10 min
        e["tentar_apos"] = time.time() + 600
        registrar(e, "erro", f"Falha ({type(ex).__name__}: {str(ex)[:200]}). Tento de novo em 10 min")
    finally:
        salvar(e)
        lock.close()


# ---------- nova entrega (plano vindo do Azure) ----------
def calendario(e, hoje):
    """Distribui os passos pendentes pelos dias úteis de amanhã até o prazo (o último passo, a review, cai no prazo)."""
    plano, pend = e["plano"], [p for p in e["plano"]["passos"] if e["passos"].get(str(p["id"]), {}).get("fase", "pendente") == "pendente"]
    from datetime import date, timedelta
    d, fim, dias = date.fromisoformat(hoje) + timedelta(days=1), date.fromisoformat(e["prazo"]), []
    while d <= fim:
        if dia_util(d.isoformat(), plano) and d.isoformat() not in e.get("pulados", []):
            dias.append(d.isoformat())
        d += timedelta(days=1)
    if len(dias) < len(pend):
        raise Precisa(f"só há {len(dias)} dia(s) útil(eis) até {e['prazo']} para {len(pend)} passo(s) (uma tarefa por dia): una tarefas ou mude o prazo")
    k, m = len(pend), len(dias)
    e["agenda"] = {str(p["id"]): dias[round(i * (m - 1) / (k - 1)) if k > 1 else m - 1] for i, p in enumerate(pend)}


def nova(pbi, prazo, forcar=False):
    """Monta a entrega da PBI a partir das tarefas filhas no Azure (suas, não removidas, com horas) e das branches locais.
    Fica desligada e em simulação até você chamar ligar()."""
    atual = carregar()
    if not forcar and atual["ativo"] and (atual["final"]["fase"] != "feito"):
        raise Precisa(f"já existe uma entrega em andamento (PBI {atual['plano']['pbi']}): termine ou use --forcar")
    plano = json.loads(json.dumps(atual["plano"]))
    repo = os.path.expanduser(plano["repo"])
    refs = lambda padrao: subprocess.run(["git", "for-each-ref", "--format=%(refname:short)", padrao], cwd=repo, capture_output=True, text=True).stdout.split()  # noqa: E731
    pbi_br = [b for b in refs(f"refs/heads/pbi/{pbi}-*") if not b.endswith(("-dev", "+dev"))]
    if len(pbi_br) != 1:
        raise Precisa(f"esperava 1 branch pbi/{pbi}-* no clone {plano['repo']} e achei {len(pbi_br)}")
    w = azdo.get(f"{azdo.BASE}/_apis/wit/workitems/{pbi}", {"$expand": "relations", "api-version": "7.1"})
    ids = [int(r["url"].rsplit("/", 1)[-1]) for r in w.get("relations") or [] if r["rel"] == "System.LinkTypes.Hierarchy-Forward"]
    if not ids:
        raise Precisa(f"a PBI {pbi} não tem tarefas filhas no Azure")
    campos = "System.Title,System.WorkItemType,System.State,System.AssignedTo,Microsoft.VSTS.Scheduling.OriginalEstimate"
    itens = azdo.get(f"{azdo.BASE}/_apis/wit/workitems", {"ids": ",".join(map(str, ids)), "fields": campos, "api-version": "7.1"})["value"]
    eu, passos, faltam = azdo.me(), [], []
    for it in itens:
        f = it["fields"]
        if f.get("System.WorkItemType") != "Task" or f.get("System.State") in ("Removed", "Done") or (f.get("System.AssignedTo") or {}).get("id") != eu:
            continue
        horas = f.get("Microsoft.VSTS.Scheduling.OriginalEstimate")
        rev = "review" in f["System.Title"].lower()
        br = None if rev else next(iter(refs(f"refs/heads/task/{it['id']}-*")), None)
        if not horas or (not rev and not br):
            faltam.append(f"{it['id']} ({'sem horas' if not horas else 'sem branch task/' + str(it['id']) + '-*'})")
            continue
        passos.append({"id": it["id"], "tipo": "review" if rev else "codigo", "horas": float(horas), **({} if rev else {"branch": br, "solucao": f["System.Title"]})})
    if faltam:
        raise Precisa("tarefas sem o que a entrega precisa: " + "; ".join(faltam))
    passos.sort(key=lambda p: (p["tipo"] == "review", p["id"]))
    if not passos:
        raise Precisa("nenhuma tarefa sua em aberto nessa PBI")
    plano.update(pbi=int(pbi), pbi_branch=pbi_br[0], passos=passos)
    if atual["plano"]["pbi"] != int(pbi) or atual["final"]["fase"] == "feito" or atual["passos"]:
        pasta = os.path.expanduser("~/.config/ftd-automacoes/entregas")
        os.makedirs(pasta, exist_ok=True)
        json.dump(atual, open(os.path.join(pasta, f"{atual['plano']['pbi']}-{time.strftime('%Y%m%d%H%M%S')}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    e = {"plano": plano, "ativo": False, "simular": True, "passos": {}, "final": {"fase": "pendente"}, "dias": {}, "eventos": [], "simulado": [],
         "prazo": prazo, "pulados": []}
    calendario(e, time.strftime("%Y-%m-%d"))
    azdo.acompanhar(pbi, prazo)  # as tarefas dela entram em Minhas tarefas, Resumo e Horômetro até o prazo
    registrar(e, "info", f"Entrega da PBI {pbi} carregada: {len(passos)} passos até {prazo} (desligada, em simulação)")
    salvar(e)
    return vista()


# ---------- painel ----------
def _proxima(e):
    plano = e["plano"]
    if not e["ativo"]:
        return "Desligada: ative para a automação começar."
    if e.get("bloqueio"):
        return "Parada, aguardando você (veja o aviso)."
    for i, passo in enumerate(plano["passos"]):
        st = e["passos"].get(str(passo["id"]), {"fase": "pendente"})
        h = e["dias"].get(time.strftime("%Y-%m-%d"))
        if st["fase"] == "feito":
            continue
        if st["fase"] == "pendente":
            quando = "assim que a anterior estiver concluída (até as 20:00)" if i else f"no começo do dia agendado, entre {plano['janela_inicio'][0]} e {plano['janela_inicio'][1]}"
            return f"Iniciar a tarefa {passo['id']} (In Progress) {quando}."
        if st["fase"] == "em_andamento":
            quando = f"às {fmt(h['pr'])}" if h else f"entre {plano['janela_pr'][0]} e {plano['janela_pr'][1]}"
            return ("Dar Done na tarefa de review " if passo["tipo"] == "review" else "Abrir o PR da tarefa ") + f"{passo['id']} no fim do dia, {quando}."
        return f"Esperar {plano['aprovacoes']} aprovações no PR #{st.get('pr')} (tem {st.get('aprovacoes', 0)}); então mesclar e dar Done."
    if e["final"]["fase"] != "feito":
        return "Abrir os PRs da branch da PBI para develop e homolog; PBI → " + plano["estado_final_pbi"] + "."
    return "Tudo entregue."


def frases_do_dia(day):
    """Frases em 1ª pessoa dos PRs e merges da entrega naquele dia (para o texto do Horômetro)."""
    return [x["h"] for x in carregar()["eventos"] if x.get("h") and x["ts"][:10] == day]


def vista():
    e = carregar()
    plano = e["plano"]
    passos = []
    for p in plano["passos"]:
        st = e["passos"].get(str(p["id"]), {"fase": "pendente"})
        passos.append({**p, **{k: st.get(k) for k in ("fase", "pr", "pr_link", "aprovacoes", "inicio_dia", "feito_em")}, "dia": e.get("agenda", {}).get(str(p["id"])), "link": ORG_LINK + str(p["id"])})
    checks = [{"ok": azdo.configured(), "texto": "Azure DevOps configurado"}, {"ok": bitbucket.configured(), "texto": "Bitbucket configurado (token com write:pullrequest para PR e merge)"}]
    repo = os.path.expanduser(plano["repo"])
    for p in plano["passos"]:
        if p["tipo"] == "codigo":
            ok = subprocess.run(["git", "rev-parse", "--verify", f"refs/heads/{p['branch']}"], cwd=repo, capture_output=True).returncode == 0
            checks.append({"ok": ok, "texto": f"Branch local {p['branch']}"})
    ok = subprocess.run(["git", "rev-parse", "--verify", f"refs/heads/{plano['pbi_branch']}"], cwd=repo, capture_output=True).returncode == 0
    checks.append({"ok": ok, "texto": f"Branch da PBI {plano['pbi_branch']}"})
    return {"ativo": e["ativo"], "simular": e["simular"], "bloqueio": e.get("bloqueio"), "proxima": _proxima(e), "pbi": plano["pbi"],
            "pbi_link": ORG_LINK + str(plano["pbi"]), "pbi_branch": plano["pbi_branch"], "passos": passos, "final": e["final"], "dias": e["dias"],
            "eventos": e["eventos"][-120:][::-1], "checks": checks, "janela_inicio": plano["janela_inicio"], "janela_pr": plano["janela_pr"],
            "skill": os.path.exists(os.path.expanduser("~/.claude/skills/entrega-pbi/SKILL.md")), "prazo": e.get("prazo"), "pulados": e.get("pulados", []), "aprovacoes": plano["aprovacoes"], "estado_final": plano["estado_final_pbi"]}


def alterar(dados):
    """Chaves do painel: ativo, simular, destravar (limpa a parada depois que você resolveu)."""
    e = carregar()
    for k in ("ativo", "simular"):
        if isinstance(dados.get(k), bool) and e[k] != dados[k]:
            e[k] = dados[k]
            registrar(e, "info", {"ativo": "Automação " + ("ligada" if dados.get(k) else "desligada"),
                                  "simular": "Modo " + ("simulação (não mexe em nada)" if dados.get(k) else "REAL (faz as ações de verdade)")}[k])
    if dados.get("pular"):
        hoje = time.strftime("%Y-%m-%d")
        if hoje not in e.setdefault("pulados", []):
            e["pulados"].append(hoje)
        calendario(e, hoje)
        registrar(e, "info", "Hoje pulado: calendário recalculado")
    if dados.get("destravar"):
        e.pop("bloqueio", None)
        e.pop("tentar_apos", None)
        registrar(e, "info", "Parada liberada: a automação tenta de novo")
    salvar(e)
    return vista()


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "vista"
    try:
        if cmd == "nova" and len(sys.argv) > 3:
            v = nova(sys.argv[2], sys.argv[3], "--forcar" in sys.argv)
        elif cmd == "ligar":
            v = alterar({"simular": False, "ativo": True})
        elif cmd == "rodar":
            rodar()
            v = vista()
        else:
            v = vista()
    except Precisa as ex:
        sys.exit(f"Não deu: {ex}")
    for p in v["passos"]:
        print(f"{p.get('dia') or p.get('inicio_dia') or '-':10} tarefa {p['id']} ({p['horas']:g} h) {p['fase']} {p.get('branch') or 'review e testes'}")
    print(f"PBI {v['pbi']} · prazo {v.get('prazo')} · {'ligada' if v['ativo'] else 'desligada'} · {'simulação' if v['simular'] else 'REAL'}")
