# Horômetro

## O que faz

Monta o texto do dia útil anterior a partir do Azure Boards, agenda e PRs, e o deixa **pendente** no site do Horômetro. Quem aceita o texto é o usuário, no site.

## Código

`scripts/horometro.py` (CLI: `texto [dia]`, `enviar [dia]`, `auto`), `scripts/config.py` (`save_connection`), rotas `/api/horometro/*` em `dashboard.py`, job `ftd-horometro.timer`.

## Regras

- **Chave só cria textos pendentes**; não lê nem altera o ponto. Conexão (`projectId`, `apiKey`, `uid`, `chave`) vem do prompt de "Conectar IA > Gerar conexão", salvo em `~/.config/ftd-automacoes/horometro.json` (600). O prompt inteiro serve. Segredo nunca volta para a tela.
- **Texto do dia** (`montar`): `Iniciei: …`, `Continuei: …`, `Fechei: … (iniciada e fechada no dia)`, `Reuniões: título (início–fim)`, `Revisei o(s) PR(s) …`. Máximo 2000 caracteres. Título sem `[TEC…]`; item com PBI mostra "(PBI n)", "(Bug n)" ou "(item n)".
- **Atividade** (`azdo.day_activity`): por histórico de revisões de estado; "iniciei" = entrou em progress; "continuei" = já estava em progress; "fechei" = foi para Done/Closed/Resolved no dia. Tarefa que teve progresso no dia e terminou em On Hold (PR aberto) conta como iniciei/continuei. Itens de PBIs em `acompanhar.json` entram mesmo fora da sprint ([tarefas.md](tarefas.md)). PBIs ficam fora.
- **Entrega automática** ([entrega.md](entrega.md)): PRs abertos, merges e PRs finais do dia entram como frases em 1ª pessoa ("Abri o PR #…", "Mesclei o PR #…").
- **PRs do dia**: eventos `approved` e `commented` de `runs/events.jsonl` naquele dia.
- **Envio automático** (`auto`, ao ligar o PC e pelo timer): só o **último dia útil** ainda não enviado (olha até 3 dias para trás, pula fim de semana, **envia um dia por execução**). Dia sem texto vira `vazio`. Falha de rede não marca como enviado (tenta de novo). Aviso "Horômetro atualizado" (som de conclusão) ao enviar.
- Estado dos dias enviados em `runs/horometro.json`. Botão **já preenchi** (`/api/horometro/mark`) marca um dia preenchido à mão para não enviar de novo.
- Envio manual (`/api/horometro/send`) usa o texto **já editado** pelo usuário. Texto vazio e data inválida são recusados. 403 do site = "gere uma nova conexão" (a antiga foi substituída).
- Reuniões do dia vêm do `.ics`; agenda fora do ar não impede o resto.

## Config

`HOROMETRO_URL` (padrão do site do projeto), conexão pela aba Configurações.
