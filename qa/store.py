"""Configuração e execuções do FTD automações QA. Segredos ficam só neste computador (arquivos 0600) e nunca voltam para a tela."""
import json
import os

DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.config"), "ftd-qa") if os.name == "nt" else os.path.expanduser("~/.config/ftd-qa")
RUNS = os.path.join(DIR, "runs")
SECRETS = {"azure_pat", "copilot_token", "senha"}


def write_private(path, text):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)


def load():
    try:
        with open(os.path.join(DIR, "config.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(updates):
    cfg = load()
    for k, v in updates.items():
        if k in SECRETS and not v:
            continue  # campo de segredo em branco = manter o atual
        cfg[k] = v
    write_private(os.path.join(DIR, "config.json"), json.dumps(cfg))


def public():
    return {k: ("configurado" if v else "") if k in SECRETS else v for k, v in load().items()}


def run_dir(rid):
    return os.path.join(RUNS, os.path.basename(rid))


def save_run(st):
    write_private(os.path.join(run_dir(st["id"]), "run.json"), json.dumps(st, ensure_ascii=False))


def load_run(rid):
    with open(os.path.join(run_dir(rid), "run.json")) as f:
        return json.load(f)


def list_runs():
    out = []
    for rid in sorted(os.listdir(RUNS), reverse=True) if os.path.isdir(RUNS) else []:
        try:
            s = load_run(rid)
            out.append({k: s.get(k) for k in ("id", "status", "criado", "publicado")} |
                       {"titulo": (s.get("pbi") or {}).get("titulo", ""), "veredito": (s.get("resultado") or {}).get("veredito")})
        except (OSError, ValueError):
            pass
    return out
