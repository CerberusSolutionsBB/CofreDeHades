"""Envelope das mensagens no tópico _sistema.

Por fora, tudo que vai ao Telegram é um cabeçalho curto e sem significado
(`HADES1 ...`) seguido de base64 ilegível. Nomes, caminhos e hashes só
existem dentro do conteúdo criptografado.
"""

from __future__ import annotations

import base64
import json

from . import crypto

PREFIX = "HADES1"
EVENT_AAD = b"cofre-de-hades/event/v1"
MANIFEST_AAD = b"cofre-de-hades/manifest/v1"
INDEX_AAD = b"cofre-de-hades/index/v1"

# Limite prático de uma mensagem de texto; acima disso o evento vai como
# documento anexado no _sistema.
MAX_EVENT_TEXT = 3500


def encode_vault_header(header: dict) -> str:
    payload = base64.b64encode(
        json.dumps(header, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")
    return f"{PREFIX} VAULT\n{payload}"


def decode_vault_header(text: str) -> dict | None:
    if not text or not text.startswith(f"{PREFIX} VAULT"):
        return None
    payload = text.split("\n", 1)[1].strip()
    return json.loads(base64.b64decode(payload).decode("utf-8"))


def encode_event(master_key: bytes, event: dict) -> str:
    raw = json.dumps(event, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
    sealed = crypto.encrypt_bytes(master_key, raw, EVENT_AAD)
    return f"{PREFIX} EVENT\n{base64.b64encode(sealed).decode('ascii')}"


def decode_event(master_key: bytes, text: str) -> dict | None:
    if not text or not text.startswith(f"{PREFIX} EVENT"):
        return None
    payload = text.split("\n", 1)[1].strip()
    raw = crypto.decrypt_bytes(master_key, base64.b64decode(payload), EVENT_AAD)
    return json.loads(raw.decode("utf-8"))


def encode_manifest(master_key: bytes, manifest: dict) -> bytes:
    raw = json.dumps(manifest, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
    return crypto.encrypt_bytes(master_key, raw, MANIFEST_AAD)


def decode_manifest(master_key: bytes, data: bytes) -> dict:
    raw = crypto.decrypt_bytes(master_key, data, MANIFEST_AAD)
    return json.loads(raw.decode("utf-8"))


def blob_caption(blob_id: str, index: int, total: int) -> str:
    return f"{PREFIX} BLOB {blob_id} {index + 1}/{total}"


def is_system_text(text: str | None) -> bool:
    return bool(text) and text.startswith(PREFIX)
