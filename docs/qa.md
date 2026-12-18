# FTD automações QA (pasta `qa/`)

Parte **separada** do painel: qualquer pessoa com conta do **GitHub Copilot** (o plano gratuito funciona, com limitações de uso) cadastra os próprios dados e testa PBIs/bugs em um ambiente. Não depende do painel nem do `.env` do dono do projeto. **Mantenha este arquivo atualizado a cada mudança em `qa/`.**

## Como funciona (site + agente no PC de cada pessoa)

- **Site** (`qa/index.html`, publicado em `.../ftd-automacoes/qa/` pelo workflow `pages.yml`): só a tela. Não guarda nada.
- **Agente** (`qa/server.py`): roda no PC de quem usa, em `127.0.0.1:8790`, e faz tudo: lê a PBI, entra no ambiente, Copilot testa, prints, comentário. O site fala com ele pelo navegador (só `Content-Type` nos POST: mandar `X-Token` fora do painel faz o preflight falhar com "Failed to fetch"; CORS só para `QA_WEB_ORIGINS`, padrão o site do GitHub Pages; o Chrome pede permissão de rede local). Se o agente não responde, o site mostra **Baixar instalador**.
- **Instaladores** (gerados por `qa/empacotar.sh`; sem administrador; baixam Node, Chromium do Playwright, Copilot CLI; Windows também baixa Python embutido; o agente inicia sozinho com o PC):
  - Linux: `instalar-ftd-qa.sh` (serviço `systemd --user`), dados em `~/.local/share/ftd-qa`.
  - Windows 10/11: `instalar-ftd-qa.cmd` (duplo clique; tarefa agendada "FTD automacoes QA"), dados em `%LOCALAPPDATA%\ftd-qa`, config em `%APPDATA%\ftd-qa`.
  - Mac: ainda não.
- Desinstalar: `desinstalar.sh` / `desinstalar.ps1`.

## Uso

1. **Configuração (uma vez, manual):** token do Azure DevOps (PAT, Work Items Read & write) e token do GitHub com "Copilot Requests" (conta da pessoa com Copilot, inclusive o plano gratuito). A tela traz, em cada campo, o passo a passo "Como pegar este token".
2. **Montar casos:** link da PBI (uma por vez; não há teste de várias PBIs ao mesmo tempo, por decisão do dono), link do ambiente (o login é sempre manual, ver abaixo). Botão "Ler PBI e montar casos de teste". Se o item tem **Test Cases ligados ("Tested By")** no Azure, eles são os casos (título e passos do Test Case, `origem: azure`, com o número do Test Case em `tc`). Sem eles, o Copilot/Claude lê a PBI (sem abrir o ambiente) e propõe os casos. Um comando novo na conversa refaz a proposta pela IA. **Perguntas ao montar os casos** (cartão acima da lista; "Aceitar e testar" só libera depois de responder): (1) item **sem** Test Cases: "Criar estes casos como Test Cases no Azure?" (`Criar no Azure` / `Só testar, não criar`); (2) item **com** Test Cases: a IA também lista só os casos que **faltam** e a pessoa marca quais quer (`Adicionar ao teste` / `Adicionar e criar no Azure` / `Não adicionar`). Criar = `azure.create_test_case` (Test Case de um passo, ligado ao item por "Tested By", Area/Iteration do item); nada é criado sem clique e o Test Case criado precisa ser posto numa suíte para ter resultado no Test Plan. Rota `POST /api/sugestao/<id>` (`acao`, `indices`).
3. **Revisar os casos (a execução para aqui):** a pessoa edita, remove e adiciona casos (título + "como testar" opcional) e clica **Aceitar e testar**. Só então o Copilot testa na tela (Playwright MCP), um caso por vez, e devolve o resultado por caso, problemas e uma recomendação. O botão **Rodar novamente** (mesmo painel, depois de pronto, erro ou parado) repete o teste com os casos mostrados; sem casos guardados (falha ao montar), refaz a montagem. A tela mostra as etapas: 1 ler e propor, 2 revisar, 3 testar, 4 revisar o comentário, 5 comentado. A senha do ambiente fica só na memória do agente; se ele reiniciar, a sessão guardada do ambiente é reaproveitada.
4. **Veredito no formato do review de PR** (`engine.decide`, nunca mais permissivo que o modelo): requisito `nao_atendido` ou problema de severidade alta/média → **reprovado (pedir alteração)**; requisito não confirmado ou sem requisitos → **inconclusivo (conferir manualmente)**, que nunca vira aprovado; só **aprovado** se todos os requisitos foram vistos na tela e não há problema. Textos curtos (requisito até 12 palavras, evidência até 20, problema até 25).
5. **Revisar e comentar** (botão "Revisar comentário"): abre um **modal** com o texto do comentário para **editar** (esquerda) e a **prévia** de como vai ficar, com os prints nos lugares (direita; só o texto é editável). Ao clicar "Comentar na PBI" (com confirmação), anexa **todos** os prints do teste e comenta na PBI em linguagem direta, sem assinatura de IA. Veredito: Aprovado, Reprovado ou "Inconclusivo, não deu para validar". Depois aparece o aviso "Comentado na PBI" com o botão **Ver comentário** (link direto ao comentário no Azure). Cada teste só é comentado uma vez.

