"""Testes da v0.3: view-model da GUI, pasta virtual e desktop.

Sem display, sem montar de verdade e sem rede: gateway falso.
"""

import asyncio
import os
import stat

import pytest

from hades import config as cfgmod, desktop, viewmodel as vm
from hades.cli import build_parser, prepare_mount_point
from hades.config import DEFAULT_MOUNT_DIR, default_mount_dir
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
    assert "30 dia" in delete
    assert "Liberar espaço" in delete


def test_shortcuts_and_font_zoom():
    actions = {action for _keys, action, _desc in vm.SHORTCUTS}
    for expected in ("buscar", "atualizar", "abrir", "baixar", "fixar",
                     "liberar", "voltar", "ajuda"):
        assert expected in actions
    help_text = vm.shortcut_help_text()
    assert "Ctrl+F" in help_text and "F1" in help_text
    assert vm.font_size(vm.DEFAULT_FONT_INDEX) == 10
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
    assert DEFAULT_MOUNT_DIR == default_mount_dir()


def test_default_mount_dir_per_system():
    # Linux: ~/cofre-de-hades; Mac: ~/CofreDeHades, como na 1ª versão.
    assert default_mount_dir("Linux") == "~/cofre-de-hades"
    assert default_mount_dir("Darwin") == "~/CofreDeHades"
    assert cfgmod.DEFAULT_MOUNT_DIR_LINUX == "~/cofre-de-hades"
    assert cfgmod.DEFAULT_MOUNT_DIR_MAC == "~/CofreDeHades"


def test_mac_legacy_folder_migrates_without_deleting(tmp_path, monkeypatch):
    # Colisão do Mac: ponto de montagem padrão = pasta antiga v0.2.
    monkeypatch.setattr(cfgmod.platform, "system", lambda: "Darwin")
    legacy = tmp_path / "CofreDeHades"
    (legacy / "pasta").mkdir(parents=True)
    (legacy / "a.txt").write_bytes(b"ola")
    (legacy / "pasta" / "b.txt").write_bytes(b"mundo")
    cfg = cfgmod.Config(
        sync_dir=str(legacy),
        mount_dir=str(legacy),
        cache_dir=str(tmp_path / "cache-files"),
    )
    messages = []
    assert prepare_mount_point(cfg, legacy, say=messages.append) is None
    # Nome liberado e vazio para montar; nada apagado.
    assert legacy.is_dir() and list(legacy.iterdir()) == []
    backup = tmp_path / "CofreDeHades-copia-antiga"
    assert (backup / "a.txt").read_bytes() == b"ola"
    assert (backup / "pasta" / "b.txt").read_bytes() == b"mundo"
    # Conteúdo copiado para o cache interno.
    assert (tmp_path / "cache-files" / "a.txt").read_bytes() == b"ola"
    assert (tmp_path / "cache-files" / "pasta" / "b.txt").read_bytes() \
        == b"mundo"
    assert any("nada foi apagado" in m for m in messages)


def test_mac_saved_v030_default_migrates(tmp_path, monkeypatch):
    # Config salva pela v0.3.0 no Mac tinha ~/cofre-de-hades; a v0.3.1
    # volta ao nome da primeira versão sem mexer em caminho personalizado.
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(cfgmod.platform, "system", lambda: "Darwin")
    cfgmod.save_config(cfgmod.Config(mount_dir="~/cofre-de-hades"))
    assert cfgmod.load_config().mount_dir == "~/CofreDeHades"
    cfgmod.save_config(cfgmod.Config(mount_dir="~/MinhaPasta"))
    assert cfgmod.load_config().mount_dir == "~/MinhaPasta"


def test_nonempty_custom_mount_point_refused(tmp_path):
    occupied = tmp_path / "ocupada"
    occupied.mkdir()
    (occupied / "x.txt").write_bytes(b"x")
    cfg = cfgmod.Config(
        sync_dir=str(tmp_path / "CofreDeHades"),
        cache_dir=str(tmp_path / "cache-files"),
    )
    problem = prepare_mount_point(cfg, occupied, say=lambda m: None)
    assert problem and "não está vazia" in problem
    assert (occupied / "x.txt").read_bytes() == b"x"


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


