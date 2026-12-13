"""Operações periódicas e de encerramento da interface gráfica."""
from . import config
from .cli import record_status

SYNC_INTERVAL_MS = 60_000


async def synchronize(worker):
    stats = await worker.engine.sync_once()
    record_status(worker.engine, worker.cfg, worker.sync_dir, stats)
    return stats


async def sign_out(worker):
    """Encerra somente a autorização desta instalação no Telegram."""
    if not await worker.engine.gateway.client.log_out():
        raise RuntimeError("O Telegram não confirmou a saída. Tente novamente.")
    cfg = config.load_config()
    cfg.account_id = None
    config.save_config(cfg)
