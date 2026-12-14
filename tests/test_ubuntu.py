from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from xml.etree import ElementTree

import pytest

from hades import desktop, ubuntu

PACKAGING = Path(__file__).parents[1] / "packaging"


def test_appstream_launcher():
    meta = ElementTree.parse(PACKAGING / f"{ubuntu.APP_ID}.metainfo.xml")
    assert meta.findtext("id") == ubuntu.APP_ID
    assert meta.findtext("launchable") == ubuntu.LAUNCHER.name
    entry = (PACKAGING / ubuntu.LAUNCHER.name).read_text()
    assert f"Icon={ubuntu.APP_ID}\n" in entry
    assert f"Exec={ubuntu.EXECUTABLE} gui\n" in entry


def test_migration_preserves_personal_shortcuts(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = desktop.install_desktop_entry()
    original = path.read_bytes()
    ubuntu.migrate_launcher()
    assert not path.exists()
    assert path.with_suffix(".desktop.bak").read_bytes() == original
    ubuntu.migrate_launcher()
    path.write_bytes(original + b"Comment=personalizado\n")
    ubuntu.migrate_launcher()
    assert path.exists()


def test_shortcut(tmp_path, monkeypatch):
    home = tmp_path / "Área de Trabalho"
    home.mkdir()
    monkeypatch.setattr(ubuntu, "LAUNCHER", PACKAGING / ubuntu.LAUNCHER.name)
    run = Mock(return_value=SimpleNamespace(stdout=str(home)))
    monkeypatch.setattr(ubuntu.subprocess, "run", run)
    path = ubuntu.shortcut_path()
    assert path.parent == home
    assert ubuntu.toggle_shortcut(path)
    assert path.stat().st_mode & 0o100
    assert not ubuntu.toggle_shortcut(path)
    assert not path.exists()
    path.write_text("personalizado")
    with pytest.raises(ValueError):
        ubuntu.toggle_shortcut(path)
    assert path.read_text() == "personalizado"
    run.return_value.stdout = str(Path.home())
    with pytest.raises(ValueError):
        ubuntu.shortcut_path()


def test_download():
    assert ubuntu.download_url("0.26.0").endswith("/v0.26.0/cofre-de-hades-v0.26.0-ubuntu-amd64.deb")
    assert ubuntu.download_url("invalid") == ubuntu.SITE
