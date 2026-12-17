"""Thread de engine assíncrono para a GUI Material.

Mantém o loop asyncio próprio para a conexão com o Telegram; a janela nunca
congela. Extraído da classe EngineThread do gui.py clássico.
"""

from __future__ import annotations

import asyncio
import threading
from contextlib import asynccontextmanager
from typing import Callable

from .cli import open_engine


class EngineThread:
    """Loop asyncio próprio mantendo a conexão; a janela nunca congela."""

    def __init__(self, args, password: str | None = None, access=None):
        self.access = access
        self._opening = None
        self._cancelled = threading.Event()
        self.args = args
        self.password = password
        self.loop = asyncio.new_event_loop()
        self.engine = None
        self.cfg = None
        self.sync_dir = None
        self.error: BaseException | None = None
        self._context = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)

        async def enter() -> None:
            self._context = open_engine(
                self.args,
                vault_password=self.password,
                interactive=False,
                access=self.access,
            )
            self.engine, self.cfg, self.sync_dir, _ = \
                await self._context.__aenter__()

        try:
            self._opening = self.loop.create_task(enter())
            if self._cancelled.is_set():
                self._opening.cancel()
            self.loop.run_until_complete(self._opening)
        except BaseException as exc:  # noqa: BLE001 - mostrado na janela
            self.error = exc
            self.loop.close()
            return
        finally:
            self.password = None
            self._ready.set()
        try:
            self.loop.run_forever()
        finally:
            self.loop.run_until_complete(self.loop.shutdown_asyncgens())
            self.loop.run_until_complete(self.loop.shutdown_default_executor())
            self.loop.close()

    def start(self) -> None:
        self._thread.start()

    def cancel_access(self) -> None:
        self._cancelled.set()
        if not self._ready.is_set() and self._opening and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self._opening.cancel)

    def ready(self) -> bool:
        return self._ready.is_set()

    def submit(self, coro, done: queue.Queue, tag: str) -> None:
        import queue  # noqa: F401  (done já é queue.Queue)
        future = asyncio.run_coroutine_threadsafe(coro, self.loop)

        def callback(fut) -> None:
            try:
                done.put((tag, True, fut.result()))
            except BaseException as exc:  # noqa: BLE001
                done.put((tag, False, exc))

        future.add_done_callback(callback)

    def close(self) -> None:
        if self._context is not None and self.error is None:
            try:
                future = asyncio.run_coroutine_threadsafe(
                    self._context.__aexit__(None, None, None), self.loop
                )
                future.result(timeout=15)
            except Exception as exc:  # noqa: BLE001
                from .cli import log
                log(f"Falha ao desconectar: {exc}")
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(timeout=5)
