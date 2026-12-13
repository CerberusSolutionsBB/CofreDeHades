"""Índice local criptografado em repouso.

Fase 0: o índice inteiro é um JSON criptografado com a chave-mestra
(AES-256-GCM), gravado de forma atômica com permissão 0600. A fase 1
troca isso por SQLCipher, como está no desenho. O índice é cache: pode
ser reconstruído a partir do manifesto + eventos do _sistema.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import config as cfgmod
from . import crypto
from .envelope import INDEX_AAD


def empty_state(device_id: str) -> dict:
    return {
        "v": 2,
        "device_id": device_id,
        "group_id": None,
        "system_topic_id": None,
        "topics": {},  # pasta de 1º nível -> topic_id ("" = raiz)
        "files": {},  # caminho -> registro compartilhado (inclui tombstones)
        "blobs": {},  # blob_id -> registro do conteúdo cifrado
        # Estado só deste computador (nunca publicado no manifesto/eventos):
        # caminho -> {presence, pinned, dirty, last_access, cached_size,
        #             cached_hash}
        "local": {},
        "last_event_id": 0,
    }


def save_index(state: dict, master_key: bytes, path: Path | None = None) -> None:
    path = path or cfgmod.index_path()
    raw = json.dumps(state, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
    sealed = crypto.encrypt_bytes(master_key, raw, INDEX_AAD)
    cfgmod.write_private(path, sealed)


def load_index(master_key: bytes, path: Path | None = None) -> dict | None:
    path = path or cfgmod.index_path()
    if not path.exists():
        return None
    raw = crypto.decrypt_bytes(master_key, path.read_bytes(), INDEX_AAD)
    return json.loads(raw.decode("utf-8"))


def save_status(status: dict) -> None:
    """Status público (sem nomes de arquivo) para `hades status`."""
    data = json.dumps(status, indent=2, ensure_ascii=False).encode("utf-8")
    cfgmod.write_private(cfgmod.status_path(), data)


def load_status() -> dict | None:
    path = cfgmod.status_path()
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
