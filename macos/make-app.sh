#!/usr/bin/env bash
# Gera Cofre de Hades.app com o ambiente instalado pelo install.sh.
set -euo pipefail
exec "$HOME/.local/share/cofre-de-hades/venv/bin/python" -m hades.mac_app "${1:-$HOME/Applications}"
