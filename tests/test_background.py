import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from hades import background


def test_periodic_sync_records_stats(monkeypatch):
    worker = Mock()
    worker.engine.sync_once = AsyncMock(return_value={"uploaded": 1})
    record = Mock()
    monkeypatch.setattr(background, "record_status", record)
    stats = asyncio.run(background.synchronize(worker))
    record.assert_called_once_with(worker.engine, worker.cfg, worker.sync_dir, stats)
    assert stats == {"uploaded": 1}


@pytest.mark.parametrize("confirmed", [False, True])
def test_logout_requires_server_confirmation(monkeypatch, confirmed):
    worker = Mock()
    client = worker.engine.gateway.client
    client.log_out = AsyncMock(return_value=confirmed)
    cfg = Mock(account_id=123)
    save = Mock()
    monkeypatch.setattr(background.config, "load_config", lambda: cfg)
    monkeypatch.setattr(background.config, "save_config", save)
    if confirmed:
        asyncio.run(background.sign_out(worker))
        save.assert_called_once_with(cfg)
        assert cfg.account_id is None
    else:
        with pytest.raises(RuntimeError):
            asyncio.run(background.sign_out(worker))
        save.assert_not_called()
        assert cfg.account_id == 123
    client.log_out.assert_awaited_once()


def test_mac_login_toggle(tmp_path, monkeypatch):
    import plistlib
    from hades import desktop
    from hades.cli import build_parser

    exe = tmp_path / "Cofre local" / "hades"
    exe.parent.mkdir()
    exe.touch(mode=0o700)
    target = tmp_path / "LaunchAgents" / "hades.plist"
    monkeypatch.setattr(desktop, "hades_executable", lambda: exe)
    monkeypatch.setattr(desktop, "login_file", lambda: target)
    assert not desktop.login_enabled()
    desktop.set_login_enabled(True)
    assert desktop.login_enabled()
    job = plistlib.loads(target.read_bytes())
    assert job["RunAtLoad"] and not job["KeepAlive"]
    assert job["LimitLoadToSessionType"] == "Aqua"
    assert job["ProgramArguments"] == [str(exe), "gui", "--background"]
    parser = build_parser()
    assert parser.parse_args(job["ProgramArguments"][1:]).background
    assert not parser.parse_args(["gui"]).background
    desktop.set_login_enabled(False)
    assert not desktop.login_enabled()
    target.write_bytes(plistlib.dumps({"Label": "outro"}))
    with pytest.raises(ValueError):
        desktop.set_login_enabled(False)
    assert target.exists()


def test_mac_bundle_metadata(tmp_path, monkeypatch):
    import plistlib
    from hades import __version__, mac_app

    (tmp_path / "Python").touch()
    monkeypatch.setattr(mac_app.sys, "base_prefix", str(tmp_path))

    def build_stub(command, **kwargs):
        if command[0] == "/usr/bin/clang":
            mac_app.Path(command[-1]).touch()

    monkeypatch.setattr(mac_app.subprocess, "run", build_stub)
    mac_app.build(tmp_path)
    binary = mac_app.executable(tmp_path)
    info = plistlib.loads((binary.parent.parent / "Info.plist").read_bytes())
    assert binary.name == info["CFBundleDisplayName"] == info["CFBundleExecutable"] == "Cofre de Hades"
    assert info["CFBundleVersion"] == __version__