@pytest.mark.parametrize("cached", [False, True])
def test_move_to_folder_without_reupload(tmp_path, cached):
    gateway, _, _, _, engine, local = seed(tmp_path, {"a.txt": b"abc"})
    run(engine.mkdir("Fotos"))
    if cached:
        run(engine.pin("a.txt"))
    before = list(gateway.blob_uploads)
    run(engine.rename_path("a.txt", "Fotos/a.txt"))
    assert engine.file_record("a.txt") is None
    assert not (local / "a.txt").exists()
    assert (local / "Fotos/a.txt").exists() == cached
    assert engine.derived_state("Fotos/a.txt") == ("pinned" if cached else "cloud")
    run(engine.rename_path("Fotos/a.txt", "a.txt"))
    assert engine.file_record("a.txt")
    assert gateway.blob_uploads == before


def test_move_preserves_unsynced_destination(tmp_path):
    from hades.crypto import VaultError

    _, _, _, _, engine, local = seed(tmp_path, {"a.txt": b"abc"})
    (local / "Fotos").mkdir()
    dest = local / "Fotos/a.txt"
    dest.write_bytes(b"local")
    with pytest.raises(VaultError):
        run(engine.rename_path("a.txt", "Fotos/a.txt"))
    assert dest.read_bytes() == b"local"
    assert engine.file_record("a.txt")


def test_failed_unlock_releases_worker(monkeypatch):
    from contextlib import asynccontextmanager
    from hades import gui

    @asynccontextmanager
    async def reject(*args, **kwargs):
        raise gui.IncorrectVaultPassword("Senha incorreta")
        yield

    monkeypatch.setattr(gui, "open_engine", reject)
    worker = gui.EngineThread(None, "teste")
    worker.start()
    worker._thread.join(timeout=3)
    assert worker.ready()
    assert isinstance(worker.error, gui.IncorrectVaultPassword)
    assert worker.password is None
    assert worker.loop.is_closed()


def test_global_search_includes_all_depths_and_cloud_files(tmp_path):
    paths = ["A/2025/Relatório.pdf", "B/Relatório.pdf", "Relatório.pdf"]
    _, _, _, _, engine, local = seed(tmp_path, {p: b"x" for p in paths})
    run(engine.mkdir("C/Vazia"))
    engine.state["local"]["D/relatorio.txt"] = {"presence": "cached"}
    engine.state["files"]["removido/relatorio.doc"] = {"deleted": True}
    entries = engine.list_entries(recursive=True)
    hits = vm.filter_entries(entries, "RELATORIO.PDF")
    assert sorted(e["path"] for e in hits) == sorted(paths)
    assert all(e["state"] == "cloud" for e in hits)
    assert not any((local / path).exists() for path in paths)
    assert len(vm.filter_entries(entries, "relatorio")) == 4
    assert vm.filter_entries(entries, "2025/relat")[0]["path"] == paths[0]
    assert vm.filter_entries(entries, "vazia")[0]["path"] == "C/Vazia"
    assert [e["name"] for e in engine.list_entries("A")] == ["2025"]


@pytest.mark.parametrize("name, group", [
    ("FÉRIAS.JPG", "images"), ("contas.2026.xlsx", "docs"),
    ("vídeo.mov", "media"), ("canção.MP3", "media"), ("sem extensão", "other"),
])
def test_grid_categories(name, group):
    assert vm.file_group(name) == group


def test_finder_batch_to_nested_folder(tmp_path):
    from hades.imports import import_files

    _, _, _, _, engine, cache = seed(tmp_path, {"Fotos/2026/antigo.pdf": b"old"})
    sources = [tmp_path / name for name in ("Ação 1.pdf", "ANTIGO.pdf", "foto.png")]
    for src in sources:
        src.write_bytes(src.name.encode())
    saved, errors = run(import_files(engine, sources, "Fotos/2026"))
    assert saved == 2 and len(errors) == 1
    assert "ANTIGO.pdf" in errors[0]
    for src in sources:
        assert src.read_bytes() == src.name.encode()
    for src in (sources[0], sources[2]):
        path = f"Fotos/2026/{src.name}"
        assert engine.file_record(path)
        assert (cache / path).read_bytes() == src.read_bytes()
    run(engine.materialize("Fotos/2026/antigo.pdf"))
    assert (cache / "Fotos/2026/antigo.pdf").read_bytes() == b"old"


