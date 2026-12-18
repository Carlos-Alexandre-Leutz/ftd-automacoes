#!/usr/bin/env bash
# FTD automações QA Copilot: instala o agente neste computador e o deixa iniciar sozinho (Linux).
# Uso: bash instalar.sh      (sem sudo; tudo em ~/.local/share/ftd-qa-copilot)
set -euo pipefail
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${QA_DEST:-$HOME/.local/share/ftd-qa-copilot}"
echo "→ Instalando em $DEST"
command -v python3 >/dev/null || { echo "Precisa do python3 (sudo apt install python3)."; exit 1; }
mkdir -p "$DEST/app"
for f in server.py engine.py azure.py store.py login.js index.html versao.txt package.json; do cp "$AQUI/$f" "$DEST/app/$f"; done

# Node 18+ (usa o do sistema ou baixa um só para o agente)
NODE=""
if command -v node >/dev/null && [ "$(node -v | sed 's/v\([0-9]*\).*/\1/')" -ge 18 ]; then NODE="$(command -v node)"; fi
if [ -z "$NODE" ]; then
  echo "→ Baixando Node 20 (só para o agente)"
  case "$(uname -m)" in x86_64) A=x64;; aarch64|arm64) A=arm64;; *) echo "Arquitetura não suportada"; exit 1;; esac
  V=v20.18.1
  curl -fsSL "https://nodejs.org/dist/$V/node-$V-linux-$A.tar.xz" | tar -xJ -C "$DEST"
  rm -rf "$DEST/node"; mv "$DEST/node-$V-linux-$A" "$DEST/node"; NODE="$DEST/node/bin/node"
fi
export PATH="$(dirname "$NODE"):$PATH"
export PLAYWRIGHT_BROWSERS_PATH="$DEST/browsers"
echo "→ Instalando navegador de teste e Copilot CLI (pode levar alguns minutos)"
( cd "$DEST/app" && npm install --no-audit --no-fund --loglevel=error && ./node_modules/.bin/playwright install chromium )

# Inicia sozinho com o login do usuário
UNIT="$HOME/.config/systemd/user/ftd-qa-copilot.service"
mkdir -p "$(dirname "$UNIT")"
cat > "$UNIT" <<UNIT
[Unit]
Description=FTD automações QA Copilot (agente local)
[Service]
ExecStart=$(command -v python3) $DEST/app/server.py
Environment=QA_NODE=$NODE
Environment=PLAYWRIGHT_BROWSERS_PATH=$DEST/browsers
Environment=PATH=$(dirname "$NODE"):/usr/local/bin:/usr/bin:/bin
Restart=always
RestartSec=3
[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user enable ftd-qa-copilot.service
systemctl --user restart ftd-qa-copilot.service  # reinicia também numa reinstalação, para valer o código novo
loginctl enable-linger "$USER" 2>/dev/null || true
sleep 1
curl -fsS http://127.0.0.1:8791/api/versao >/dev/null && echo "✔ Pronto! Agente rodando. Volte ao site e atualize a página." || { echo "✖ O agente não respondeu: systemctl --user status ftd-qa-copilot"; exit 1; }
