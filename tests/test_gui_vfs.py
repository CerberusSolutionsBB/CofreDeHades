"""Testes da v0.3: view-model da GUI, pasta virtual e desktop.

Sem display, sem montar de verdade e sem rede: gateway falso.
"""

import asyncio
import os
import stat

import pytest

from hades import desktop, viewmodel as vm
from hades.cli import build_parser
from hades.config import DEFAULT_MOUNT_DIR
from hades.vfs import VaultFS

from test_cache import seed
from test_engine import run


# ---------- view-model / acessibilidade ----------

def test_states_have_icon_and_text_never_color_only():
    for state in ("cloud", "cached", "pinned", "dirty", "dir"):
        icon, label, explanation = vm.STATES[state]
        assert icon and label and explanation
        assert vm.state_label(state) == f"{icon} {label}"


def test_entry_row_accessible_name_and_search():
    entries = [
        {"name": "contrato.pdf", "path": "contrato.pdf", "is_dir": False,
         "size": 2048, "state": "cloud"},
        {"name": "Fotos", "path": "Fotos", "is_dir": True,
         "size": 5000, "count": 3, "state": "dir"},
    ]
    row = vm.entry_row(entries[0])
    assert "Só na nuvem" in row["accessible_name"]
    assert "contrato.pdf" in row["accessible_name"]
    assert vm.filter_entries(entries, "CONTRATO") == [entries[0]]
    assert vm.filter_entries(entries, "") == entries
    assert "1 resultado" in vm.search_result_text("contrato", 1, "")
    assert "Nenhum resultado" in vm.search_result_text("xyz", 0, "Fotos")


def test_empty_breadcrumb_cache_and_confirmations():
    assert "vazio" in vm.empty_state_text("")
    assert "Nada encontrado" in vm.empty_state_text("", "xyz")
    assert vm.breadcrumb("") == "Cofre de Hades"
    assert vm.breadcrumb("a/b") == "Cofre de Hades  ›  a  ›  b"
    info = {"limit": 1000, "usage": 250,
            "counts": {"cloud": 2, "pinned": 1}}
    assert vm.cache_fraction(info) == 0.25
    assert "só na nuvem" in vm.cache_text(info)
    # Liberar espaço deixa óbvio que NÃO apaga; apagar avisa o contrário.
    _, release = vm.confirm_release_space("a.txt")
    assert "continua guardado no cofre" in release
    assert "Nada é apagado" in release
    _, delete = vm.confirm_delete("a.txt")
    assert "apagado do cofre" in delete
    assert "diferente de liberar espaço" in delete


def test_shortcuts_and_font_zoom():
    actions = {action for _keys, action, _desc in vm.SHORTCUTS}
    for expected in ("buscar", "atualizar", "abrir", "baixar", "fixar",
                     "liberar", "voltar", "ajuda"):
        assert expected in actions
    help_text = vm.shortcut_help_text()
    assert "Ctrl+F" in help_text and "F1" in help_text
    assert vm.font_size(vm.DEFAULT_FONT_INDEX) == 12
    assert vm.next_font_index(0, -1) == 0
    assert vm.next_font_index(len(vm.FONT_SIZES) - 1, 1) == \
        len(vm.FONT_SIZES) - 1
    # Temas de alto contraste definidos para claro e escuro.
    for theme in vm.THEMES.values():
        assert theme["texto"] != theme["fundo"]
        assert theme["selecao_texto"] != theme["selecao"]


def test_cli_surface_v03():
    help_text = build_parser().format_help()
    for command in ("gui", "mount", "umount", "autostart"):
        assert command in help_text
    assert DEFAULT_MOUNT_DIR == "~/cofre-de-hades"


def test_gui_module_imports_without_display():
    import hades.gui as gui

    assert "Tkinter" in gui.tkinter_missing_message()


# ---------- pasta virtual (sem montar) ----------

def make_vfs(engine):
    return VaultFS(engine, lambda coro: asyncio.run(coro))


