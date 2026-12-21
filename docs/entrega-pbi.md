# Roteiro: desenvolver uma PBI e entregar aos poucos (para o Claude seguir)

Use quando o usuário disser algo como "vou desenvolver a PBI 123456, entrega até 18/01". Este arquivo é a **única cópia** do roteiro; a skill `entrega-pbi` (instalada por `scripts/instalar-skill.sh`) só manda ler isto. Funcionamento da automação: [entrega.md](entrega.md).

Variáveis: `<pbi>` número da PBI, `<X>` data limite (AAAA-MM-DD), repositório `~/code/vulcano` (remote `bitbucket`, base `bitbucket/homolog`), automação em `/home/alexandre/code/tens automação/scripts/entrega.py`.

## 1. Começo (antes de codar)
1. Se faltar o número da PBI ou a data X, **pergunte**. Não adivinhe.
2. Leia a PBI e as tarefas filhas no Azure (`scripts/azdo.py`; para tarefas, `item <id>`). Confira: tarefas suas, em aberto, **com horas (Original Estimate)** e uma tarefa de **review e testes** (título com "review") por último. Se faltar alguma, avise o usuário (as tarefas são criadas no Azure como o time já faz).
3. Calcule os dias úteis de amanhã até X (uma tarefa por dia, a review no dia X). Se não couber, avise já.
4. `git fetch bitbucket` e crie a branch de trabalho `pbi/<pbi>-<slug>` a partir de `bitbucket/homolog`, **sem upstream e sem push**.

## 2. Desenvolvimento
- Desenvolva e teste normalmente. Trabalhe em blocos que fecham sozinhos (um assunto por commit): isso é o que permite dividir no fim. Anote, a cada bloco, a que tarefa do Azure ele pertence.

## 3. "Terminei" (frase sugerida na tela: "terminei a PBI, divida pelas tarefas e carregue a entrega") (dividir pelas tarefas que já existem)
1. Renomeie a branch completa para `wip/<pbi>-completo` (guarda tudo) e recrie `pbi/<pbi>-<slug>` **igual a `bitbucket/homolog`** (as partes entram nela pelos PRs; ela não pode conter o código pronto).
2. Para cada tarefa de código, na ordem em que o código pode entrar: crie `task/<id>-<slug>` a partir de `bitbucket/homolog` com **só os commits/arquivos dessa tarefa**. Mensagem do commit: `<título da tarefa> [<id>]`, sem linhas de atribuição.
3. Conferir antes de entregar: (a) juntar todas as `task/*` numa branch temporária e comparar com `wip/<pbi>-completo` (`git diff` tem que ser **vazio**); (b) rodar os testes/lint/build em cada parte, na ordem. Se uma parte não funcionar sozinha ou duas tarefas mexerem nas mesmas linhas, **avise o usuário** e proponha unir tarefas; não force.
4. Nunca dê `git push` à mão nem `--force`: quem envia é a automação.

## 4. Carregar a entrega
1. `python3 "/home/alexandre/code/tens automação/scripts/entrega.py" nova <pbi> <X>`: lê as tarefas no Azure, acha as branches `task/<id>-*` e monta o calendário. Fica **desligada e em simulação**. Se ela recusar (tarefa sem horas, sem branch, poucos dias), corrija a causa e repita.
2. Mostre ao usuário o calendário que ela imprimiu (dia de cada tarefa, horas, review no dia X) e **espere a aprovação explícita**.
3. Só então (frase do usuário: "calendário aprovado, pode ligar a automação"): `python3 ".../entrega.py" ligar` (passa para o modo REAL). Diga ao usuário onde acompanhar: `http://127.0.0.1:8765/entrega`.

## O que a automação faz depois (sem o Claude)
Uma tarefa por dia: In Progress de manhã → PR para a branch da PBI no fim do dia (tarefa On Hold com o link e "aguardando aprovação") → merge com 2 aprovações e Done com as horas → próxima no dia seguinte. A review vira Done no dia X e abre os PRs da branch da PBI para develop e homolog; a PBI vai para Deploy HML. O texto do Horômetro do dia inclui os PRs e merges.
