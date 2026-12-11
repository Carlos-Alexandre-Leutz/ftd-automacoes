#!/usr/bin/env bash
# Instala os serviços do FTD automações para ligarem sozinhos quando você entra no computador (systemd de usuário).
#   scripts/install-services.sh            instala e liga
#   scripts/install-services.sh --remove   desliga e apaga
# Variáveis para teste: UNIT_DIR=<pasta> NO_SYSTEMCTL=1
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$(command -v python3)"
DIR="${UNIT_DIR:-$HOME/.config/systemd/user}"
UNITS=(ftd-dashboard.service ftd-teams.service ftd-tick.timer ftd-horometro.timer)
ctl() { [ -n "${NO_SYSTEMCTL:-}" ] || systemctl --user "$@"; }

if [ "${1:-}" = "--remove" ]; then
  for u in "${UNITS[@]}"; do ctl disable --now "$u" 2>/dev/null || true; done
  rm -f "$DIR"/ftd-{dashboard,teams,tick,horometro}.{service,timer}
  ctl daemon-reload
  echo "serviços removidos"; exit 0
fi

mkdir -p "$DIR"
cat > "$DIR/ftd-dashboard.service" <<UNIT
[Unit]
Description=FTD automações - painel local (http://127.0.0.1:8765)

[Service]
ExecStart=$PY -I "$ROOT/scripts/dashboard.py"
Restart=on-failure

[Install]
WantedBy=default.target
UNIT
cat > "$DIR/ftd-teams.service" <<UNIT
[Unit]
Description=FTD automações - escuta notificações do Teams e lembra em 5 min

[Service]
ExecStart=$PY -I "$ROOT/scripts/teams_listener.py"
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
UNIT
cat > "$DIR/ftd-tick.service" <<UNIT
[Unit]
Description=FTD automações - verificação a cada minuto (avisos de reunião e, se ligado, review de PRs)

[Service]
Type=oneshot
ExecStart=$PY -I "$ROOT/scripts/tick.py"
UNIT
cat > "$DIR/ftd-tick.timer" <<UNIT
[Unit]
Description=FTD automações - verificação a cada 1 minuto

[Timer]
OnBootSec=2min
OnUnitActiveSec=1min

[Install]
WantedBy=timers.target
UNIT
cat > "$DIR/ftd-horometro.service" <<UNIT
[Unit]
Description=FTD automações - atualizar o Horômetro (tarefas e reuniões do dia útil anterior)

[Service]
Type=oneshot
ExecStart=$PY -I "$ROOT/scripts/horometro.py" auto
UNIT
cat > "$DIR/ftd-horometro.timer" <<UNIT
[Unit]
Description=FTD automações - Horômetro ao ligar o PC (e a cada 30 min até enviar)

[Timer]
OnBootSec=3min
OnUnitActiveSec=30min

[Install]
WantedBy=timers.target
UNIT

ctl daemon-reload
for u in "${UNITS[@]}"; do ctl enable --now "$u"; done
echo "ok: painel em http://127.0.0.1:8765 (abra e vá em Configurações)"
