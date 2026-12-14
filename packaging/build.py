#!/usr/bin/env python3
"""Compila o executável único do Cofre de Hades com PyInstaller.

Uso:  python packaging/build.py
Saída: dist/cofre-de-hades  (Linux)  ou  dist/Cofre de Hades.app (macOS)

O executável dispensa Python instalado: ele carrega o interpretador e
todas as dependências dentro de um arquivo só. A pasta montada (FUSE)
continua dependendo do FUSE/macFUSE do sistema, como na instalação
pelo código-fonte.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HIDDEN_IMPORTS = [
    "telethon",
    "cryptography",
    "argon2",
    "watchdog",
    "qrcode",
    "PIL",
    # ImageTk carrega a ponte com Tcl/Tk dinamicamente na primeira imagem.
    "PIL._tkinter_finder",
    "PIL._imagingtk",
    "tkinterdnd2",
]


def main() -> int:
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--paths",
        str(ROOT / "src"),
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build" / "pyinstaller"),
        "--specpath",
        str(ROOT / "build"),
    ]
    for module in HIDDEN_IMPORTS:
        args += ["--hidden-import", module]
    args += ["--collect-all", "tkinterdnd2"]
    if sys.platform == "darwin":
        args += ["--windowed", "--name", "Cofre de Hades"]
    else:
        args += ["--name", "cofre-de-hades"]
    args.append(str(ROOT / "packaging" / "entry.py"))
    print(" ".join(args))
    return subprocess.call(args, cwd=ROOT)


if __name__ == "__main__":
    raise SystemExit(main())
