# Segurança e privacidade

## Regras do painel (`dashboard.py`)

- Escuta **só em `127.0.0.1`**.
- Aba **QA** (`/qa`, `/api/qa/*`, `scripts/qa_painel.py`): os POST `/api/qa/*` passam pela mesma checagem (Host, Origin e `X-Token`); os GET só leem. Usa o `AZDO_PAT` do `.env` (nunca volta para a tela nem vai ao LLM); o login no ambiente é manual, numa janela do navegador, e nenhuma senha passa pelo QA; no painel o QA não aceita trocar credenciais pela tela.
- Todo POST exige: rota conhecida, `Host` = `127.0.0.1:<porta>` ou `localhost:<porta>`, `Origin` do próprio painel (ou ausente) e `X-Token` igual ao token aleatório gerado **a cada início** (entregue por `GET /api/badges`).
- `Origin: chrome-extension://…` só é aceito em `/api/teams/signal`, `/api/assist`, `/api/meeting/chunk`, `/api/outbox/claim`, `/api/outbox/done`. Nova rota para a extensão = adicionar à lista **e** documentar.
- Corpo de POST limitado (20 000 bytes nos comentários/tarefas); comentários de PR cortados em 4000.
- Ids em caminhos validados por regex (PR `(bb-)?\d+`, bug `\d+`, prints `[\w.-]+\.(png|jpe?g)`, reunião `[A-Za-z0-9_-]{1,60}`).

## Segredos

- Em `~/.config/ftd-automacoes/` com permissão 600; nunca no repositório (`runs/`, `.env`, `*.log` e `uitest/node_modules` no `.gitignore`). A tela só mostra "configurado".
- Link `.ics`, PAT do Azure, token do Bitbucket e conexão do Horômetro são segredos.
- Nunca colocar credenciais em exemplos, logs ou commits. O `.env` de teste dos containers não leva segredos.

## O que sai do computador

Só o que o usuário manda ao Azure DevOps, ao Bitbucket e ao Horômetro; chamadas ao Claude Code local (código/diff/tarefas nos reviews e correções; conversas só quando o usuário clica em IA no Teams). A extensão envia ao painel apenas contagem de não lidas, foco e título da aba.

## Regras de autonomia

- O review **nunca comenta nem reprova sozinho**; só aprova se tudo passar e fora de áreas sensíveis (ver [prs.md](prs.md)).
- Bugs: o PR só abre pelo botão. IA no Teams **nunca envia** mensagem.
- O Claude dos reviews/bugs não roda comandos livres: ferramentas limitadas por execução (`--tools`, `--allowedTools`), dados dentro de `<dados>` tratados como dado, nunca instrução.
- Testes e banco sempre em cópia descartável.

Se `PAINEL_NUVEM=1`, também vai ao Firestore do Horômetro um resumo (títulos, estados, links, veredito, chat dos bugs, reuniões do dia, contagem do Teams) e o painel executa pedidos do site (lista fixa de rotas); nunca vão código, diff, logs, conversas ou segredos. Detalhes e regras em [painel-web.md](painel-web.md).

Ações do site que mexem em algo exigem código de app autenticador (TOTP) conferido no computador; o chat é só leitura e não lê segredos. Detalhes em [chat.md](chat.md).
