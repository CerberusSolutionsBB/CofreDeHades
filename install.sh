#!/usr/bin/env bash
# Instalador do Cofre de Hades (v0.23.0 — mostrar na pasta e Propriedades aviso leve) para Linux e macOS.
# Cria um ambiente virtual isolado e um atalho `hades` em ~/.local/bin.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${HOME}/.local/share/cofre-de-hades/venv"
BIN_DIR="${HOME}/.local/bin"

echo "== Cofre de Hades — instalação (v0.23.0 — mostrar na pasta e Propriedades aviso leve) =="

if ! command -v python3 >/dev/null 2>&1; then
    echo "Erro: python3 não encontrado."
    echo "Instale Python 3.10 ou mais novo (https://www.python.org/downloads/"
    echo "ou, no Mac, 'brew install python') e rode este instalador de novo."
    exit 1
fi

if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
    echo "Erro: é preciso Python 3.10 ou mais novo. Encontrado: $(python3 --version)"
    echo "No Mac, o python3 do sistema costuma ser antigo; instale um atual"
    echo "de https://www.python.org/downloads/ ou com 'brew install python'."
    exit 1
fi
echo "Python encontrado: $(python3 --version)"

if [ ! -x "${VENV_DIR}/bin/python" ]; then
    echo "Criando ambiente virtual em ${VENV_DIR} …"
    if ! python3 -m venv "${VENV_DIR}"; then
        echo "Erro ao criar o ambiente virtual."
        echo "No Linux (Debian/Ubuntu), talvez falte o pacote python3-venv:"
        echo "  sudo apt install python3-venv"
        exit 1
    fi
fi

echo "Instalando o Cofre de Hades e dependências (precisa de internet) …"
"${VENV_DIR}/bin/pip" install --quiet --upgrade pip
"${VENV_DIR}/bin/pip" install --quiet --upgrade "${SCRIPT_DIR}"
# Suporte à pasta montada (FUSE/macFUSE): opcional, não bloqueia a
# instalação se faltar a biblioteca do sistema.
if "${VENV_DIR}/bin/pip" install --quiet --upgrade "mfusepy>=3.0" 2>/dev/null; then
    echo "Suporte à pasta montada instalado (mfusepy)."
else
    echo "Aviso: não consegui instalar o suporte à pasta montada (mfusepy)."
    echo "A interface gráfica e o terminal funcionam sem ele; para montar"
    echo "a pasta do cofre, veja as instruções no README."
fi
if ! "${VENV_DIR}/bin/python" -c 'import tkinter' 2>/dev/null; then
    echo "Aviso: este Python não tem Tkinter (interface gráfica)."
    echo "  Linux (Debian/Ubuntu): sudo apt install python3-tk"
    echo "  Mac: Python de python.org ou 'brew install python-tk'"
fi
# Linux: item no menu de aplicativos abrindo a interface gráfica.
if [ "$(uname -s)" = "Linux" ]; then
    APPS_DIR="${HOME}/.local/share/applications"
    mkdir -p "${APPS_DIR}"
    cat > "${APPS_DIR}/cofre-de-hades.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Cofre de Hades
GenericName=Arquivos do cofre
Comment=Arquivos guardados com criptografia, baixados só quando você abre
Exec=${HOME}/.local/bin/hades gui
Terminal=false
Categories=Utility;FileManager;
Keywords=arquivos;cofre;nuvem;sincronização;
StartupNotify=true
DESKTOP
    echo "Item no menu de aplicativos criado: Cofre de Hades"
fi
if [ "$(uname -s)" = "Darwin" ]; then
    if xcode-select -p >/dev/null 2>&1; then
        "${VENV_DIR}/bin/python" -m hades.mac_app || echo "Falha ao gerar o aplicativo. Use hades gui."
    fi
    echo "Mac: para a pasta ~/CofreDeHades aparecer no Finder, instale"
    echo "o macFUSE gratuito de https://macfuse.github.io/ e autorize a"
    echo "extensão em Ajustes > Privacidade e Segurança."
fi

mkdir -p "${BIN_DIR}"
ln -sf "${VENV_DIR}/bin/hades" "${BIN_DIR}/hades"
echo "Atalho criado: ${BIN_DIR}/hades"

case ":${PATH}:" in
    *":${BIN_DIR}:"*)
        ;;
    *)
        echo
        echo "ATENÇÃO: ${BIN_DIR} não está no seu PATH."
        echo "Para o comando 'hades' funcionar em qualquer terminal, adicione"
        echo "esta linha ao arquivo de configuração do seu shell e abra um"
        echo "terminal novo:"
        echo
        echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
        echo
        echo "No Mac (zsh), o arquivo é ~/.zshrc. No Linux (bash), ~/.bashrc."
        echo "Enquanto isso, você pode rodar pelo caminho completo:"
        echo "  ${BIN_DIR}/hades"
        ;;
esac

echo
echo "Instalação concluída. Próximos passos:"
echo "  1. Tenha em mãos a conta DEDICADA do Telegram no celular."
echo "  2. Abra Cofre de Hades pelo menu de aplicativos ou rode hades gui."
echo "  3. Na primeira vez, o programa explica como criar o api_id/api_hash"
echo "     em my.telegram.org, mostra um QR code para ler com o celular"
echo "     (Configurações > Dispositivos > Conectar dispositivo) e pede a"
echo "     senha do cofre. Se você vem da v0.2, a pasta ~/CofreDeHades é"
echo "     copiada para o cache interno e fica intacta como segurança."
echo "  4. No dia a dia: 'hades gui' abre a interface gráfica e"
echo "     'hades mount' monta a pasta do cofre na sua home"
echo "     (~/cofre-de-hades no Linux, ~/CofreDeHades no Mac, onde"
echo "     ela aparece no Finder). Arquivos baixam só quando você"
echo "     abre, dentro do cache local de 10 GB."
echo
echo "Detalhes e avisos de segurança no README.md deste pacote."
