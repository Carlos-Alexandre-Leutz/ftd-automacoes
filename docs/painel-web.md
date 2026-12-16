# Painel na web (ver e comandar pelo celular)

## O que faz

Um site mostra o que o painel local sabe e **aciona os mesmos botões**: **Hoje** (o que fazer / o que fiz ontem), **PRs** (veredito, etapas, comentário sugerido; Aprovar, Comentar, Rodar de novo), **Bugs** (Corrigir, Validar, Abrir PR, Liberar para QA, Parar e **chat com o Claude**), **Tarefas** (mover de coluna, lançar horas), **Reuniões** (e quantas mensagens do Teams não vistas) e **Horômetro** (editar o texto do dia, Enviar, Já preenchi). O painel local continua sendo a fonte e o executor: **o computador precisa estar ligado** para os botões funcionarem.

Fora do site (só no computador): Configurações (têm segredos), IA no Teams, caixa do Teams e fila de envio, reuniões gravadas.

## Como funciona

```
painel local (Python) --PATCH, chave--> Firestore painel/<uid>/dados/<seção> --leitura, login Google--> web/index.html (GitHub Pages)
        ^                                                                                              |
        '--GET ctl/<uid>/fila/<sha256 da chave>  <------ pedidos (updateDoc, dono logado) -------------'
        '--PATCH painel/<uid>/dados/res (resultado de cada pedido)
```

- **O site vive neste repositório**, em `web/` (`index.html`, `painel.js`, `firebase-config.js`), e é publicado no **GitHub Pages** por `.github/workflows/pages.yml` a cada push em `web/` (por isso o repositório é **público**: o Pages grátis não serve repositório privado; nunca coloque segredo no repositório). Usa o **banco e o login do Horômetro** (mesmo projeto, mesma conta Google); a conexão do painel local (`horometro.json`) é a mesma.
- **As regras do Firestore ficam no repositório `pontoeletronico`** (`firestore.rules` + `tests/rules.test.js`): o projeto tem um arquivo de regras só, então é lá que se edita e se publica, para um deploy não apagar o outro.
- `scripts/nuvem.py` fala com o Firestore (REST, só biblioteca padrão); `dashboard.secoes_nuvem()` monta o resumo; `dashboard.nuvem_loop()` é a thread que lê pedidos e envia o resumo; `dashboard.executar_pedido()` chama o próprio painel (`127.0.0.1`, com o token) como se o botão fosse clicado na tela local, então **todas as regras dos outros documentos continuam valendo** (só aprova PR aberto, bug precisa ser seu etc.).
- Seções: `prs`, `bugs`, `tarefas`, `hoje`, `reunioes`, `teams`, `horo`, `res` e `bugchat<id>` (chat de cada bug).
- **Desligado por padrão**: `PAINEL_NUVEM=1` em Configurações.

## Economia do Firebase (regra)

- **Só envia o que mudou**: cada seção tem um hash do conteúdo (sem o horário); igual = nenhuma escrita. Os hashes ficam em `runs/nuvem.json`, então reiniciar o painel não reenvia tudo.
- **Leitura da fila adaptativa**: site fechado = confere a cada **30 s**; site aberto (o site grava um sinal de vida a cada 60 s enquanto a aba está visível) = a cada **5 s**, e o resumo é conferido a cada 15 s. Sem o site aberto o resumo só é conferido a cada 60 s.
- O site usa `onSnapshot`: só gasta leitura quando algo muda. O chat de um bug só é lido **enquanto a janela do chat está aberta**.
- Chat: últimas 60 mensagens (1500 caracteres cada); seção limitada a 200 000 caracteres.

## Regras

- **Só o dono vê e comanda.** `painel/<uid>/...` só é lido por quem está logado com aquele `uid` e fica **fora de `/users`** (nem o admin do Horômetro lê). Os pedidos vão para `ctl/<uid>/fila/<hash>`: só o dono escreve; o painel local lê o documento pelo nome secreto (o hash da chave da API; `get` permitido, listar não).
- **Escrita do painel local sem login, só com a chave** (hash SHA-256 no banco, o mesmo da caixa de entrada do Horômetro), só nas seções acima, só com os campos `chave`/`em`/`json`, sem apagar. Gerar nova conexão no Horômetro invalida a chave: o painel local precisa receber a nova.
- **Rotas permitidas ao site** (`PEDIDOS_OK`): `approve|comment|read|move|hours|rerun` de PR/tarefa, `bug/(run|pr|qa|chat|validate|stop|settings|read)`, `horometro/send|mark`, `tasks/seen`. **Nunca** configurações, extensão, IA do Teams, fila de envio. Para liberar mais, mude a lista e este documento.
- **Cada pedido roda uma vez**: o id fica em `runs/nuvem.json` (últimos 300) antes de executar, nem reinício do painel repete uma aprovação. Pedido com mais de **10 min** não roda (o PC pode ter ficado desligado) e o site mostra o motivo.
- O site pede confirmação antes de aprovar, rodar de novo, corrigir, abrir PR, liberar para QA e enviar ao Horômetro. Mover tarefa, parar, validar e mensagem de chat vão direto.
- **O que vai para a nuvem**: títulos, estados, prioridades, links, veredito, motivos, etapas, comentário sugerido, resumo da correção do bug, últimos passos, chat do bug, texto do Horômetro, reuniões do dia, contagem do Teams. **Nunca**: código, diff, log de teste, conversas do Teams, segredos.
- Quem comprometer a conta Google do dono consegue comandar o painel (aprovar PRs, falar com o Claude no bug). Use verificação em duas etapas nessa conta.
- Mudou as regras? Edite no `pontoeletronico`, rode `npm test` (69 casos) e publique: `npx firebase deploy --only firestore:rules --project loginestacionamento`.

## Para ligar (uma vez)

1. Publicar as regras novas (comando acima, no `pontoeletronico`).
2. Publicar o site: é só dar push em `master` (o workflow publica em `https://carlos-alexandre-leutz.github.io/ftd-automacoes/`; esse domínio já é autorizado no login do Firebase, igual ao do Horômetro).
3. No Horômetro: Conectar IA > Gerar conexão (se ainda não tem) e colar no painel local.
4. Configurações → Painel na web = `1` e reiniciar o painel. Abra o site e entre com a mesma conta Google do Horômetro.

## Ideias futuras

Teams (responder, resumir), histórico de dias anteriores, notificação push no celular quando um PR precisar de revisão.
