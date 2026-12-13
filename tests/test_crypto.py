import os
import struct

import pytest

from hades import crypto

FAST_KDF = {"time_cost": 1, "memory_cost": 8 * 1024, "parallelism": 1}


def test_vault_password_and_recovery():
    header, master, kit = crypto.create_vault("senha-bem-forte", FAST_KDF)
    assert crypto.unlock_with_password(header, "senha-bem-forte") == master
    assert crypto.unlock_with_recovery(header, kit) == master
    # kit com espaços/minúsculas também abre
    assert crypto.unlock_with_recovery(header, kit.lower().replace("-", " ")) == master
    with pytest.raises(crypto.VaultUnlockError):
        crypto.unlock_with_password(header, "senha-errada")
    with pytest.raises(crypto.VaultUnlockError):
        crypto.unlock_with_recovery(header, "AAAA-BBBB-CCCC")


def test_file_stream_roundtrip(tmp_path):
    src = tmp_path / "orig.bin"
    data = os.urandom(10_000)
    src.write_bytes(data)
    key = os.urandom(32)
    cipher = tmp_path / "cipher.bin"
    plain = tmp_path / "plain.bin"
    crypto.encrypt_file_stream(src, cipher, key, "blob1", chunk_size=1024)
    assert data not in cipher.read_bytes()
    crypto.decrypt_file_stream(cipher, plain, key, "blob1", chunk_size=1024)
    assert plain.read_bytes() == data


def test_empty_file_roundtrip(tmp_path):
    src = tmp_path / "vazio.txt"
    src.write_bytes(b"")
    key = os.urandom(32)
    cipher = tmp_path / "c.bin"
    plain = tmp_path / "p.bin"
    crypto.encrypt_file_stream(src, cipher, key, "blob0", chunk_size=64)
    crypto.decrypt_file_stream(cipher, plain, key, "blob0", chunk_size=64)
    assert plain.read_bytes() == b""


def _records(data: bytes) -> list[bytes]:
    records = []
    pos = 0
    while pos < len(data):
        (ct_len,) = struct.unpack(">I", data[pos : pos + 4])
        end = pos + 4 + 12 + ct_len
        records.append(data[pos:end])
        pos = end
    return records


def _cipher(tmp_path) -> tuple[bytes, bytes]:
    src = tmp_path / "orig.bin"
    src.write_bytes(os.urandom(3000))
    key = os.urandom(32)
    cipher = tmp_path / "cipher.bin"
    crypto.encrypt_file_stream(src, cipher, key, "blobX", chunk_size=1024)
    return key, cipher.read_bytes()


def test_tampered_block_detected(tmp_path):
    key, data = _cipher(tmp_path)
    tampered = bytearray(data)
    tampered[-5] ^= 0xFF
    bad = tmp_path / "bad.bin"
    bad.write_bytes(bytes(tampered))
    with pytest.raises(crypto.IntegrityError):
        crypto.decrypt_file_stream(bad, tmp_path / "out", key, "blobX", 1024)


def test_reordered_blocks_detected(tmp_path):
    key, data = _cipher(tmp_path)
    records = _records(data)
    assert len(records) >= 3
    records[0], records[1] = records[1], records[0]
    bad = tmp_path / "bad.bin"
    bad.write_bytes(b"".join(records))
    with pytest.raises(crypto.IntegrityError):
        crypto.decrypt_file_stream(bad, tmp_path / "out", key, "blobX", 1024)


def test_truncated_detected(tmp_path):
    key, data = _cipher(tmp_path)
    records = _records(data)
    bad = tmp_path / "bad.bin"
    bad.write_bytes(b"".join(records[:-1]))  # sem o bloco final
    with pytest.raises(crypto.IntegrityError):
        crypto.decrypt_file_stream(bad, tmp_path / "out", key, "blobX", 1024)
    bad.write_bytes(data[: len(data) - 10])  # corte no meio do bloco
    with pytest.raises(crypto.IntegrityError):
        crypto.decrypt_file_stream(bad, tmp_path / "out", key, "blobX", 1024)


def test_split_and_join(tmp_path):
    src = tmp_path / "grande.bin"
    data = os.urandom(5000)
    src.write_bytes(data)
    parts = crypto.split_file(src, 700, tmp_path / "parts", "stem")
    assert len(parts) == 8
    assert all(p.stat().st_size <= 700 for p in parts)
    joined = tmp_path / "joined.bin"
    crypto.join_parts(parts, joined)
    assert joined.read_bytes() == data