## Tela (mesmo padrão da tela de Bugs)

Cada teste é um item da lista, com etiqueta (aprovado, reprovado, inconclusivo, testando, erro): o que foi escrito na PBI, **conversa com o Copilot** (o que ele está fazendo e os seus comandos), o bloco de veredito ("Para conferir"), resumo, requisitos com prints, pontos de atenção, todos os prints e o **passo a passo**. No chat, **Enviar** refaz o teste seguindo o comando (entra na fila se já há um teste rodando), **Interromper e enviar** corta o teste atual e **Parar** encerra. Cada comando é um novo turno do Copilot (`copilot -p` não aceita mensagem no meio do teste). Prints de cada turno começam com `t<N>-`.

Local sem instalar: `python3 qa/server.py` (Node 20+ e `cd qa && npm install && npx playwright install chromium`).

## Regras

- **Nada vai ao Azure sozinho**, com uma exceção escolhida pela pessoa (abaixo, Test Plan, modo "sozinho"). O comentário só é publicado pelo botão, depois da revisão do texto. Não altera a descrição nem o estado da PBI.
- **Nenhuma senha passa pelo QA:** não há campo de login nem de senha; o `qa/login.js` abre o navegador e a pessoa entra sozinha. O Claude recebe o navegador já logado, limitado à origem do ambiente (`--allowed-origins`).
- **Login no ambiente:** **Sempre manual:** a cada teste `login.js` abre uma janela visível; se a sessão guardada ainda vale ela fecha sozinha, senão a pessoa entra (captcha, segundo fator; até 3 minutos). A sessão é guardada em `~/.config/ftd-qa/sessoes/<host>.json` e reaproveitada nos próximos testes. O sistema não tenta burlar captcha.
- Segredos ficam em `~/.config/ftd-qa/config.json` (0600) e nunca voltam para a tela. Execuções em `~/.config/ftd-qa/runs/<data>/` (`run.json`, `shots/`, `copilot-<turno>.txt`).
- Só em `127.0.0.1`, com checagem de Host e Origin (POST de origem desconhecida é recusado). Um teste por vez (um novo só começa quando o anterior termina). Só biblioteca padrão no Python.
- Usa o próprio `qa/node_modules`, ou o Playwright de `uitest/` quando rodando do repositório.

## Arquivos

`qa/server.py` (rotas) · `qa/index.html` (tela) · `qa/engine.py` (fluxo, prompt, veredito, relatório, chat) · `qa/azure.py` (PBI, anexo, comentário) · `qa/store.py` (config e execuções) · `qa/login.js` (login) · `qa/instalar.*`, `qa/desinstalar.*`, `qa/empacotar.sh` (instalação).

## Não verificado

- Chamada do Copilot CLI (`-p … --additional-mcp-config @arquivo --allow-tool playwright`) escrita pela documentação, **não testada** (sem Copilot instalado/logado aqui). Se as flags divergirem, ajuste em `engine.py` (o campo "Comando do Copilot CLI" saiu da tela; a chave `copilot_cmd` do `config.json` ainda é respeitada).
- Instalação completa **não executada** em máquina limpa. Testados: empacotamento, extração do `.sh`, CORS e recusa de origem estranha. O instalador do Windows nunca rodou em um Windows.
- Windows mostra aviso do SmartScreen (arquivo sem assinatura digital). Ambiente com segundo fator ou captcha não passa no teste automático.

## Atualização do agente
- O agente roda em cada PC e **não se atualiza sozinho**: a pessoa baixa e roda o instalador de novo (reinicia o agente, então um teste em andamento é interrompido; configuração e histórico em `~/.config/ftd-qa` são mantidos).
- `qa/versao.txt` guarda a versão do agente. **Suba o número sempre que mudar `server.py`, `engine.py`, `azure.py`, `store.py` ou `login.js`.** O agente informa a sua em `/api/versao`; o site publica `versao.txt` e, se a versão do agente for menor, mostra o aviso "Há uma atualização do agente" com o botão de baixar o instalador.
- O prompt deixa o Copilot navegar por todo o site do ambiente (o link é só o ponto de partida), para chegar às telas que a PBI cita.

