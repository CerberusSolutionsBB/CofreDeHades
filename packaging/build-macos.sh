#!/usr/bin/env bash
# Compila o "Cofre de Hades.app" no Mac e empacota em zip para a Release.
# Precisa rodar num Mac (ou no runner macOS do GitHub Actions).
# Sem assinatura/notarização por enquanto: na primeira abertura o
# Gatekeeper pode avisar; clique com o botão direito > Abrir.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
python3 packaging/build.py
VERSAO="$(python3 -c "import sys; sys.path.insert(0, 'src'); import hades; print(hades.__version__)")"
cd dist
zip -qry "cofre-de-hades-v${VERSAO}-macos.zip" "Cofre de Hades.app"
echo "Pronto: dist/cofre-de-hades-v${VERSAO}-macos.zip"
echo "Instalar: descompacte e arraste 'Cofre de Hades.app' para Aplicativos."
