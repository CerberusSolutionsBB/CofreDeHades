"""Criptografia do Cofre de Hades.

Modelo de chaves (desenho, seção 8.2):
- chave-mestra aleatória de 32 bytes;
- senha do usuário -> Argon2id -> chave que embrulha a chave-mestra;
- kit de recuperação (segredo aleatório) -> HKDF -> chave que também
  embrulha a chave-mestra;
- cada arquivo tem chave própria aleatória, embrulhada pela chave-mestra;
- conteúdo cifrado com AES-256-GCM em blocos, cada bloco autenticado e
  amarrado à sua posição (índice + marca de último bloco no AAD), de modo
  que bloco adulterado, reordenado ou truncado é detectado.
"""

from __future__ import annotations

import base64
import hashlib
import os
import struct
from pathlib import Path
from typing import BinaryIO

from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

KEY_SIZE = 32
NONCE_SIZE = 12
DEFAULT_CHUNK_SIZE = 4 * 1024 * 1024  # 4 MiB de texto puro por bloco

# Parâmetros Argon2id padrão (memória em KiB). Guardados no cabeçalho do
# cofre, então podem ser aumentados no futuro sem quebrar cofres antigos.
DEFAULT_KDF = {"time_cost": 3, "memory_cost": 64 * 1024, "parallelism": 4}


class VaultError(Exception):
    """Erro genérico do cofre."""


class VaultUnlockError(VaultError):
    """Senha ou kit de recuperação não abriram o cofre."""


class IntegrityError(VaultError):
    """Dado criptografado adulterado, reordenado ou truncado."""


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


def derive_kek(password: str, salt: bytes, params: dict) -> bytes:
    """Deriva a chave que embrulha a chave-mestra a partir da senha."""
    return hash_secret_raw(
        secret=password.encode("utf-8"),
        salt=salt,
        time_cost=int(params["time_cost"]),
        memory_cost=int(params["memory_cost"]),
        parallelism=int(params["parallelism"]),
        hash_len=KEY_SIZE,
        type=Type.ID,
    )


def _wrap(wrapping_key: bytes, key: bytes, aad: bytes) -> dict:
    nonce = os.urandom(NONCE_SIZE)
    ct = AESGCM(wrapping_key).encrypt(nonce, key, aad)
    return {"nonce": _b64(nonce), "ct": _b64(ct)}


def _unwrap(wrapping_key: bytes, wrapped: dict, aad: bytes) -> bytes:
    try:
        return AESGCM(wrapping_key).decrypt(
            _unb64(wrapped["nonce"]), _unb64(wrapped["ct"]), aad
        )
    except (InvalidTag, KeyError, ValueError) as exc:
        raise VaultUnlockError("não foi possível desembrulhar a chave") from exc


def format_recovery_kit(secret: bytes) -> str:
    """Formata o segredo de recuperação em grupos legíveis."""
    encoded = base64.b32encode(secret).decode("ascii").rstrip("=")
    groups = [encoded[i : i + 4] for i in range(0, len(encoded), 4)]
    return "-".join(groups)


def parse_recovery_kit(kit: str) -> bytes:
    cleaned = "".join(kit.split()).replace("-", "").upper()
    padding = "=" * ((8 - len(cleaned) % 8) % 8)
    try:
        return base64.b32decode(cleaned + padding)
    except Exception as exc:  # binascii.Error e afins
        raise VaultUnlockError("kit de recuperação em formato inválido") from exc


def _recovery_key(secret: bytes, salt: bytes) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=KEY_SIZE,
        salt=salt,
        info=b"cofre-de-hades/recovery/v1",
    ).derive(secret)


def create_vault(password: str, kdf_params: dict | None = None) -> tuple[dict, bytes, str]:
    """Cria um cofre novo.

    Retorna (cabeçalho público do cofre, chave-mestra, kit de recuperação).
    O cabeçalho só contém dados embrulhados e pode ser publicado no
    Telegram; sem senha ou kit ele é ruído.
    """
    params = dict(kdf_params or DEFAULT_KDF)
    master_key = os.urandom(KEY_SIZE)
    salt = os.urandom(16)
    kek = derive_kek(password, salt, params)
    recovery_secret = os.urandom(KEY_SIZE)
    recovery_salt = os.urandom(16)
    header = {
        "v": 1,
        "kdf": {"salt": _b64(salt), **params},
        "wrapped_master": _wrap(kek, master_key, b"cofre-de-hades/master/v1"),
        "recovery": {
            "salt": _b64(recovery_salt),
            "wrapped_master": _wrap(
                _recovery_key(recovery_secret, recovery_salt),
                master_key,
                b"cofre-de-hades/master-recovery/v1",
            ),
        },
    }
    return header, master_key, format_recovery_kit(recovery_secret)


def unlock_with_password(header: dict, password: str) -> bytes:
    kdf = header["kdf"]
    params = {k: kdf[k] for k in ("time_cost", "memory_cost", "parallelism")}
    kek = derive_kek(password, _unb64(kdf["salt"]), params)
    return _unwrap(kek, header["wrapped_master"], b"cofre-de-hades/master/v1")


