#!/usr/bin/env bash
# Execute no Xvfb com um perfil descartável, sem acessar dados reais.
set -euo pipefail
export HOME="$(mktemp -d)"
export XDG_CONFIG_HOME="$HOME/.config" XDG_DATA_HOME="$HOME/.local/share"
if [[ ${1:-} == --deb ]]; then
  desktop=/usr/share/applications/br.cerberus.CofreDeHades.desktop
  desktop-file-validate "$desktop"
  [[ "$(/usr/bin/hades --version)" == "hades ${GITHUB_REF_NAME#v}" ]]
  grep -Fx 'Exec=/usr/bin/cofre-de-hades gui' "$desktop"
  test -s /usr/share/icons/hicolor/128x128/apps/br.cerberus.CofreDeHades.png
  appstreamcli validate --no-net /usr/share/metainfo/br.cerberus.CofreDeHades.metainfo.xml
  cp dist/cofre-de-hades packaging/instalar-linux.sh "$HOME/"
  bash "$HOME/instalar-linux.sh"
  legacy="$HOME/.local/share/applications/cofre-de-hades.desktop"
  test -f "$legacy"
  gio launch "$desktop"
else
  cp dist/cofre-de-hades packaging/instalar-linux.sh "$HOME/"
  bash "$HOME/instalar-linux.sh"
  "$HOME/.local/bin/hades" gui &
  pid=$!
fi
trap 'if [[ -n ${pid:-} ]]; then kill "$pid" 2>/dev/null || true; fi' EXIT
# No Xvfb isolado só há o aplicativo. O título usa travessão, que o
# WM_NAME legado do X11 pode representar de forma diferente.
access_window() {
  xdotool search --onlyvisible --name 'Cofre de Hades' ||
    xdotool search --onlyvisible --class '^Toplevel$'
}
for _ in {1..100}; do
  if [[ -n ${pid:-} ]] && ! kill -0 "$pid"; then wait "$pid"; exit 1; fi
  if access_window >/dev/null; then
    sleep 2
    if [[ -n ${pid:-} ]]; then kill -0 "$pid"; fi
    access_window
    if [[ ${1:-} == --deb ]]; then
      test ! -e "$legacy"
      test -s "$legacy.bak"
    fi
    exit 0
  fi
  sleep .3
done
xdotool search --onlyvisible --name ".*" getwindowname %@ || true
echo "A janela de acesso não abriu." >&2
exit 1
