#!/usr/bin/env python3
"""Configuração das integrações (Azure DevOps, Outlook, Horômetro, Teams), feita pela aba Configurações.

Tudo fica em ~/.config/ftd-automacoes/ (fora do código e do GitHub). Segredos nunca voltam para a tela:
ela só mostra "configurado". Quem baixar o projeto preenche isso na aba, sem editar arquivos.
"""
import json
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

# chave -> (seção, rótulo, segredo?)
FIELDS = {
    "AZDO_ORG": ("azure", "Organização (ex.: minha-empresa)", False),
    "AZDO_PROJECT": ("azure", "Projeto dos PRs", False),
    "AZDO_REPO": ("azure", "Repositório dos PRs", False),
    "AZDO_WORK_PROJECT": ("azure", "Projeto das tarefas (Boards)", False),
    "AZDO_TEAM": ("azure", "Time (para o link do board da sprint)", False),
    "AZDO_PAT": ("azure", "Token de acesso (PAT)", True),
    "BB_WORKSPACE": ("bitbucket", "Workspace do Bitbucket", False),
    "BB_REPO": ("bitbucket", "Repositório", False),
    "BB_EMAIL": ("bitbucket", "E-mail da sua conta Atlassian", False),
    "BB_TOKEN": ("bitbucket", "Token de API do Bitbucket", True),
    "BB_AUTO_APPROVE": ("bitbucket", "Aprovar PRs do Bitbucket sozinho (1 = sim, vazio = só avisar)", False),
    "PR_CHECK_MINUTES": ("avisos", "Buscar PRs novos a cada (minutos)", False),
    "MEETING_ALERT_MINUTES": ("avisos", "Avisar da reunião quantos minutos antes", False),
    "BUG_REMIND_MINUTES": ("avisos", "Lembrar de bug pronto sem você voltar a cada (minutos, até 3 vezes)", False),
    "TEAMS_REMIND_MINUTES": ("avisos", "Lembrar de mensagem do Teams sem resposta após (minutos)", False),
    "PR_REMIND_MINUTES": ("avisos", "Lembrar de PR não aberto após (minutos)", False),
    "REVIEW_PRS": ("revisao", "Revisar PRs automaticamente (1 = sim, vazio = não)", False),
    "AUTO_APPROVE": ("revisao", "Aprovar sozinho quando tudo estiver certo (1 = sim, 0 = só avisar)", False),
    "BUG_AUTO": ("revisao", "Preparar bugs novos sozinho: põe em andamento, cria a tarefa e avisa para você escolher o repositório (1 = sim, 0 = só pelo botão; padrão 0)", False),
    "BUG_BASE_BRANCH": ("revisao", "Branch de homologação dos bugs (padrão: homolog)", False),
    "BUG_MAX_TENTATIVAS": ("revisao", "Bugs: máximo de tentativas de correção quando os testes quebram (1 a 10, padrão 3)", False),
    "BUG_FIX_TOKENS": ("revisao", "Bugs: teto de tokens de cada rodada de correção do Claude (padrão 1000000)", False),
    "QA_ENV_URL": ("qa", "Link do ambiente de QA (ex.: https://qa-vulcano.ftd.com.br/usuario/pendencia)", False),
    "QA_MODEL": ("qa", "Modelo do Claude na aba QA (padrão sonnet)", False),
    "QA_EFFORT": ("qa", "Esforço do Claude na aba QA: low, medium, high (padrão low)", False),
    "UI_TEST_LOGIN": ("revisao", "Teste na tela: usuário Master do Vulcano local", False),
    "UI_TEST_PASSWORD": ("revisao", "Teste na tela: senha (no local qualquer uma vale; padrão 123456)", False),
    "UI_TEST_URL": ("revisao", "Teste na tela: endereço do Vulcano local (padrão http://localhost:8080)", False),
    "UI_TEST_CLONE": ("revisao", "Teste na tela: pasta do clone usado pelo container (padrão ~/code/vulcano-bb)", False),
    "UI_TEST_CLONE_AZ": ("revisao", "PRs do Azure: pasta do clone para testar na tela (padrão ~/code/vulcano)", False),
    "UI_TEST_URL_AZ": ("revisao", "PRs do Azure: endereço do Vulcano local (padrão http://localhost)", False),
    "UI_TEST_MODEL": ("revisao", "Teste na tela do PR: modelo do Claude (padrão claude-sonnet-5-5)", False),
    "UI_TEST_EFFORT": ("revisao", "Teste na tela do PR: esforço low, medium ou high (padrão medium)", False),
    "UI_TEST_PRS": ("revisao", "Teste automático na tela de TODO PR (padrão ligado; 0 = desligado)", False),
    "UI_TEST": ("revisao", "Teste na tela dos bugs (1 = ligado, 0 = desligado)", False),
    "BUG_QA_NAME": ("revisao", "Quem recebe o bug para teste (QA), nome como no Azure", False),
    "AGENDA_ICS_URL": ("outlook", "Link .ics do calendário", True),
    "HOROMETRO_URL": ("horometro", "Endereço do site do Horômetro", False),
    "PAINEL_NUVEM": ("horometro", "Painel na web: copiar PRs, bugs e tarefas (só títulos e estados) para o site, visível só para você (1 = sim, vazio = não)", False),
    "TEAMS_URL": ("teams", "Endereço do Teams", False),
    "TEAMS_SOUND": ("teams", "Arquivo de som para mensagens (opcional)", False),
    "TEAMS_AI": ("teams", "IA no Teams: resumir e sugerir resposta (1 = ligada, 0 = desligada)", False),
    "TEAMS_MY_NAME": ("teams", "Seu nome como aparece no Teams (para a IA saber o que é seu)", False),
    "MEETING_SUMMARY_MINUTES": ("teams", "Resumo da reunião a cada (minutos)", False),
    "TEAMS_MATCH": ("teams", "Filtro avançado das notificações (opcional)", False),
}
DEFAULTS = {"PR_CHECK_MINUTES": "1", "MEETING_ALERT_MINUTES": "5", "TEAMS_REMIND_MINUTES": "5", "PR_REMIND_MINUTES": "5", "BB_WORKSPACE": "ftd-desenvolvimento", "BB_REPO": "vulcano", "HOROMETRO_URL": "https://carlos-alexandre-leutz.github.io/pontoeletronico/index.html", "TEAMS_URL": "https://teams.cloud.microsoft/"}


