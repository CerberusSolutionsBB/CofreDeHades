#!/usr/bin/env bash
# Remove o executável e o item de menu. NÃO apaga o cofre, os arquivos
# sincronizados nem as configurações em ~/.local/share/cofre-de-hades.
set -euo pipefail

rm -f "$HOME/.local/bin/cofre-de-hades" \
      "$HOME/.local/bin/hades" \
      "$HOME/.local/share/applications/cofre-de-hades.desktop"

echo "Cofre de Hades desinstalado (seus arquivos e configurações foram mantidos)."
