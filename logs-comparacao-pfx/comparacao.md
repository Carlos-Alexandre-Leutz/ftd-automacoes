# Comparação do código antigo (homolog) × novo (bugfix/475797-n+1-criar-salvar)

Bug [475797](https://dev.azure.com/ftd-educacao/FTD/_workitems/edit/475797). Gerado em 2026-12-22 no Vulcano local (Docker `vulcano`, banco de desenvolvimento).

## Como foi feito
- Script: [`captura.php`](captura.php). Cria um PFX novo (factory), roda o mesmo fluxo que o `BaseController::_save` usa e despeja o **estado do banco normalizado** (sem ids autoincrementais): etapas, pré-requisitos, status, vínculos etapa→grupo, usuários dos grupos, notificações, grupos criados, `admin_status`, históricos, logs, e o retorno de `getStepsAndUsers`, `getIdsUsers` (projeto e por etapa) e `getArEtapaProxima` (etapas iniciais).
- Tudo roda dentro de uma transação desfeita no final (`rollBack`): nada foi gravado no banco.
- **Antigo:** `origin/homolog` @ `e7b22bf4f` → [`log-antigo-homolog.json`](log-antigo-homolog.json).
- **Novo:** `bugfix/475797-n+1-criar-salvar` @ `d29334c23` → [`log-novo-bugfix.json`](log-novo-bugfix.json).
- Cenário A (criar): 5 etapas com usuários `[u1,u2,u3]`, `[u2,u4]`, `[u1,u1]` (repetido), `[]`, `[u5,u6,u3]`; depois `habilitarEtapasIni`.
- Cenário B (editar): remove e adiciona usuários, esvazia e renomeia uma etapa, preenche outra e deixa uma igual (`alterGroupToSteps` + log de mudanças de usuários).

## Resultado: os dados são os mesmos
Diferenças encontradas: **somente os números de id dentro do texto dos logs** (`"id": 1004` × `1009`, `"id_admin": 183707` × `183708`), que mudam a cada execução porque o MySQL não volta o autoincrement após o rollback. Na tabela abaixo esses ids são ignorados; todo o resto é igual.

| Cenário | Campo | Itens | Antigo × novo |
|---|---|---|---|
| A_criar | `etapas` | 5 | idêntico |
| B_editar | `etapas` | 5 | idêntico |
| A_criar | `prerequisitos` | 4 | idêntico |
| B_editar | `prerequisitos` | 4 | idêntico |
| A_criar | `status_por_etapa` | 20 | idêntico |
| B_editar | `status_por_etapa` | 20 | idêntico |
| A_criar | `etapa_grupos` | 9 | idêntico |
| B_editar | `etapa_grupos` | 9 | idêntico |
| A_criar | `usuarios_dos_grupos` | 6 | idêntico |
| B_editar | `usuarios_dos_grupos` | 6 | idêntico |
| A_criar | `notificacoes` | 6 | idêntico |
| B_editar | `notificacoes` | 6 | idêntico |
| A_criar | `grupos_criados_dono_admin` | 6 | idêntico |
| B_editar | `grupos_criados_dono_admin` | 6 | idêntico |
| A_criar | `admin_status` | 1 | idêntico |
| B_editar | `admin_status` | 1 | idêntico |
| A_criar | `historicos` | 1 | idêntico |
| B_editar | `historicos` | 1 | idêntico |
| A_criar | `logs` | 5 | idêntico |
| B_editar | `logs` | 12 | idêntico |
| A_criar | `getStepsAndUsers` | 5 | idêntico |
| B_editar | `getStepsAndUsers` | 5 | idêntico |
| A_criar | `getIdsUsers_projeto` | 6 | idêntico |
| B_editar | `getIdsUsers_projeto` | 6 | idêntico |
| A_criar | `getIdsUsers_por_etapa` | 5 | idêntico |
| B_editar | `getIdsUsers_por_etapa` | 5 | idêntico |
| A_criar | `etapas_iniciais` | 1 | idêntico |
| B_editar | `etapas_iniciais` | 1 | idêntico |

Exemplo do que foi comparado (cenário B, `getIdsUsers` por etapa; igual nos dois): `{"1:Etapa A": [8, 12], "2:Etapa B": [7, 10, 21], "3:Etapa C2": [], "4:Etapa D": [2], "5:Etapa E": [8, 12, 21]}`

## Queries e tempo (mesmo cenário, banco local)
| Cenário | Antigo | Novo |
|---|---|---|
| A: criar (5 etapas + `habilitarEtapasIni`) | 371 queries, 250 ms | 125 queries, 123 ms |
| B: editar (5 etapas) | 102 queries, 66 ms | 61 queries, 38 ms |

Erros no cenário B: antigo `None`, novo `None`.

## Limites
- Banco local pequeno e sem latência de rede: os tempos não representam produção.
- Não cobre a tela (clicar em "Criar Projeto"/"Salvar Projeto"), só o que as funções gravam e retornam.
- O cenário B usa só usuários que já têm grupo ou que o fluxo cria; o caso em que `alterGroupToSteps` precisa **criar** um grupo novo (e passa o id do PFX como `idAdmin`) não foi exercitado.
