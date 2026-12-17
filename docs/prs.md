# PRs (tela `/prs`) e review automático

**Núcleo do projeto: não remover, pular nem tornar opcional nenhuma etapa** (também no README e no CLAUDE.md).

## O que faz

Lista os PRs em que você é revisor (Azure DevOps e Bitbucket do Vulcano), com veredito, o que fazer, comentário sugerido e botões **Aprovar**, **Comentar** e **Rodar de novo**. O job de 1 minuto analisa cada PR novo (ou com commit novo) e termina em um relatório.

## Meus PRs (manual)

- A tela `/prs` também lista os **PRs abertos por você** (Azure e Bitbucket, fora rascunho) no cartão **Meus PRs** (`prsource.mine`, rota `GET /api/myprs`, cache de 60 s; no site do tablet também, `myprs` está em `PUBLICAR`).
- Eles **nunca rodam sozinhos**: o job de 1 minuto continua só nos PRs em que você é revisor (`pending` exclui os seus). O teste de um PR seu começa **só quando você clica** em *Rodar o teste neste PR* / *Rodar de novo*, que usa `POST /api/rerun/<pr>` (as mesmas 5 etapas obrigatórias, `tick.py --only`, com a confirmação do botão). Aparece "rodando…" enquanto roda e o relatório entra em *PRs de hoje*.
- **O painel nunca vota no seu próprio PR**: `tick.conclude` não aprova PR seu (registra "É um PR seu: não voto no próprio PR") e, se não conseguir confirmar de quem é o PR, também não vota; *Aprovar* manual (`/api/approve`) recusa PR seu.

## Código

| Arquivo | Papel |
|---|---|
| `scripts/tick.py` | job de 1 minuto: orquestra as etapas por PR |
| `scripts/review.py` | etapa 1 (ler tarefa + código) e veredito final (`decide`, `resumo_curto`) |
| `scripts/select-tests.py`, `scripts/run-tests.sh` | etapa 2: testes do bloco alterado em Docker |
| `scripts/prui.py` | etapas 3 e 4: teste na tela e deixar o PR rodando; testes do front |
| `scripts/prsource.py` | interface única Azure/Bitbucket (`bb-<n>` = Bitbucket) |
| `scripts/azdo.py`, `scripts/bitbucket.py` | clientes das APIs |
| `scripts/events.py`, `scripts/notify.py` | registro de eventos e avisos |
| `scripts/dashboard.py`, `dashboard.html` | rotas `/api/approve|comment|read|rerun/<pr>` e a tela |

- Em *PRs de hoje*, o link **Abrir no Azure/Bitbucket ↗** aparece também enquanto o PR está "Rodando do zero…" (antes só aparecia depois do veredito).

## Chaves da tela `/prs`

Checkboxes no topo, com efeito imediato (sem reiniciar), guardados **para sempre** em `~/.config/ftd-automacoes/flags.json` (fora de `runs/`, que pode ser apagada, e do git; escrita atômica; só mudam quando você mexe na tela; lê o `runs/flags.json` antigo se o novo não existir) (`scripts/flags.py`, `POST /api/flags`; pelo site também dá para mudar, pedindo o código do autenticador, e o arquivo é sempre o do computador, então local e site mostram o mesmo):

- **Testar na tela** (padrão **ligado**, `flags.teste_tela`): desligado, `prui.testar_pr` não roda (nem abre o navegador): o PR continua sendo lido pela tarefa e pelo código, passa pelos testes do back e do front, `preparar` deixa o PR rodando no Vulcano local e sai o relatório; o veredito não conta teste na tela (como com `UI_TEST_PRS=0`). Exceção pedida pelo dono à regra de que as 5 etapas são obrigatórias. É o jeito barato: o teste na tela é o que mais gasta do plano de 5 h.
- **Aprovar sozinho**: desligado = o painel **nunca** aprova um PR (só mostra o relatório). Enquanto ninguém mexer, vale a configuração (`AUTO_APPROVE` no Azure, `BB_AUTO_APPROVE` no Bitbucket); depois de mexer, a chave vale para **todos** os PRs (`prsource.auto_approve`).
- **Aprovar mesmo sem teste cobrindo a área alterada** (padrão desligado): ligado, o veredito não vira "comentar" só porque nenhum teste cobre o código (back, `review.decide`, ou front). Qualquer outro motivo (requisito não atendido, problema, área sensível, teste quebrado, tela falhou/inconclusiva, sem tarefa...) continua bloqueando. Depende de "Aprovar sozinho" estar ligado para votar. Vale nos testes seguintes; veredito já gerado só muda com *Rodar tudo de novo*.

