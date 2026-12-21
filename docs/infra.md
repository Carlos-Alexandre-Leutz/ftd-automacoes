# Infraestrutura: serviços, job, runs, espelhos e Docker

## Serviços (systemd de usuário, `scripts/install-services.sh`)

| Unidade | Roda | Obs. |
|---|---|---|
| `ftd-dashboard.service` | `python3 -I scripts/dashboard.py` (porta 8765, `DASHBOARD_PORT`) | `Restart=on-failure` |
| `ftd-teams.service` | `scripts/teams_listener.py` | `Restart=always` |
| `ftd-tick.timer` → `ftd-tick.service` | `scripts/tick.py` a cada **1 min** (2 min após ligar) | oneshot |
| `ftd-horometro.timer` | `horometro.py auto` ao ligar o PC | ver [horometro.md](horometro.md) |

`--remove` desliga e apaga tudo. Scripts rodam com `python3 -I` (isolado). Comandos úteis no README.

## Job de 1 minuto (`tick.py`) — ordem

1. Lembrete de PR (antes do lock). 2. Aviso de reunião. 3. Bugs: `watch`, `lembretes`, `auto_start`. 4. Se `REVIEW_PRS` desligado: só `heartbeat` e fim. 5. Respeita `PR_CHECK_MINUTES` (`runs/last-scan.json`). 6. Lock `runs/tick.lock` (`--only` espera a vez; ciclo normal desiste). 7. Lista PRs pendentes e processa os novos. Cada bloco de avisos está em `try/except`: **um recurso fora do ar não derruba os outros**. Uma thread do `tick.py` grava o `heartbeat` a cada 60 s enquanto o processo vive, para um teste longo (teste na tela, Docker) não aparecer como "Parado" no painel (que marca parado após `HEARTBEAT_STALE_SECONDS`=600 s sem sinal).

## Pasta `runs/` (local, no `.gitignore`)

`events.jsonl`, `heartbeat.json`, `seen.json`, `notify.json`, `read.json`, `reunioes.json`, `horometro.json`, `teams.json`, `teams-outbox.json`, `notif-raw.jsonl`, `last-scan.json`, `baseline.json` (falhas conhecidas da suíte), `pr-<id>/` (veredito, logs, prints), `bug-<id>/` ([bugs.md](bugs.md)), `meetings/` ([teams-ia.md](teams-ia.md)). Nada disso vai ao git nem a terceiros.

## Clones espelho e pastas de trabalho

- `~/reviews/vulcano.git` (Azure, `scripts/setup-mirror.sh`, usa `VULCANO_LOCAL_CLONE`) e `~/reviews/vulcano-bb.git` (Bitbucket, `setup-mirror-bb.sh`).
- Pastas descartáveis em `~/reviews/work/` (worktrees de PR e `bug-<id>`).
- Clones locais usados para clicar: `~/code/vulcano` e `~/code/vulcano-bb` (**nunca trocar a branch se houver alterações não salvas**; devolver à branch anterior).

## Docker de teste

`run-tests.sh`: container descartável a partir do `Dockerfile-dev` do próprio PR (imagem `vulcano-review:<hash>`, só reconstrói se mudar), banco = **cópia** do volume `ftd-db-base` (criado por `snapshot-db.sh`, que só **lê** a origem), `.env` de teste sem segredos (`make-test-env.sh`), migrations aplicadas na cópia, phpunit com filtro das classes escolhidas. Um review por vez (`/tmp/ftd-review.lock`). Limpa container, volume e worktree ao sair. `LOCAL_REF` testa uma branch local (usado pelos bugs).

## Teste de tela (playwright)

`uitest/` (`package.json` com `@playwright/mcp`; `node_modules` **não vai ao git**). Teste de PR: `prui.py` sobe `uitest/uidrive.js serve` (Node 2x + `playwright-core`; Chrome headless, viewport 1366x800, logado uma vez, escuta só em 127.0.0.1 com token, fecha sozinho em 20 min) e o Claude o usa por comandos curtos. O `bugs.py` e a aba QA continuam com o playwright-mcp. Um teste de tela por vez (`/tmp/ftd-ui.lock`).

## Requisitos

Linux com GNOME e systemd, Python 3.10+, `notify-send`, `pw-play`, `busctl`, Chrome; para review: Docker e Claude Code logado (`claude`, `/login`).

## Modelo do Claude

Todas as chamadas `claude -p` (revisão de PR, bugs, chat, assist) usam `--model sonnet --effort low` para não gastar o limite de 5h. Só a revisão de PR é configurável (`REVIEW_MODEL`/`REVIEW_EFFORT`).

Cada chamada do Claude grava tokens e custo em `runs/claude-uso.jsonl` (`review.registrar_uso`), para medir quanto um PR gasta.
