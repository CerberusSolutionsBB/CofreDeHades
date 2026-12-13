#!/usr/bin/env bash
# Instalador do Cofre de Hades (v0.2 — arquivos sob demanda, cache de 10 GB) para Linux e macOS.
# Cria um ambiente virtual isolado e um atalho `hades` em ~/.local/bin.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="${HOME}/.local/share/cofre-de-hades/venv"
BIN_DIR="${HOME}/.local/bin"

echo "== Cofre de Hades — instalação (v0.2 — arquivos sob demanda, cache de 10 GB) =="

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
echo "  2. Rode:  hades"
echo "  3. Na primeira vez, o programa explica como criar o api_id/api_hash"
echo "     em my.telegram.org, mostra um QR code para ler com o celular"
echo "     (Configurações > Dispositivos > Conectar dispositivo), pede a"
echo "     senha do cofre e começa a sincronizar ~/CofreDeHades."
echo "  4. Arquivos do cofre ficam só na nuvem até você pedir:"
echo "     'hades ls' lista tudo, 'hades get <caminho>' baixa para o"
echo "     cache local (limite padrão de 10 GB), 'hades browse' navega."
echo
echo "Detalhes e avisos de segurança no README.md deste pacote."