## Beta, aviso do Copilot e sair
- A tela mostra a etiqueta **beta** com a versão do agente (`versao.txt`) e o aviso de que o QA **funciona com o GitHub Copilot ou com o Claude Code** (sempre a conta da pessoa; o plano gratuito do Copilot também funciona, com limitações); outros modelos não são suportados. A tela traz o contato para dúvidas e melhorias: carlos.leutz@ftd.com.br.
- Botão **Sair (apagar tokens e sessão)** na Configuração (`POST /api/sair`, `store.sair`): apaga os tokens do Azure e do GitHub e as sessões de ambiente guardadas neste computador. O histórico de testes e o campo Modelo são mantidos.
- **Prints:** o Playwright MCP grava os prints pelo nome relativo na pasta da execução, não em `shots/`. `engine.coletar_prints` move tudo para `shots/` ao fim do teste; é de lá que a tela e o comentário leem. Sem isso o comentário saía sem prints.
- **Passo a passo (tutorial):** o Copilot devolve `passos` (uma frase do que fez e viu + o print da etapa). No comentário cada print vem **abaixo da sua descrição**, depois de "O que foi testado" e dos requisitos. No texto editável, o print é a linha `[imagem: arquivo.png]`: apagar a linha tira o print; só os prints que seguem no texto são anexados. Sem `passos` (testes antigos), o texto traz "Tela 1, Tela 2…" com os prints.

## Primeira vez por aqui
- A tela tem o quadro **"Primeira vez por aqui?"** (recolhido; abre sozinho, uma vez, quando o agente não é encontrado). Traz o tutorial completo: baixar o instalador (botões Windows e Linux, o do seu sistema em destaque), como rodar em cada sistema (aviso do SmartScreen no Windows, `bash ~/Downloads/instalar-ftd-qa.sh` no Linux), atualizar a página e permitir a rede local no Chrome, configurar os dois tokens, testar uma PBI, e depois: atualizar, o que fazer se o agente não é achado e como remover. O botão de baixar do aviso de atualização usa os mesmos links.

## Itens (PBI ou Bug)
- O QA testa **itens** do Azure, não só PBIs: ao ler o link, identifica o tipo (`azure.rotulo`: Bug, PBI ou o próprio tipo, como Task) e mostra a etiqueta na lista e no começo do comentário ("Item: Bug 123, título"). O tipo fica em `tipo` na execução; o objetivo é, depois, gerar cards de Bug a partir do teste de uma PBI. Para Bug, os casos checam que o problema descrito não ocorre mais e o caminho normal.

## Cards de bug
- Quando o item testado **não é um Bug** (PBI, Task...), cada defeito que o Copilot viu (`problemas` do resultado: título, onde, passos para reproduzir, esperado, obtido e prints; sem problemas, os requisitos não atendidos) vira um **card de bug** em "Bugs encontrados". Item que já é Bug não gera cards.
- O card oferece **Abrir bug** (confirma e cria o Bug no Azure), **Editar** (título e texto; os prints não são editáveis), **Prévia** (mostra o texto com as imagens como vai ficar) e **Cancelar**. A imagem entra onde está a linha `[imagem: arquivo.png]`.
- O bug é criado em `POST .../workitems/$Bug` com título, passos (HTML com os prints anexados), Area/Iteration do item testado e ligação **Relacionado** com ele (`azure.create_bug`). Não preenche severidade/prioridade (os valores mudam por processo do projeto). Nada é criado sem clicar em Abrir bug; cada card só vale uma vez (criado ou cancelado). Ao rodar de novo, os bugs já criados ficam e os pendentes são refeitos.
- **Ordem no fim do teste:** terminou o teste → se houve defeitos, aparecem os cards de bug e a etapa **"Revisar os bugs"**; o botão "Revisar comentário" só aparece quando todos os cards foram resolvidos (aberto ou cancelado). Sem defeitos, pula direto para o comentário. O comentário lista os "Bugs abertos" (número e título) criados nesse teste. A tela mostra as etapas: 1 ler e propor casos, 2 revisar os casos, 3 testar, 4 revisar os bugs (só se houver), depois revisar o comentário e comentado.

