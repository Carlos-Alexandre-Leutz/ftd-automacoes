# Entrega automática de PBI (tela Entrega)

Entrega uma PBI dividida em tarefas diárias, sem você precisar ligar o computador para cada passo, e mostra tudo na tela `/entrega`.

## Fluxo
1. **Início do dia útil:** a próxima tarefa de código vai para **In Progress** (horário sorteado dentro de `janela_inicio`, padrão 08:30–09:30).
2. **Fim do dia:** (≥ 2 h depois do início, horário sorteado em `janela_pr`, padrão 17:00–17:45) a branch da tarefa é enviada ao Bitbucket (sem `--force`), abre-se o **PR da tarefa para a branch da PBI** e a tarefa vai para **On Hold** com o comentário com o link do PR e "aguardando aprovação".
3. **Com 2 aprovações** (de pessoas que não são o autor) o PR é **mesclado** na branch da PBI e a tarefa vai para **Done** com as horas do plano: primeiro o Done (`move_item`, que grava as horas em Original Estimate e Remaining Work, exigidas pelo Azure) e só depois `log_hours` (Completed Work += horas, Remaining Work baixa). Nessa ordem, um Done que falha não soma horas a cada nova tentativa.
4. **Emenda:** quando a anterior é concluída (merge e Done), a seguinte vai para **In Progress** na hora, antes das 20:00, sem esperar a janela da manhã nem a data do calendário. Se a conclusão for depois das 20:00 ou em dia sem execução, ela começa no próximo dia útil, na janela da manhã. Quando começa no mesmo dia da conclusão da anterior, o PR dela (ou o Done da review) só sai a partir do dia útil seguinte, no horário da tarde. O calendário (`agenda`) só controla o início da 1ª tarefa.
5. Depois das tarefas de código, a tarefa de **review/testes** (tipo `review`, sem PR): In Progress no início do dia, Done com as horas no fim.
6. **Final:** abre PR da **mesma branch da PBI** para `develop` e outro para `homolog` (sem branch `-dev`), e move a PBI para **Deploy HML**.

Só roda em dias úteis (seg–sex, fora `folgas`). Na primeira vez que é ligada, a 1ª tarefa começa e abre o PR na hora (sem esperar os horários); as demais seguem a rotina. Tolera o computador desligado: ao ligar, o job de 1 minuto retoma de onde parou (cada passo é idempotente: reaproveita PR aberto igual).

## Entrega nova (a partir das tarefas do Azure)
- `scripts/entrega.py nova <pbi> <AAAA-MM-DD>` lê as tarefas filhas da PBI (suas, não removidas, com Original Estimate; a de título "review" fica por último, sem PR), acha as branches locais `task/<id>-*` e a `pbi/<pbi>-*`, e monta o **calendário**: uma tarefa por dia útil de amanhã até o prazo, espalhadas, com a review no dia do prazo. Fica desligada e em simulação; `ligar` passa para REAL. A entrega anterior é arquivada em `~/.config/ftd-automacoes/entregas/`. Recusa se não couberem as tarefas nos dias, se faltar horas/branch, ou se já houver entrega em andamento (`--forcar`).
- Botão **Pular hoje** (tela): a automação não age hoje e o calendário é recalculado. Atrasos se recuperam sozinhos (a tarefa começa assim que a anterior termina).
- A tela traz o card **Como usar** com as frases de iniciar, finalizar e liberar (botão Copiar) e avisa se a skill não está instalada neste computador.
- Roteiro para o Claude seguir no chat: [entrega-pbi.md](entrega-pbi.md); skill `entrega-pbi` instalada por `scripts/instalar-skill.sh`.
- **Horômetro:** PRs abertos, merges e PRs finais da entrega entram no texto do dia em 1ª pessoa (sem citar a automação), via `entrega.frases_do_dia`.

## Chaves (na tela)
- **Ligada/Desligada** (padrão desligada). **Simulação/REAL** (padrão simulação: só registra "faria agora…", não mexe em nada). Trocar para REAL pede confirmação.
- **Parada ("preciso de você")**: conflito, PR recusado, merge recusado (token sem `write:pullrequest`, restrição da branch), branch sem commits. A automação para, avisa por notificação e só continua em "Tentar de novo". Erro de rede/API não para: tenta de novo em 10 min.

## Onde está
- `scripts/entrega.py` (regras e passada `rodar()`, chamada por `tick.py` a cada minuto antes do lock), `scripts/entrega.html`, rotas `GET/POST /api/entrega` no `dashboard.py` (**só pela tela local**, fora do site/painel web), helpers `find_open_pr`, `approvals` e `merge` em `scripts/bitbucket.py`.
- Plano e estado em `~/.config/ftd-automacoes/entrega.json` (fora do git): `plano` (PBI, branches, horas, janelas, `aprovacoes`, `folgas`, `repo` local e `remote`), `passos`, `final`, `dias` (horários sorteados) e `eventos` (a linha do tempo da tela). Para outra PBI, edite o `plano` nesse arquivo.
- Os commits ficam prontos nas branches locais do clone indicado em `plano.repo` (padrão `~/code/vulcano`); a automação **não cria nem altera código**, só envia as branches.

## Regras
- Exceção documentada a "nada é enviado sozinho": com a chave **REAL** ligada, move tarefas, envia branches, abre e mescla PRs e move a PBI. Não vale nada enquanto a chave estiver em simulação ou desligada.
- Descrição dos PRs no template do time: só "Descrição e link da task" e "Solução efetuada" são preenchidos; "Testes (Coverage)" e "Sonar" ficam com o texto original do template, sem comentário (`bitbucket.descricao_template`, vale também para os PRs de bugs).
- Nunca `push --force`; nenhum texto (PR, comentário) diz que foi criado automaticamente.
- Revisores dos PRs (`plano.revisores`, padrão Rodolfo e Bonetti): entram como revisores, mas o merge não depende deles.
- Merge só com o número de aprovações do plano; PR recusado para a automação.

## Em outro computador (quem baixa o repositório)
Vem do git: `scripts/`, `docs/` e o texto da skill (`docs/skills/entrega-pbi/`). **Não** vem e precisa ser feito: configurar `.env` (Azure e Bitbucket, aba Configurações), ter o clone do Vulcano em `plano.repo`, instalar os serviços (README) e rodar `scripts/instalar-skill.sh`. O `entrega.json` (plano e estado) é local; o plano padrão traz a PBI 228218 como exemplo, desligado: use `entrega.py nova` para carregar a sua.
