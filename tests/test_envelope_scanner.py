import os

from hades import crypto, envelope, scanner


def test_event_envelope_hides_plaintext():
    master = os.urandom(32)
    event = {"op": "put", "path": "Segredos/contrato.pdf", "hash": "abc123"}
    text = envelope.encode_event(master, event)
    assert text.startswith("HADES1 EVENT")
    assert "contrato" not in text
    assert "Segredos" not in text
    assert envelope.decode_event(master, text) == event
    assert envelope.decode_event(master, "mensagem qualquer") is None


def test_manifest_and_header_roundtrip():
    master = os.urandom(32)
    manifest = {"files": {"a/b.txt": {"size": 3}}, "last_event_id": 42}
    data = envelope.encode_manifest(master, manifest)
    assert b"b.txt" not in data
    assert envelope.decode_manifest(master, data) == manifest

    header, _, _ = crypto.create_vault(
        "senha-bem-forte", {"time_cost": 1, "memory_cost": 8192, "parallelism": 1}
    )
    text = envelope.encode_vault_header(header)
    assert envelope.decode_vault_header(text) == header
    assert envelope.decode_vault_header("outra coisa") is None


def test_scanner_ignores_junk(tmp_path):
    (tmp_path / "documento.txt").write_text("oi")
    (tmp_path / ".DS_Store").write_text("lixo")
    (tmp_path / "download.tmp").write_text("lixo")
    (tmp_path / "foto.jpg.crdownload").write_text("lixo")
    git = tmp_path / ".git"
    git.mkdir()
    (git / "config").write_text("lixo")
    sub = tmp_path / "Projetos"
    sub.mkdir()
    (sub / "codigo.py").write_text("print(1)")

    found = scanner.scan(tmp_path)
    assert set(found) == {"documento.txt", "Projetos/codigo.py"}
    assert found["documento.txt"].content_hash == crypto.sha256_file(
        tmp_path / "documento.txt"
    )


def test_scanner_case_collision(tmp_path):
    (tmp_path / "Arquivo.txt").write_text("um")
    (tmp_path / "arquivo.txt").write_text("dois")
    # Em sistema de arquivos que diferencia caixa, os dois existem;
    # o scanner deve ficar só com um e avisar.
    if len(list(tmp_path.iterdir())) == 2:
        found = scanner.scan(tmp_path)
        assert len(found) == 1
