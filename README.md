# FTD automações

Review automático de PRs do Vulcano (Azure DevOps).

Fase 1: listar PRs pendentes, ler o PBI, rodar testes isolados, gerar veredito (modo sombra).
Fase 2: correção automática de bugs atribuídos.

- `scripts/setup-mirror.sh` clone bare dedicado (não usa seus clones de trabalho)
- `scripts/run-tests.sh <pr> <branch>` testes em container descartável
- Token do Azure: `~/.config/ftd-automacoes/.env` (fora do repo)
