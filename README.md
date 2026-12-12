# nexo-ponte

Plugin do Decky Loader que liga o **Nexo** ao Modo Jogo da Steam. Ele não desenha nada bonito: só repassa pedidos ao `nexo-cli` (o Nexo é quem baixa e atualiza os jogos).

**É opcional.** Sem ele, o Nexo e o tema funcionam normalmente.

## O que cada combinação faz

| Você tem | O que acontece |
|---|---|
| Só o Nexo | Atualiza os jogos pela janela do Nexo e pelos timers dele. |
| Nexo + tema BCOS Temas | O tema funciona como sempre. Não mostra nada sobre atualizações. |
| Nexo + tema + nexo-ponte | O tema mostra a tag "Update" nos jogos e o botão "Atualizar" no Modo Jogo. |
| Nexo + nexo-ponte (sem tema) | Você usa o painel deste plugin (menu do Decky): procurar atualizações e atualizar jogos. |

Sem o Nexo, o plugin só mostra "Nexo não encontrado" e não faz mais nada.

**Jogos de emulador (PS5, por enquanto):** com o tema e um Nexo que tenha o recurso `emuladores`, cada jogo fica com um atalho só na Steam e você escolhe no Modo Jogo qual emulador o abre. O emulador é atualizado como qualquer jogo do Nexo.

O Nexo pode ter um timer próprio (opcional); a ponte também checa ao abrir o Game Mode se o cache estiver velho (mais de 6 horas), e depois a cada hora.

## Requisitos

- Decky Loader instalado.
- Linux (a ponte não existe para Windows).
- Nexo **1.7.0 ou mais novo** (a primeira versão com os comandos da ponte; "Trocar versão" e "Apagar versões antigas" pedem o **1.7.1**; "Trocar emulador" pede o **1.7.2**), com o `nexo-cli` em `~/.local/bin/nexo-cli` (ou no PATH).
- O comando `nexo-cli contrato` precisa responder com `versao_contrato` igual a 1. Se não responder, o Nexo é antigo demais: atualize o Nexo.

## Instalar

**Pelo Decky (mais fácil):**
1. No menu do Decky, abra a engrenagem (Configurações) > Desenvolvedor. Se não aparecer, ligue o "Modo desenvolvedor" nas configurações do Decky.
2. Em "Instalar plugin a partir de URL", cole:
   `https://github.com/ShadowBC250/nexo-ponte/releases/latest/download/nexo-ponte.zip`
3. Confirme. O painel da ponte deve mostrar "Nexo encontrado, contrato v1".

Também dá para baixar o `nexo-ponte.zip` da página de releases e usar "Instalar plugin de ZIP".

**Manual:** no Modo Desktop, abra um terminal, descompacte o zip e copie a pasta:

```
sudo cp -r nexo-ponte ~/homebrew/plugins/
sudo systemctl restart plugin_loader
```

(O `sudo` é só para copiar a pasta. O plugin em si nunca usa sudo.)

## Desinstalar

Menu do Decky > ícone de loja/plugins > engrenagem ao lado do nexo-ponte > Desinstalar. Ou manualmente:

```
sudo rm -rf ~/homebrew/plugins/nexo-ponte
sudo systemctl restart plugin_loader
```

Pode apagar também `~/.cache/nexo-ponte` (só guarda o último progresso).

## Problemas comuns

- **"Nexo não encontrado"**: o `nexo-cli` não está em `~/.local/bin` nem no PATH. Abra o Nexo ao menos uma vez ou reinstale-o.
- **"Nexo antigo"**: atualize o Nexo para uma versão que tenha o comando `nexo-cli contrato`.
- **"Já existe outra atualização em andamento"**: o Nexo só atualiza um jogo por vez. Espere acabar (ou cancele).
- **"Feche o jogo antes de atualizar"**: o jogo está aberto. Saia dele e tente de novo.
- **Botão Atualizar apagado, "Falta: ..."**: o jogo precisa de um arquivo que só você escolhe, dentro do Nexo.
- **Barra parada**: pode ser um download grande. Se o Decky reiniciar no meio, a atualização continua e o painel retoma sozinho.

## Para desenvolvedores

- Contrato entre as peças: `docs/CONTRATO.md`.
- Testes (usam um `nexo-cli` falso): `python -m unittest discover -s tests`
- Build do painel: `npm install && npm run build`. Pacote para release: `scripts/empacotar.sh`.

Licença: GPL-3.0-or-later.
