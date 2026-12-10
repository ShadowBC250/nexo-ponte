#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Gera nexo-ponte-<versao>.zip pronto para o Decky (Instalar de ZIP / release).
#   scripts/empacotar.sh [--sem-build]
set -euo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ"

if [ "${1:-}" != "--sem-build" ]; then
  [ -d node_modules ] || npm install
  npm run build
fi
[ -f dist/index.js ] || { echo "empacotar: dist/index.js nao existe (rode npm run build)" >&2; exit 1; }

VERSAO="$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' package.json | head -1)"
SAIDA="$RAIZ/nexo-ponte-$VERSAO.zip"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
DEST="$TMP/nexo-ponte"
mkdir -p "$DEST"
cp -r main.py plugin.json package.json LICENSE README.md CHANGELOG.md dist "$DEST/"
rm -f "$SAIDA"

if command -v zip >/dev/null; then
  (cd "$TMP" && zip -qr "$SAIDA" nexo-ponte)
else
  python3 - "$TMP" "$SAIDA" <<'PY'
import os, sys, zipfile
base, saida = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
    for pasta, _, arquivos in os.walk(base):
        for a in arquivos:
            p = os.path.join(pasta, a)
            z.write(p, os.path.relpath(p, base))
PY
fi
echo "Gerado: $SAIDA"
