# Painel na web (as mesmas telas, pelo celular)

## O que faz

O site mostra **exatamente as mesmas telas do painel local** (Home, PRs, Minhas tarefas, Bugs, Reuniões; os arquivos são os mesmos `scripts/*.html` e `scripts/nav.js`) e os botões fazem a mesma coisa. **Uma mudança numa tela vale para o local e para o site**, porque o arquivo é um só. A única diferença é de onde vêm os dados: no local, do painel em `127.0.0.1:8765`; no site, de uma cópia no Firestore que o painel do computador mantém, e os botões viram pedidos que o computador executa. **O computador precisa estar ligado** (o site mostra "● Computador online").

Também está no site a aba **QA** ([qa.md](qa.md)): a mesma tela do QA (`qa/index.html`, publicada como `qa-painel.html`, porque `/qa/` do site é o instalador do agente avulso). Pelo tablet/celular dá para montar casos, aceitar e testar, resolver os cards de bug e comentar; **os prints não aparecem no site** (ficam no computador).

Só no computador: Configurações (têm segredos), IA no Teams, fila de envio do Teams, as imagens de teste dos bugs (`/api/bug/shot/...`).

## Como funciona

```
tela (scripts/*.html) --fetch("/api/x")--> local: dashboard.py (127.0.0.1)
                      \--> site: web/shim.js --> Firestore painel/<uid>/dados/api_x   <-- dashboard.nuvem_loop (publica a resposta da rota)
                                            --> Firestore ctl/<uid>/fila/<hash>  --> dashboard.nuvem_loop --> executa a rota no próprio painel
                                            <-- painel/<uid>/dados/res (resultado do pedido)
```

- **`web/shim.js`** (só carrega no site; no `127.0.0.1` não faz nada) troca o `fetch` das rotas `/api/...`: GET lê a seção do Firestore, POST vira um pedido e a tela recebe a mesma resposta JSON de sempre. Tem login Google (mesma conta do Horômetro), faixa "Computador online/sem sinal" e botão "sair".
- **`web/build.py`** monta o site: `home→index`, `dashboard→prs`, `bugs`, `tarefas`, `reunioes`, `nav.js`, `shim.js`, `firebase-config.js`, e injeta o `shim.js` no `<head>`. O workflow `.github/workflows/pages.yml` roda isso a cada push que mude `scripts/*.html`, `scripts/nav.js` ou `web/**` e publica no GitHub Pages: `https://carlos-alexandre-leutz.github.io/ftd-automacoes/` (repositório **público**, porque o Pages grátis não serve privado; **nunca coloque segredo no repositório**).
- **Celular (largura até 700 px):** o menu vira hambúrguer (☰) com as abas, o limite de 5 h, Reiniciar painel, Atalhos e Sair; o botão do Teams sobe para o cabeçalho (não cobre mais os botões da tela) e o "Computador online" vira só a bolinha colorida ao lado dele (verde = online). Tudo em `scripts/nav.js` (CSS no fim) e `faixa()` de `web/shim.js`.
- **Versão nos arquivos:** o Pages manda `max-age=600`, então o celular guardava `nav.js`/`shim.js` velhos. `web/build.py` põe `?v=<hora do build>` nesses dois, e cada publicação vale na hora (a página em si ainda pode levar até 10 min).
- **Links das telas são relativos** (`prs`, `tarefas`, `nav.js`), para funcionar na raiz (`/prs`) e na subpasta do site. Não volte para `/prs` absoluto.
- **`scripts/nuvem.py`** fala com o Firestore (REST, só biblioteca padrão); **`dashboard.nuvem_loop()`** é a thread que lê pedidos, publica e responde; `executar_pedido()` chama o próprio painel com o token como se o botão fosse clicado na tela local, então **todas as regras dos outros documentos continuam valendo**.
- Banco e login: o projeto Firebase **do Horômetro** (`loginestacionamento`); a conexão do painel local (`horometro.json`) é a mesma. **As regras do Firestore ficam no repositório `pontoeletronico`** (`firestore.rules` + `tests/rules.test.js`): o projeto tem um arquivo de regras só.
- **Desligado por padrão**: `PAINEL_NUVEM=1` em Configurações.

## Rotas

- **Publicadas** (`PUBLICAR` em `dashboard.py`, igual a `PUBLICADOS` em `web/shim.js`; mude os dois juntos): `status`, `tasks`, `bugs`, `links`, `teams`, `myprs` (seus PRs abertos), `qa/runs` (os 12 testes mais novos, com o fim da conversa), `qa/estado`, `meeting/list`, `badges`, `resumo`, `horometro/days`, `meetings?date=<hoje>` `qa/rascunho/<id>` sob demanda e `bug/chat/<id>` de cada bug da lista, `chat` e `chat/<id>` das 8 conversas mais recentes. Seção = rota sem símbolos (`/api/bug/chat/12` → `api_bug_chat_12`, `nuvem.secao_de`).
- **Sob demanda** (`LEITURAS_OK`): `item/<id>`, `horometro?date=`, `meetings?date=`, `bug/chat/<id>`. O site pede, o computador publica e o site lê (cache de 45 s no navegador).
- **Botões permitidos** (`PEDIDOS_OK`; só os que alteram código (corrigir bug, comando à correção, abrir o PR dela) exigem o código do app autenticador, veja [chat.md](chat.md)): `approve|comment|read|move|hours|rerun`, `bug/(run|pr|qa|chat|validate|stop|settings|read)`, `horometro/send|mark`, `flags` (as chaves da tela PRs: pede o código), `tasks/seen`, `teams/seen`, `chat/(new|<id>/send|<id>/stop|<id>/delete)`, `painel/reiniciar` (botão ↻ do menu: responde e reinicia o painel 4 s depois), `qa/(testar|casos|chat|parar|publicar)/<id>` e `qa/bug/<id>/<n>/(criar|cancelar)` (todos pedem o código, menos cancelar o card; o teste roda no computador com o Claude Code dele). **Nunca** configurações (inclui as credenciais do QA e o Sair do QA), extensão, IA do Teams, fila de envio. Para liberar mais, mude a lista e este documento.

