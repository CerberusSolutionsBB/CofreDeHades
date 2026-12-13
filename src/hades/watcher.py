"""Observação da pasta sincronizada (watchdog)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from .scanner import is_ignored


class _Handler(FileSystemEventHandler):
    def __init__(self, sync_dir: Path, loop: asyncio.AbstractEventLoop, event: asyncio.Event):
        self.sync_dir = sync_dir
        self.loop = loop
        self.event = event

    def _notify(self, src_path: str) -> None:
        try:
            rel = Path(src_path).relative_to(self.sync_dir).as_posix()
        except ValueError:
            return
        if rel == "." or is_ignored(rel):
            return
        self.loop.call_soon_threadsafe(self.event.set)

    def on_created(self, event):
        self._notify(event.src_path)

    def on_modified(self, event):
        if not event.is_directory:
            self._notify(event.src_path)

    def on_deleted(self, event):
        self._notify(event.src_path)

    def on_moved(self, event):
        self._notify(event.src_path)
        self._notify(event.dest_path)


class FolderWatcher:
    def __init__(self, sync_dir: Path, loop: asyncio.AbstractEventLoop):
        self.changed = asyncio.Event()
        self._observer = Observer()
        self._observer.schedule(
            _Handler(sync_dir, loop, self.changed),
            str(sync_dir),
            recursive=True,
        )

    def start(self) -> None:
        self._observer.start()

    def stop(self) -> None:
        self._observer.stop()
        self._observer.join(timeout=5)
