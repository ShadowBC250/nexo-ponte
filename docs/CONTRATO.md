# Contrato nexo-ponte — versão 1

Três peças **independentes**. Cada uma funciona sozinha; a ponte é opcional.

| Peça | Sozinha | Com as outras |
|---|---|---|
| Nexo (app + `nexo-cli`) | gerencia tudo (janela, timers) | é a fonte da verdade |
| BCOS Temas (Decky) | tema normal | se `nexo-ponte` existir, mostra tag "Update" e botão "Atualizar" |
| nexo-ponte (Decky, só backend) | sem efeito visível | repassa pedidos do tema ao `nexo-cli` |

Se o `nexo-cli` não existir ou for antigo (sem `contrato`), a ponte responde `{"disponivel": false, "motivo": "..."}` e o tema não mostra nada.

## 1. Lado Nexo: `nexo-cli` (saída JSON, uma linha por objeto, UTF-8)

### `nexo-cli contrato`
`{"versao_contrato":1,"nexo":"1.7.0"}`

### `nexo-cli steam mapa --json`
Atalhos da Steam que apontam para `nexo --jogar <id>`. **appid sempre string** (passa de 2^31).
`{"versao_contrato":1,"mapa":{"3123456789":"tlg-pc","2987654321":"longshot"}}`

### `nexo-cli estado --json`
Sem rede: lê `biblioteca.json` + `atualizacoes.json` (cache).
```json
{"versao_contrato":1,"checado_em":1796724297,
 "jogos":{"tlg-pc":{"nome":"The Last Guardian PC","atual":"v2026.11.14","nova":"v2026.12.01",
   "precisa_preparo":false,"min_estimados":2,"falta_arquivo":null}}}
```
`nova` é `null` quando não há update. `falta_arquivo` é texto curto (ex.: "o .nup do jogo") quando o update exige algo que o usuário ainda não escolheu no Nexo.

### `nexo-cli verificar --json [--forcar]`
Consulta o GitHub (respeita o limite de 60/h sem token, nada de token embutido) e no fim imprime o mesmo objeto do `estado --json`.

### `nexo-cli atualizar <id> --json`
Eventos, um por linha:
```
{"id":"tlg-pc","etapa":"baixando","pct":42,"texto":"Baixando tlg-linux-x86_64.tar.gz"}
{"id":"tlg-pc","etapa":"preparando","pct":80,"texto":"Levando saves para a versão nova"}
{"id":"tlg-pc","fim":true,"ok":true,"de":"v2026.11.14","para":"v2026.12.01","msg":"Jogo atualizado"}
{"id":"tlg-pc","fim":true,"ok":false,"msg":"Sem espaço no disco"}
```
Etapas: `verificando`, `baixando`, `extraindo`, `preparando`, `remontando`, `finalizando`.
Regras:
- **Trava única** (`~/.local/share/nexo/atualizando.lock` com id e pid). Se já houver outra atualização: `{"id":..,"fim":true,"ok":false,"motivo":"ocupado","msg":"..."}` com código de saída 3.
- **Jogo aberto**: recusa com `motivo":"jogo_aberto"`.
- **SIGTERM** = cancelar: para limpo, a versão antiga continua valendo, último evento `ok:false, motivo:"cancelado"`.
- **Versão antiga intacta** até o fim; a troca só acontece no último passo.
- **Inibe suspensão** enquanto roda (`systemd-inhibit`, sem sudo) quando estiver no Linux.
- Código de saída: 0 ok, 1 erro, 3 ocupado, 4 cancelado.

## 2. Lado ponte: funções do backend Decky (`callable`)
Chamadas pelo tema com `call("nexo-ponte", "<função>", ...)` (ou equivalente da API do Decky).

| Função | Devolve |
|---|---|
| `disponivel()` | `{disponivel, versao_contrato, nexo, motivo?}` |
| `mapa()` | `{appid(str): id}` (cache de 60 s) |
| `estado()` | objeto do `estado --json` (barato, sem rede) |
| `verificar()` | dispara `verificar --json` em segundo plano; `{ok, motivo?}` |
| `atualizar(id)` | `{ok:true, tarefa}` ou `{ok:true, motivo:"em_andamento"}` (idempotente) ou `{ok:false, motivo, msg?, tarefa?}`. Recusa do Nexo nos 2 primeiros segundos (jogo_aberto, ocupado…) já vem aqui |
| `progresso()` | `{id, tarefa, inicio, etapa, pct, texto, fim, ok, msg, de, para, motivo}` da tarefa atual ou da última; `{}` se nunca rodou. `tarefa` (uuid) muda a cada pedido aceito |
| `cancelar(id)` | `{ok, motivo?}` |

- O `nexo-cli atualizar` roda como **processo separado** (não morre se a interface da Steam recarregar). O último evento fica em `~/.cache/nexo-ponte/progresso.json`.
- Roda como o usuário `deck`, **sem sudo**.
- O tema consulta `progresso()` a cada 1 s só com a janela aberta.
- Fase 3 (só tag): o tema usa apenas `mapa()` e `estado()`.

## 3. Compatibilidade
- `versao_contrato` sobe só em mudança incompatível. O tema ignora campos que não conhece.
- Ponte nova + Nexo velho: `disponivel:false, motivo:"nexo_antigo"`.
