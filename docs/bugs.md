# Bugs (tela `/bugs`)

Documentação do fluxo de correção automática de bugs. **Mantenha este arquivo atualizado a cada mudança em `scripts/bugs.py`, `scripts/bugs.html` ou nas rotas `/api/bug*` do `scripts/dashboard.py`.**

## Visão geral

O painel pega os bugs do Azure DevOps atribuídos a você, cria uma branch a partir da homologação, o Claude tenta corrigir, o sistema valida (testes, teste na tela e revisão) e deixa tudo pronto para você conferir. **O PR só é aberto pelo botão da tela.** Bitbucket (clone espelho `~/reviews/vulcano-bb.git`) ou Azure (ver abaixo); o PR sempre vai para a homologação (`BUG_BASE_BRANCH`, padrão `homolog`).

## Destino do PR: Bitbucket ou Azure

Padrão é o Bitbucket. O botão **Criar branch e resolver (PR no Azure)** (ou `bugs.py run <id> azure`, ou `destino: "azure"` em `/api/bug/run/<id>`) faz o mesmo fluxo no repositório do Azure: espelho `~/reviews/vulcano.git`, teste na tela no clone `UI_TEST_CLONE_AZ` (`~/code/vulcano`, `UI_TEST_URL_AZ`, padrão `http://localhost`) e PR aberto com `azdo.create_pr`, vinculado ao bug. O destino fica em `state.json` (`destino`). Se o bug já tinha PR em outro destino, o registro antigo é guardado em `runs/bug-<id>/state-<destino>.json` e recomeça. O PR antigo não é fechado. Continua valendo: o PR só é aberto pelo botão.

## Fluxo

1. **Início.** Sozinho (job de 1 minuto, `BUG_AUTO=0` desliga) para bug novo, ou pelo botão **Criar branch e tentar resolver** / **Tentar de novo**. Um bug por vez.
2. **Preparo (`run`).** Bug vai para *In Progress* (se estava *New*), cria a tarefa filha com o nome do bug, atualiza a `homolog`, cria a branch `bugfix/<id>-<titulo>` e uma pasta de trabalho em `~/reviews/work/bug-<id>`.
3. **Conserto.** O Claude lê o bug e o código e edita só arquivos da pasta (sem rodar comandos). Se faltar informação, responde `resolvido=false` com o motivo (status *não resolvi*). A conversa aparece no chat do bug e você pode dar comandos durante o trabalho.
4. **Validação (`validar`).**
   - commit na branch;
   - testes do bloco alterado (`select-tests.py` + `run-tests.sh`);
   - **teste na tela**: o Claude opera o Vulcano local, com a branch do bug, via navegador automático (Playwright) e salva prints;
   - revisão do diff (mesma do review de PRs).
5. **Novas tentativas.** Se o teste na tela falhar, os testes quebrarem ou a revisão pedir alterações, o Claude recebe o que foi reprovado e corrige de novo, até `BUG_MAX_TENTATIVAS` (padrão 3).
6. **Resultado.** Status `pronto` (conferir e abrir PR), `revisar` (conferir pontos de atenção), `sem_solucao` ou `erro`. Você é avisado (som + notificação) e lembrado até 3 vezes, de 5 em 5 min (`BUG_REMIND_MINUTES`), se não abrir o bug.
7. **Abrir PR** (botão): envia a branch ao Bitbucket e abre o PR para a homologação. Só então o bug recebe um comentário.
8. **Liberar para QA** (botão, depois do merge): tarefa vai para *Done* (Original Estimate = Remaining Work = horas informadas), bug recebe o Effort, vai para *Waiting QA* com a QA, ganha comentário com @menção e link, e a extensão envia a mensagem no Teams.

## Comentário no bug

**Não há comentário com resultado de testes e revisão.** O único comentário da correção é feito ao abrir o PR:

```
PR aguardando aprovação: <link do PR>

Solução:
<resumo>
- <explicação 1>
- ...
```

(O comentário de @menção da QA, em *Liberar para QA*, continua sendo o aviso de que o bug está pronto para teste.)

## Histórico = a própria tela de Bugs

Não há aba nem seção separada. O bug **continua na lista**, com tudo o que foi feito (resultado, passo a passo, testes, teste na tela com prints, revisão, PR e conversa), mesmo depois de sair da sua lista no Azure (por exemplo, ao ir para a QA). Esses aparecem no fim da lista, com "fora da sua lista · some em DD/MM".

- **Quanto tempo fica:** até o fim da **sprint seguinte** à do trabalho (duas sprints). A sprint é gravada em `state.json` (`sprint`) quando o bug é trabalhado; o dia em que some é o fim dela mais a duração dela (`expira()` em `bugs.py`). Registros sem sprint gravada valem 28 dias.
- **Limpeza:** `limpar_expirados()` roda no job de 1 minuto e apaga `runs/bug-<id>/` e a pasta de trabalho. Nunca apaga bug que está sendo trabalhado.
- Os prints e o resultado mostrados são os da última tentativa (o estado e `ui/` são sobrescritos a cada tentativa; o passo a passo registra todas).

## Arquivos e estado

| Onde | O quê |
|---|---|
| `scripts/bugs.py` | todo o fluxo (CLI: `list`, `run`, `turn`, `validate`, `pr`, `qa`) |
| `scripts/bugs.html` | a tela |
| `scripts/dashboard.py` | rotas `/api/bug/*` e `/api/bugs` |
| `runs/bug-<id>/` | `state.json`, `chat.jsonl`, `task.json`, `settings.json`, `ui/` (prints da última tentativa) |

## Configurações (Configurações do painel ou `.env`)

| Chave | Padrão | Função |
|---|---|---|
| `BUG_BASE_BRANCH` | `homolog` | base da branch e destino do PR |
| `BUG_AUTO` | `1` | começa sozinho com bug novo |
| `BUG_MAX_TENTATIVAS` | `3` | tentativas de correção (1 a 10) |
| `BUG_REMIND_MINUTES` | `5` | intervalo dos lembretes |
| `BUG_QA_NAME` | Thais Lima Neves Vieira | quem recebe o bug na QA |
| `UI_TEST` | `1` | teste na tela dos bugs |
| `UI_TEST_LOGIN` / `UI_TEST_PASSWORD` | – / `123456` | usuário do Vulcano local |
| `UI_TEST_URL` / `UI_TEST_CLONE` | `http://localhost:8080` / `~/code/vulcano-bb` | Vulcano local usado no teste |

## Quando o teste na tela não roda (resultado "inconclusivo")

Sem `UI_TEST_LOGIN`; container `vulcano-bb` desligado; clone do Vulcano com alterações não salvas (não troca de branch). O bug fica em `revisar`, sem confirmação na tela.

## Outros bloqueios

- Branch `bugfix/<id>-…` já existe no Bitbucket: apague ou renomeie antes de tentar de novo.
- Bug com PR aberto não reinicia.
- A tarefa vinculada mostra o estado real no Azure (relido só quando a tela abre, `/api/bugs?atualizar=1`): se você a mover na mão, o painel acompanha sozinho e, ao liberar para QA, não tenta fechá-la de novo.
- A etiqueta do bug acompanha o estado real do PR: *PR aberto* (aguardando merge), *PR mesclado* (aparece o botão Liberar para QA), *PR recusado* e, depois da liberação (ou quando o bug já saiu da sua lista, por ter ido para a QA na mão), *Liberado para QA* sem o botão de liberar (só na tela; o `status` interno continua `pr_aberto`).
- O token do Azure precisa de Work Items (Read & write) para criar tarefa, mover estado e comentar.
