import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from telethon.errors import PasswordHashInvalidError, SessionPasswordNeededError

from hades import config, crypto
from hades.onboarding import AccessFlow, RetryAccount


def run_step(flow, call, steps):
    async def exercise():
        task = asyncio.create_task(call)
        for step, response in steps:
            while flow.screens.empty():
                if task.done():
                    await task
                    pytest.fail(f"Etapa ausente: {step}")
                await asyncio.sleep(.001)
            name, data, answer = flow.screens.get_nowait()
            assert name == step
            if answer:
                answer.set_result(response)
        return await task

    return asyncio.run(asyncio.wait_for(exercise(), timeout=5))


def test_gui_credentials_validation():
    cfg = config.Config()
    flow = AccessFlow()
    run_step(flow, flow.credentials(cfg), [
        ("credentials", ("abc", "x")),
        ("credentials", ("12345", "a" * 32)),
    ])
    assert cfg.api_id == 12345 and cfg.has_api_credentials


def test_qr_renews_and_telegram_password_retries():
    flow = AccessFlow()
    qr = Mock(url="test")
    qr.wait = AsyncMock(side_effect=[asyncio.TimeoutError(), SessionPasswordNeededError(None)])
    client = Mock()
    client.qr_login = AsyncMock(return_value=qr)
    client.sign_in = AsyncMock(side_effect=[PasswordHashInvalidError(None), True])
    run_step(flow, flow.authorize(client), [
        ("qr", None), ("qr", None), ("telegram", ("bad",)),
        ("telegram", ("good",)), ("waiting", None),
    ])
    assert client.sign_in.await_count == 2


def test_wrong_account_restarts_without_creating_vault():
    flow = AccessFlow()
    client = Mock(log_out=AsyncMock(return_value=True))
    with pytest.raises(RetryAccount):
        run_step(flow, flow.confirm(client, "Exemplo", "teste"), [("account", None)])
    client.log_out.assert_awaited_once()


def test_gui_new_vault_and_recovery(monkeypatch):
    flow = AccessFlow()
    create = crypto.create_vault
    header, key, kit = create("teste-local-apenas")
    monkeypatch.setattr(crypto, "create_vault", lambda _: (header, key, kit))
    gateway = Mock(publish_system_text=AsyncMock(return_value=7), pin_message=AsyncMock())
    result = run_step(flow, flow.create(gateway), [
        ("create", ("abc", "abc")),
        ("create", ("teste-local-apenas", "outro")),
        ("create", ("teste-local-apenas", "teste-local-apenas")),
        ("kit", True),
    ])
    assert result == key
    gateway.pin_message.assert_awaited_once_with(7)
    assert run_step(flow, flow.unlock(header), [
        ("unlock", ("inválida",)), ("unlock", None), ("recovery", (kit,))
    ]) == key


@pytest.mark.parametrize("connected", [True, False])
def test_open_gui_without_terminal(tmp_path, monkeypatch, connected):
    from types import SimpleNamespace
    import telethon
    from hades import cli, telegram_gateway
    from test_engine import FakeGateway

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr("builtins.input", lambda *_: pytest.fail("prompt de terminal"))
    monkeypatch.setattr("getpass.getpass", lambda *_: pytest.fail("senha no terminal"))
    cfg = config.Config(api_id=123, api_hash="b" * 32, group_id=11,
                        account_id=42 if connected else None, sync_dir=str(tmp_path / "legacy"))
    config.save_config(cfg)
    client = Mock()
    client.connect = AsyncMock()
    client.disconnect = AsyncMock()
    client.is_user_authorized = AsyncMock(return_value=connected)
    client.get_me = AsyncMock(return_value=SimpleNamespace(
        id=42, first_name="Teste", last_name="", username="teste"))
    client.qr_login = AsyncMock(return_value=Mock(url="demo", wait=AsyncMock()))
    monkeypatch.setattr(telethon, "TelegramClient", lambda *a, **kw: client)
    gateway = FakeGateway()
    gateway.group = SimpleNamespace(id=11, title="Teste")
    gateway.find_group = AsyncMock(return_value=gateway.group)
    gateway.ensure_system_topic = AsyncMock(return_value=22)
    monkeypatch.setattr(telegram_gateway, "TelegramGateway", lambda *a, **kw: gateway)
    header, _, _ = crypto.create_vault("apenas-teste")
    monkeypatch.setattr(cli, "find_vault_header", AsyncMock(return_value=header))
    flow = AccessFlow()

    async def open_gui():
        async with cli.open_engine(SimpleNamespace(command="gui"), interactive=False, access=flow):
            pass

    steps = [] if connected else [("qr", None), ("waiting", None), ("account", True)]
    run_step(flow, open_gui(), steps + [("unlock", ("apenas-teste",))])
    assert config.load_config().account_id == 42
    assert client.qr_login.await_count == int(not connected)
    client.disconnect.assert_awaited_once()