def test_vfs_list_read_downloads_on_demand(tmp_path):
    _, _, _, _, b, dir_b = seed(
        tmp_path, {"a.txt": b"ola", "pasta/b.txt": b"mundo"})
    vfs = make_vfs(b)
    assert vfs.readdir("/") == [".", "..", "pasta", "a.txt"]
    assert vfs.readdir("/pasta") == [".", "..", "b.txt"]
    attrs = vfs.getattr("/a.txt")
    assert stat.S_ISREG(attrs["st_mode"]) and attrs["st_size"] == 3
    assert stat.S_ISDIR(vfs.getattr("/pasta")["st_mode"])
    assert not (dir_b / "a.txt").exists()  # listar não baixa
    fh = vfs.open("/a.txt", os.O_RDONLY)
    assert vfs.read("/a.txt", 100, 0, fh) == b"ola"  # abrir baixa
    vfs.release("/a.txt", fh)
    assert (dir_b / "a.txt").exists()
    with pytest.raises(FileNotFoundError):
        vfs.getattr("/nao-existe.txt")


def test_vfs_write_create_rename_unlink_mkdir(tmp_path):
    _, _, a, dir_a, b, dir_b = seed(tmp_path, {"a.txt": b"ola"})
    vfs = make_vfs(b)

    # Criar e escrever sobe criptografado ao fechar.
    fh = vfs.create("/novo.txt")
    vfs.write("/novo.txt", b"conteudo novo", 0, fh)
    vfs.release("/novo.txt", fh)
    run(a.sync_once())
    run(a.materialize("novo.txt"))
    assert (dir_a / "novo.txt").read_bytes() == b"conteudo novo"

    # Editar arquivo existente.
    fh = vfs.open("/a.txt", os.O_RDWR)
    vfs.write("/a.txt", b"OLA!", 0, fh)
    vfs.flush("/a.txt", fh)
    vfs.release("/a.txt", fh)
    run(a.sync_once())
    run(a.materialize("a.txt"))  # cópia velha é despejada; baixar a nova
    assert (dir_a / "a.txt").read_bytes() == b"OLA!"

    # Pasta vazia existe no cofre e aparece no outro computador.
    vfs.mkdir("/vazia")
    assert "vazia" in vfs.readdir("/")
    run(a.sync_once())
    assert a.is_dir("vazia")
    vfs.rmdir("/vazia")
    assert "vazia" not in vfs.readdir("/")

    # Renomear sem baixar de novo e apagar (tombstone).
    vfs.rename("/novo.txt", "/renomeado.txt")
    assert "renomeado.txt" in vfs.readdir("/")
    assert "novo.txt" not in vfs.readdir("/")
    vfs.unlink("/renomeado.txt")
    assert "renomeado.txt" not in vfs.readdir("/")
    run(a.sync_once())
    assert a.state["files"]["renomeado.txt"]["deleted"] is True

    # .DS_Store do Finder é ignorado, não vira conteúdo do cofre.
    fh = vfs.create("/.DS_Store")
    vfs.write("/.DS_Store", b"lixo", 0, fh)
    vfs.release("/.DS_Store", fh)
    assert ".DS_Store" not in b.state["files"]


def test_engine_delete_rename_and_dirs(tmp_path):
    _, _, a, dir_a, b, _dir_b = seed(tmp_path, {"p/x.txt": b"x"})
    run(b.mkdir("p/sub"))
    assert b.is_dir("p/sub")
    run(b.rename_path("p/x.txt", "p/y.txt"))
    assert b.file_record("p/y.txt") is not None
    assert b.file_record("p/x.txt") is None
    run(b.delete_path("p/y.txt"))
    assert b.file_record("p/y.txt") is None
    run(a.sync_once())
    assert a.is_dir("p/sub")


# ---------- desktop ----------

def test_desktop_entry_and_systemd_not_enabled(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    entry = desktop.install_desktop_entry()
    text = entry.read_text()
    assert "Name=Cofre de Hades" in text
    assert "gui" in text
    service = desktop.install_systemd_service()
    service_text = service.read_text()
    assert "mount" in service_text and "WantedBy=default.target" in service_text
    assert "Cofre de Hades.app" in desktop.mac_app_script()
