# Teams: caixa, ouvinte, extensão e fila de envio

Sem API do Teams (exigiria aprovação da TI). Tudo vem das **notificações que o Teams já mostra no seu desktop** e de uma extensão do Chrome.

## Peças

| Peça | Arquivo | Função |
|---|---|---|
| Ouvinte | `scripts/teams_listener.py` (serviço `ftd-teams`) | lê notificações por D-Bus (`busctl --user monitor`, `org.freedesktop.Notifications.Notify`), filtra app Chrome/Chromium/Brave/Edge/Teams e texto `teams|microsoft` (`TEAMS_MATCH` troca o filtro) |
| Armazenamento | `scripts/teams.py` | `runs/teams.json` (com `flock`), conversas, contagem, visto, lembrete |
| Caixa | `scripts/nav.js` | caixa no canto inferior direito: texto, **Visto**, **Abrir no Teams** |
| Extensão | `extensao-chrome/` (`manifest.json` v1.1, `content.js`, `background.js`) | sinal de leitura, envio pedido pelo painel, botão de IA |
| Fila de envio | `scripts/outbox.py` | `runs/teams-outbox.json` |

## Regras

- O ouvinte **só lê** notificações do próprio desktop; não usa login nem API. Guarda as últimas 100 em `runs/notif-raw.jsonl` (para ajustar o filtro).
- Notificação duplicada em 3 s é ignorada. O Chrome já mostra o aviso; o painel só toca o som do Teams (`notify.tocar_teams`).
- Prévia escondida pelo Teams vira "Nova mensagem (o Teams esconde a prévia…)". Para ver o texto, ligar "Show message and content previews in notifications" no Teams.
- Conversa **não vista há mais de 12 h** vira vista sozinha (o Teams novo não manda contagem no título, então a extensão não consegue marcar; sem isso a caixa ficava com mensagens antigas).
- Conversa vista e com mais de 3 dias some da lista; lista limitada a 30.
- **Um único lembrete** por conversa não vista em `TEAMS_REMIND_MINUTES` (padrão 5): marca `reminded` antes de avisar. O ouvinte checa a cada 30 s.
- **Sinal da extensão** (`/api/teams/signal`): só número de não lidas do título da aba `(N)`, se a aba está em foco e o título. **Nenhum conteúdo de conversa.** 0 não lidas = tudo visto **só se o título da aba trouxer `(N)`** (o Teams novo, `teams.cloud.microsoft`, não mostra contagem no título; sem ela tudo era marcado como visto na hora e a caixa/Home ficavam vazias, sem som de lembrete); aba em foco no chat de alguém = essa conversa vista. Sem a extensão o lembrete tocaria mesmo após responder.
- Teams precisa estar aberto no Chrome com notificações permitidas. URL em `TEAMS_URL`.

## Extensão do Chrome

- Instalar em `chrome://extensions` > Modo do desenvolvedor > Carregar sem compactação > `extensao-chrome`. Recarregar após atualizar o projeto.
- Permissões: só `http://127.0.0.1:8765/*`, `alarms`, `storage`; content script só nas páginas do Teams. **Só fala com o painel local.**
- O painel só aceita a extensão (Origin `chrome-extension://`) nas rotas `/api/teams/signal`, `/api/assist`, `/api/meeting/chunk`, `/api/outbox/claim`, `/api/outbox/done`, sempre com `X-Token` (lido de `/api/badges`; no 403 renova o token).
- Seletores do Teams usados (`data-tid`: `ckeditor`, `newMessageCommands-send`, `chat-pane-item`, `chat-pane-message`, `message-author-name`, `chat-title`) **mudam com o Teams**: se parar, inspecione a estrutura, não o conteúdo.

## Fila de envio (mensagens que o painel pede)

Hoje: aviso de bug liberado para teste ([bugs.md](bugs.md)).

- O painel **só enfileira**; a extensão envia na sua sessão (abre `teams.microsoft.com/l/chat/0/0?users=<e-mail>&message=<texto>` numa aba própria sem foco, envia e fecha). Consulta a fila a cada 30 s.
- **Entrega única**: `pendente` → `enviando` → `enviado|falhou`. Se a extensão pegar e não confirmar em 5 min, vira `falhou`; **nunca reenvia sozinha** (para não duplicar). Timeout da aba: 2 min. Só e-mails válidos como destino.
- Envio confirmado quando a caixa de mensagem esvazia.
- Guarda as últimas 200 entradas.

## Sons

Ver [avisos.md](avisos.md). `TEAMS_SOUND` (opcional, `.wav/.ogg`) troca o som.
