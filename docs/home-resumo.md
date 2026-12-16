# Home e Resumo do dia

## O que faz

Home (`scripts/home.html`) reúne PRs, tarefas em andamento, reuniões que faltam hoje, mensagens do Teams e os últimos dias do Horômetro. No topo, o **Resumo do dia** (`scripts/resumo.py`, **sem IA, só regras**), montado sozinho quando o painel sobe (`/api/resumo`, cache de 1 min).

## "O que fazer hoje" (`resumo.hoje`) — ordem

1. **Bugs** atribuídos a você, urgentes primeiro (prioridade 1 ou severidade começando por 1/2 → texto "URGENTE: priorizar o bug…").
2. Tarefas **em andamento** (estado contém progress/desenvolvimento) → "Continuar a tarefa…".
3. **PRs** para revisar (vindos do que o painel já sabe).
4. **Mensagens do Teams** não vistas → "Responder <quem> no Teams".
5. **Preparação para cada reunião que ainda falta** (fim > agora), ignorando almoço/intervalo; reunião "daily" ganha "leve o resumo de ontem".
6. Se nenhuma tarefa em andamento: sugere **começar** uma `To Do/New/Planejado`.

Itens parados há muito tempo são ignorados (`recente`): bugs 120 dias, outras tarefas 45 dias.

## "O que fiz ontem"

Último dia útil (segunda → sexta; `horometro.dia_anterior`): tarefas fechei / continuei / iniciei (`azdo.day_activity`), PRs revisados e reuniões (sem almoço). Botão **Copiar para a daily**.

## Regras

- Sem IA e sem escrever em nada externo: só lê.
- Falha de Teams ou agenda não pode quebrar o resumo (try/except em cada fonte).
- Rótulos de dia: "segunda, 15/12" etc. em português.
- Home mostra os últimos 4 dias do Horômetro (hoje + 3 úteis) com texto e se já foi enviado (cache de 2 min).
