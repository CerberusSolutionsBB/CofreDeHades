"""Gera o aplicativo local do Mac usando o Python do ambiente instalado."""
from pathlib import Path
import json
import plistlib
import subprocess
import sys
import tempfile

from . import __version__

NAME = "Cofre de Hades"
IDENTIFIER = "br.cerberus.cofre-de-hades"


def executable(directory=None):
    directory = directory or Path.home() / "Applications"
    return directory / (NAME + ".app") / "Contents" / "MacOS" / NAME


def build(directory):
    target = executable(directory)
    contents = target.parent.parent
    info = contents / "Info.plist"
    if info.exists() and plistlib.loads(info.read_bytes()).get("CFBundleIdentifier") != IDENTIFIER:
        raise ValueError("Destino ocupado por outro aplicativo.")
    framework = Path(sys.base_prefix) / "Python"
    if not framework.exists():
        raise RuntimeError("O aplicativo requer uma instalação framework do Python.")
    # Mantém o processo no executável do pacote e usa o ambiente virtual do Cofre.
    source = r"""
    extern int Py_BytesMain(int, char **);
    int main(int argc, char **argv) {
        char *args[argc + 9];
        int n = 0;
        args[n++] = VENV_PYTHON;
        args[n++] = "-I";
        args[n++] = "-X";
        args[n++] = "hades_app";
        args[n++] = "-m";
        args[n++] = "hades";
        args[n++] = "gui";
        for (int i = 1; i < argc; ++i) args[n++] = argv[i];
        args[n] = 0;
        return Py_BytesMain(n, args);
    }
    """
    metadata = {
        "CFBundleName": NAME, "CFBundleDisplayName": NAME, "CFBundleExecutable": NAME,
        "CFBundleIdentifier": IDENTIFIER, "CFBundlePackageType": "APPL",
        "CFBundleVersion": __version__, "CFBundleShortVersionString": __version__,
        "NSHighResolutionCapable": True,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=directory) as temp:
        binary = Path(temp) / NAME
        subprocess.run(["/usr/bin/clang", "-DVENV_PYTHON=" + json.dumps(sys.executable, ensure_ascii=False),
                        "-x", "c", "-", "-x", "none", str(framework), "-o", str(binary)],
                       input=source, text=True, check=True)
        binary.replace(target)
    info.write_bytes(plistlib.dumps(metadata))
    subprocess.run(["/usr/bin/codesign", "--force", "--sign", "-", str(contents.parent)], check=True)
    print(contents.parent)


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "Applications")