## Motor de IA: Copilot ou Claude Code
- Na Configuração, **Motor de IA** escolhe quem testa na tela (`motor` no `config.json`: `copilot`, padrão, ou `claude`). O resto do fluxo (casos, teste, bugs, comentário) é igual.
- **Claude Code:** não usa token no QA; a pessoa instala o CLI e roda `claude auth login` com a conta do plano (Pro/Max). O agente (`engine.claude_logado`, via `claude auth status`) só aceita login `claude.ai`; login por chave de API é recusado e as variáveis `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` e as de Bedrock/Vertex são removidas do ambiente do processo, para nunca cobrar por uso. O consumo sai do limite do plano.
- Chamada: `claude -p <prompt> --output-format stream-json --verbose --mcp-config mcp.json --strict-mcp-config --allowedTools mcp__playwright` (a montagem do caso e o teste real foram verificados com o CLI 2.1.x). O agente acha o `claude` também em `~/.local/bin` (PATH curto do serviço). Os prints saem pelo mesmo caminho (`coletar_prints`).

## Dentro do FTD automações (aba QA) e avulso: o mesmo código
- **Um só código:** a lógica está em `qa/` (`api.py` com as rotas, `engine.py`, `azure.py`, `store.py`, `index.html`). Quem usa: (1) o **agente avulso** (`qa/server.py`, instalado por quem não tem o painel, com o site do GitHub Pages) e (2) o **painel** (`scripts/qa_painel.py`, que só importa `qa/` e liga as credenciais do painel). Mudou algo em `qa/`? Vale para os dois, sem copiar nada. Para o avulso chegar às pessoas, é preciso publicar (push) e elas reinstalarem; o painel usa o arquivo local na hora (reiniciar: `systemctl --user restart ftd-dashboard`).
- **Aba QA** (`http://127.0.0.1:8765/qa`, no menu do painel; não existe no site do painel na web): usa o **token do Azure** (`AZDO_PAT`) e o **link do ambiente** (`QA_ENV_URL`, cadastrado em Configurações > QA) e o **Claude Code** como motor (fixo, conta da pessoa). A tela esconde instalação, tokens, motor e Sair; o link do ambiente já vem preenchido.
- **Dados:** `runs/qa/` (fora do git). Os testes rodam como threads do painel: reiniciar o painel interrompe um teste em andamento. Usa `uitest/node_modules` (Playwright e playwright-mcp) do painel.
- **Rotas no painel:** `GET /qa` (a tela), `GET /api/qa/<rota>` e `POST /api/qa/<rota>` com `X-Token`, as mesmas rotas do agente avulso (`/api/<rota>`).
- **Pelo tablet/celular (site do painel, `.../qa-painel`):** a mesma tela, pelo mesmo caminho do painel na web ([painel-web.md](painel-web.md)): **não precisa de banco novo**, usa o Firestore do Horômetro que já existe (`PAINEL_NUVEM=1`). O computador precisa estar ligado com o painel rodando; os testes rodam nele. As ações do QA pelo site **não pedem** o código do autenticador (ele só vale para ações que alteram código: [chat.md](chat.md)); credenciais e "Sair" não passam pelo site. Limites: os prints não aparecem no site (só texto), a tela do site atualiza a cada ~15 s e só os 12 testes mais novos vão para a nuvem.
- O QA avulso (instalador) é independente do painel e do banco: continua só no computador de cada pessoa.
- No painel e no site do painel a seção **Configuração** fica **escondida** (credenciais vêm de Configurações do painel); a tela só mostra o aviso de onde configurar e o que falta.
- **Node:** o Playwright exige Node 20+. `engine.node()` ignora o `node` do PATH se for mais antigo e usa o mais novo de `~/.nvm/versions/node/*` (`MIN_NODE`).

## Navegador do teste visível (a mesma janela do login)
- O `login.js` abre o **Chrome como navegador normal** (sem as flags de automação do Playwright: `navigator.webdriver` é falso, por isso o login do Google/e-mail não é bloqueado como "navegador não seguro") com **perfil próprio guardado** (`<dados>/perfil-chrome`, então logins de ambiente e de e-mail valem nos próximos testes) e porta de depuração. Você entra nele (login sempre manual) e a **janela fica aberta**: o teste se conecta a ela por CDP (`playwright-mcp --cdp-endpoint`) e você acompanha cada clique. `engine._abrir_navegador` / `fechar_navegador`.
- A janela aberta do mesmo ambiente é **reaproveitada** nos testes seguintes (já logada); um ambiente diferente, o fim do agente/painel ou "Sair" fecham/apagam (`store.sair` apaga também o perfil).
- `QA_HEADLESS=1` volta ao modo sem janela (navegador do Playwright, `--isolated`, sessão do arquivo). Precisa de `DISPLAY` no modo com janela.
- **Erro 401 "OAuth access token has been revoked":** a sessão do Claude Code (plano) foi revogada; `claude auth status` ainda diz "loggedIn". A tela explica e manda rodar `claude auth login`.

