# FTD automações

Painel local que concentra o dia de trabalho de quem desenvolve no Azure DevOps: **PRs, tarefas da sprint, reuniões, mensagens do Teams e o Horômetro**, com avisos na tela e em som. Roda no seu computador (Linux com GNOME), sobe sozinho ao ligar e **não envia nada para servidores de terceiros** (exceto o [painel na web](docs/painel-web.md), opcional e desligado por padrão): o painel só escuta em `127.0.0.1`.

## O que faz

| Tela | O que mostra / faz |
|---|---|
| **Home** | Resumo de tudo: PRs, tarefas em andamento, reuniões que ainda faltam hoje, mensagens do Teams e os últimos dias do Horômetro. |
| **PRs** | PRs em que você é revisor, com veredito, o que fazer, comentário sugerido e botões *Aprovar* e *Comentar*. O cartão **Meus PRs** lista os PRs abertos por você, com um botão para rodar o teste neles **só quando você quiser** (não rodam sozinhos e o painel nunca vota no seu PR). (O review automático com testes é opcional e específico do Vulcano, veja abaixo.) |
| **Minhas tarefas** | Quadro da sprint atual (To Do, Em progresso, On Hold, Done), agrupado por PBI. Arraste para mover, lance horas, leia a descrição completa. Tudo é gravado no Azure Boards. |
| **Resumo do dia** (topo da Home) | "O que fazer hoje" (bugs urgentes primeiro, tarefa em andamento, PRs, mensagens do Teams, preparação para cada reunião que falta) e "o que fiz ontem" (fechei, continuei, iniciei, PRs e reuniões) com o botão *Copiar para a daily*. Montado sozinho assim que o painel sobe. |
| **Bugs** | Bugs atribuídos a você: cria a branch a partir da homologação (`homolog`), tenta corrigir com o Claude, roda os testes, testa na tela, revisa o resultado e mantém tudo (prints incluídos) na própria tela até o fim da sprint seguinte; ao abrir o PR, comenta no bug só o link do PR e a solução. Fluxo completo em [`docs/bugs.md`](docs/bugs.md). Cria a tarefa vinculada, abre o PR (Bitbucket → homolog) pelo botão e, depois do merge, **Liberar para QA** (tarefa Done, bug para a QA em *Waiting QA*, comentário com @menção e mensagem no Teams enviada pela extensão). Começa sozinho com bug novo (`BUG_AUTO=0` desliga). |
| **QA** | Testa um item (PBI ou Bug) no ambiente de QA: o Claude Code propõe os casos de teste, você revisa, ele testa na tela com prints e passo a passo, abre cards de bug no Azure e gera o comentário para a PBI. Também pelo tablet (site). Veja o passo 7 abaixo e `docs/qa.md`. |
| **Reuniões de hoje** | Agenda do Outlook (link `.ics`), com botão *Entrar* nas reuniões do Teams. |
| **Configurações** | Onde você preenche as chaves e links. Nada fica no código. |
| **Caixa do Teams** (canto inferior direito) | Conversas com mensagem nova, com o texto, *Visto* e *Abrir no Teams*. |

Avisos automáticos:
- **Reunião:** 5 minutos antes, uma vez, com toque de chamada 3 vezes.
- **Mensagem do Teams:** som ao chegar e **um** lembrete se ficar 5 minutos sem ser vista.
- **PR novo / precisa de revisão / aprovado** (se o review automático estiver ligado).
- **Bolinha vermelha** nas abas *PRs* e *Minhas tarefas* quando há novidade.
- **Horômetro:** ao ligar o PC, o texto do dia útil anterior (tarefas iniciadas, continuadas e fechadas, reuniões e PRs revisados) vai como **pendente** para o seu Horômetro; você aceita no site.

## Requisitos

- Linux com **GNOME** e **systemd** (usa serviços de usuário). Testado no Ubuntu.
- **Python 3.10+** (só biblioteca padrão, não há `pip install`), `git`.
- Para avisos: `notify-send` (pacote `libnotify-bin`) e `pw-play` (pacote `pipewire-utils`).
- Para o Teams: `busctl` (já vem com o systemd) e o Chrome.
- Só para o review automático de PRs: **Docker** e o **Claude Code** (CLI) logado.

## Passo a passo: do zero até tudo funcionando

