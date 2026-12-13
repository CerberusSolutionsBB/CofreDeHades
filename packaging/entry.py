"""Ponto de entrada do executável compilado (PyInstaller)."""

import sys

from hades.cli import main

if __name__ == "__main__":
    # Sem argumentos (clique no ícone), abre a interface gráfica.
    argv = sys.argv[1:] or ["gui"]
    sys.exit(main(argv))