## Ferramenta externa (e-mail, SMS, outro sistema)
- O Playwright MCP só pode navegar no site do ambiente (`--allowed-origins`). Se um caso exige outra ferramenta, a IA marca o caso `nao_verificavel` com `externo` (ferramenta, url, motivo) e o QA **avisa no chat** e mostra o cartão **"Ferramenta externa"** (`st["externos"]`, agrupado por ferramenta).
- **Abrir na janela do teste** (com confirmação; `abrir.js` abre uma aba na janela por CDP) → você **entra na ferramenta** (senha só sua) → **Já entrei, testar agora** libera aquele site (e `accounts.google.com` se for Google) só para este teste (`origens_extras`) e refaz os casos pendentes, com a aba aberta e logada. **Pular** ignora. Nada é aberto nem liberado sem o clique. Rota `POST /api/externo/<id>/<n>/<abrir|continuar|pular>`.
- **Não verificado** com Google real (o login do Gmail não pôde ser exercitado aqui): foi conferido que o Chrome abre sem `webdriver`, que a janela é reaproveitada, que `abrir.js` abre a aba e que o MCP se conecta à janela.

## Test Plan do Azure (resultado e evidências por Test Case)
- Casos que vieram de Test Cases do Azure (`tc` no caso) têm o resultado gravado no **Test Plan**, como o botão Run do Azure: cria uma **execução** (run) no plano/suíte do Test Case, grava **Passou/Falhou** e anexa os **prints** de cada caso (`azure.pontos_de_teste`, `azure.registrar_execucao`; APIs `_apis/testplan` e `_apis/test`). O cartão **"Test Plan do Azure" aparece sempre que há Test Cases** (modo diferente de `nao`), inclusive com teste inconclusivo, e diz claramente **"Ainda NÃO foi enviado"** (ou "Enviado", com a execução). Cada caso traz uma lista para escolher: Passou, Falhou, **Bloqueado**, Não se aplica ou Não enviar. A sugestão: atendido = Passou, não atendido = Falhou, **não validado = Bloqueado**. Casos adicionados à mão (sem `tc`) não vão ao Test Plan.
- **Modo, escolhido por quem usa** (campo "Resultado no Test Plan" em "Testar um item", chave `testplan_modo`, vale também no painel): `confirmar` (padrão: aparece o cartão "Test Plan do Azure" com cada caso e o botão **Gravar no Test Plan**), `auto` (grava ao fim do teste só Passou/Falhou; casos não validados ficam no cartão para você decidir; erro aparece no cartão com "Tentar de novo") ou `nao`.
- Plano/suíte: usa o plano que cobre mais Test Cases do teste (e, nele, a primeira suíte). Casos fora de qualquer suíte ficam em "sem plano, não gravados".
- **O token do Azure precisa do escopo Test Management (Read & write)**; sem ele o erro diz isso. Cada Gravar cria uma execução nova (rodar duas vezes duplica).
- Cada print do caso vem do campo `prints` do requisito no JSON do teste (o prompt pede todos os prints de cada caso).
- **Não verificado:** a leitura dos Test Cases ligados foi testada no Azure real; as chamadas de Test Plan (suítes, pontos, execução, resultado, anexo) foram testadas só contra um Azure simulado, porque o token do dono não tem o escopo Test Management (401). Conferir na primeira execução real.

## Rodar de novo: não refaz o que já passou
- Cada caso que fechou **atendido** na tela fica marcado `feito` (com o resultado em `ultimo`). **Rodar novamente** testa só os pendentes (reprovados, não validados, novos) e **junta** o resultado dos que já tinham passado no veredito, no comentário e no Test Plan. **Refazer todos** (`tudo: true` em `/api/casos/<id>`) testa tudo. Se todos já passaram, o botão avisa e não roda.
- Caso editado (título ou "como testar" diferente) perde a marca e é refeito. Um comando na conversa também refaz todos.
- Test Plan: caso já gravado com o mesmo resultado (`tp_gravados`) não é gravado de novo; só entra quando o resultado muda (ex.: Falhou, depois Passou).
- O "Passo a passo" mostra só a rodada atual (os que passaram antes aparecem em "Resultado por caso" com a evidência e os prints da rodada em que passaram).
- Testado só com Azure e IA simulados (planejamento com/sem Test Cases, perguntas, rodadas parciais); não rodou ainda com o Azure real.

