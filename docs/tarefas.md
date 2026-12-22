# Minhas tarefas (tela `/tarefas`)

## O que faz

Quadro da sprint atual no Azure Boards (To Do, In Progress, On Hold, Done), agrupado por PBI ou Bug. Arrastar move a tarefa, lança horas e mostra a descrição completa (`/api/item/<id>`). **Tudo é gravado no Azure Boards.**

## Código

`scripts/tarefas.html` (tela), `scripts/azdo.py` (`sprint_board`, `move_item`, `log_hours`, `add_comment`, `item_detail`), `scripts/dashboard.py` (`task_action`, `my_tasks`, `new_task_ids`).

## Regras

- **Layout do quadro**: a primeira coluna, "Item", mostra o card do PBI ou Bug de cada grupo (título abre a descrição, `#id ↗` abre no Azure); depois vêm as 4 colunas de estado.
- **Grupos**: tarefa com pai é agrupada pelo pai. Item sem pai que seja PBI **ou Bug** vira o próprio grupo; o resto cai em "Sem PBI vinculado".
- **Recolher**: a setinha ▾/▸ no cabeçalho do grupo esconde ou mostra as tarefas dele. O estado fica só no navegador (`localStorage`, chave `ftd-lanes`) e não vai para o Azure.
- Estados aceitos: `To Do`, `In Progress`, `On Hold`, `Done`. Outro valor é recusado.
- **Para `Done` as horas gastas são obrigatórias**: vão antes para *Original Estimate* e *Remaining Work* (`azdo.move_item`).
- **Lançar horas** (`/api/hours/<id>`): entre 0,1 e 24 h; soma ao *Completed Work*, abate do *Remaining Work* (nunca abaixo de 0) e, se houver texto, comenta na tarefa com "(+N h registradas)".
- Comentários no Azure escapam HTML e viram `<br>`.
- Falha 401/403 → mensagem "o token precisa de Work Items (Read & write)".
- Depois de mover/lançar, o cache do quadro é invalidado.
- Consulta do quadro em cache de 60 s e pré-aquecida (`aquecer`).
- **Bolinha vermelha** na aba: itens que apareceram para você desde a última vez que abriu a tela (`/api/tasks/seen`); a primeira leitura só marca o que já existe.
- Itens `Product Backlog Item` não entram na atividade do dia (Horômetro/ontem); ver [horometro.md](horometro.md).
- Títulos exibem sem o prefixo `[TEC...]`.

## Config

`AZDO_ORG`, `AZDO_WORK_PROJECT`, `AZDO_TEAM` (link do board), `AZDO_PAT` com Work Items Read & write.

## PBIs fora da sprint (acompanhar)
`~/.config/ftd-automacoes/acompanhar.json`: lista `[{"pbi": 228218, "ate": "2026-12-31"}]`. Suas tarefas filhas dessas PBIs entram no quadro (e, portanto, em Resumo e Horômetro) até a data `ate`, mesmo fora da sprint (`azdo.acompanhar`). `entrega.py nova` inclui a PBI sozinho, com o prazo da entrega.