def test_finder_drop_root_and_local_collision(tmp_path):
    from hades.imports import import_files

    _, _, _, _, engine, cache = seed(tmp_path, {})
    src = tmp_path / "teste.txt"
    src.write_text("novo")
    (cache / src.name).write_text("original")
    saved, errors = run(import_files(engine, [src, tmp_path], ""))
    assert saved == 0 and len(errors) == 2
    assert (cache / src.name).read_text() == "original"
    other = tmp_path / "outro.txt"
    other.write_text("novo")
    assert run(import_files(engine, [other], "")) == (1, [])
    assert engine.file_record(other.name)


@pytest.mark.parametrize("folder", ["", "Destino"])
def test_finder_tree_survives_remote_rebuild(tmp_path, folder):
    from hades.imports import import_files

    _, _, other, _, engine, _ = seed(tmp_path, {"Destino/inicial": b"x"})
    src = tmp_path / "Álbum 2026"
    (src / "A/B/Vazia").mkdir(parents=True)
    (src / "outra").mkdir()
    (src / ".DS_Store").write_bytes(b"skip")
    (src / "A/B/foto.jpg").write_bytes(b"abc")
    (src / "outra/foto.jpg").write_bytes(b"xyz")
    extra = tmp_path / "extra.pdf"
    extra.write_bytes(b"pdf")
    saved, errors = run(import_files(engine, [src, extra], folder))
    assert saved == 8 and not errors
    run(other.rebuild_from_remote())
    prefix = folder + "/" if folder else ""
    root = prefix + src.name
    assert other.is_dir(root + "/A/B/Vazia")
    assert other.file_record(prefix + extra.name)
    assert not other.file_record(root + "/.DS_Store")
    for rel in ("A/B/foto.jpg", "outra/foto.jpg"):
        assert run(other.materialize(root + "/" + rel)).read_bytes() == (src / rel).read_bytes()


def test_finder_merge_keeps_original_and_skips_symlink(tmp_path):
    from hades.imports import import_files

    _, _, _, _, engine, cache = seed(tmp_path, {"Fotos/a.jpg": b"original"})
    src = tmp_path / "fotos"
    src.mkdir()
    (src / "A.jpg").write_bytes(b"conflict")
    (src / "b.jpg").write_bytes(b"new")
    (src / "loop").symlink_to(src)
    saved, errors = run(import_files(engine, [src], ""))
    assert saved == 1 and len(errors) == 2
    assert (cache / "Fotos/b.jpg").read_bytes() == b"new"
    assert run(engine.materialize("Fotos/a.jpg")).read_bytes() == b"original"


def test_item_details_offline_and_cloud(tmp_path):
    _, _, _, _, engine, cache = seed(tmp_path, {
        "docs/local.pdf": b"abcd", "docs/arquivos/remoto.txt": b"abc",
    })
    run(engine.pin("docs/local.pdf"))
    run(engine.mkdir("docs/vazia"))
    items = {item["path"]: item for item in engine.list_entries(recursive=True)}
    local = dict(vm.item_details(engine, items["docs/local.pdf"]))
    assert local["Neste computador"] == "Sim"
    assert local["Formato"] == "PDF"
    assert local["Tamanho local"] == "4 B"
    assert local["Fixado para uso offline"] == "Sim"
    assert len(local["SHA-256 registrado"]) == 64
    remote = dict(vm.item_details(engine, items["docs/arquivos/remoto.txt"]))
    assert remote["Neste computador"] == "Não"
    assert "Local no computador" not in remote
    folder = dict(vm.item_details(engine, items["docs"]))
    assert folder["Tamanho total"] == "7 B"
    assert folder["Tamanho das cópias locais"] == "4 B"
    assert folder["Subpastas"] == "2"
    assert folder["Somente na nuvem"] == "1"
    assert not (cache / "docs/arquivos/remoto.txt").exists()


