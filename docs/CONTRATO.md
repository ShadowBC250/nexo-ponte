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

## 2b. Versões instaladas (acréscimo compatível ao contrato 1)
O `disponivel()` / `nexo-cli contrato` passa a trazer `"recursos": ["atualizar", "versoes"]`. Sem `versoes` na lista, o tema esconde as opções abaixo.

Nexo:
- `nexo-cli versoes-instaladas <id> --json` →
  `{"id","atual":"v4.2.0","versoes":[{"tag","em_uso":bool,"bytes","instalado_em","apagavel":bool,"motivo":null|"em_uso"}]}`
- **Saves seguem a versão em uso** (decisão do usuário, 10/12): ao atualizar e ao trocar de versão, o Nexo MOVE os saves/configurações (o que a receita manda levar) da versão que sai para a que entra. Não ficam cópias nas versões antigas, então apagar uma versão antiga nunca apaga save e não há aviso de save.
- `nexo-cli usar-versao <id> <tag> --json` → `{"ok":true,"de","para"}` ou `{"ok":false,"motivo","msg"}`. Instantâneo: só troca qual versão o atalho abre; nada é apagado. Fica fixado nessa versão (sem selo de update) até o usuário pedir Atualizar.
- `nexo-cli apagar-versoes <id> <tag>... --json` → `{"ok","apagadas":[tags],"bytes","recusadas":[{"tag","motivo"}]}`. Nunca apaga a versão em uso.
- `usar-versao` e `apagar-versoes` usam a trava única (`motivo:"ocupado"`, exit 3) e recusam com o jogo aberto. `versoes-instaladas` só lê e responde sempre (Nexo 1.7.1: também recusava com `ocupado`/`jogo_aberto`; o tema deve mostrar o `msg` recebido).

Ponte (`callable`): `versoes(id)`, `usar_versao(id, tag)`, `apagar_versoes(id, tags[])` — repassam o JSON acima; validam id e tags (`^[A-Za-z0-9._+-]{1,120}$`).

Tema: nos "•••" do jogo, "Trocar versão" (lista, a em uso marcada) e "Apagar versões antigas" (lista com caixas de marcar; a em uso desabilitada; confirmação mostrando o espaço que libera).

## 2c. Jogos de emulador: um atalho, vários emuladores (acréscimo compatível ao contrato 1)
Recurso novo em `recursos`: `"emuladores"`. Sem ele, o tema esconde tudo desta seção. Começa pelo PS5; o formato serve para outros consoles.

Ideia: **um atalho por jogo**. O atalho abre o jogo pelo Nexo, e o Nexo usa o emulador escolhido para aquele jogo. Emulador é um item normal do Nexo: atualizar, trocar versão e apagar versões usam os comandos que já existem, com o id do emulador.

Nexo:
- `nexo-cli emulados --json` (sem rede) →
  `{"versao_contrato":1,
    "jogos":{"ps5-gta-vi":{"nome":"GTA VI","sistema":"ps5","emulador":"kytyps5-native","existe":true}},
    "emuladores":{"ps5":[{"id":"emu-kytyps5","nome":"KytyPS5-Native","atual":"<tag>","nova":null|"<tag>"}]},
    "mapa":{"<appid str>":"ps5-gta-vi"}}`
  `emuladores` traz só os instalados. `existe:false` = o arquivo do jogo sumiu.
  `jogos[].emulador` é sempre um `id` que está em `emuladores[sistema]`, ou `null`: se o emulador escolhido foi desinstalado, vem `"emulador":null,"emulador_ausente":"<id>"` (o campo `emulador_ausente` só aparece nesse caso) e o jogo não abre até o usuário escolher outro. Um sistema com jogo cadastrado e nenhum emulador instalado traz a lista vazia.
- `nexo-cli usar-emulador <jogo> <emulador> --json` → `{"ok":true,"de","para"}` ou `{"ok":false,"motivo","msg"}`. Motivos: `ocupado`, `jogo_aberto`, `nao_instalado`, `desconhecido`. Só troca a escolha; nada é baixado nem apagado.
- `nexo-cli steam mapa --json` também traz os atalhos dos **próprios emuladores** (appid → id do emulador). Assim o selo, Atualizar, Trocar versão e Apagar versões valem neles sem código novo.
- `estado --json` traz os emuladores instalados como qualquer item (nome, `atual`, `nova`), com ou sem atalho na Steam.
- `nexo-cli jogar-emulado <jogo>` é o que o atalho chama (alvo `nexo-cli`, opções `jogar-emulado <jogo>`); é assim que o `mapa` daqui o reconhece. O cadastro é pela linha de comando: `nexo-cli emulados adicionar|opcao|remover` (ver `nexo-ponte.md` no Nexo).
- Com um jogo aberto por um emulador, `atualizar`, `usar-versao` e `apagar-versoes` desse emulador recusam com `jogo_aberto`.
- Os jogos de emulador ficam fora do `mapa` antigo (só em `emulados.mapa`), para um tema antigo não oferecer ações que não servem.

Ponte (`callable`): `emulados()` e `usar_emulador(jogo, emulador)` — repassam o JSON acima; validam os dois ids (`^[a-z0-9][a-z0-9._-]{0,80}$`; senão `id_invalido`). `emulados()` não tem cache: depois de `usar_emulador()` a chamada seguinte já traz a escolha nova. Com um Nexo sem o recurso, as duas devolvem `{"ok":false,"motivo":"nexo_antigo"}`.

Tema:
- "•••" do jogo: "Trocar emulador" → lista dos emuladores do sistema com a versão de cada um, o em uso marcado e a etiqueta "Update" em quem tem `nova`.
- "•••" do emulador: Atualizar, Trocar versão, Apagar versões antigas (os mesmos de hoje).
- Home: aviso discreto num canto, "N atualizações", juntando jogos e emuladores do `estado()`; leva a uma tela com a lista, onde dá para atualizar cada um. Some quando não há updates.

## 3. Compatibilidade
- `versao_contrato` sobe só em mudança incompatível. O tema ignora campos que não conhece.
- Ponte nova + Nexo velho: `disponivel:false, motivo:"nexo_antigo"`.
