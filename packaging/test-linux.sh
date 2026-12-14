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
# No Xvfb isolado só há o aplicativo. O título usa travessão, que o
# WM_NAME legado do X11 pode representar de forma diferente.
access_window() {
  xdotool search --onlyvisible --name 'Cofre de Hades' ||
    xdotool search --onlyvisible --class '^Toplevel$'
}
for _ in {1..100}; do
  kill -0 "$pid" || { wait "$pid"; exit 1; }
  if access_window >/dev/null; then
    sleep 2
    kill -0 "$pid"
    access_window
    exit 0
  fi
  sleep .3
done
xdotool search --onlyvisible --name ".*" getwindowname %@ || true
echo "A janela de acesso não abriu." >&2
exit 1
