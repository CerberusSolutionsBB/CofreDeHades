"""Integração do .deb com a sessão gráfica do usuário atual."""
import os
import subprocess
import webbrowser
import sys
from pathlib import Path

from . import desktop

APP_ID = "br.cerberus.CofreDeHades"
LAUNCHER = Path("/usr/share/applications") / f"{APP_ID}.desktop"
EXECUTABLE = Path("/usr/bin/cofre-de-hades")
SITE = "https://cerberussolutionsbb.github.io/CofreDeHades/#baixar"


def download_url(version):
    from .updater import RELEASES_PAGE_URL, parse_version, format_version
    parsed = parse_version(version)
    if parsed is None:
        return SITE
    tag = "v" + format_version(parsed)
    return f"{RELEASES_PAGE_URL}/download/{tag}/cofre-de-hades-{tag}-ubuntu-amd64.deb"


def installed():
    return (sys.platform == "linux" and Path(sys.executable).resolve() == EXECUTABLE
            and LAUNCHER.is_file())


def migrate_launcher():
    """Arquiva apenas os dois modelos exatos dos instaladores antigos."""
    path = desktop.desktop_entry_path()
    if path.is_symlink() or not path.is_file():
        return
    legacy = f"""[Desktop Entry]
Type=Application
Name=Cofre de Hades
Comment=Sincronização criptografada usando o Telegram como armazenamento
Exec={Path.home()}/.local/bin/cofre-de-hades gui
Icon=system-file-manager
Terminal=false
Categories=Network;FileTransfer;Utility;
"""
    if path.read_bytes() not in (legacy.encode(), desktop.desktop_entry().encode()):
        return
    backup = path.with_suffix(".desktop.bak")
    if not backup.exists():
        os.link(path, backup)
    if not backup.is_symlink() and backup.read_bytes() == path.read_bytes():
        path.unlink()


def shortcut_path():
    result = subprocess.run(["/usr/bin/xdg-user-dir", "DESKTOP"], capture_output=True,
                            text=True, check=True, timeout=5)
    folder = Path(result.stdout.strip())
    if not folder.is_absolute() or not folder.is_dir() or folder.samefile(Path.home()):
        raise ValueError("A área de trabalho está desativada ou indisponível.")
    return folder / LAUNCHER.name


def toggle_shortcut(path):
    content = LAUNCHER.read_bytes()
    if path.is_symlink():
        raise ValueError("Existe um link personalizado com esse nome.")
    if path.exists():
        if not path.is_file() or path.read_bytes() != content:
            raise ValueError("Já existe um arquivo personalizado com esse nome.")
        path.unlink()
        return False
    with path.open("xb") as stream:
        stream.write(content)
        os.fchmod(stream.fileno(), 0o755)
    return True


def settings(parent, section, busy, close):
    import tkinter as tk
    from tkinter import messagebox, ttk

    area = section("Ubuntu", "Gerencie o aplicativo neste computador. "
                   "A remoção mantém os arquivos e as configurações do cofre.")
    ttk.Button(area, text="Baixar atualização (.deb)",
               command=lambda: webbrowser.open(SITE)).pack(anchor="w")

    def shortcut():
        try:
            created = toggle_shortcut(shortcut_path())
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            messagebox.showerror("Área de trabalho", str(exc), parent=parent)
            return
        label.set(remove if created else create)
        if created:
            messagebox.showinfo("Atalho criado", "Se necessário, clique com o botão direito "
                                "no atalho e escolha “Permitir iniciar”.", parent=parent)

    create, remove = "Criar atalho na área de trabalho", "Remover atalho da área de trabalho"
    try:
        exists = shortcut_path().exists()
    except (ValueError, OSError, subprocess.SubprocessError):
        exists = False
    label = tk.StringVar(parent, value=remove if exists else create)
    ttk.Button(area, textvariable=label, command=shortcut).pack(anchor="w", pady=8)

    def uninstall():
        if busy[0]:
            messagebox.showinfo("Ubuntu", "Aguarde o fim da operação atual.", parent=parent)
            return
        if not messagebox.askyesno("Desinstalar o Cofre de Hades?",
                "O aplicativo será fechado e removido para todos os usuários deste computador. "
                "Os arquivos e dados da conta serão mantidos. Continuar?",
                default="no", parent=parent):
            return
        try:
            path = shortcut_path()
            original = LAUNCHER.read_bytes()
        except (ValueError, OSError, subprocess.SubprocessError):
            path = None
        try:
            # O diálogo do sistema autoriza somente a remoção deste pacote.
            result = subprocess.run(["/usr/bin/pkexec", "/usr/bin/dpkg", "--remove",
                                     "cofre-de-hades"], capture_output=True)
        except OSError:
            result = None
        if result and result.returncode == 126:
            return
        if not result or result.returncode:
            messagebox.showerror("Ubuntu", "Remoção não concluída. Abra a central de aplicativos "
                                 "e procure Cofre de Hades nos instalados.", parent=parent)
            return
        if path is not None:
            try:
                if not path.is_symlink() and path.is_file() and path.read_bytes() == original:
                    path.unlink()
            except OSError:
                pass
        close()

    ttk.Button(area, text="Desinstalar aplicativo…", style="Danger.TButton",
               command=uninstall).pack(anchor="w")
