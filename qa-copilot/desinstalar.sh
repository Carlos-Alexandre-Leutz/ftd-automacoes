#!/usr/bin/env bash
# Remove o agente (mantém seus tokens em ~/.config/ftd-qa-copilot; apague essa pasta para removê-los também).
systemctl --user disable --now ftd-qa-copilot.service 2>/dev/null
rm -f "$HOME/.config/systemd/user/ftd-qa-copilot.service"; systemctl --user daemon-reload
rm -rf "${QA_DEST:-$HOME/.local/share/ftd-qa-copilot}"; echo "Removido."
