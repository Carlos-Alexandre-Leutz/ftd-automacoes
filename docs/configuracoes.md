# Configurações (tela `/configuracoes`)

## O que faz

Preenche e testa tudo, sem editar arquivos. Cada cartão tem **Salvar** e **Testar**. Código: `scripts/config.py` (`FIELDS`, `public`, `save`, `test`, `links`), `scripts/configuracoes.html`, `scripts/azdo.py` (`load_env`, `reload`, `minutes`).

## Regras

- Arquivo real: `~/.config/ftd-automacoes/.env`, permissão **600**, fora do git. **Segredos nunca voltam para a tela** (só "configurado"); segredo vazio ao salvar = mantém o atual.
- Valores entre aspas (`_q`), para os scripts de shell também lerem (`source`). Quebras de linha removidas. Só chaves de `FIELDS` são aceitas.
- Vale **sem reiniciar** (`azdo.reload()`); intervalos são relidos do arquivo a cada uso.
- **Adicionar chave nova** = incluir em `FIELDS` (seção, rótulo, segredo?), em `DEFAULTS` se tiver padrão, no `test()` da seção e documentar aqui e na parte que usa.
- Seção **Teams**: botão **Baixar extensão do Chrome** (`GET /extensao-chrome.zip`, zip da pasta `extensao-chrome/` gerado na hora) e o passo a passo de instalação (extrair, `chrome://extensions`, Modo do desenvolvedor, Carregar sem compactação, Testar).
- Botão **↻ Reiniciar painel** no menu (`nav.js`, rota `/api/painel/reiniciar`): confirma, o painel reinicia 4 s depois e a tela recarrega sozinha.
- Menu de links (`links()`): Horômetro, Board da sprint, PRs no Azure, Teams, Outlook e-mail, Outlook calendário.

## Chaves por seção

| Seção | Chaves |
|---|---|
| azure | `AZDO_ORG`, `AZDO_PROJECT`, `AZDO_REPO`, `AZDO_WORK_PROJECT`, `AZDO_TEAM`, `AZDO_PAT` (segredo). PAT: Code, Pull Request Threads e Work Items, Read & write |
| bitbucket | `BB_WORKSPACE` (padrão ftd-desenvolvimento), `BB_REPO` (vulcano), `BB_EMAIL`, `BB_TOKEN` (segredo), `BB_AUTO_APPROVE` |
| avisos | `PR_CHECK_MINUTES` 1, `MEETING_ALERT_MINUTES` 5, `BUG_REMIND_MINUTES` 5, `TEAMS_REMIND_MINUTES` 5, `PR_REMIND_MINUTES` 5 |
| qa | `QA_MODEL` (padrão sonnet) e `QA_EFFORT` (padrão low): modelo e esforço do Claude na aba QA do painel; `QA_ENV_URL`: link do ambiente do QA, cadastrado uma vez (login e senha não existem mais: o login é sempre manual) para a aba QA ([qa.md](qa.md)) |
| revisao | `REVIEW_PRS` (padrão desligado), `AUTO_APPROVE` (padrão 1), `BUG_AUTO` (1), `BUG_BASE_BRANCH` (homolog), `BUG_MAX_TENTATIVAS` (3), `BUG_QA_NAME`, `UI_TEST` (1), `UI_TEST_PRS` (1), `UI_TEST_LOGIN`, `UI_TEST_PASSWORD` (123456), `UI_TEST_URL` (http://localhost:8080), `UI_TEST_CLONE` (~/code/vulcano-bb), `UI_TEST_CLONE_AZ` (~/code/vulcano), `UI_TEST_URL_AZ` (http://localhost) |
| outlook | `AGENDA_ICS_URL` (segredo) |
| horometro | `HOROMETRO_URL` + conexão colada (não é chave do `.env`) |
| teams | `TEAMS_URL`, `TEAMS_SOUND`, `TEAMS_AI` (1), `TEAMS_MY_NAME`, `MEETING_SUMMARY_MINUTES` (10), `TEAMS_MATCH` |

`AUTO_APPROVE`/`BB_AUTO_APPROVE` são sobrepostos pela chave **Aprovar sozinho** da tela `/prs` depois que ela é mexida ([prs.md](prs.md)).

Chaves só no `.env` (sem campo na tela): `BASE_DB_PASSWORD`, `SNAPSHOT_SOURCE_DB`, `TEST_DB_*` (snapshot do banco de testes), `REVIEW_MIRROR`, `REVIEW_MIRROR_BB`, `UI_TEST_STALL_SEGUNDOS`, `MAX_RELATED_TESTS`.

## Testes (botão Testar)

azure (conexão, leitura de PRs, escrita em tarefas), bitbucket, revisao (review ligado?, aprova sozinho?, Docker, clones espelho, volume `ftd-db-base`, Claude Code instalado), avisos (valor ≥ 1), outlook (lê o calendário), horometro (só confere a conexão: **não envia teste**, para não criar texto pendente), teams (extensão ativa há menos de 120 s, notificações recebidas).

`PAINEL_NUVEM` (seção Horômetro): `1` liga o painel na web (resumo para o site e pedidos vindos dele) ([painel-web.md](painel-web.md)); vazio = desligada.