def unlock_with_recovery(header: dict, kit: str) -> bytes:
    secret = parse_recovery_kit(kit)
    recovery = header["recovery"]
    key = _recovery_key(secret, _unb64(recovery["salt"]))
    return _unwrap(
        key, recovery["wrapped_master"], b"cofre-de-hades/master-recovery/v1"
    )


def wrap_file_key(master_key: bytes, file_key: bytes, blob_id: str) -> dict:
    return _wrap(master_key, file_key, f"cofre-de-hades/file-key/{blob_id}".encode())


def unwrap_file_key(master_key: bytes, wrapped: dict, blob_id: str) -> bytes:
    return _unwrap(
        master_key, wrapped, f"cofre-de-hades/file-key/{blob_id}".encode()
    )


def encrypt_bytes(master_key: bytes, plaintext: bytes, aad: bytes) -> bytes:
    """Cifra um bloco pequeno (evento, manifesto, índice). nonce + ct."""
    nonce = os.urandom(NONCE_SIZE)
    return nonce + AESGCM(master_key).encrypt(nonce, plaintext, aad)


def decrypt_bytes(master_key: bytes, data: bytes, aad: bytes) -> bytes:
    if len(data) <= NONCE_SIZE:
        raise IntegrityError("dado criptografado curto demais")
    nonce, ct = data[:NONCE_SIZE], data[NONCE_SIZE:]
    try:
        return AESGCM(master_key).decrypt(nonce, ct, aad)
    except InvalidTag as exc:
        raise IntegrityError("autenticação falhou (dado adulterado?)") from exc


def _chunk_aad(blob_id: str, index: int, is_final: bool) -> bytes:
    return f"cofre-de-hades/blob/{blob_id}/{index}/{1 if is_final else 0}".encode()


def encrypt_file_stream(
    src: Path,
    dst: Path,
    file_key: bytes,
    blob_id: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> int:
    """Cifra `src` para `dst` em blocos. Retorna o tamanho cifrado.

    Formato de cada registro: [4 bytes: tamanho do ct][12 bytes: nonce][ct]
    """
    aes = AESGCM(file_key)
    written = 0
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        index = 0
        current = fin.read(chunk_size)
        while True:
            following = fin.read(chunk_size)
            is_final = len(following) == 0
            nonce = os.urandom(NONCE_SIZE)
            ct = aes.encrypt(nonce, current, _chunk_aad(blob_id, index, is_final))
            record = struct.pack(">I", len(ct)) + nonce + ct
            fout.write(record)
            written += len(record)
            if is_final:
                break
            current = following
            index += 1
    return written


def decrypt_file_stream(
    src: Path,
    dst: Path,
    file_key: bytes,
    blob_id: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
) -> int:
    """Descriptografa `src` para `dst` conferindo cada bloco.

    Levanta IntegrityError se algum bloco estiver adulterado, fora de
    ordem ou se o arquivo estiver truncado (o último bloco presente não
    autentica como bloco final).
    """
    aes = AESGCM(file_key)
    written = 0
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        index = 0
        while True:
            header = fin.read(4)
            if not header:
                raise IntegrityError(
                    "arquivo cifrado truncado: bloco final ausente"
                )
            if len(header) < 4:
                raise IntegrityError("arquivo cifrado truncado no cabeçalho")
            (ct_len,) = struct.unpack(">I", header)
            if ct_len > chunk_size + 16:
                raise IntegrityError("bloco cifrado maior que o esperado")
            nonce = fin.read(NONCE_SIZE)
            ct = fin.read(ct_len)
            if len(nonce) < NONCE_SIZE or len(ct) < ct_len:
                raise IntegrityError("arquivo cifrado truncado no bloco")
            # O bloco é o último se não houver mais nada depois dele.
            pos = fin.tell()
            is_final = fin.read(1) == b""
            if not is_final:
                fin.seek(pos)
            try:
                plain = aes.decrypt(
                    nonce, ct, _chunk_aad(blob_id, index, is_final)
                )
            except InvalidTag as exc:
                raise IntegrityError(
                    f"bloco {index} não autenticou "
                    "(adulterado, reordenado ou truncado)"
                ) from exc
            fout.write(plain)
            written += len(plain)
            if is_final:
                break
            index += 1
    return written


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def split_file(src: Path, part_size: int, out_dir: Path, stem: str) -> list[Path]:
    """Divide `src` em partes de no máximo `part_size` bytes."""
    out_dir.mkdir(parents=True, exist_ok=True)
    parts: list[Path] = []
    with open(src, "rb") as fin:
        index = 0
        while True:
            data = fin.read(part_size)
            if not data and parts:
                break
            part = out_dir / f"{stem}.part{index:04d}"
            part.write_bytes(data)
            parts.append(part)
            index += 1
            if len(data) < part_size:
                break
    return parts


def join_parts(parts: list[Path], dst: Path) -> int:
    written = 0
    with open(dst, "wb") as fout:
        for part in parts:
            data = part.read_bytes()
            fout.write(data)
            written += len(data)
    return written
