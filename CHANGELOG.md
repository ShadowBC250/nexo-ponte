# Changelog

## 0.3.0 - não lançada

- Jogos de emulador (um atalho por jogo, o emulador escolhido por jogo): funções `emulados` e `usar_emulador`. Precisam do Nexo com o recurso `emuladores`; sem ele, respondem `nexo_antigo`. `emulados` não usa cache: a escolha nova aparece na chamada seguinte.

## 0.2.0 - 12/12/2026

- Versões instaladas: funções `versoes`, `usar_versao` e `apagar_versoes` (trocar de versão e apagar versões antigas pelo modo jogo). Precisam do Nexo com o recurso `versoes`; sem ele, respondem `nexo_antigo`.
- `disponivel()` informa `recursos`.

## 0.1.0 - 10/12/2026

- Cada pedido de atualização tem um campo `tarefa` (uuid) e `inicio`; recusas do Nexo nos 2 primeiros segundos voltam já na resposta de `atualizar`.
- O processo do Nexo é recolhido ao terminar (não fica "defunct").
- Primeira versão: funções do contrato 1 (`disponivel`, `mapa`, `estado`, `verificar`, `atualizar`, `progresso`, `cancelar`).
- Painel mínimo no menu do Decky: status do Nexo, "Procurar atualizações" e lista de jogos com botão Atualizar e barra de progresso.
- A atualização roda em processo separado e continua se o Decky ou a interface da Steam reiniciarem.
- Checagem automática: ao carregar e a cada 1 h, se o cache do Nexo (`checado_em`) tiver mais de 6 h (ou for 0), dispara `verificar` em segundo plano, sem duplicar.
- Ao retomar uma atualização, confere se o pid ainda é um `nexo-cli atualizar` (em POSIX, via `/proc/<pid>/cmdline`); se não for, trata como processo morto.
