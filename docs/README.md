# Documentação do sistema (índice)

Um arquivo por parte do sistema, com **o que faz, onde está o código, as regras que não podem mudar e as configurações**. O `README.md` da raiz é o guia de instalação e uso; aqui fica o funcionamento por dentro.

> **Regra para quem mexe no código (inclusive o Claude):** antes de alterar uma parte, **leia o documento dela**. As seções "Regras" descrevem comportamento que o dono do projeto aprovou: não mude sem pedido explícito. Depois de mudar o comportamento, **atualize o documento na mesma alteração**.

| Documento | Parte do sistema |
|---|---|
| [prs.md](prs.md) | PRs: review automático, veredito, teste na tela, aprovar/comentar (**núcleo, não remover**) |
| [bugs.md](bugs.md) | Tela Bugs: escolha do repositório, correção pelo código, testes, teste na tela (manual ou QA Copilot), PR |
| [qa.md](qa.md) | FTD automações QA: testar itens (PBI/Bug) no ambiente; aba QA do painel e agente avulso para quem não tem o painel (mesmo código) |
| [qa-copilot.md](qa-copilot.md) | QA Copilot: cópia da versão de quarta (16/12), só com GitHub Copilot, instalador e tela próprios |
| [tarefas.md](tarefas.md) | Minhas tarefas: quadro da sprint, mover, horas |
| [home-resumo.md](home-resumo.md) | Home e Resumo do dia (o que fazer hoje / o que fiz ontem) |
| [reunioes.md](reunioes.md) | Reuniões de hoje e aviso antes da reunião |
| [teams.md](teams.md) | Caixa do Teams, ouvinte de notificações, extensão do Chrome, fila de envio |
| [teams-ia.md](teams-ia.md) | IA no Teams: resumir, sugerir resposta, resumo de reunião |
| [painel-web.md](painel-web.md) | As mesmas telas do painel pelo celular (Firestore do Horômetro + GitHub Pages), só o dono |
| [chat.md](chat.md) | Chat com o Claude (leitura e edição pontual) e segundo fator (TOTP) para ações do site |
| [horometro.md](horometro.md) | Texto do dia e envio ao Horômetro |
| [avisos.md](avisos.md) | Notificações, sons, lembretes e bolinhas |
| [configuracoes.md](configuracoes.md) | Aba Configurações e todas as chaves do `.env` |
| [infra.md](infra.md) | Serviços systemd, job de 1 minuto, pasta `runs/`, clones espelho, Docker |
| [orcamento.md](orcamento.md) | Limite de 5 h do plano do Claude: % real, reserva, cota, avisos e bloqueio das automações; barra do painel |
| [entrega-pbi.md](entrega-pbi.md) | Roteiro para o Claude: desenvolver uma PBI, dividir pelas tarefas e carregar a entrega (skill `entrega-pbi`) |
| [entrega.md](entrega.md) | Entrega automática de uma PBI: tarefas diárias, PRs, merge com 2 aprovações, PRs finais (tela Entrega) |
| [seguranca.md](seguranca.md) | Token, Host/Origin, segredos, o que nunca é enviado |

## Convenções do projeto (valem para tudo)

- **Nada é enviado, aprovado ou publicado sozinho sem a regra dizer isso.** Ações com efeito externo (aprovar, comentar, abrir PR, liberar para QA, enviar ao Horômetro, mensagem no Teams) são por clique do usuário. Exceções documentadas: aprovação automática de PR (`AUTO_APPROVE`), entrega automática de PBI em modo REAL ([entrega.md](entrega.md)) e envio automático do texto do dia ao Horômetro (fica *pendente*; o usuário aceita no site).
- Única exceção a "nada sai do computador": o **painel na web** (`PAINEL_NUVEM=1`, desligado por padrão) envia um resumo para o seu Firestore (legível só por você) e recebe pedidos do site ([painel-web.md](painel-web.md)).
- Python **só com biblioteca padrão** (sem `pip install`). Painel só em `127.0.0.1`.
- Textos e mensagens para o usuário em **português do Brasil**, curtos e objetivos.
- Configuração real em `~/.config/ftd-automacoes/.env` (fora do git); estado em `runs/` (ignorado pelo git). Valores do `.env` entre aspas.
- Commits **sem linhas de atribuição**.
- Consultas lentas ao Azure ficam em cache (`azdo.cached`) e são pré-aquecidas (`dashboard.aquecer`).
- Conexão ao Azure tenta cada endereço por 4 s (um IP às vezes não responde): não remover.
- Reiniciar o painel após mudar código Python: `systemctl --user restart ftd-dashboard`. Extensão: recarregar em `chrome://extensions`. Também há o botão **↻ Reiniciar painel** no menu superior (local e site).
