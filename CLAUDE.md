# FTD automações

**Regra inegociável (detalhes no README, seção "Núcleo do projeto"):** todo PR aberto deve ser verificado no sistema: ler a tarefa pela API, rodar os testes, testar na tela clicando no Vulcano local (`scripts/prui.py`), deixar o PR rodando para o dev e gerar o relatório. Nunca remova, pule ou torne opcional nenhuma dessa etapas.

**Documentação por parte do sistema (consultar antes de mudar):** a pasta `docs/` tem um arquivo por parte (`prs.md`, `bugs.md`, `tarefas.md`, `teams.md`, `horometro.md`, `avisos.md`, `configuracoes.md`, `infra.md`, `seguranca.md` etc.; índice em `docs/README.md`). Antes de alterar uma parte, leia o documento dela e **não mude as regras descritas sem pedido explícito**. Depois de mudar o comportamento, atualize o documento na mesma alteração.

**Reiniciar sozinho quando a alteração exige:** toda mudança que só vale com a aplicação reiniciada deve ser aplicada por você, automaticamente, sem esperar pedido nem mandar o usuário rodar o comando. Painel (`scripts/`, `qa/` usado pela aba QA, `.env`): `systemctl --user restart ftd-dashboard`. Agente avulso do QA (`qa/`): copiar os arquivos alterados para `~/.local/share/ftd-qa/app/` e `systemctl --user restart ftd-qa`. Depois confira que subiu (`is-active` e uma chamada à rota). Só avise antes se houver teste em andamento que o reinício interromperia.
