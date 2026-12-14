#!/usr/bin/env bash
# Execute na raiz do projeto após packaging/build.py.
set -euo pipefail
version=$(dist/cofre-de-hades --version)
version=${version#hades }
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
[[ "v$version" == "${GITHUB_REF_NAME:-v$version}" ]]
[[ "$(dpkg --print-architecture)" == amd64 ]]
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
install -Dm755 dist/cofre-de-hades "$root/usr/bin/cofre-de-hades"
ln -s cofre-de-hades "$root/usr/bin/hades"
install -Dm644 packaging/br.cerberus.CofreDeHades.desktop \
  "$root/usr/share/applications/br.cerberus.CofreDeHades.desktop"
install -Dm644 packaging/br.cerberus.CofreDeHades.metainfo.xml \
  "$root/usr/share/metainfo/br.cerberus.CofreDeHades.metainfo.xml"
PYTHONPATH=src python3 - "$root" <<'PYICON'
from pathlib import Path
import sys
from hades.webui import PALETTES, logo_image

image = logo_image(256, PALETTES["claro"])
for size in (32, 48, 64, 128, 256):
    folder = Path(sys.argv[1]) / "usr/share/icons/hicolor" / f"{size}x{size}" / "apps"
    folder.mkdir(parents=True, exist_ok=True)
    image.resize((size, size)).save(folder / "br.cerberus.CofreDeHades.png")
PYICON
mkdir -p "$root/DEBIAN"
cat > "$root/DEBIAN/control" <<EOF
Package: cofre-de-hades
Version: $version
Architecture: amd64
Section: net
Priority: optional
Maintainer: Cerberus Solutions <CerberusSolutionsBB@users.noreply.github.com>
Homepage: https://cerberussolutionsbb.github.io/CofreDeHades/
Depends: xdg-user-dirs, libglib2.0-bin, libc6 (>= 2.35), libx11-6, libxext6, libxft2, libxrender1, libxss1, libfontconfig1, libfreetype6, libgcc-s1, libstdc++6, zlib1g
Recommends: hicolor-icon-theme, desktop-file-utils, pkexec | policykit-1
Installed-Size: $(du -sk "$root/usr" | cut -f1)
Description: Cofre de Hades — arquivos criptografados no Telegram
 Gerencie arquivos e pastas pelo aplicativo gráfico com sincronização
 e acesso sob demanda.
EOF
dpkg-deb --root-owner-group -Zgzip --build "$root" "cofre-de-hades-v$version-ubuntu-amd64.deb"