Siga na ordem. Os passos 5 e 6 são só para quem usa o review de PRs, os bugs com teste na tela e o QA.

1. **Requisitos** (seção acima): Linux com GNOME e systemd, Python 3.10+, `git`. Para os passos 5 a 7, também Docker, Node.js 18+ e o **Claude Code** logado (`claude auth login`, conta do seu plano).
2. **Baixar e instalar os serviços** (seção "Instalação" abaixo): `git clone`, `cd`, `scripts/install-services.sh`.
3. **Configurar:** abra **http://127.0.0.1:8765**, vá em **Configurações** e preencha o **Azure DevOps** (seção "Configuração" abaixo). Os outros itens são opcionais.
4. **Ligar sempre que o PC ligar:** já é automático (os serviços ficam habilitados no systemd). Confira com `systemctl --user status ftd-dashboard` e veja "Ligar sempre que o PC ligar" abaixo. Para atualizar depois, veja "Atualizar para a versão nova".
5. **Deixar o Vulcano local rodando** (usado pelo teste na tela dos PRs e dos bugs):
   - Clone o Vulcano em `~/code/vulcano` (Azure, abre em `http://localhost`) e, para PRs do Bitbucket, em `~/code/vulcano-bb` (abre em `http://localhost:8080`).
   - **A completar: o comando para subir os containers do Vulcano local** (o do próprio projeto Vulcano; ele não está neste repositório). Depois de subir, o endereço acima tem que abrir o Vulcano.
   - Em **Configurações → Revisão automática**, informe o usuário Master do Vulcano local em `UI_TEST_LOGIN` (e `UI_TEST_PASSWORD`, se não for a padrão). As outras chaves `UI_TEST_*` só mudam se o seu Vulcano local usa outra pasta ou endereço.
6. **Preparar o review e os testes** (uma vez; detalhes em "Review automático de PRs"): `scripts/setup-mirror.sh`, `scripts/make-test-env.sh` e `scripts/snapshot-db.sh`, com o Docker funcionando. Para o review automático rodar sozinho, ligue `REVIEW_PRS` em Configurações.
7. **QA (testar itens no ambiente de QA):**
   - Em **Configurações → QA**, cadastre uma vez o link, o login e a senha do ambiente de QA (por exemplo o `qa-vulcano`). O QA usa o mesmo token do Azure e o mesmo Claude Code do painel.
   - Abra a aba **QA** (`http://127.0.0.1:8765/qa`), cole o link da PBI ou do Bug e clique em **Ler o item e montar casos de teste**. Revise os casos, clique em **Aceitar e testar**, resolva os cards de bug (se houver) e comente na PBI.
   - **Pelo tablet ou celular:** ligue **Painel na web** em Configurações e use o site (`docs/painel-web.md`); a aba QA do site se chama `qa-painel`. O computador precisa estar ligado. Os prints só aparecem no computador.
   - Quem não usa o painel pode instalar o **QA avulso** (site `.../ftd-automacoes/qa/`, botão de baixar o instalador).
8. **Conferir:** a Home abre, a aba PRs lista os seus PRs, e `systemctl --user list-timers | grep ftd` mostra os jobs agendados.

## Instalação

```bash
git clone <url-deste-repositorio> ftd-automacoes
cd ftd-automacoes
scripts/install-services.sh
```

O instalador cria e liga 4 itens do systemd (usuário): o **painel**, o **ouvinte do Teams**, o **job de 1 minuto** (avisos de reunião) e o **job do Horômetro**. Abra **http://127.0.0.1:8765** e vá em **Configurações**.

### Ligar sempre que o PC ligar

Os serviços ficam *habilitados*: iniciam sozinhos quando você **entra na sua sessão** do computador (e os jobs agendados, 2 e 3 minutos depois de ligar). Conferir:

```bash
systemctl --user status ftd-dashboard ftd-teams
systemctl --user list-timers | grep ftd
```

Para iniciar mesmo antes de você fazer login (opcional; os avisos na tela só aparecem com a sessão aberta):

```bash
sudo loginctl enable-linger "$USER"
```

Comandos úteis:

```bash
systemctl --user restart ftd-dashboard      # reiniciar o painel
journalctl --user -u ftd-dashboard -n 50    # ver o log do painel
scripts/install-services.sh --remove        # desligar e apagar tudo
```

