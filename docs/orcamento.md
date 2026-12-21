# Orçamento do limite de 5 horas do plano (`scripts/orcamento.py`)

As automações (PRs, correção/teste de bugs, QA) não podem comer o limite todo quando você está fora. O painel mede a **% real** das 5 h e bloqueia.

## De onde vem a %
`GET https://api.anthropic.com/api/oauth/usage` (a mesma fonte do `/usage` do Claude Code; rota interna, **não documentada**: pode mudar) com o login do Claude Code em `~/.claude/.credentials.json`. O token só é lido em memória e vai só para a API da Anthropic. O endpoint devolve **429** se for consultado muito: o painel lê no máximo **a cada 5 min** (15 min de espera depois de um 429, mantendo a última leitura). Login expirado: abra o `claude` uma vez (ele renova). 

## Regras (configuráveis na barra do painel, canto direito do menu; `~/.config/ftd-automacoes/orcamento.json`)
- **Cota do FTD automações** (padrão 40; o dono usa 15): % do limite de cada janela de 5 h que o FTD automações pode gastar. O resto (100 − cota) é **seu** (Horômetro, chat, desktop) e o FTD não toca. Chegou na cota = bloqueado até a janela renovar (ou você subir a cota). Plano em 100% também bloqueia.
- **Contas separadas:** a % que sobe **enquanto há alguma automação rodando** conta no FTD (`auto_gasto`, via `rodando()`); a que sobe sem nenhuma rodando conta como sua (`fora_gasto`), e o que já estava usado quando o painel começou a medir a janela também conta como seu. Aproximado: se você usar o chat enquanto uma automação roda, aquele trecho entra na conta do FTD.
- **Passo** (padrão 10): aviso (notificação e som) a cada N% que o FTD gastou.
- **Pausar**: o FTD automações não começa nem continua nada.
- Janela nova de 5 h (o plano informa a hora): as contas zeram.

## Entre uma leitura e outra: estimativa por tokens
- Cada mensagem do Claude de uma automação soma seus tokens de contexto (`registrar_tokens`). O gasto do FTD = o medido + `tokens desde a última leitura × k`, onde `k` = % do limite por 1 M de tokens (começa em 20 (medido em 17/12: ~0,09 M tokens de um caso do QA custaram ~1,9% do plano) e **recalibra sozinho** a cada leitura: sempre entre 1 e 40). É isso que corta a tempo, sem consultar o endpoint a toda hora. A barra mostra `~` quando o valor inclui estimativa.
- Sem leitura nenhuma (login expirado, 429), a cota continua valendo pela estimativa; só o limite de 100% do plano deixa de ser conferido.

## Janela vencida
Quando a hora de renovar (`fim`) passa, o painel zera sozinho (plano 0%, FTD 0%, seu uso 0%, avisos e bloqueio limpos), mesmo que a leitura da API falhe (login expirado etc.). A barra mostra "janela nova começa no próximo uso" até a próxima leitura trazer a janela nova de 5 h.

## Histórico
Cada leitura do plano vira uma linha em `runs/orcamento-historico.jsonl` (`ts`, `fim` da janela, `pct`, `ftd`, `fora`, `semana`), para ver o gasto ao longo das horas.

## Agente avulso do QA
O agente `ftd-qa` (a aba QA do site roda nele) carrega o `orcamento.py` do repositório (`FTD_REPO`, padrão `~/code/tens automação`) e divide o mesmo estado do painel. Em outra máquina, sem o repositório, ele fica sem o guarda do plano (só o corte de 0,5 M tokens por caso).

## Onde o guarda atua
- Antes de começar: `tick.py` (PRs: o PR fica pendente e entra sozinho quando liberar; bugs novos esperam), `bugs.claude_turn` e `bugs._claude_json` (correção e teste na tela), `review.ask_model`, `qa/engine._copilot` (QA, também o botão manual; o escape é subir a cota/baixar a reserva na barra).
- No meio da execução: a cada mensagem do Claude (bugs e QA) confere de novo e **corta** se passou. No QA, **estourou um limite (cota, plano, 1,2 M tokens somados do teste todo) o teste inteiro para**; estourar só o limite do próprio caso (0,5 M tokens ou passos) marca esse caso como "não deu para validar" e segue nos outros** e os casos que não rodaram viram "não deu para validar: parou pelo limite do plano"; rode de novo depois (só os pendentes). Na correção de bug a sessão fica guardada.
- Não passam pelo guarda: chat do painel e Horômetro.
- O agente avulso do QA (sem painel) não tem este guarda (só o corte por tokens).

## Barra do painel
Canto direito do menu: `FTD: 12% de 40% · livre 28%` e uma barra de 100% do limite em 4 cores: verde escuro = o que o FTD já gastou, verde claro = ainda livre para o FTD, amarelo forte = seu uso por fora, amarelo claro = reservado para você (o FTD não toca); depois o plano todo e a janela `11:40–16:40 · renova em 2h36`. Clique: ajustes (cota, passo, pausar) e o detalhe das contas. Aparece também no **site** (tablet/celular): `/api/orcamento` é rota publicada (`PUBLICAR`/`PUBLICADOS`, atualiza a cada ~15 s) e ajustável pelo site (`PEDIDOS_OK`, sem código do autenticador: só ações que alteram código pedem, veja [chat.md](chat.md)). O computador precisa estar ligado com o painel rodando.
