# Bliss QA — ex-QA Copilot (pasta `qa-copilot/`)

Cópia **congelada** do FTD automações QA como estava na quarta, 16/12, às 16:24 (commit `007f9ce`), **antes** de o Claude Code virar motor. Funciona **só com o GitHub Copilot** (o plano gratuito serve), não usa o plano do Claude e não depende do painel nem do `.env`. É independente de `qa/` (a aba QA do painel, que usa Claude): não edite uma esperando mudar a outra.

## O que tem
- Tutorial "Primeira vez por aqui?" e, em cada campo, "Como pegar este token" (Azure DevOps e GitHub com "Copilot Requests").
- Instaladores para baixar: `instalar-ftd-qa-copilot.sh` (Linux) e `instalar-ftd-qa-copilot.cmd` (Windows), gerados por `qa-copilot/empacotar.sh`.
- Gera os casos de teste **pela PBI/Bug** (não lê Test Cases ligados no Azure); a execução para na revisão: dá para **editar, remover e adicionar casos** antes de "Aceitar e testar".
- Chat com o Copilot em cada teste.
- Comentário **editável com prévia e prints**: nada vai ao Azure sozinho, só pelo botão "Comentar na PBI", depois de revisar.
- **Motor opcional: Claude Code** (conta do plano), escolhido em Configuração → *Motor de IA*. O padrão é o Copilot e o caminho dele não muda: o motor Claude é o desvio `engine._claude`, chamado só quando `motor = "claude"` (`engine._copilot` despacha). Mesmo fluxo, prompts, veredito, prints, chat e comentário (o Claude devolve o mesmo bloco ```json). Com mais de um caso, **cada caso roda em sua própria chamada do Claude** (sessão curta, teto e passos próprios); o log mostra "Iniciou o caso N de M" e "Finalizou o caso N de M" e a conversa da IA aparece em frases em português ("Clicou em «…»"), não em JSON. No Copilot a sessão continua única para todos os casos. Caso que a IA não conseguiu verificar (teto de tokens, limite de passos, resposta ilegível ou "não verificável") sai com a mensagem "Teste manualmente: o teste automático não conseguiu porque …" e a tela mostra "Refazer só os não verificados" (e "com limite maior (2×)" quando o motivo foi tokens/passos, gastando mais do plano); os resultados dos casos que passaram são mantidos (`engine.refazer`, `POST /api/refazer/<id>`).
- Na revisão dos casos, cada um tem uma caixa de seleção: só os marcados rodam (os desmarcados ficam na lista, sem precisar remover; "Remover" continua existindo). O botão de rodar mostra quantos estão marcados.
- Item PBI ou Bug, cards de bug com editar/prévia/abrir no Azure.

## Onde abrir
**Fora do painel**, por decisão do dono (não tem aba nem rota no painel do FTD automações; não repassar pelo `dashboard.py`).
- **Local:** `python3 qa-copilot/server.py` (ou o serviço `ftd-qa-copilot` do instalador) e `http://127.0.0.1:8791`.
- **No site:** `https://carlos-alexandre-leutz.github.io/ftd-automacoes/qa-copilot/` (tela com o instalador para baixar; fala direto com o agente local na 8791). Só existe depois de um push na master (workflow `pages.yml`).

## Isolamento (para rodar junto do `qa/`)
| | `qa/` | `qa-copilot/` |
|---|---|---|
| Porta | 8790 | **8791** (`QA_PORT`) |
| Serviço Linux | `ftd-qa` | `ftd-qa-copilot` |
| Tarefa Windows | `FTD automacoes QA` | `FTD automacoes QA Copilot` |
| Dados | `~/.local/share/ftd-qa` | `~/.local/share/ftd-qa-copilot` |
| Config e tokens | `~/.config/ftd-qa` | `~/.config/ftd-qa-copilot` (cadastre os tokens de novo) |
| Site | `.../ftd-automacoes/qa/` | `.../ftd-automacoes/qa-copilot/` |

## Regras
- **Motor Claude (gasta o plano do Claude, por tokens; o Copilot cobra por tarefa):** `sonnet`, esforço baixo, `--system-prompt` curto, sem `CLAUDE.md`/memória/skills, só as ferramentas do navegador, sem chave de API (só `claude auth login` com conta claude.ai). Teto de **600 mil tokens por caso** (aviso em 2/3; passou, o caso é cortado e marcado como "não deu para verificar" e o teste segue para o próximo) e 40 passos por caso (`--max-turns`). Motivo: numa sessão única o contexto (~25 mil tokens) é relido a cada chamada, e 12 casos estouravam o teto de 1,2 M (aviso aos 0,8 M em ~1 min). Ajustáveis por `QA_CLAUDE_MODEL`, `QA_CLAUDE_EFFORT`, `QA_CLAUDE_MAX_TOKENS`, `QA_CLAUDE_PASSOS`. Não integra o orçamento de 5 h do painel (o QA Copilot é independente do painel).
- **Login só manual:** não há campos de login/senha nem a caixa "Entrar eu mesmo"; `server.py` força `manual=True`. A cada teste abre uma janela, a pessoa entra e a sessão fica guardada em `~/.config/ftd-qa-copilot/sessoes/`.
- **Copilot CLI:** o `/usr/bin/copilot` do VS Code (`copilot-shim`) não serve e é ignorado (aparece "Copilot CLI instalado" em "Falta configurar"). Sem o CLI instalado pelo instalador, aponte `copilot_cmd` em `~/.config/ftd-qa-copilot/config.json` para `node .../@github/copilot/npm-loader.js`.
- Mesmas regras de `qa.md` sobre login manual, nada de senha no QA, só `127.0.0.1` e um teste por vez.
- Não adicionar motor Claude aqui: o objetivo é ser barato (conta gratuita do Copilot).
- Suba o número de `versao.txt` ao mudar `server.py`, `engine.py`, `azure.py`, `store.py` ou `login.js`.
- O workflow `.github/workflows/pages.yml` publica esta pasta em `/qa-copilot/` (só vale depois de um push na master).

## Não verificado
- O agente sobe e responde (`/api/versao`, tela). Motor Claude: só a chamada de montar casos (sem navegador) e a checagem de login foram executadas; **o teste na tela com o Claude ainda não foi rodado** (gasto e comportamento reais por medir). **Não rodei um teste de ponta a ponta** (instalação, token do Copilot, teste na tela, comentário na PBI).
