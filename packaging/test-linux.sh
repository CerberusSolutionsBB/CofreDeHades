#!/usr/bin/env bash
# Execute no Xvfb com um perfil descartável, sem acessar dados reais.
set -euo pipefail
export HOME="$(mktemp -d)"
export XDG_CONFIG_HOME="$HOME/.config" XDG_DATA_HOME="$HOME/.local/share"
cp dist/cofre-de-hades packaging/instalar-linux.sh "$HOME/"
bash "$HOME/instalar-linux.sh"
"$HOME/.local/bin/hades" gui &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
for _ in {1..100}; do
  kill -0 "$pid" || { wait "$pid"; exit 1; }
  if xdotool search --onlyvisible --name '^Cofre de Hades — v' >/dev/null; then
    sleep 2
    kill -0 "$pid"
    xdotool search --onlyvisible --name '^Cofre de Hades — v'
    exit 0
  fi
  sleep .3
done
echo "A janela de acesso não abriu." >&2
exit 1