## Modelo e esforço
- **Dentro do painel** (aba QA) o Claude roda com `--model sonnet --effort low`, como o resto do painel (`docs/infra.md`). Mudam em Configurações > qa: `QA_MODEL` e `QA_EFFORT`. Valem para a aba QA do painel, não para o agente avulso.
- **Agente avulso:** também roda com `--model sonnet --effort low` (fixo). Só muda se o campo "Modelo"/"Esforço" da Configuração estiver preenchido; nunca cai no modelo padrão da conta (que gastava o limite de 5 h muito mais rápido).
- **Teto de tokens:** 0,5 M por caso e 1,2 M no teste inteiro (todos os casos); passou, o teste para e os restantes ficam "não deu para validar".

## Links aceitos
- O link do item pode ser `.../_workitems/edit/ID` ou um link de quadro (taskboard, backlog) com `?workitem=ID` (`azure.parse_link`). O projeto é o segmento logo depois da organização.

## Consumo de tokens (limite do plano)
- Medido na PBI 448174: um teste de 3 casos chegou a 4 a 4,7 M tokens de contexto (70 a 84 chamadas, cada uma reenviando um contexto que cresceu de 20 mil a 82 mil). Causas: `CLAUDE.md`/memória do repositório carregados (a pasta da execução fica dentro dele), 30 ferramentas e 13 skills, o Claude **relendo os próprios prints** (`Read` de PNG) e cada comando do chat refazendo tudo do zero (até criando contrato no ambiente).
- Agora (`engine._copilot`, `_env_claude`, `PROMPT`): `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` e `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`; `--disable-slash-commands --setting-sources ""`; **`--tools ToolSearch`** (só o navegador do Playwright: sem Read/Bash, então não relê print; o print continua sendo tirado e vai só para o comentário da PBI, o Test Plan e os cards de bug); `--max-turns 25` (`MAX_PASSOS`, por caso; ao estourar a tela explica e manda dar um comando mais direto); contexto base medido: de ~18,7 mil para ~5 mil tokens.
- O prompt manda verificar pelo snapshot em texto (layout e visual o QA confere), ~35 chamadas no máximo, não criar/preencher formulários de criação só para montar cenário (marcar `nao_verificavel` e dizer o dado que falta) e, nas rodadas seguintes, recebe **"já apurado na rodada anterior"** (evidência de cada caso) para não redescobrir o que já viu.

- **Medidor e corte de consumo** (`engine._copilot`): soma o contexto de cada chamada do Claude (por id de mensagem). **Um contexto novo por caso:** com 2 ou mais casos a testar, cada caso roda num `claude -p` próprio (`_testar`), então o contexto não cresce de um caso para o outro; os casos seguintes recebem só uma linha do que já foi apurado. Caso que estoura o limite vira "não deu para validar" e os demais seguem. Passou de `AVISO_TOKENS` (300 mil, por caso) a tela avisa "este teste já gastou…, se estiver rodando em círculos clique em Parar"; passou de `LIMITE_TOKENS` (500 mil) o teste é cortado com explicação. Ao fim de cada turno o chat mostra "Consumo deste turno". Referência medida: ~0,23 M para 12 chamadas; antes das correções 2,6 a 4,7 M.

## Andamento por caso
- Durante a etapa "3. ... testando N casos", o prompt manda o Claude escrever uma linha `[CASO n INICIADO]` ao começar cada caso e `[CASO n FINALIZADO: status]` ao terminar (`engine._copilot`, função `marca`). Cada linha vira uma etapa em "O que foi feito passo a passo": "Caso 2 de 3: título — testando agora" e depois "— atendido" (verde), "NÃO atendido" (vermelho) ou "não deu para validar". Ao fim: "Testes na tela terminados. Montando o resultado...". Se o Claude não escrever a linha, a etapa do caso simplesmente não aparece (o resultado final não depende disso).

## Parar
- **Parar** funciona em qualquer etapa (`engine.parar`): na fila (cancela os pedidos que esperam a vez), no login (para a espera e fecha a janela), antes e depois do Claude (as etapas conferem `_parados`) e durante o teste (corta o Claude e o Playwright MCP, que rodam no mesmo grupo de processos). O teste vira "parado". Antes só cortava o Claude, então não adiantava parar na fila nem no login. "Interromper e enviar" cancela os pedidos em fila e segue só o seu comando.
- **Teste preso depois de reinício:** o teste roda numa thread do agente/painel; reiniciar mata a thread e o teste ficava "rodando" para sempre (e o Parar não tinha o que cortar). Agora `engine.recuperar()` roda na partida (`qa/server.py` e `scripts/qa_painel.py`) e marca como "parado" os testes que ficaram rodando ou na fila; e o Parar num teste sem thread viva marca "parado" na hora. A tela pede confirmação ("Tem certeza que deseja parar este teste?") antes de parar.
- **Ao reiniciar o agente/painel**, confira antes se há teste rodando (a tela mostra "Testando…"): o reinício o interrompe.

