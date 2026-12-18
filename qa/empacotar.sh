#!/usr/bin/env bash
# Gera, em <pasta-de-saida>, o que o site entrega: instalar-ftd-qa.sh (Linux), instalar-ftd-qa.cmd (Windows) e ftd-qa-app.zip (arquivos do agente).
# Uso: bash empacotar.sh <pasta-de-saida>
set -euo pipefail
AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; OUT="${1:-.}"; mkdir -p "$OUT"
T="$(mktemp -d)"; mkdir "$T/ftd-qa"
cp "$AQUI"/{server.py,api.py,engine.py,azure.py,store.py,login.js,abrir.js,replay.js,ficha.py,dicas.md,index.html,versao.txt,package.json,instalar.sh,desinstalar.sh,instalar.ps1,desinstalar.ps1} "$T/ftd-qa/"
cp "$AQUI/versao.txt" "$OUT/versao.txt"
python3 - "$T" "$OUT" <<'PY'
import sys, zipfile, os
t, out = sys.argv[1:]
with zipfile.ZipFile(os.path.join(out, "ftd-qa-app.zip"), "w", zipfile.ZIP_DEFLATED) as z:
    for f in sorted(os.listdir(os.path.join(t, "ftd-qa"))):
        z.write(os.path.join(t, "ftd-qa", f), "ftd-qa/" + f)
PY
# Windows: .cmd que roda o PowerShell embutido (sem política de execução, sem administrador)
{ printf '@echo off\r\ntitle FTD automacoes QA - instalador\r\npowershell -NoProfile -ExecutionPolicy Bypass -Command "iex ((Get-Content -LiteralPath \x27%%~f0\x27 -Raw -Encoding UTF8) -split (\x27#PS\x27+\x271#\x27))[1]"\r\npause\r\nexit /b\r\n#PS1#\r\n'; cat "$AQUI/instalar.ps1"; } > "$OUT/instalar-ftd-qa.cmd"
# Linux: arquivo único que se extrai e instala
tar -czf "$T/p.tgz" -C "$T" ftd-qa
cat > "$OUT/instalar-ftd-qa.sh" <<'STUB'
#!/usr/bin/env bash
set -e
D="$(mktemp -d)"; trap 'rm -rf "$D"' EXIT
sed '1,/^__PAYLOAD__$/d' "$0" | tar -xz -C "$D"
bash "$D/ftd-qa/instalar.sh"
exit 0
__PAYLOAD__
STUB
cat "$T/p.tgz" >> "$OUT/instalar-ftd-qa.sh"; chmod +x "$OUT/instalar-ftd-qa.sh"; rm -rf "$T"
