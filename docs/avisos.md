# Avisos: notificações, sons, lembretes e bolinhas

## Código

`scripts/notify.py` (`send`, `pr_event`, `remind_due`, `mark_read`, `tocar_teams`), `scripts/events.py` (registro), `scripts/nav.js` (bolinhas e caixa do Teams). Estado: `runs/notify.json`, `runs/read.json`, `runs/events.jsonl`, `runs/heartbeat.json`.

## Regras

- Notificação com `notify-send -u critical` (aparece mesmo em "Não perturbe" e fica até fechar). Som com `pw-play` (`/usr/share/sounds/freedesktop/stereo/`). **Aviso nunca derruba o job** (exceções engolidas).
- Sons por tipo (**cada tipo tem som próprio, não misturar**):

| kind | Som | Vezes |
|---|---|---|
| `novo`, `manual`, `lembrete` (PR) | alarm-clock-elapsed | 2 |
| `aprovado` | complete | 1 |
| `reuniao` | phone-incoming-call | 3 |
| `teams` | message-new-instant (ou `TEAMS_SOUND`) | 2 (1 ao chegar) |
| `bug_novo` | bell | 2 |
| `bug_inicio` | service-login | 1 |
| `bug_fim` | window-attention | 2 |
| `bug_lembrete` | dialog-warning | 2 |

- **Lembretes são limitados**: PR em revisão manual = **um** lembrete (marca `reminded` antes de enviar); Teams = **um** por conversa; bug pronto = até **3**, de `BUG_REMIND_MINUTES` em `BUG_REMIND_MINUTES`. Quem já abriu o PR/bug no painel (`mark_read`) não é lembrado. Antes de lembrar de PR, confere se ele continua pendente.
- O lembrete de PR roda **antes do lock** do review, para não esperar um review longo.
- **Bolinha vermelha** nas abas PRs e Minhas tarefas quando há novidade (`/api/badges`, que também entrega o token). PRs: avisados e ainda não abertos, e que seguem abertos.
- Intervalos configuráveis em minutos (mínimo 1, vale na hora): `PR_CHECK_MINUTES`, `MEETING_ALERT_MINUTES`, `TEAMS_REMIND_MINUTES`, `PR_REMIND_MINUTES`, `BUG_REMIND_MINUTES`.
- Eventos: `events.emit(kind, pr, msg, detail)`; o painel monta o checklist de etapas de cada PR a partir deles. `heartbeat` = "job vivo".