## Avisos no celular (push)

O computador manda uma notificação ao celular quando chega **mensagem do Teams**, **PR novo/aprovado/precisa de revisão**, lembretes, reunião e bugs (tudo que já aparece como aviso no desktop: `notify.send` e `teams_listener`). Funciona com o navegador fechado.

- **Ativar (uma vez por aparelho):** no iPhone, abra o site pelo ícone da **Tela de Início** (iOS 16.4+; em aba do Safari não há push) → menu ☰ → **Ativar avisos no celular** → Permitir. Se o ícone foi criado antes do `manifest.webmanifest` existir, apague e adicione de novo.
- **Como funciona:** `web/sw.js` (service worker) mostra o aviso; `web/shim.js` (`FTD_PUSH`) inscreve o aparelho e grava a inscrição em `ctl/<uid>/fila/<hash>` (campo `pushes`, as regras já permitem); `dashboard.nuvem_loop` copia para `runs/push-subs.json`; `scripts/webpush.py` cifra (RFC 8291) e entrega pelo serviço de push da Apple/Google com chaves VAPID próprias (`runs/vapid.json`, **não vai ao git**; a pública sai em `/api/pushkey`, rota publicada). Só biblioteca `cryptography`.
- Inscrição vencida (404/410) é esquecida sozinha. Teste manual: `python3 scripts/webpush.py "Título" "Texto"`.

## Economia do Firebase (regra)

- **Só grava o que mudou**: hash do conteúdo de cada seção (em `runs/nuvem.json`, sobrevive a reinício). Igual = nenhuma escrita.
- **Site fechado**: o computador confere a fila a cada **15 s** (≈ 11 mil leituras/dia, abaixo dos 50 mil grátis) e publica a cada 60 s. **Site aberto** (sinal de vida a cada 60 s): fila a cada 5 s, publica a cada 15 s e avisa "online" a cada 60 s.
- **Dados novos ao abrir:** quando o computador percebe que o site abriu (ou voltou à aba; o sinal anterior tinha mais de 90 s), zera os caches (tarefas, resumo, Horômetro) e publica tudo na hora, sem esperar o ciclo. Demora no máximo o intervalo de conferência (15 s) mais o tempo das consultas.
- **Abertura rápida**: o site guarda no navegador (`localStorage`, chaves `ftd:*`; apagado ao sair) a última cópia de cada seção e mostra na hora enquanto conecta. O site usa `onSnapshot` e guarda a última versão: as telas que consultam a cada 2–10 s não geram leitura extra.
- **Mudança na hora:** além do ciclo, o painel vigia (a cada 1 s) os arquivos de estado (`dashboard._grupos`: Teams, bugs, PRs, testes do QA, chat, tarefas vistas, orçamento) e, quando um muda, publica só as seções daquele grupo, no máximo uma vez a cada 3 s por grupo. Mensagem nova do Teams chega ao site em ~2 s. O hash continua evitando escrita igual.
- Uma seção tem no máximo 190 000 caracteres; se passar, o log de teste e depois o relatório completo dos PRs saem da cópia.

## Regras

- **Só o dono vê e comanda.** `painel/<uid>/...` é lido só por quem está logado com aquele `uid` e fica **fora de `/users`** (nem o admin do Horômetro lê). Pedidos vão para `ctl/<uid>/fila/<hash>`: só o dono escreve; o computador lê esse documento pelo nome secreto (hash da chave da API; `get` permitido, listar não).
- **O computador grava sem login, só com a chave** (hash SHA-256 no banco, o da caixa de entrada do Horômetro), só em seções `api_*`, `res` e `vivo`, só com `chave`/`em`/`json`, sem apagar. Gerar nova conexão no Horômetro invalida a chave: o painel local precisa receber a nova.
- **Cada pedido roda uma vez** (id guardado em `runs/nuvem.json` antes de executar). Pedido com mais de **10 min** não roda (o PC pode ter ficado desligado).
- **O que vai para a nuvem**: a resposta de cada rota publicada, que é o que a tela mostra: PRs com veredito, relatório e o fim do log de teste, bugs e chat do Claude, tarefas, **mensagens do Teams (texto da prévia)**, reuniões, texto do Horômetro. **Nunca**: o token do painel (`token` sai vazio), segredos de configuração, código-fonte e diff. Está no Firestore do Horômetro, legível só pelo dono.
- Quem comprometer a conta Google do dono consegue comandar o painel (aprovar PRs, falar com o Claude). Use verificação em duas etapas nela.
- Mudou as regras? Edite no `pontoeletronico`, rode `npm test` (69 casos) e publique: `npx firebase deploy --only firestore:rules --project loginestacionamento` (login do Firebase com a conta que tem acesso ao `loginestacionamento`).

## Para ligar (uma vez)

1. Publicar as regras (comando acima).
2. Push em `master`: o workflow publica o site.
3. No Horômetro: Conectar IA > Gerar conexão (se ainda não tem) e colar no painel local.
4. Configurações → Painel na web = `1` e `systemctl --user restart ftd-dashboard`. Abra o site e entre com a conta Google do Horômetro.

## Ideias futuras

Buscar do próprio PC quando ele estiver acessível (túnel) e usar o Firestore só como reserva; notificação push no celular; imagens de teste dos bugs.
