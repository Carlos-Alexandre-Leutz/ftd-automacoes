#!/usr/bin/env bash
# Instala a skill entrega-pbi na pasta pessoal do Claude (funciona em qualquer pasta). Rode de novo após mudar o SKILL.md.
set -e
AQUI="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p ~/.claude/skills/entrega-pbi
cp "$AQUI/docs/skills/entrega-pbi/SKILL.md" ~/.claude/skills/entrega-pbi/SKILL.md
echo "skill entrega-pbi instalada em ~/.claude/skills/entrega-pbi"
