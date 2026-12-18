# Bugs (tela `/bugs`)

Documentação do fluxo de correção de bugs. **Mantenha este arquivo atualizado a cada mudança em `scripts/bugs.py`, `scripts/bugs.html` ou nas rotas `/api/bug*` do `scripts/dashboard.py`.**

## Visão geral

Fluxo **com travas, feito para gastar poucos tokens**. O Claude só corrige lendo o código (não testa na tela nem revisa o diff com o modelo); o teste na tela é **escolha sua** e, quando você pede o Copilot, usa o motor do QA (`qa/engine.py`, o mesmo da aba QA e do Bliss QA: um caso por vez, sessão curta, teto de tokens por caso). O fluxo antigo (que gastava muito) está guardado em `legado/bugs-antigo/` até você apagar.

## Fluxo (cada "PARA" só anda com o seu clique)

1. **Bug novo** atribuído a você: você é avisado (`watch`). Ao iniciar (botão **Colocar em andamento e criar a tarefa**, ou sozinho se `BUG_AUTO=1`) o bug vai para *In Progress* (se estava *New*) e ganha a tarefa filha com o mesmo nome, no seu nome, *In Progress*. **PARA: escolha o repositório.** Não cria branch ainda.
2. **Escolha do repositório** (botões Bitbucket ou Azure; também dá para clicar direto num deles sem o passo anterior, que então prepara junto): cria a branch **`hotfix/<id>-<descrição>`** a partir da homologação (`BUG_BASE_BRANCH`, padrão `homolog`) **do repositório escolhido** (Bitbucket: espelho `~/reviews/vulcano-bb.git`; Azure: `~/reviews/vulcano.git`) numa pasta de trabalho `~/reviews/work/bug-<id>`.
3. **Correção só pelo código:** o Claude (sonnet, esforço baixo) lê o bug e o repositório e edita; não roda comandos nem testa na tela. Sem informação suficiente responde `resolvido=false` (status *não resolvi*). A conversa aparece no chat do bug e você pode dar comandos. Cada rodada tem teto de tokens (`BUG_FIX_TOKENS`, padrão 1 milhão): passou, ela é cortada.
4. **Testes:** uma segunda rodada do Claude (mesma sessão) cria/atualiza só os testes que faltam ou mudaram (PHPUnit em `tests/`; spec de front só se já houver padrão). Faz o **commit local** (nada vai ao Bitbucket/Azure) e roda os testes do bloco alterado (`select-tests.py` + `run-tests.sh`). Se quebrarem, o Claude corrige e roda de novo, até `BUG_MAX_TENTATIVAS`. O front não tem runner de teste aqui: só o build roda junto. **PARA: escolha como testar na tela.**
5. **Teste na tela** (você escolhe), no Vulcano local do repositório escolhido: **Vulcano BB** (`UI_TEST_URL`/`UI_TEST_CLONE`) para Bitbucket e **Vulcano** (`UI_TEST_URL_AZ`/`UI_TEST_CLONE_AZ`, PHP diferente) para Azure. O seu clone fica com a branch do bug (e volta como estava ao criar o PR, ao pedir correção de novo ou ao reabrir o ambiente). Clone com alterações não salvas: não troca de branch, avisa.
   - **Eu mesmo testo:** o ambiente fica pronto e o sistema espera. **PARA:** botões *Passou* / *Não passou* (com o motivo).
   - **QA Copilot:** `bugs.py` chama `qa/engine.py` em processo (`new_run` → monta os casos a partir do bug → aceita os casos sem criar Test Cases no Azure → `rodar`), copia os prints para `runs/bug-<id>/ui/` e mostra veredito, requisitos e prints. Nada é comentado no Azure pelo QA. Aprovado: segue direto; reprovado ou inconclusivo: **PARA** e você decide *Passou* / *Não passou*. O QA abre uma janela do Chrome para o login do Vulcano (manual, a sessão fica guardada). Um teste de tela por vez (`/tmp/ftd-ui.lock`).
   - **Não passou:** o motivo vai para o chat, o Claude corrige de novo, refaz testes e commit e volta ao passo 4.
6. **Criar PR** (botão, só com o teste aprovado): push da branch (sem force), PR para a homologação do repositório escolhido (Bitbucket: `bitbucket.create_pr`; Azure: `azdo.create_pr` vinculado ao bug), comentário no bug (`PR aguardando aprovação: <link>`, `Solução:` e itens) e **tarefa em *On Hold***. O bug continua *In Progress*. Aqui o fluxo termina por enquanto: **não há mais "Liberar para QA"** (Done, Effort, Waiting QA, Teams): o código dele foi retirado.

