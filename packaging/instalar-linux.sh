#!/usr/bin/env bash
# Instalador do executável do Cofre de Hades para Linux.
# Não precisa de Python nem de git: instala o binário em ~/.local/bin
# e cria o item "Cofre de Hades" no menu de aplicativos.
set -euo pipefail

AQUI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BINARIO="$AQUI/cofre-de-hades"
DESTINO_BIN="$HOME/.local/bin"
DESTINO_MENU="$HOME/.local/share/applications"

if [ ! -f "$BINARIO" ]; then
  echo "Não encontrei o executável 'cofre-de-hades' ao lado deste instalador." >&2
  echo "Baixe o pacote completo da Release no GitHub e tente de novo." >&2
  exit 1
fi

# Valide o carregador antes de substituir uma instalação funcional.
if ! "$BINARIO" --version; then
  echo "O executável não iniciou. A instalação anterior foi preservada." >&2
  echo "Confira a arquitetura x86_64 e a glibc (2.35 ou posterior) ou use o instalador pelo código-fonte." >&2
  exit 1
fi

mkdir -p "$DESTINO_BIN" "$DESTINO_MENU"
install -m 0755 "$BINARIO" "$DESTINO_BIN/cofre-de-hades"
ln -sf "$DESTINO_BIN/cofre-de-hades" "$DESTINO_BIN/hades"

cat > "$DESTINO_MENU/cofre-de-hades.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Cofre de Hades
Comment=Sincronização criptografada usando o Telegram como armazenamento
Exec=$DESTINO_BIN/cofre-de-hades gui
Icon=system-file-manager
Terminal=false
Categories=Network;FileTransfer;Utility;
EOF

echo "Cofre de Hades instalado."
echo "  Programa:  $DESTINO_BIN/cofre-de-hades (atalho: hades)"
echo "  Menu:      procure por 'Cofre de Hades' nos aplicativos"
case ":$PATH:" in
  *":$DESTINO_BIN:"*) ;;
  *) echo "  Atenção: $DESTINO_BIN não está no seu PATH; abra pelo menu de aplicativos." ;;
esac
echo "Para desinstalar: ./desinstalar-linux.sh"
