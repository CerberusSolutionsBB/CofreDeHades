"""Testes de arquivos sob demanda e cache LRU (v0.2), sem rede."""

import os
import time

import pytest

from hades import config as cfgmod, crypto, store
from hades.cli import build_parser, normalize_rel_path, parse_browse_input
from hades.config import parse_size
from hades.engine import Engine

from test_engine import FakeGateway, make_engine, run


def seed(tmp_path, files: dict[str, bytes], cache_limit=10 * 1024**3):
    gateway = FakeGateway()
    master = os.urandom(32)
    a, dir_a = make_engine(tmp_path, gateway, master, "linux")
    for name, data in files.items():
        target = dir_a / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    run(a.sync_once())
    b, dir_b = make_engine(
        tmp_path, gateway, master, "mac", cache_limit=cache_limit
    )
    run(b.rebuild_from_remote())
    run(b.sync_once())
    return gateway, master, a, dir_a, b, dir_b


def test_remote_not_downloaded_until_get(tmp_path):
    _, _, _, _, b, dir_b = seed(tmp_path, {"a.txt": b"ola", "p/b.txt": b"mundo"})
    assert not (dir_b / "a.txt").exists()
    entries = {e["name"]: e for e in b.list_entries("")}
    assert entries["a.txt"]["state"] == "cloud"
    assert entries["p"]["is_dir"] and entries["p"]["count"] == 1
    assert b.list_entries("p")[0]["state"] == "cloud"
    run(b.materialize("a.txt"))
    assert (dir_b / "a.txt").read_bytes() == b"ola"
    assert b.derived_state("a.txt") == "cached"
    info = b.cache_info()
    assert info["counts"]["cloud"] == 1
    assert info["usage"] == 3


def test_lru_eviction_keeps_pinned_and_dirty(tmp_path):
    files = {f"{name}.bin": bytes([ord(name)]) * 100 for name in "abcd"}
    gateway, _, a, dir_a, b, dir_b = seed(tmp_path, files, cache_limit=250)
    # Fixa a.bin (baixa e protege) e baixa b/c: o limite de 250 força
    # despejo do menos usado entre os não fixados.
    run(b.pin("a.bin"))
    run(b.materialize("b.bin"))
    time.sleep(0.01)
    run(b.materialize("c.bin"))  # 300 > 250: despeja b (LRU não fixado)
    assert (dir_b / "a.bin").exists()
    assert not (dir_b / "b.bin").exists()
    assert (dir_b / "c.bin").exists()
    assert b.derived_state("b.bin") == "cloud"

    # Arquivo sujo (alterado, não enviado) nunca é despejado.
    (dir_b / "c.bin").write_bytes(b"z" * 100)
    b.state["local"]["c.bin"]["dirty"] = True
    run(b.materialize("d.bin"))  # força nova rodada de despejo
    assert (dir_b / "c.bin").exists()
    assert (dir_b / "a.bin").exists()

    # Despejo não apaga do cofre nem gera tombstone: sincronizar não
    # apaga nada e baixar de novo funciona.
    stats = run(b.sync_once())
    assert stats["deleted"] == 0
    run(a.sync_once())
    assert a.state["files"]["b.bin"]["deleted"] is False
    run(b.materialize("b.bin"))
    assert (dir_b / "b.bin").read_bytes() == b"b" * 100


def test_manual_evict_and_reget(tmp_path):
    _, _, a, _, b, dir_b = seed(tmp_path, {"x.txt": b"conteudo"})
    run(b.materialize("x.txt"))
    assert b.evict("x.txt") == ["x.txt"]
    assert not (dir_b / "x.txt").exists()
    stats = run(b.sync_once())
    assert stats["deleted"] == 0  # despejo não é exclusão
    run(a.sync_once())
    assert a.state["files"]["x.txt"]["deleted"] is False
    run(b.materialize("x.txt"))
    assert (dir_b / "x.txt").read_bytes() == b"conteudo"


def test_evict_dirty_refused_and_manual_delete_is_tombstone(tmp_path):
    _, _, _, _, b, dir_b = seed(tmp_path, {"x.txt": b"original"})
    run(b.materialize("x.txt"))
    (dir_b / "x.txt").write_bytes(b"alterado sem enviar")
    with pytest.raises(crypto.VaultError):
        b.evict("x.txt")
    # Apagar manualmente da pasta = apagar do cofre (documentado).
    (dir_b / "x.txt").unlink()
    stats = run(b.sync_once())
    assert stats["deleted"] == 1
    assert b.state["files"]["x.txt"]["deleted"] is True


def test_pin_downloads_and_protects(tmp_path):
    _, _, _, _, b, dir_b = seed(
        tmp_path, {"p.bin": b"p" * 100, "q.bin": b"q" * 100},
        cache_limit=150,
    )
    run(b.pin("p.bin"))
    assert (dir_b / "p.bin").exists()
    assert b.derived_state("p.bin") == "pinned"
    run(b.materialize("q.bin"))  # excede: q é exceção de uso, p fica
    assert (dir_b / "p.bin").exists()
    b.enforce_cache_limit()  # sem exclude: despeja q, nunca o fixado
    assert (dir_b / "p.bin").exists()
    assert not (dir_b / "q.bin").exists()
    b.unpin("p.bin")
    assert b.derived_state("p.bin") == "cached"


