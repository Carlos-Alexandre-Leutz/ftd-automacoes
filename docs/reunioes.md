# Reuniões de hoje e aviso de reunião

## O que faz

Tela `/reunioes` com a agenda do Outlook (link `.ics` publicado), botão **Entrar** nas reuniões do Teams. O job de 1 minuto avisa antes de cada reunião.

## Código

`scripts/agenda.py` (lê o `.ics`), `scripts/reunioes.py` (aviso), `scripts/reunioes.html`, rota `/api/meetings`, chamada em `tick.py`.

## Regras da agenda (`agenda.py`)

- Fonte: `AGENDA_ICS_URL` (segredo; **trate como senha**). Sem ele, lista vazia.
- Entende eventos únicos e repetições `DAILY`/`WEEKLY` (`INTERVAL`, `BYDAY`, `UNTIL`, `COUNT`, `EXDATE`); MONTHLY/YEARLY só a primeira ocorrência.
- **Ignora** dia inteiro, cancelados e recusados (`PARTSTAT=DECLINED`).
- Fusos do Windows mapeados (`WIN_TZ`); fuso desconhecido assume o do computador.
- Cache do `.ics` (`agenda.CACHE`); o "Testar" em Configurações apaga o cache.

## Regras do aviso (`reunioes.avisar`)

- Avisa **uma vez por reunião**, `MEETING_ALERT_MINUTES` (padrão 5) antes, com **toque de chamada 3 vezes** (`phone-incoming-call`), notificação crítica.
- Estado em `runs/reunioes.json`, só do dia de hoje.
- Agenda fora do ar **não pode atrapalhar** o resto do job (try/except no `tick.py`).
- Funciona mesmo com `REVIEW_PRS` desligado (o job existe para isso também).

## Texto de reuniões para o Horômetro

`horometro.montar` inclui "Reuniões: título (início–fim)". Ver [horometro.md](horometro.md).
