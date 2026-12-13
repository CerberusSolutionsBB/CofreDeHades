#!/usr/bin/env bash
# Gera "Cofre de Hades.app" simples (sem assinatura Apple) que abre a
# interface gráfica. Uso: ./make-app.sh [pasta-de-destino]
set -euo pipefail
DEST="${1:-$HOME/Applications}"
APP="$DEST/Cofre de Hades.app"
mkdir -p "$APP/Contents/MacOS"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Cofre de Hades</string>
  <key>CFBundleIdentifier</key><string>br.cerberus.cofre-de-hades</string>
  <key>CFBundleVersion</key><string>0.10.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>cofre-de-hades</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST
cat > "$APP/Contents/MacOS/cofre-de-hades" <<'RUN'
#!/usr/bin/env bash
exec "$HOME/.local/bin/hades" gui
RUN
chmod +x "$APP/Contents/MacOS/cofre-de-hades"
echo "Criado: $APP"
echo "Sem assinatura Apple: na primeira abertura, clique com o botão"
echo "direito no app e escolha Abrir."
