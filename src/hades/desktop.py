"""Integração com a área de trabalho (Linux e Mac), sem ativar sozinho.

- Linux: arquivo .desktop para abrir a interface gráfica pelo menu de
  aplicativos e serviço systemd do usuário para montar no login
  (gerado por comando; quem ativa é o usuário).
- Mac: script que gera um .app simples abrindo a interface gráfica
  (sem assinatura Apple; documentado no README).
"""

from __future__ import annotations

import os
from pathlib import Path


def hades_executable() -> Path:
    return Path.home() / ".local" / "bin" / "hades"


def desktop_entry(exec_path: Path | None = None) -> str:
    exe = exec_path or hades_executable()
    return f"""[Desktop Entry]
Type=Application
Name=Cofre de Hades
GenericName=Arquivos do cofre
Comment=Arquivos guardados com criptografia, baixados só quando você abre
Exec={exe} gui
Terminal=false
Categories=Utility;FileManager;
Keywords=arquivos;cofre;nuvem;sincronização;
StartupNotify=true
"""


def desktop_entry_path() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(
        Path.home() / ".local" / "share"
    )
    return Path(base) / "applications" / "cofre-de-hades.desktop"


def install_desktop_entry() -> Path:
    path = desktop_entry_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(desktop_entry(), encoding="utf-8")
    path.chmod(0o644)
    return path


def systemd_user_service(exec_path: Path | None = None) -> str:
    exe = exec_path or hades_executable()
    return f"""[Unit]
Description=Cofre de Hades — pasta cofre-de-hades montada
After=network-online.target

[Service]
Type=simple
ExecStart={exe} mount
ExecStop={exe} umount
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
"""


def systemd_service_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "systemd" / "user" / "cofre-de-hades.service"


def install_systemd_service() -> Path:
    """Só escreve o arquivo; ativar é decisão do usuário."""
    path = systemd_service_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(systemd_user_service(), encoding="utf-8")
    path.chmod(0o644)
    return path


def mac_app_script() -> str:
    return """#!/usr/bin/env bash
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
"""


LOGIN_LABEL = "br.cerberus.cofre-de-hades.login"


def login_file() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LOGIN_LABEL}.plist"


def login_enabled() -> bool:
    return login_file().is_file()


def set_login_enabled(enabled: bool) -> None:
    """Altera a próxima entrada gráfica do usuário, sem iniciar outra instância."""
    import plistlib
    from tempfile import NamedTemporaryFile

    target = login_file()
    exe = hades_executable()
    if target.is_symlink():
        raise ValueError("O arquivo de inicialização é um link simbólico.")
    if target.exists():
        with target.open("rb") as stream:
            current = plistlib.load(stream)
        if current.get("Label") != LOGIN_LABEL:
            raise ValueError("O arquivo de inicialização pertence a outro aplicativo.")
    if not enabled:
        target.unlink(missing_ok=True)
        return
    if not exe.is_file() or not os.access(exe, os.X_OK):
        raise FileNotFoundError("Instale o Cofre antes de ativar o início automático.")
    job = {
        "Label": LOGIN_LABEL,
        "ProgramArguments": [str(exe), "gui", "--background"],
        "LimitLoadToSessionType": "Aqua",
        "RunAtLoad": True,
        "KeepAlive": False,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            plistlib.dump(job, stream)
            stream.flush()
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