## Atualizar para a versão nova

```bash
cd ftd-automacoes
git pull
systemctl --user restart ftd-dashboard
```

- **Reiniciar o painel é preciso** sempre que o `git pull` trouxer arquivos Python (`scripts/*.py`, `qa/*.py`): eles só são lidos quando o painel inicia. As telas (arquivos `.html` e `nav.js`) pegam na hora: basta recarregar a página.
- Se a extensão do Chrome mudou, recarregue-a em `chrome://extensions`.
- Reiniciar interrompe um teste do QA que esteja rodando: espere terminar.
- O site do painel (tablet) não depende do `git pull`: ele é publicado pelo GitHub Pages a cada push na `master`.

## Configuração (aba Configurações)

Os dados ficam só neste computador, em `~/.config/ftd-automacoes/` (permissão `600`), **fora do repositório**. Segredos nunca voltam para a tela: ela só mostra "configurado". Cada cartão tem **Salvar** e **Testar**.

### 1. Azure DevOps

Preencha organização, projeto e repositório dos PRs, o projeto das tarefas (Boards) e o time (para o link do board). Crie um **token de acesso pessoal (PAT)** em  
`https://dev.azure.com/<sua-organizacao>/_usersSettings/tokens` com estas permissões:

- **Code**: Read & write (listar e aprovar PRs)
- **Pull Request Threads**: Read & write (comentar em PRs)
- **Work Items**: Read & write (listar, mover, lançar horas e comentar em tarefas)

Cole o token no campo e clique em **Salvar**: o teste mostra com quem você está conectado e o que o token consegue fazer.

### 2. Outlook (reuniões)

No Outlook na web: **Configurações → Calendário → Calendários compartilhados → Publicar um calendário** (permissão *Pode ver todos os detalhes*) e copie o link que termina em **`.ics`**. Cole em *Link .ics do calendário*. O link dá leitura do seu calendário: **trate como senha**. Se a sua empresa bloquear a publicação, as reuniões não aparecem e você pode digitá-las no texto do Horômetro.

### 3. Horômetro

No site do Horômetro: **Conectar IA → Gerar conexão**, copie o prompt e cole no campo *Conexão do Horômetro* (o prompt inteiro serve). A chave só consegue **criar textos pendentes**; não lê nem altera o seu ponto. Quem aceita o texto é você, no site. Para dias que você preencheu à mão, use o botão **já preenchi** na Home, para o painel não enviar de novo.

### 4. Teams (mensagens)

O painel não usa a API do Teams (que exige aprovação da TI). Ele lê as **notificações que o próprio Teams mostra no seu desktop**:

1. Deixe o **Teams aberto no Chrome**, com as notificações permitidas.
2. No Teams: **Configurações → Notificações e atividade → Display** e marque **"Show message and content previews in notifications"**, para o texto da mensagem aparecer no painel.
3. Instale a **extensão do Chrome** (abaixo): é ela que avisa o painel quando você **leu ou respondeu**.

Opcional: um arquivo de som (`.wav`/`.ogg`) para o aviso de mensagem, no campo *Arquivo de som*.

### Extensão do Chrome (ponte do Teams)

A extensão também **envia no Teams** as mensagens que o painel pede (hoje: aviso de bug liberado para teste), abrindo a conversa numa aba própria; recarregue-a em `chrome://extensions` após atualizar o projeto (versão 1.1). Sem ela, o painel não sabe quando você respondeu e o lembrete de 5 minutos tocaria mesmo assim.

1. Abra `chrome://extensions` e ligue o **Modo do desenvolvedor** (canto superior direito).
2. Clique em **Carregar sem compactação** e escolha a pasta `extensao-chrome` deste projeto.
3. Recarregue a aba do Teams (`F5`).
4. Em **Configurações → Teams → Testar** deve aparecer "extensão do Chrome ativa".

O que a extensão envia ao painel local: o número de não lidas do título da aba, se a aba está em foco e o título da aba. **Nenhum conteúdo de conversa.** O painel só aceita esses sinais de uma extensão do Chrome e com o token da sessão.

### 5. Bitbucket (PRs do Vulcano, opcional)

