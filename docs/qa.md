# FTD automações QA (pasta `qa/`)

Parte **separada** do painel: qualquer pessoa com plano **GitHub Copilot pago** cadastra os próprios dados e testa PBIs/bugs em um ambiente. Não depende do painel nem do `.env` do dono do projeto. **Mantenha este arquivo atualizado a cada mudança em `qa/`.**

## Como funciona (site + agente no PC de cada pessoa)

- **Site** (`qa/index.html`, publicado em `.../ftd-automacoes/qa/` pelo workflow `pages.yml`): só a tela. Não guarda nada.
- **Agente** (`qa/server.py`): roda no PC de quem usa, em `127.0.0.1:8790`, e faz tudo: lê a PBI, entra no ambiente, Copilot testa, prints, comentário. O site fala com ele pelo navegador (CORS só para `QA_WEB_ORIGINS`, padrão o site do GitHub Pages; o Chrome pede permissão de rede local). Se o agente não responde, o site mostra **Baixar instalador**.
- **Instaladores** (gerados por `qa/empacotar.sh`; sem administrador; baixam Node, Chromium do Playwright, Copilot CLI; Windows também baixa Python embutido; o agente inicia sozinho com o PC):
  - Linux: `instalar-ftd-qa.sh` (serviço `systemd --user`), dados em `~/.local/share/ftd-qa`.
  - Windows 10/11: `instalar-ftd-qa.cmd` (duplo clique; tarefa agendada "FTD automacoes QA"), dados em `%LOCALAPPDATA%\ftd-qa`, config em `%APPDATA%\ftd-qa`.
  - Mac: ainda não.
- Desinstalar: `desinstalar.sh` / `desinstalar.ps1`.

## Uso

1. **Configuração (uma vez, manual):** token do Azure DevOps (PAT, Work Items Read & write) e token do GitHub com "Copilot Requests" (plano Copilot pago da pessoa). A tela traz, em cada campo, o passo a passo "Como pegar este token".
2. **Testar:** link da PBI (uma por vez; não há teste de várias PBIs ao mesmo tempo, por decisão do dono), link do ambiente, login e senha do ambiente.
3. O Copilot testa na tela (Playwright MCP) e devolve requisitos, problemas e uma recomendação.
4. **Veredito no formato do review de PR** (`engine.decide`, nunca mais permissivo que o modelo): requisito `nao_atendido` ou problema de severidade alta/média → **reprovado (pedir alteração)**; requisito não confirmado ou sem requisitos → **inconclusivo (conferir manualmente)**, que nunca vira aprovado; só **aprovado** se todos os requisitos foram vistos na tela e não há problema. Textos curtos (requisito até 12 palavras, evidência até 20, problema até 25).
5. **Publicar** (botão, com confirmação): anexa os prints usados como evidência e comenta na PBI a avaliação como QA (veredito, por quê, o que foi testado, requisitos com prints, pontos de atenção, próximo passo).

## Tela (mesmo padrão da tela de Bugs)

Cada teste é um item da lista, com etiqueta (aprovado, reprovado, inconclusivo, testando, erro): o que foi escrito na PBI, **conversa com o Copilot** (o que ele está fazendo e os seus comandos), o bloco de veredito ("Para conferir"), resumo, requisitos com prints, pontos de atenção, todos os prints e o **passo a passo**. No chat, **Enviar** refaz o teste seguindo o comando (entra na fila se já há um teste rodando), **Interromper e enviar** corta o teste atual e **Parar** encerra. Cada comando é um novo turno do Copilot (`copilot -p` não aceita mensagem no meio do teste). Prints de cada turno começam com `t<N>-`.

Local sem instalar: `python3 qa/server.py` (Node 18+ e `cd qa && npm install && npx playwright install chromium`).

## Regras

- **Nada vai ao Azure sozinho.** O comentário só é publicado pelo botão. Não altera a descrição nem o estado da PBI.
- **A senha do ambiente nunca vai ao LLM nem é gravada:** só `qa/login.js` a usa para entrar e salvar a sessão; o Copilot recebe o navegador já logado, limitado à origem do ambiente (`--allowed-origins`).
- **Login no ambiente:** `login.js` preenche usuário/senha e **clica** no botão de entrar (espera ele habilitar; Enter não envia no `qa-vulcano`, que usa reCAPTCHA invisível). A sessão é guardada em `~/.config/ftd-qa/sessoes/<host>.json` e reaproveitada nos próximos testes. A caixa **Entrar eu mesmo no navegador** abre uma janela para a pessoa fazer o login (captcha ou segundo fator); o sistema não tenta burlar captcha.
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
