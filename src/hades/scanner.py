"""Varredura da pasta sincronizada."""

from __future__ import annotations

import fnmatch
import time
from dataclasses import dataclass
from pathlib import Path

from .crypto import sha256_file

IGNORED_DIRS = {".git", "__pycache__", ".hades-tmp"}
IGNORED_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
IGNORED_PATTERNS = ["*.tmp", "*.temp", "*.part", "*~", ".#*", "*.swp", "*.crdownload"]


def is_ignored(rel_path: str) -> bool:
    parts = rel_path.split("/")
    if any(part in IGNORED_DIRS for part in parts[:-1]):
        return True
    name = parts[-1]
    if name in IGNORED_NAMES:
        return True
    return any(fnmatch.fnmatch(name, pattern) for pattern in IGNORED_PATTERNS)


@dataclass
class LocalFile:
    path: str  # relativo, com barras "/"
    size: int
    mtime: float
    content_hash: str


def scan(sync_dir: Path, log=lambda msg: None) -> dict[str, LocalFile]:
    """Varre a pasta e retorna {caminho_relativo: LocalFile} com hash."""
    found: dict[str, LocalFile] = {}
    if not sync_dir.exists():
        return found
    seen_lower: dict[str, str] = {}
    for path in sorted(sync_dir.rglob("*")):
        if path.is_symlink():
            log(f"ignorando link simbólico: {path.relative_to(sync_dir)}")
            continue
        if not path.is_file():
            continue
        rel = path.relative_to(sync_dir).as_posix()
        if is_ignored(rel):
            continue
        lower = rel.lower()
        if lower in seen_lower and seen_lower[lower] != rel:
            log(
                "aviso: nomes que só diferem por maiúsculas/minúsculas "
                f"({seen_lower[lower]} × {rel}); sincronizando só o primeiro "
                "para não colidir no Mac"
            )
            continue
        seen_lower[lower] = rel
        try:
            stat = path.stat()
            digest = sha256_file(path)
        except OSError as exc:
            log(f"aviso: não consegui ler {rel}: {exc}")
            continue
        found[rel] = LocalFile(
            path=rel, size=stat.st_size, mtime=stat.st_mtime, content_hash=digest
        )
    return found


def wait_stable(path: Path, interval: float = 0.6, timeout: float = 30.0) -> bool:
    """Espera o arquivo parar de mudar (cópia/download em andamento)."""
    deadline = time.monotonic() + timeout
    try:
        last = (path.stat().st_size, path.stat().st_mtime)
    except OSError:
        return False
    while time.monotonic() < deadline:
        time.sleep(interval)
        try:
            current = (path.stat().st_size, path.stat().st_mtime)
        except OSError:
            return False
        if current == last:
            return True
        last = current
    return False
