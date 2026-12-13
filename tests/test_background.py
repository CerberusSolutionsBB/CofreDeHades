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