def test_storage_explains_single_and_multiple_parts(tmp_path):
    _, _, _, _, engine, _ = seed(tmp_path, {"a": b"x", "b": b"x" * 1000})
    first, second = engine.list_entries()
    label = "Como está guardado no Telegram"
    assert dict(vm.item_details(engine, first))[label] == "Arquivo inteiro, sem divisão."
    description = dict(vm.item_details(engine, second))[label]
    assert "partes" in description and "ao baixar" in description


def test_rename_folder_keeps_contents_pins_and_empty_dirs(tmp_path):
    g, _, other, _, engine, cache = seed(tmp_path, {
        "docs/sub/a.txt": b"texto", "docs/b.pdf": b"pdf"})
    run(engine.mkdir("docs/sub/vazia"))
    run(engine.pin("docs/sub/a.txt"))
    uploads = list(g.blob_uploads)
    assert run(engine.rename_item("docs", "Meus dados")) == "Meus dados"
    assert not (cache / "docs").exists()
    assert (cache / "Meus dados/sub/a.txt").read_bytes() == b"texto"
    assert engine.derived_state("Meus dados/sub/a.txt") == "pinned"
    assert engine.derived_state("Meus dados/b.pdf") == "cloud"
    run(other.sync_once())
    assert not other.is_dir("docs") and other.is_dir("Meus dados/sub/vazia")
    assert run(other.materialize("Meus dados/b.pdf")).read_bytes() == b"pdf"
    assert not other.state["trash"] and g.blob_uploads == uploads


def test_rename_file_and_conflicts(tmp_path):
    g, _, other, _, engine, cache = seed(tmp_path, {"p/a.pdf": b"abc", "p/b.pdf": b"xyz"})
    for bad in ("", "..", "a/b", "B.pdf", ".DS_Store"):
        with pytest.raises(ValueError):
            run(engine.rename_item("p/a.pdf", bad))
    assert run(engine.rename_item("p/a.pdf", "Meu arquivo.pdf")) == "p/Meu arquivo.pdf"
    assert not (cache / "p/Meu arquivo.pdf").exists()
    run(other.sync_once())
    assert run(other.materialize("p/Meu arquivo.pdf")).read_bytes() == b"abc"
    assert not other.state["trash"]


def test_folder_rename_offline_rolls_back(tmp_path):
    from unittest.mock import AsyncMock
    g, _, _, _, engine, cache = seed(tmp_path, {"docs/a": b"x"})
    run(engine.pin("docs"))
    g.publish_system_text = AsyncMock(side_effect=OSError("sem conexão"))
    with pytest.raises(OSError):
        run(engine.rename_item("docs", "nova"))
    assert (cache / "docs/a").read_bytes() == b"x"
    assert engine.is_dir("docs") and not engine.is_dir("nova")


def test_move_tree_between_folders_and_back(tmp_path):
    g, _, other, _, engine, cache = seed(tmp_path, {
        "A/doc": b"doc", "A/sub/foto": b"foto", "B/outro": b"outro"})
    run(engine.mkdir("A/vazia"))
    run(engine.pin("A/doc"))
    before = list(g.blob_uploads)
    run(engine.move_item("A", "B"))
    run(other.sync_once())
    assert other.is_dir("B/A/vazia") and not other.is_dir("A")
    assert engine.derived_state("B/A/doc") == "pinned"
    assert (cache / "B/A/doc").read_bytes() == b"doc"
    assert engine.derived_state("B/A/sub/foto") == "cloud"
    run(engine.move_item("B/A", ""))
    assert engine.is_dir("A/vazia") and not engine.is_dir("B/A")
    assert not engine.state["trash"] and g.blob_uploads == before


def test_invalid_folder_drop(tmp_path):
    from hades.crypto import VaultError
    _, _, _, _, engine, _ = seed(tmp_path, {"A/sub/doc": b"a", "B/a/doc": b"b"})
    for target in ("", "A", "A/sub", "B", "missing"):
        with pytest.raises(VaultError):
            run(engine.move_item("A", target))
    assert engine.file_record("A/sub/doc") and engine.file_record("B/a/doc")