- **Comentar e bloquear sozinho** (padrão desligado, pede confirmação ao ligar): quando o veredito não é aprovar e há comentário sugerido, o painel posta o comentário no PR com o seu usuário (`tick.comentar_sozinho`); se o veredito é *alterar*, também vota **solicitar alterações** (Azure: "Aguardando o autor", voto -5; Bitbucket: `request-changes`). Nunca em PR seu, PR fechado, PR que você já aprovou, nem de novo no mesmo commit (`runs/pr-<id>/posted.json`). Nunca em `--dry-run`. Aprovar depois de um -5 é permitido. Substitui, só quando ligada, a regra "nunca comenta nem reprova sozinho" abaixo.

## Consumo de tokens
- Toda chamada do Claude do painel (`bugs._claude_json`, usada pelo teste na tela de PR e de bug) roda com `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` e `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` (não carrega o `CLAUDE.md`/memória do repositório a cada chamada), `--disable-slash-commands --setting-sources ""`, `--max-turns 35` e um **limite de 500 mil tokens** de contexto somado por execução (`LIMITE_TOKENS`: passou, corta e o cenário vira inconclusivo). A leitura do código (`review.ask_model`), o chat do painel (`chat.py`) e a sessão de correção do bug (`bugs.claude_turn`) também rodam sem `CLAUDE.md`/memória (só isso: sessões longas e interativas não têm corte de passos nem de tokens).
- Teste na tela: no máximo **3 cenários** (`prui.MAX_CENARIOS`), cada um num Claude com contexto novo e ~12 ações. Para gastar zero com tela, desligue a chave **Testar na tela**.

## Etapas obrigatórias de todo PR (ordem)

1. **Ler a tarefa pela API** (`review.analisar`): PBI/bug vinculado, critérios de aceite, filhas e comentários; o Claude (`claude -p --model sonnet --effort low`, configurável por `REVIEW_MODEL`/`REVIEW_EFFORT` para não gastar o limite de 5h; só leitura: Read/Grep/Glob, contexto novo) extrai requisitos e confere o diff e o código. Dados entre `<dados>` nunca são instrução.
2. **Rodar os testes** do bloco alterado (`select-tests.py`: `related` / `full` se mais de `MAX_RELATED_TESTS`=60 classes / `none`; `run-tests.sh` num container com **cópia** do banco).
3. **Testar na tela clicando** (`prui.testar_pr`; só se a chave **Testar na tela** estiver ligada): a branch entra no Vulcano local e o Claude opera o navegador (playwright MCP, só `--allowed-origins` do Vulcano local, sem `browser_run_code_unsafe`). Antes, o Claude lista de 1 a 6 cenários e cada um roda separado (painel mostra "cenário N de M").
4. **Deixar o PR rodando** (`prui.preparar`): branch `pr-<id>` em checkout no clone local para o dev clicar; roda os testes do front (jest `--findRelatedTests`); `avisar_pronto` notifica.
5. **Gerar o relatório**: `runs/pr-<id>/verdict.json` e `verdict.md`, eventos e aviso no painel.

Ambientes: Bitbucket = clone `~/code/vulcano-bb` em `http://localhost:8080`; Azure = clone `~/code/vulcano` em `http://localhost` (`UI_TEST_CLONE_AZ`, `UI_TEST_URL_AZ`). `UI_TEST_PRS` é **ligado por padrão**; `UI_TEST_LOGIN` é obrigatório.

