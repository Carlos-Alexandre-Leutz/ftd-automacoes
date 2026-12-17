"""Configuração e execuções do FTD automações QA. Segredos ficam só neste computador (arquivos 0600) e nunca voltam para a tela."""
import json
import os
import shutil
import threading

DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.config"), "ftd-qa") if os.name == "nt" else os.path.expanduser("~/.config/ftd-qa")
RUNS = os.path.join(DIR, "runs")
SECRETS = {"azure_pat", "copilot_token", "senha", "env_senha"}


PAINEL = None  # no FTD automações (painel): função que devolve a config vinda do .env do painel


def usar_painel(pasta, fonte):
    """Modo painel: dados em <pasta> e credenciais cadastradas em Configurações do painel (o mesmo código roda no agente avulso e no painel)."""
    global DIR, RUNS, PAINEL
    DIR, RUNS, PAINEL = pasta, os.path.join(pasta, "runs"), fonte


def write_private(path, text):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = path + ".tmp%d" % threading.get_ident()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)  # troca inteira: quem está lendo nunca vê o arquivo pela metade


def load():
    try:
        with open(os.path.join(DIR, "config.json")) as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    if PAINEL:
        cfg.update(PAINEL())  # as credenciais do painel valem sobre qualquer arquivo local
    return cfg


def save(updates):
    cfg = load()
    for k, v in updates.items():
        if k in SECRETS and not v:
            continue  # campo de segredo em branco = manter o atual
        cfg[k] = v
    write_private(os.path.join(DIR, "config.json"), json.dumps(cfg))


def sair():
    """Apaga os segredos e as sessões de ambiente guardadas neste computador (o histórico de testes fica)."""
    cfg = load()
    for k in SECRETS:
        cfg.pop(k, None)
    write_private(os.path.join(DIR, "config.json"), json.dumps(cfg))
    shutil.rmtree(os.path.join(DIR, "sessoes"), ignore_errors=True)
    shutil.rmtree(os.path.join(DIR, "perfil-chrome"), ignore_errors=True)  # logins do navegador do teste (ambiente e e-mail)


def public():
    return {k: ("configurado" if v else "") if k in SECRETS else v for k, v in load().items()}


def run_dir(rid):
    return os.path.join(RUNS, os.path.basename(rid))


_lock = threading.RLock()


def save_run(st):
    with _lock:
        write_private(os.path.join(run_dir(st["id"]), "run.json"), json.dumps(st, ensure_ascii=False))


def load_run(rid):
    with open(os.path.join(run_dir(rid), "run.json")) as f:
        return json.load(f)


def list_runs():
    """Execuções completas (mais novas primeiro) para a tela."""
    out = []
    for rid in sorted(os.listdir(RUNS), reverse=True) if os.path.isdir(RUNS) else []:
        try:
            s = load_run(rid)
            s["busy"] = s.get("status") in ("na_fila", "rodando")
            out.append(s)
        except (OSError, ValueError):
            pass
    return out
