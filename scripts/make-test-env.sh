#!/usr/bin/env bash
# Gera o .env usado nos testes a partir do .env de desenvolvimento do Vulcano,
# apontando o banco para a cópia descartável e anulando integrações externas (Slack, S3, Sentry, Microsoft),
# para que nenhum teste fale com serviços reais. Saída: ~/.config/ftd-automacoes/vulcano-test.env
set -euo pipefail
SRC="${VULCANO_DEV_ENV:-$HOME/code/vulcano/.env}"
DST="$HOME/.config/ftd-automacoes/vulcano-test.env"
python3 -I - "$SRC" "$DST" <<'PY'
import os, sys
src, dst = sys.argv[1:]
over = {"APP_ENV": "testing", "APP_DEBUG": "true", "LOG_CHANNEL": "single",
        "DB_PORT": "3306", "DB_PORT_TEST": "3306", "DB_USERNAME": "root", "DB_USERNAME_TEST": "root",
        "LOG_SLACK_WEBHOOK_URL": "", "INCOMING_WEBHOOK_URL": "", "SENTRY_DNS": "",
        "S3_ACCESS_KEY": "", "S3_SECRET_KEY": "", "ICONR_S3_KEY": "", "ICONR_S3_SECRET": "",
        "NTN_SERVICE_IN_MICROSOFT_CLIENT_SECRET": "", "MAIL_PASSWORD": "", "MAIL_USERNAME": ""}
seen, out = set(), []
for line in open(src, encoding="utf-8"):
    k = line.split("=", 1)[0].strip()
    if "=" in line and not line.lstrip().startswith("#") and k in over:
        out.append(f"{k}={over[k]}\n"); seen.add(k)
    else:
        out.append(line)
out += [f"{k}={v}\n" for k, v in over.items() if k not in seen]
os.makedirs(os.path.dirname(dst), exist_ok=True)
open(dst, "w", encoding="utf-8").writelines(out)
os.chmod(dst, 0o600)
PY
echo "$DST"