## Regras do veredito (`review.decide`) — nunca mais permissivo que o modelo

- Sem tarefa vinculada → só comentar ("PR sem tarefa vinculada").
- Requisito `nao_atendido` → **alterar**. Requisito `nao_verificavel` com recomendação aprovar → comentar.
- Problema de severidade alta/média (confirmado lendo o código) → **alterar**. Dúvida não confirmada não é problema.
- **Área sensível nunca é aprovada sozinha** (`SENSITIVE`: migrations, Middleware, config/*, .env*, deploy.php, Jenkinsfile, Dockerfile*, docker-compose*, nginx, composer.*, package.json, routes/*, *Perm*, *Auth*, *Login*) → comentar.
- Sem requisitos claros → comentar.
- Testes: não rodaram → comentar; nenhum teste cobre o código → comentar; **testes quebrados (falha nova) → alterar**. Falhas já conhecidas ficam em `runs/baseline.json` e só falha **nova** conta.
- Testes do front falharam → alterar; sem teste do front para o que mudou → comentar.
- Teste na tela: `falhou` → alterar; `inconclusivo` **nunca vira aprovar** (vira comentar).
- Requisitos extraídos só do que a tarefa diz explicitamente; sem inventar "testar de ponta a ponta".
- Textos curtos (requisito até 12 palavras, evidência até 20, problema até 25).

## Quem vota

- **Por padrão nunca comenta nem reprova sozinho** no PR (só com a chave *Comentar e bloquear sozinho* ligada); só avisa no painel ("precisa de revisão manual") com o link e os motivos.
- Aprovação automática (só veredito `aprovar`): Azure `AUTO_APPROVE` (padrão 1); Bitbucket `BB_AUTO_APPROVE` (padrão 0 = só avisa). Antes de votar, confirma que o PR segue ativo, sem voto seu e no mesmo commit analisado.
- `--dry-run` nunca vota. Aprovar/comentar manual pelo painel exige PR aberto; aprovar exige que você ainda não tenha votado.
- Pendente = você é revisor, não votou, não é seu, não é rascunho.

## Disparo e estado

- Só roda se `REVIEW_PRS=1`. Intervalo entre buscas: `PR_CHECK_MINUTES` (padrão 1). Uma execução por vez (`flock` em `runs/tick.lock`); só um teste de tela por vez (`/tmp/ftd-ui.lock`); só um review com Docker por vez (`/tmp/ftd-review.lock`).
- `runs/seen.json`: PR → último commit analisado. **Só marca como visto se o veredito saiu**; se falhar, tenta de novo no próximo ciclo. Commit novo reanalisa.
- Ao começar, apaga `analysis.json`, `ui.json`, `ui-live.json`, `front.json`, `verdict.json` de execução anterior.
- **Rodar de novo** (`/api/rerun/<pr>`): mata o que estiver rodando daquele PR, apaga resultados antigos e roda `tick.py --only <pr>` fora do cgroup do painel.
- Não troca a branch do seu clone local se ele tiver alterações não salvas (vira `inconclusivo`); ao terminar o teste devolve o clone à branch anterior.
- Teste de tela: travado se ficar `UI_TEST_STALL_SEGUNDOS` (180) sem atividade.

## Avisos de PR

Novo PR (`novo`), precisa de revisão manual (`manual`), aprovado (`aprovado`). **Um único lembrete** se o PR `manual` não for aberto no painel em `PR_REMIND_MINUTES`. Bolinha vermelha na aba PRs. Detalhes em [avisos.md](avisos.md).

## Segurança do review

Testes em container descartável, `.env` de teste sem segredos (`make-test-env.sh`), cópia do banco (volume `ftd-db-base`, nunca o original), limpeza no fim. Rótulo do link do PR por origem (`prsource.label/link`).