Mesma ideia do Azure, para repositórios no Bitbucket Cloud. Crie um **token de API com escopos** em  
`https://id.atlassian.com/manage-profile/security/api-tokens` (app **Bitbucket**) com `read:user`, `read:repository`, `read:pullrequest`, `write:pullrequest` (e `read:account`). Em **Configurações → Bitbucket** informe workspace, repositório, o e-mail da conta Atlassian e o token. Os PRs do Bitbucket aparecem como **Bitbucket #<número>**. A tarefa é lida do **Azure Boards** a partir do link ou número no título/descrição do PR. Por padrão o review **só avisa** nos PRs do Bitbucket; para aprovar sozinho use `BB_AUTO_APPROVE=1`. Crie o clone espelho uma vez: `scripts/setup-mirror-bb.sh`.

### 6. Entrega automática de PBI (opcional)
Desenvolver uma PBI no chat e entregá-la aos poucos (uma tarefa por dia, PR, merge com 2 aprovações, PRs finais), com acompanhamento na tela **Entrega** (`/entrega`). Para funcionar em outro computador:
1. Azure e Bitbucket configurados (itens 1 e 5 acima). O token do Bitbucket precisa de `write:pullrequest` (criar PR e mesclar).
2. Clone do Vulcano em `~/code/vulcano` com remote `bitbucket` e acesso SSH ao Bitbucket (ou ajuste `plano.repo`/`plano.remote` em `~/.config/ftd-automacoes/entrega.json`).
3. Instalar a skill do Claude (uma vez): `scripts/instalar-skill.sh`, e abrir um chat novo.
4. As frases para iniciar, finalizar e liberar estão no card **Como usar** da tela Entrega. Detalhes: `docs/entrega.md` e `docs/entrega-pbi.md`.

Atenção: as branches `task/...` e `pbi/...` ficam só no clone local do Vulcano; o git deste projeto não as leva.

## ⚠️ Núcleo do projeto: todo PR é verificado no sistema (NÃO REMOVER)

Esta é a parte **mais importante** da automação e **não pode ser removida nem enfraquecida**. Todo PR aberto (Azure ou Bitbucket) tem que passar por **todas** as etapas abaixo e terminar em um relatório para o dev:

1. **Ler a tarefa pela API** (Azure DevOps): PBI/bug vinculado, critérios de aceite, filhas e comentários, e conferir se o que foi pedido foi feito no código (`review.py`).
2. **Rodar os testes** do bloco alterado (`select-tests.py` + `run-tests.sh`).
3. **Testar na tela, clicando** (liga/desliga pela chave **Testar na tela** da tela `/prs`, por pedido explícito do dono: ligada por padrão; desligada, o PR só passa por 1, 2, 4 e 5, sem navegador): a branch do PR é colocada no Vulcano local e **uma sessão** do Claude, já com o diff das telas e os requisitos, confere a tela por um navegador logado uma vez (`uitest/uidrive.js`), seguindo o que a tarefa pede (`prui.py`, `testar_pr`).
   - Bitbucket: clone `~/code/vulcano-bb` em `http://localhost:8080`. Azure: clone `~/code/vulcano` em `http://localhost` (`UI_TEST_CLONE_AZ`, `UI_TEST_URL_AZ`).
   - Falha na tela vira "pedir alteração"; inconclusivo nunca vira "aprovar".
4. **Deixar o PR rodando** nesse ambiente para o dev também clicar antes de liberar (`prui.preparar`).
5. **Gerar o relatório** (`verdict.json`/`.md`, eventos e aviso no painel) com requisitos, testes, resultado na tela e o que fazer.

Quem mexer no código: não desligue, pule nem torne opcional nenhuma dessas etapas. `UI_TEST_PRS` vem ligado por padrão. A chave `UI_TEST_LOGIN` (usuário Master do Vulcano local) é obrigatória para o teste na tela.

## Review automático de PRs (opcional, específico do Vulcano)

Desligado por padrão. Quando ligado, a cada minuto o job procura PRs em que você é revisor, baixa a branch, roda os testes do bloco alterado em um container, confere a tarefa vinculada e **aprova sozinho se tudo estiver certo**; caso contrário avisa no painel com o que fazer. Nunca comenta nem reprova sozinho.

Pré-requisitos (uma vez):

```bash
scripts/setup-mirror.sh        # clone bare dedicado (~/reviews/vulcano.git); usa VULCANO_LOCAL_CLONE
scripts/make-test-env.sh       # gera o .env de teste sem segredos a partir do seu .env de desenvolvimento
scripts/snapshot-db.sh         # copia um banco (SNAPSHOT_SOURCE_DB) para o volume base de testes
```