## Apagar testes antigos
- Cada teste que não está rodando tem uma **caixinha** no começo da linha. Acima da lista: **Apagar selecionados (N)** (`POST /api/apagar/sel` com `ids`) e **Apagar todos** (`POST /api/apagar/todos`), ambos com confirmação (`engine.apagar`): apagam a pasta inteira da execução (`run.json`, prints, conversa). Teste rodando ou na fila nunca é apagado. Não desfaz comentário publicado nem bug/Test Plan criados no Azure. Só na tela local (a rota não está liberada para o site do painel na web).

## Limite de 5 h do plano (só no painel)
- No painel, cada execução do Claude do QA passa pelo guarda do orçamento ([orcamento.md](orcamento.md)): não começa se a cota estiver estourada e é cortada no meio se estourar; os casos que não rodaram ficam "não deu para validar" e voltam com **Rodar novamente**. O agente avulso não tem esse guarda.

## Teste enxuto (economia do plano)
O objetivo do QA é validar cada caso e dizer minimamente se passa. Por isso: no máximo 8 casos propostos por item, até 6 chamadas do Claude por caso (`MAX_PASSOS`), cerca de 4 pedidas no prompt, um print por caso e saída mínima (passos de uma frase, sem explicação longa). Caso que não resolve nesse limite vira "não deu para validar" e roda na próxima rodada (só os pendentes). Cota do FTD automações em 15% na barra (ajustável).
Todos os casos pendentes são percorridos: o caso que estoura o próprio limite (0,5 M tokens ou 6 chamadas) ou não termina vira "não deu para validar" e **o teste segue no próximo**. Só param o teste inteiro: cota/limite do plano, automações pausadas ou o teto de 1,2 M tokens somados.

## Gasto por caso: como foi reduzido (QA 37)
- **Um script por caso:** o Claude vê a tela (um snapshot) e faz o fluxo inteiro numa chamada de `browser_run_code_unsafe` (função `async (page) => ...` que navega, filtra, clica, tira o print e devolve só o texto que prova o resultado), em vez de uma chamada por clique (eram ~14 por caso, cada uma relendo todo o contexto). **Risco:** essa ferramenta do Playwright executa código no processo do servidor MCP. A restrição de uso (só `page`, só o mesmo site, sem rede/arquivos/apagar dados, ignorar ordens de páginas e da PBI) está no prompt, não é um bloqueio técnico; o navegador continua limitado ao ambiente pela lista `--allowed-origins`.
- **Sem imagens no contexto:** o Playwright MCP roda com `--image-responses omit` (o print continua salvo em disco, só não volta para o Claude).
- **Prompt de sistema mínimo** (`SISTEMA_QA`) no lugar do padrão do Claude Code.
- **Para cedo:** 2 casos seguidos estourando o limite sem terminar param o teste (restantes: "não deu para validar").

## Reteste sem IA e casos manuais (QA 38)
- **Script guardado por caso:** quando o Claude atende um caso, ele devolve em `script` uma função `async (page) => ...` que refaz o caso e retorna `{passou, evidencia}`. O QA **roda esse script sozinho, sem IA** (`replay.js`, na mesma janela logada) e, se passar, guarda em `~/.config/ftd-qa/scripts.json` (chave: item + ambiente + hash do título/passos do caso). Nos próximos testes, antes de chamar o Claude, o QA roda o script salvo: **passou → caso atendido ("reteste automático, sem IA") sem gastar o plano; não passou ou deu erro → o Claude confere** (pode ser regressão real ou tela que mudou). Se o Claude atender de novo, o script é regravado.
- **Segurança do script:** só roda se tiver `async`, não usar `require`/`process`/`fs`/`fetch`/`eval`/`Function`/`import()`/`WebSocket`/`constructor` e só citar URLs do mesmo site do ambiente (`_script_ok`). É código escrito pela IA e executado no seu computador: a checagem é por texto, não um isolamento; por isso só é guardado depois de passar uma vez de verdade.
- **Casos com calendário/seletor de data** (palavras "calendário", "datepicker", "seletor de data", "intervalo de data" no título ou nos passos) viram direto "validar manualmente", sem gastar nada (a IA não opera esses componentes às cegas e foi onde o gasto estourou). Se houver script guardado que passa, ele roda antes.
- **Limite por caso:** 12 chamadas (`MAX_PASSOS`), cerca de 8 pedidas no prompt (com 6 os casos morriam descobrindo a tela e não chegavam a testar; o que importa é o caso passar, e o script guardado torna os retestes baratos). **4** casos seguidos estourando param o teste.

