# nexo-ponte

Decky Loader plugin that connects **Nexo** to Steam Game Mode. It only forwards requests to `nexo-cli`; Nexo does the real work (downloading and updating games).

**It is optional.** Nexo and the theme work fine without it.

| You have | Result |
|---|---|
| Nexo only | Update games from the Nexo window and its timers. |
| Nexo + BCOS Temas theme | Theme works as usual, no update info. |
| Nexo + theme + nexo-ponte | Theme shows an "Update" tag and an "Update" button in Game Mode. |
| Nexo + nexo-ponte (no theme) | Use this plugin's panel in the Decky menu to check and apply updates. |

Emulated games (PS5 for now): with the theme and a Nexo that reports the `emuladores` feature, each game has a single Steam shortcut and you pick which emulator opens it in Game Mode. Emulators update like any other Nexo game.

Requirements: Decky Loader, and Nexo whose `nexo-cli contrato` reports `versao_contrato` 1 (`~/.local/bin/nexo-cli` or in PATH).

Requires Linux and Nexo 1.7.0 or newer ("Switch version" and "Delete old versions" need 1.7.1, "Switch emulator" needs 1.7.2).

Install: Decky settings > Developer > install plugin from URL: `https://github.com/ShadowBC250/nexo-ponte/releases/latest/download/nexo-ponte.zip` (or from the ZIP), or copy the folder to `~/homebrew/plugins/` with sudo and restart `plugin_loader`. Uninstall from the Decky plugin list, or delete that folder.

Build: `npm install && npm run build`; package with `scripts/empacotar.sh`; tests: `python -m unittest discover -s tests`. License: GPL-3.0-or-later. Contract: `docs/CONTRATO.md`.