Também é preciso o **Claude Code** instalado e logado (`claude`, depois `/login`) e Docker funcionando. Em `~/.config/ftd-automacoes/.env` ficam, além das chaves da aba:

```
REVIEW_PRS=1        # liga o review automático
AUTO_APPROVE=1      # 0 = só avisar, nunca aprovar
BASE_DB_PASSWORD=…  SNAPSHOT_SOURCE_DB=…   # usados pelo snapshot do banco de testes
```

Para testar sem votar: `python3 scripts/tick.py --only <id-do-pr> --dry-run`.

**Segurança:** mudanças em banco, rotas, configuração, login, permissões e CI nunca são aprovadas sozinhas. Os testes rodam isolados, com segredos esvaziados.

## Avisos e intervalos

Em **Configurações → Avisos e intervalos** você escolhe, em minutos: de quanto em quanto tempo buscar PRs novos (`PR_CHECK_MINUTES`, padrão 1), quantos minutos antes avisar da reunião (`MEETING_ALERT_MINUTES`, padrão 5), após quanto tempo lembrar de uma mensagem do Teams sem resposta (`TEAMS_REMIND_MINUTES`, padrão 5) e de um PR não aberto (`PR_REMIND_MINUTES`, padrão 5). Vale na hora, sem reiniciar. O job em si roda a cada minuto e custa pouco: cerca de 1 s e 4 chamadas de API por busca; o Claude só é usado quando aparece um PR novo.

## Segurança e privacidade

- O painel escuta só em `127.0.0.1`; ações (aprovar, comentar, mover tarefa, enviar ao Horômetro) exigem um token aleatório gerado a cada início e checam `Host`/`Origin`.
- Segredos ficam em `~/.config/ftd-automacoes/` com permissão `600`, nunca no repositório (`runs/` e `.env` estão no `.gitignore`).
- Mensagens do Teams e o estado do dia ficam em `runs/` (local). Nada é enviado a terceiros, exceto o que você manda ao Azure DevOps e ao seu Horômetro.

## Solução de problemas

| Sintoma | O que fazer |
|---|---|
| Página não abre | `systemctl --user status ftd-dashboard` e `journalctl --user -u ftd-dashboard -n 50`. |
| Azure: "sem permissão" | Revise as 3 permissões do token em *Configurações → Azure DevOps → Testar*. |
| Nenhuma reunião | Confira o link `.ics` em *Configurações → Outlook → Testar*. |
| Mensagem do Teams sem texto | Ligue a prévia nas notificações do Teams (passo 2 do Teams). |
| Lembrete do Teams mesmo depois de responder | Instale ou reative a extensão do Chrome. |
| Sem som | Confira `pw-play` e o volume do sistema. Use *Arquivo de som* para trocar. |
| QA: "Falta configurar" | Confira o token do Azure e o login do Claude Code (`claude auth status` deve mostrar a conta do plano). Veja `docs/qa.md`. |
| QA: teste não entra no ambiente | Confira o login e a senha em *Configurações → QA*; se o ambiente pede captcha ou segundo fator, marque "Entrar eu mesmo no navegador". |
| Horômetro: "recusou a chave" | Gere uma nova conexão no site (a antiga foi substituída) e cole de novo. |

## Estrutura

```
scripts/                 código (Python, sem dependências) e páginas do painel
  dashboard.py           servidor local e API        install-services.sh  instala/remove os serviços
  azdo.py bitbucket.py   clientes do Azure DevOps e do Bitbucket     teams_listener.py    lê as notificações do Teams
  horometro.py           texto do dia e envio        agenda.py            lê o calendário .ics
  tick.py                job de 1 minuto             review.py, run-tests.sh  review de PRs (opcional)
qa/                      QA: testar PBIs e Bugs no ambiente (agente avulso e código usado pela aba QA do painel)
web/                     painel na web (site): shim e montagem das páginas
extensao-chrome/         extensão da ponte do Teams
docs/                    documentação por parte do sistema (comece por docs/README.md)
config.example.env       exemplo das chaves (o arquivo real fica em ~/.config/ftd-automacoes/)
runs/                    estado e registros locais (não vai para o git)
```