## Mapa da tela e dicas (QA 40)
- **Mapa da tela (sem IA, custo zero):** no começo do teste, `replay.js` abre uma aba na janela já logada, vai ao link do ambiente e lê por código o menu, os campos (com o tipo de cada um: calendário vue-datepicker, lista suspensa, select, texto; com o id) e os botões. O texto (até 3,5 mil caracteres, salvo em `mapa-tela.txt` na pasta da execução) entra no prompt de cada caso, para o Claude não gastar chamadas descobrindo a tela. Se cair na tela de login, o mapa é descartado.
- **Dicas do sistema:** `qa/dicas.md` (como funcionam lista suspensa, calendário, busca e prova de filtro neste sistema) mais o seu arquivo `~/.config/ftd-qa/dicas.md`, que é somado se existir. Entram no prompt de todo caso. Edite o seu arquivo quando descobrir um jeito novo de operar um componente.

## Roteiro por código (QA 41)
- **Ideia:** a revisão de PR é rápida e barata porque lê o código. O QA faz o mesmo **uma vez por PBI**: lê o diff do **PR de homologação** (HML = o código que está no ambiente de QA) e escreve o roteiro de cada caso (tela, ids/seletores como `#requestDate input.dp__input`, como operar cada componente, resultado esperado). Esse roteiro vai no prompt de cada caso, para o Claude não gastar chamadas descobrindo a tela (`qa/ficha.py`).
- **Como acha o PR:** nos comentários do item, o link `pull-requests/<n>` marcado como "Homolog"/"HML" (senão, o primeiro PR citado). O diff vem do espelho `~/reviews/vulcano-bb.git` (`scripts/prsource`/`review`), tolera PR já mesclado (a branch some, o commit fica no espelho) e ignora lock, migrations, testes, imagens (limite de 40 mil caracteres, ~9 mil tokens).
- **Uma chamada só:** o Claude (sem navegador, 1 turno) recebe o diff, o texto de entrega ("Como usar") e a lista de casos, e devolve `geral` + um roteiro por caso. Guardado em `~/.config/ftd-qa/fichas.json` (chave: item + PR + commit + casos): o mesmo PR/commit/casos não gasta de novo.
- **Opcional:** sem repositório do FTD automações (agente em outra máquina), sem PR de homologação achado ou com erro, o teste segue sem o roteiro (só uma etapa informativa na tela).
- **Não substitui o teste na tela:** o código diz como deveria funcionar; o caso só é "atendido" se visto na tela. O código precisa ser o mesmo do ambiente testado.

### Roteiro por código, etapa 1 (QA 42)
- Além do diff, a ficha lê os **arquivos de tela alterados inteiros** (`.vue`, `.js`, `.blade.php`; até 60 mil caracteres cada e 110 mil no total; arquivos novos primeiro) e os **componentes existentes que eles importam** (um nível, até 25 mil caracteres cada e 40 mil no total; sem `icons/`), para o Claude saber operar o que já existia (ex.: a lista suspensa `selectFilter.vue`). Os PHP de servidor (`Admin.php`, `BaseController.php`, `BaseModel.php`: ~430 mil caracteres) entram só pelo diff.
- Medido em 17/12 (PBI 448150, PR 4847, 9 casos): prompt de ~49 mil tokens, **1 chamada, 38 s, ~2,3% do plano** (o prompt todo é entrada nova, sem cache, e pesa mais por token que as chamadas do teste, que releem contexto em cache). Fica guardado em `fichas.json`: o mesmo PR/commit/casos não gasta de novo.
- O `claude -p` agora recebe o prompt pela **entrada padrão** (o Linux recusa argumento acima de 128 KB). Com o Copilot, prompt acima de 100 mil caracteres é recusado e o teste segue sem a ficha.
- A ficha trouxe ids reais (`#pgtOwnerId`, `#pgtSupplier`, `#requestDate`, `#paymentDate`), o botão Confirmar do calendário e o resultado esperado de cada caso, e até uma divergência com a PBI (a tag "Responsável pelo ID" não tem destaque no hover, decisão da PO).
- Etapa 2 (agente em outra máquina, sem o repositório): ler diff e arquivos pela API do Bitbucket com um token de leitura no agente. Ainda não feita.
