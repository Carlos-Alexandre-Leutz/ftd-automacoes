# IA no Teams: resumir, sugerir resposta e reuniões

**Estado:** etapas 1 e 2 implementadas (`scripts/assist.py`, rota `/api/assist`, botão flutuante arrastável ✦ em `extensao-chrome/content.js`: *Resumir* e *Sugerir resposta*, que nunca enviam). Reuniões (`/api/meeting/chunk`, `runs/meetings/`) têm o backend em `assist.meeting_chunk`; a captura de legendas na extensão ainda não está pronta. Regras da seção 3 valem para tudo. Chaves: `TEAMS_AI`, `TEAMS_MY_NAME`, `MEETING_SUMMARY_MINUTES`. O restante deste arquivo é o plano original: confira o código antes de assumir que algo falta.

## 1. Estado atual do projeto (resumo)

"FTD automações": painel local (Python, só biblioteca padrão) em `http://127.0.0.1:8765`, que sobe sozinho com o PC (systemd de usuário, `scripts/install-services.sh`). Código em `scripts/`, extensão do Chrome em `extensao-chrome/`, configuração em `~/.config/ftd-automacoes/` (fora do git). Repositório privado no GitHub (`master`).

Telas: **Home** (resumo do dia: o que fazer hoje + o que fiz ontem para a daily), **PRs** (Azure DevOps e Bitbucket do Vulcano), **Minhas tarefas** (quadro da sprint, mover, horas, detalhe), **Reuniões de hoje** (calendário `.ics`), **Configurações** (todas as chaves; segredos nunca voltam para a tela). Avisos: som e notificação para PR, reunião (5 min antes, 3 toques), mensagem do Teams sem resposta (lembrete em 5 min). Horômetro: ao ligar o PC envia o texto do dia útil anterior como pendente.

Peças que importam para este plano:
- `scripts/dashboard.py`: servidor HTTP. POSTs exigem `X-Token` (aleatório a cada início, lido em `GET /api/badges`) e checam `Host`/`Origin`. A extensão do Chrome é aceita só em `/api/teams/signal` (Origin `chrome-extension://`).
- `scripts/teams.py` + `teams_listener.py`: conversas do Teams vêm das **notificações do Chrome** lidas por D-Bus (`busctl monitor`); estado em `runs/teams.json`. A extensão (`content.js`, `background.js`) só lê o **título da aba** (número de não lidas, foco, nome do chat) e avisa o painel quando você leu/respondeu.
- `scripts/review.py`: já chama o **Claude Code em modo não interativo** (`claude -p --output-format json --json-schema ... --tools "Read,Grep,Glob" --no-session-persistence`), contexto novo a cada chamada. É o modelo a copiar para resumos e respostas.
- Convenções: respostas curtas e objetivas em português; nada é enviado/publicado sem clique do usuário; commits sem linhas de atribuição; `.env` com valores entre aspas; consultas lentas ficam em cache (`azdo.cached`) e são pré-aquecidas (`dashboard.aquecer`).
- Lições: conexão ao Azure usa 4 s por endereço (um IP às vezes não responde); `AZDO_TEAM` etc. vivem em `~/.config/ftd-automacoes/.env`; o painel reinicia com `systemctl --user restart ftd-dashboard`.

## 2. O que o usuário quer

1. **Contexto do chat:** em chats com várias pessoas, entender o que aconteceu e **o que é para eu fazer**.
2. **Ajuda para responder:** quando alguém pergunta algo, propor uma resposta que eu edito e envio.
3. **Reuniões:** algo como transcrição que gere **um resumo a cada intervalo de tempo** durante a reunião.

## 3. Regras e restrições (decididas ou propostas)

- **Nunca enviar mensagem sozinho.** A IA só propõe texto; o envio é sempre um clique do usuário.
- A extensão só lê mensagens **quando o usuário clica** num botão (não monitora conversas em segundo plano).
- Usar o **Claude Code local** (`claude -p`), sem chave nova. O conteúdo vai ao Claude: **confirmar a política da empresa** antes de usar com conversas reais. Nada de conversa fica no git (`runs/` é ignorado).
- Reuniões: usar as **legendas ao vivo do Teams** (texto na tela). **Não gravar áudio** (privacidade, LGPD, política da empresa e consentimento dos participantes).
- Limitar tamanho: últimas N mensagens (ex.: 40) e/ou últimas N horas; descartar anexos e imagens.

## 4. Arquitetura proposta

```
Teams (aba do Chrome)
  content.js  -> lê mensagens/legendas do DOM (só ao clicar / com legendas ligadas)
  background.js -> POST http://127.0.0.1:8765/api/assist  (token + Origin da extensão)
Painel (dashboard.py)
  assist.py -> monta o prompt, chama `claude -p` (contexto novo), devolve texto
  runs/meetings/<id>.json -> blocos de legenda + resumos parciais
Volta ao Teams: caixa lateral com resultado + Copiar / Colocar no campo de mensagem
```

Endpoints novos (todos com token): `POST /api/assist` `{modo: "resumo"|"resposta", mensagens: [{autor, hora, texto}], dica?}` e, para reuniões, `POST /api/meeting/chunk` `{reuniao, linhas: [{autor, hora, texto}]}`, `GET /api/meeting/<id>`. Configurações novas: intervalo do resumo da reunião (minutos), tamanho máximo do contexto, liga/desliga da IA no Teams.

## 5. Etapas e critério de pronto

1. **Resumo do chat.** Botão "Resumir" injetado no Teams; resultado em até ~30 s com: decisões, pendências, o que é para mim. Pronto quando funcionar em um chat de grupo real e em um 1:1.
2. **Sugerir resposta.** Botão "Sugerir resposta" (com campo opcional de dica); proposta editável, Copiar e Colocar no campo. Nunca enviar.
3. **Reuniões.** Detectar reunião aberta + legendas ligadas, mandar blocos a cada ~30 s, resumo parcial a cada X minutos e final com ações; mostrar na Home/Reuniões e permitir levar ao texto do Horômetro.

## 6. Riscos e perguntas em aberto

- **Seletores do Teams** (nomes de elementos como `data-tid`) mudam: preciso inspecionar a **estrutura** da página com um chat/reunião aberto (não o conteúdo). O usuário ainda não autorizou olhar; perguntar antes.
- Política da empresa sobre enviar conteúdo de chats/reuniões a um serviço externo (Claude).
- Legendas exigem estar ligadas pelo usuário na reunião; podem não existir em algumas reuniões ou idiomas.
- Custo em uso do Claude: um resumo por clique, e na reunião um a cada X minutos (definir padrão, ex.: 10).
- Como localizar "o chat atual" de forma estável (título da aba traz o nome da conversa).

## 7. Como retomar

```bash
cd "/home/alexandre/code/tens automação"
git pull && cat README.md docs/CONTEXTO-TEAMS-IA.md
systemctl --user status ftd-dashboard ftd-teams   # painel e ouvinte do Teams
```
Abra o painel em http://127.0.0.1:8765 . Para testar a extensão: `chrome://extensions` > recarregar "FTD automações · ponte do Teams" depois de mudar `extensao-chrome/`.
