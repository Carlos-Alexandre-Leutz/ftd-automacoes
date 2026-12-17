# Orçamento do limite de 5 horas do plano (`scripts/orcamento.py`)

As automações (PRs, correção/teste de bugs, QA) não podem comer o limite todo quando você está fora. O painel mede a **% real** das 5 h e bloqueia.

## De onde vem a %
`GET https://api.anthropic.com/api/oauth/usage` (a mesma fonte do `/usage` do Claude Code; rota interna, **não documentada**: pode mudar) com o login do Claude Code em `~/.claude/.credentials.json`. O token só é lido em memória e vai só para a API da Anthropic. Leitura em cache de 45 s. Login expirado: abra o `claude` uma vez (ele renova). Sem leitura, o guarda **não trava** as automações (a barra mostra "sem leitura"); o corte por tokens de cada execução continua valendo.

## Regras (configuráveis na barra do painel, canto direito do menu; `~/.config/ftd-automacoes/orcamento.json`)
- **Reserva** (padrão 30): % do limite que as automações nunca tocam (Horômetro, chat, uso manual). Plano em ≥ 100 − reserva = automações bloqueadas.
- **Cota** (padrão 40): % do limite de cada janela de 5 h que as automações podem gastar. A % que sobe **enquanto há alguma automação rodando** conta como delas (`rodando()`; aproximado: se você usar o chat ao mesmo tempo, entra na conta).
- **Passo** (padrão 10): aviso (notificação e som) a cada N% gastos pelas automações.
- **Pausar**: nenhuma automação começa nem continua.
- Janela nova de 5 h (o plano informa a hora): a conta das automações zera.

## Onde o guarda atua
- Antes de começar: `tick.py` (PRs: o PR fica pendente e entra sozinho quando liberar; bugs novos esperam), `bugs.claude_turn` e `bugs._claude_json` (correção e teste na tela), `review.ask_model`, `qa/engine._copilot` (QA, também o botão manual; o escape é subir a cota/baixar a reserva na barra).
- No meio da execução: a cada mensagem do Claude (bugs e QA) confere de novo e **corta** se passou. No QA os casos que não rodaram viram "não deu para validar: parou pelo limite do plano"; rode de novo depois (só os pendentes). Na correção de bug a sessão fica guardada.
- Não passam pelo guarda: chat do painel e Horômetro.
- O agente avulso do QA (sem painel) não tem este guarda (só o corte por tokens).

## Barra do painel
Canto direito do menu: `5 h: 20% usado · 80% livre`, barra, janela `11:40–16:40 · renova em 2h36`. Clique: ajustes, quanto as automações gastaram e se estão bloqueadas. Só no painel local (não aparece no site).