def test_remote_change_cloud_and_pinned(tmp_path):
    _, _, a, dir_a, b, dir_b = seed(
        tmp_path, {"nuvem.txt": b"v1", "fixo.txt": b"v1"}
    )
    run(b.pin("fixo.txt"))
    (dir_a / "nuvem.txt").write_bytes(b"v2")
    (dir_a / "fixo.txt").write_bytes(b"v2")
    run(a.sync_once())
    stats = run(b.sync_once())
    # Só-na-nuvem: metadado novo, sem baixar. Fixado: baixa a nova versão.
    assert not (dir_b / "nuvem.txt").exists()
    assert (dir_b / "fixo.txt").read_bytes() == b"v2"
    assert stats["downloaded"] == 1
    run(b.materialize("nuvem.txt"))
    assert (dir_b / "nuvem.txt").read_bytes() == b"v2"


def test_file_bigger_than_cache_kept_as_exception(tmp_path):
    _, _, _, _, b, dir_b = seed(
        tmp_path, {"grande.bin": os.urandom(1000)}, cache_limit=100
    )
    run(b.materialize("grande.bin"))
    assert (dir_b / "grande.bin").exists()
    b.enforce_cache_limit()  # não despeja automaticamente o maior que o cache
    assert (dir_b / "grande.bin").exists()
    assert b.cache_info()["usage"] > b.cache_info()["limit"]
    b.evict("grande.bin")  # despejo manual funciona
    assert not (dir_b / "grande.bin").exists()


def test_part_size_default_and_old_blob_readable(tmp_path):
    assert cfgmod.DEFAULT_PART_SIZE == 32 * 1024 * 1024
    assert cfgmod.DEFAULT_CACHE_LIMIT == 10 * 1024**3
    # Blob antigo com parte maior que o novo padrão continua legível.
    gateway = FakeGateway()
    master = os.urandom(32)
    a, dir_a = make_engine(
        tmp_path, gateway, master, "linux", part_size=10_000
    )
    (dir_a / "velho.bin").write_bytes(os.urandom(5000))
    run(a.sync_once())
    assert len(gateway.blob_uploads) == 1  # uma parte grande, formato antigo
    b, dir_b = make_engine(tmp_path, gateway, master, "mac", part_size=300)
    run(b.rebuild_from_remote())
    run(b.sync_once())
    run(b.materialize("velho.bin"))
    assert (dir_b / "velho.bin").read_bytes() == (dir_a / "velho.bin").read_bytes()
    # Envio novo usa o tamanho de parte configurado (300 nos testes).
    (dir_b / "novo.bin").write_bytes(os.urandom(2000))
    before = len(gateway.blob_uploads)
    run(b.sync_once())
    assert len(gateway.blob_uploads) - before > 1


def test_migration_v01_index_and_config(tmp_path):
    gateway = FakeGateway()
    master = os.urandom(32)
    sync_dir = tmp_path / "pc"
    sync_dir.mkdir()
    (sync_dir / "presente.txt").write_text("oi")
    state = store.empty_state("dev")
    state["v"] = 1
    del state["local"]
    state["local_known"] = {"presente.txt": "hash", "ausente.txt": "hash2"}
    for name in ("presente.txt", "ausente.txt"):
        state["files"][name] = {
            "path": name, "size": 2, "mtime": 0, "deleted": False,
            "content_hash": "hash", "version": "v1", "blob_id": "b",
        }
    engine = Engine(
        gateway=gateway, sync_dir=sync_dir, state=state,
        master_key=master, device_id="dev", tmp_dir=tmp_path / "tmp",
    )
    assert engine.derived_state("presente.txt") == "cached"
    assert engine.derived_state("ausente.txt") == "cloud"

    # Config v0.1: parte de 1,8 GB migra para 32 MiB; cache ganha padrão.
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    (cfg_dir / "config.json").write_text(
        '{"api_id": 1, "api_hash": "x", "part_size": 1800000000}'
    )
    old = os.environ.get("XDG_CONFIG_HOME")
    os.environ["XDG_CONFIG_HOME"] = str(tmp_path)
    try:
        (tmp_path / "cofre-de-hades").mkdir(exist_ok=True)
        (tmp_path / "cofre-de-hades" / "config.json").write_text(
            '{"api_id": 1, "api_hash": "x", "part_size": 1800000000}'
        )
        cfg = cfgmod.load_config()
    finally:
        if old is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = old
    assert cfg.part_size == 32 * 1024 * 1024
    assert cfg.cache_limit_bytes == 10 * 1024**3


def test_parse_size_and_cli_surface(tmp_path):
    assert parse_size("10GB") == 10 * 1000**3
    assert parse_size("500MB") == 500 * 1000**2
    assert parse_size("32MiB") == 32 * 1024**2
    assert parse_size("1,5GB") == int(1.5 * 1000**3)
    with pytest.raises(ValueError):
        parse_size("dez gigas")
    help_text = build_parser().format_help()
    for command in ("ls", "get", "open", "browse", "pin", "unpin",
                    "evict", "cache", "config"):
        assert command in help_text
    assert parse_browse_input("2") == ("select", 2)
    assert parse_browse_input("o3") == ("open", 3)
    assert parse_browse_input("f1") == ("pin", 1)
    assert parse_browse_input("d4") == ("evict", 4)
    assert parse_browse_input("v") == ("back", None)
    assert parse_browse_input("s") == ("quit", None)
    sync_dir = tmp_path / "CofreDeHades"
    sync_dir.mkdir()
    assert normalize_rel_path("a/b.txt", sync_dir) == "a/b.txt"
    assert normalize_rel_path(str(sync_dir / "a.txt"), sync_dir) == "a.txt"
    with pytest.raises(ValueError):
        normalize_rel_path("../fora.txt", sync_dir)