def public():
    """Valores não secretos e, para todos, se já estão preenchidos."""
    azdo.reload()
    out = {k: {"section": sec, "label": lab, "secret": sec_, "set": bool(azdo.ENV.get(k)),
               "value": "" if sec_ else azdo.ENV.get(k, DEFAULTS.get(k, ""))} for k, (sec, lab, sec_) in FIELDS.items()}
    conf = horometro.load_conf()
    out["_horometro_conexao"] = {"set": bool(conf), "value": f"…{conf['uid'][-4:]}" if conf else ""}
    return out


def _q(v):
    """Aspas para o valor caber no .env e também ser lido pelos scripts de shell (source)."""
    return "'" + v + "'" if "'" not in v else '"' + re.sub(r'(["\\$`])', r"\\\1", v) + '"'


def _quote_line(ln):
    m = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)=(.*)", ln)
    if not m or (m.group(2)[:1] in ("'", '"') and m.group(2)[-1:] == m.group(2)[:1] and len(m.group(2)) > 1):
        return ln
    return f"{m.group(1)}={_q(m.group(2))}" if re.search(r"[^A-Za-z0-9_./:@%+=,-]", m.group(2)) else ln


def save(values):
    """Grava no arquivo de configuração; segredo vazio = mantém o atual."""
    path = azdo.CONF
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = [_quote_line(ln) for ln in open(path, encoding="utf-8").read().splitlines()] if os.path.exists(path) else []
    for k, v in values.items():
        if k not in FIELDS:
            continue
        v = re.sub(r"[\r\n]", "", str(v or "")).strip()
        if FIELDS[k][2] and not v:
            continue
        lines = [ln for ln in lines if not ln.startswith(k + "=")]
        if v:
            lines.append(f"{k}={_q(v)}")
    open(path, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    os.chmod(path, 0o600)
    azdo.reload()


def save_connection(text):
    """Aceita o prompt inteiro (ou só o bloco JSON) que o Horômetro gera em 'Conectar IA'."""
    m = re.search(r"\{[^{}]*\"projectId\"[^{}]*\}", text or "", re.S)
    try:
        conf = json.loads(m.group(0)) if m else None
    except ValueError:
        conf = None
    if not conf or not all(conf.get(k) for k in ("projectId", "apiKey", "uid", "chave")):
        raise ValueError("não achei a conexão: cole o prompt inteiro gerado em Conectar IA > Gerar conexão")
    path = os.path.join(horometro.CONF_DIR, "horometro.json")
    json.dump({k: conf[k] for k in ("projectId", "apiKey", "uid", "chave")}, open(path, "w", encoding="utf-8"))
    os.chmod(path, 0o600)


def test(section):
    """Confere uma integração. Devolve lista de {ok, msg}."""
    azdo.reload()
    r = []
    try:
        if section == "azure":
            if not azdo.configured():
                return [{"ok": False, "msg": "preencha organização, projeto, repositório e token"}]
            r.append({"ok": True, "msg": f"conectado como {azdo.get(f'{azdo.BASE}/_apis/connectionData', {'api-version': '7.1-preview'})['authenticatedUser']['providerDisplayName']}"})
            try:
                azdo.get(f"{azdo.repo_url()}/pullrequests", {"searchCriteria.status": "active", "$top": 1, "api-version": "7.1"})
                r.append({"ok": True, "msg": "consegue ler os PRs"})
            except Exception as e:  # noqa: BLE001
                r.append({"ok": False, "msg": f"não leu os PRs ({e}): o token precisa de Code (Read)"})
            w = azdo.can_write_items()
            r.append({"ok": bool(w), "msg": "pode alterar tarefas (mover, horas, comentários)" if w else "sem permissão de escrita em tarefas: o token precisa de Work Items (Read & write)"})
        elif section == "bitbucket":
            import bitbucket
            if not bitbucket.configured():
                return [{"ok": False, "msg": "preencha workspace, repositório, e-mail e token"}]
            u = bitbucket.me()
            r.append({"ok": True, "msg": f"conectado como {u.get('display_name')}"})
            try:
                n = len(bitbucket.pending_prs())
                r.append({"ok": True, "msg": f"consegue ler os PRs ({n} aguardando a sua revisão)"})
            except Exception as e:  # noqa: BLE001
                r.append({"ok": False, "msg": f"não leu os PRs ({e}): o token precisa de read:pullrequest:bitbucket e read:repository:bitbucket"})
        elif section == "revisao":
            import shutil
            import subprocess
            on = azdo.ENV.get("REVIEW_PRS") == "1"
            r.append({"ok": on, "msg": "review automático ligado" if on else "review automático desligado (REVIEW_PRS não é 1)"})
            aa = (azdo.ENV.get("AUTO_APPROVE") or "1") == "1"
            r.append({"ok": True, "msg": "vai aprovar sozinho os PRs do Azure quando tudo passar" if aa else "só avisa: nunca aprova sozinho os PRs do Azure"})
            dk = subprocess.run(["docker", "info"], capture_output=True, timeout=20).returncode == 0 if shutil.which("docker") else False
            r.append({"ok": dk, "msg": "Docker funcionando" if dk else "Docker indisponível: os testes não rodam"})
            for nome, p in (("Azure", "~/reviews/vulcano.git"), ("Bitbucket", "~/reviews/vulcano-bb.git")):
                ok = os.path.isdir(os.path.expanduser(p))
                r.append({"ok": ok, "msg": f"clone espelho do {nome} existe" if ok else f"falta o clone espelho do {nome} (scripts/setup-mirror{'-bb' if nome == 'Bitbucket' else ''}.sh)"})
            vol = shutil.which("docker") and subprocess.run(["docker", "volume", "inspect", "ftd-db-base"], capture_output=True, timeout=20).returncode == 0
            r.append({"ok": bool(vol), "msg": "banco de testes (volume ftd-db-base) pronto" if vol else "falta o banco de testes (scripts/snapshot-db.sh)"})
            cl = shutil.which("claude")
            r.append({"ok": bool(cl), "msg": "Claude Code instalado (para conferir o login, rode `claude` no terminal)" if cl else "Claude Code não encontrado no PATH"})
        elif section == "avisos":
            for k in ("PR_CHECK_MINUTES", "MEETING_ALERT_MINUTES", "TEAMS_REMIND_MINUTES", "PR_REMIND_MINUTES"):
                raw = azdo.ENV.get(k) or DEFAULTS[k]
                ok = raw.replace(".", "", 1).isdigit() and float(raw) >= 1
                r.append({"ok": ok, "msg": f"{FIELDS[k][1]}: {raw} min" if ok else f"{FIELDS[k][1]}: valor inválido ({raw}); use um número a partir de 1"})
        elif section == "outlook":
            url = azdo.ENV.get("AGENDA_ICS_URL")
            if not url:
                return [{"ok": False, "msg": "informe o link .ics do calendário"}]
            os.path.exists(agenda.CACHE) and os.remove(agenda.CACHE)
            ms = agenda.meetings(time.strftime("%Y-%m-%d"), url)
            r.append({"ok": True, "msg": f"calendário lido: {len(ms)} reunião(ões) hoje"})
        elif section == "horometro":
            c = horometro.load_conf()
            r.append({"ok": bool(c), "msg": "conexão guardada (o envio de teste não é feito para não criar um texto pendente)" if c else "falta colar a conexão gerada no site"})
        elif section == "teams":
            n = teams.list_items()["captured"]
            age = teams.bridge_age()
            r.append({"ok": age is not None and age < 120, "msg": "extensão do Chrome ativa: leitura e resposta atualizam o painel" if age is not None and age < 120
                      else "extensão do Chrome não detectada: sem ela o painel não sabe quando você respondeu (instruções acima)"})
            r.append({"ok": n > 0, "msg": f"{n} notificação(ões) do Teams recebida(s)" if n else "ainda nenhuma notificação do Teams: deixe o Teams aberto no Chrome com as notificações permitidas"})
        else:
            r.append({"ok": False, "msg": "integração desconhecida"})
    except Exception as e:  # noqa: BLE001
        r.append({"ok": False, "msg": str(e)})
    return r


def links():
    """Atalhos do menu, montados a partir da configuração."""
    e = azdo.ENV
    org, work = e.get("AZDO_ORG"), azdo.work_project()
    out = [["Horômetro", e.get("HOROMETRO_URL") or DEFAULTS["HOROMETRO_URL"]]]
    if org:
        team = f"/{e['AZDO_TEAM'].replace(' ', '%20')}" if e.get("AZDO_TEAM") else ""
        out.append(["Board da sprint", f"https://dev.azure.com/{org}/{work}/_sprints/taskboard{team}"])
        if e.get("AZDO_PROJECT") and e.get("AZDO_REPO"):
            out.append(["PRs no Azure", f"https://dev.azure.com/{org}/{e['AZDO_PROJECT']}/_git/{e['AZDO_REPO']}/pullrequests?_a=active"])
    out += [["Teams", e.get("TEAMS_URL") or DEFAULTS["TEAMS_URL"]], ["Outlook · e-mail", "https://outlook.cloud.microsoft/mail/"],
            ["Outlook · calendário", "https://outlook.cloud.microsoft/calendar/"]]
    return out
