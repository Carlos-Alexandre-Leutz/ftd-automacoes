#!/usr/bin/env bash
# Remove o agente (mantém seus tokens em ~/.config/ftd-qa; apague essa pasta para removê-los também).
systemctl --user disable --now ftd-qa.service 2>/dev/null
rm -f "$HOME/.config/systemd/user/ftd-qa.service"; systemctl --user daemon-reload
rm -rf "${QA_DEST:-$HOME/.local/share/ftd-qa}"; echo "Removido."