Status na tela: `preparando`, `aguardando_repo`, `corrigindo`, `testando`, `aguardando_teste`, `testando_tela`, `aguardando_manual`, `aguardando_resultado`, `reprovado`, `teste_ok`, `pr_aberto`, `sem_solucao`, `erro`. Quando o fluxo para esperando você, há aviso (som + notificação) e até 3 lembretes (`BUG_REMIND_MINUTES`) enquanto você não abrir o bug. Bugs do fluxo antigo (`pronto`, `revisar`...) continuam visíveis, só para consulta.

## Início automático

`BUG_AUTO` (padrão **0**): com `1`, o job de 1 minuto prepara sozinho um bug novo (passo 1) **e para** esperando a escolha do repositório; só prepara outro quando nenhum bug está trabalhando ou esperando você. Nada além do passo 1 acontece sem o seu clique.

## Histórico = a própria tela de Bugs

Não há aba nem seção separada. O bug **continua na lista**, com tudo o que foi feito (resultado, passo a passo, testes, teste na tela com prints, revisão, PR e conversa), mesmo depois de sair da sua lista no Azure (por exemplo, ao ir para a QA). Esses aparecem no fim da lista, com "fora da sua lista · some em DD/MM".

- **Quanto tempo fica:** até o fim da **sprint seguinte** à do trabalho (duas sprints). A sprint é gravada em `state.json` (`sprint`) quando o bug é trabalhado; o dia em que some é o fim dela mais a duração dela (`expira()` em `bugs.py`). Registros sem sprint gravada valem 28 dias.
- **Limpeza:** `limpar_expirados()` roda no job de 1 minuto e apaga `runs/bug-<id>/` e a pasta de trabalho. Nunca apaga bug que está sendo trabalhado.
- Os prints e o resultado mostrados são os da última tentativa (o estado e `ui/` são sobrescritos a cada tentativa; o passo a passo registra todas).

## Arquivos e estado

| Onde | O quê |
|---|---|
| `scripts/bugs.py` | todo o fluxo (CLI: `list`, `preparar`, `run <id> <bitbucket|azure>`, `testar <id> <manual|copilot>`, `turn`, `pr`); também fornece `git`, `ui_cfg`, `_wait_front`, `_claude_json` e `UI_SCHEMA` ao `prui.py` (review de PRs) |
| `scripts/bugs.html` | a tela |
| `scripts/dashboard.py` | rotas `/api/bug/(run\|pr\|chat\|testar\|resultado\|stop\|read)/<id>` e `/api/bugs` |
| `qa/engine.py` | motor do teste na tela quando você escolhe o Copilot (dados em `runs/qa/`) |
| `runs/bug-<id>/` | `state.json`, `chat.jsonl`, `task.json`, `ui/` (prints do Copilot) |
| `legado/bugs-antigo/` | o fluxo antigo, guardado até o dono apagar |

## Configurações (Configurações do painel ou `.env`)

| Chave | Padrão | Função |
|---|---|---|
| `BUG_BASE_BRANCH` | `homolog` | base da branch e destino do PR |
| `BUG_AUTO` | `0` | prepara sozinho o bug novo (passo 1) |
| `BUG_MAX_TENTATIVAS` | `3` | tentativas de corrigir quando os testes quebram (1 a 10) |
| `BUG_FIX_TOKENS` | `1000000` | teto de tokens de cada rodada do Claude na correção |
| `BUG_REMIND_MINUTES` | `5` | intervalo dos lembretes |
| `UI_TEST_URL` / `UI_TEST_CLONE` | `http://localhost:8080` / `~/code/vulcano-bb` | Vulcano BB (Bitbucket) |
| `UI_TEST_URL_AZ` / `UI_TEST_CLONE_AZ` | `http://localhost` / `~/code/vulcano` | Vulcano (Azure) |
| `QA_MODEL` / `QA_EFFORT` | `sonnet` / `low` | modelo do QA Copilot |

## Quando o teste na tela não roda

Vulcano local desligado ou clone com alterações não salvas: o bug volta para "escolha como testar" com o motivo no passo a passo. QA sem configurar (token do Azure, Claude Code logado, Playwright): idem, com o que falta.

## Outros bloqueios

- Branch `hotfix/<id>-…` já existe no repositório escolhido: apague ou renomeie antes de tentar de novo.
- Bug com PR aberto não reinicia.

