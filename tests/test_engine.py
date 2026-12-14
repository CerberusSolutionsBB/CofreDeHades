"""Testes do motor com gateway falso: dois 'computadores', sem rede."""

import asyncio
import os
from pathlib import Path

from hades import crypto, store
from hades.engine import Engine, SysMessage


class FakeGateway:
    """Telegram de mentira, compartilhado entre os motores de teste."""

    def __init__(self):
        self.next_id = 1
        self.system_messages: list[SysMessage] = []
        self.files: dict[int, bytes] = {}
        self.blob_uploads: list[tuple[int, str, str]] = []  # topic, nome, caption
        self.topics: dict[int, str] = {}

    def _new_id(self) -> int:
        msg_id = self.next_id
        self.next_id += 1
        return msg_id

    async def list_system_messages(self, min_id: int = 0):
        return [m for m in self.system_messages if m.id > min_id]

    async def publish_system_text(self, text: str) -> int:
        msg_id = self._new_id()
        self.system_messages.append(SysMessage(id=msg_id, text=text))
        return msg_id

    async def publish_system_file(self, path: Path, caption: str) -> int:
        msg_id = self._new_id()
        self.files[msg_id] = Path(path).read_bytes()
        self.system_messages.append(
            SysMessage(id=msg_id, caption=caption, has_file=True)
        )
        return msg_id

    async def download_file(self, message_id: int, dest: Path) -> None:
        Path(dest).write_bytes(self.files[message_id])

    async def create_topic(self, title: str) -> int:
        topic_id = self._new_id()
        self.topics[topic_id] = title
        return topic_id

    async def upload_blob(self, topic_id: int, path: Path, caption: str) -> int:
        msg_id = self._new_id()
        self.files[msg_id] = Path(path).read_bytes()
        self.blob_uploads.append((topic_id, Path(path).name, caption))
        return msg_id


def make_engine(tmp_path, gateway, master, name, cache_limit=10 * 1024**3,
                part_size=300):
    sync_dir = tmp_path / name
    sync_dir.mkdir(exist_ok=True)
    state = store.empty_state(name)
    engine = Engine(
        gateway=gateway,
        sync_dir=sync_dir,
        state=state,
        master_key=master,
        device_id=name,
        part_size=part_size,  # força divisão em partes nos testes
        chunk_size=128,
        cache_limit=cache_limit,
        tmp_dir=tmp_path / f"{name}-tmp",
    )
    return engine, sync_dir


def run(coro):
    return asyncio.run(coro)


def test_upload_download_between_devices(tmp_path):
    gateway = FakeGateway()
    master = os.urandom(32)
    a, dir_a = make_engine(tmp_path, gateway, master, "linux")
    b, dir_b = make_engine(tmp_path, gateway, master, "mac")

    (dir_a / "Documentos").mkdir()
    (dir_a / "Documentos" / "contrato.txt").write_text("conteúdo secreto")
    (dir_a / "grande.bin").write_bytes(os.urandom(2000))  # várias partes

    stats = run(a.sync_once())
    assert stats["uploaded"] == 2
    # Nada legível foi para o "Telegram": nem nome, nem conteúdo.
    for msg in gateway.system_messages:
        assert "contrato" not in (msg.text or "")
        assert "secreto" not in (msg.text or "")
    for _topic, name, caption in gateway.blob_uploads:
        assert name.endswith(".bin") and "contrato" not in name
        assert "contrato" not in caption
    assert len(gateway.blob_uploads) > 2  # grande.bin foi dividido

    # Sob demanda: computador novo enxerga tudo, mas não baixa nada.
    run(b.rebuild_from_remote())
    stats = run(b.sync_once())
    assert stats["downloaded"] == 0
    assert not (dir_b / "Documentos" / "contrato.txt").exists()
    assert not (dir_b / "grande.bin").exists()
    entries = {e["name"]: e for e in b.list_entries("")}
    assert entries["grande.bin"]["state"] == "cloud"
    assert entries["Documentos"]["is_dir"]

    # Download ao clicar (get) materializa; segundo acesso usa o cache.
    run(b.materialize("Documentos/contrato.txt"))
    run(b.materialize("grande.bin"))
    assert (dir_b / "Documentos" / "contrato.txt").read_text() == "conteúdo secreto"
    assert (dir_b / "grande.bin").read_bytes() == (dir_a / "grande.bin").read_bytes()
    downloads = len(gateway.files)
    run(b.materialize("grande.bin"))
    assert len(gateway.files) == downloads

    # Edição no Mac volta para o Linux; a cópia limpa em cache no Linux é
    # despejada (nunca fica velha fingindo ser atual) e baixa no clique.
    (dir_b / "Documentos" / "contrato.txt").write_text("versão nova")
    run(b.sync_once())
    stats = run(a.sync_once())
    assert stats["downloaded"] == 0
    assert not (dir_a / "Documentos" / "contrato.txt").exists()
    run(a.materialize("Documentos/contrato.txt"))
    assert (dir_a / "Documentos" / "contrato.txt").read_text() == "versão nova"


def test_conflict_keeps_both_versions(tmp_path):
    gateway = FakeGateway()
    master = os.urandom(32)
    a, dir_a = make_engine(tmp_path, gateway, master, "linux")
    b, dir_b = make_engine(tmp_path, gateway, master, "mac")

    (dir_a / "nota.txt").write_text("original")
    run(a.sync_once())
    run(b.rebuild_from_remote())
    run(b.sync_once())
    run(b.materialize("nota.txt"))

    (dir_a / "nota.txt").write_text("edição do linux")
    (dir_b / "nota.txt").write_text("edição do mac")
    run(a.sync_once())
    stats = run(b.sync_once())
    assert stats["conflicts"] == 1
    assert (dir_b / "nota.txt").read_text() == "edição do linux"
    conflicts = list(dir_b.glob("nota (conflito*).txt"))
    assert len(conflicts) == 1
    assert conflicts[0].read_text() == "edição do mac"

    # A cópia de conflito também aparece no outro lado (só na nuvem até
    # ser pedida).
    run(a.sync_once())
    conflicts_a = [e for e in a.list_entries("") if "conflito" in e["name"]]
    assert len(conflicts_a) == 1
    assert conflicts_a[0]["state"] == "cloud"
    run(a.materialize(conflicts_a[0]["path"]))
    assert list(dir_a.glob("nota (conflito*).txt"))


def test_delete_tombstone_and_dedupe(tmp_path):
    gateway = FakeGateway()
    master = os.urandom(32)
    a, dir_a = make_engine(tmp_path, gateway, master, "linux")
    b, dir_b = make_engine(tmp_path, gateway, master, "mac")

    (dir_a / "foto.bin").write_bytes(b"x" * 500)
    run(a.sync_once())
    uploads_after_first = len(gateway.blob_uploads)

    # Mesmo conteúdo em outro caminho: deduplica, não sobe de novo.
    (dir_a / "copia.bin").write_bytes(b"x" * 500)
    run(a.sync_once())
    assert len(gateway.blob_uploads) == uploads_after_first

    run(b.rebuild_from_remote())
    run(b.sync_once())
    assert not (dir_b / "foto.bin").exists()  # só na nuvem
    run(b.materialize("foto.bin"))
    run(b.materialize("copia.bin"))
    assert (dir_b / "foto.bin").exists() and (dir_b / "copia.bin").exists()

    # Apagar gera tombstone; o blob continua no "Telegram".
    (dir_a / "foto.bin").unlink()
    run(a.sync_once())
    stats = run(b.sync_once())
    assert stats["deleted"] == 1
    assert not (dir_b / "foto.bin").exists()
    assert (dir_b / "copia.bin").exists()
    assert gateway.files  # blobs não foram apagados


def test_new_device_does_not_delete_remote(tmp_path):
    gateway = FakeGateway()
    master = os.urandom(32)
    a, dir_a = make_engine(tmp_path, gateway, master, "linux")
    (dir_a / "importante.txt").write_text("não apague")
    run(a.sync_once())

    # Computador novo, pasta vazia: enxerga sem baixar e nunca apaga o
    # remoto.
    c, dir_c = make_engine(tmp_path, gateway, master, "novo")
    run(c.rebuild_from_remote())
    stats = run(c.sync_once())
    assert stats["downloaded"] == 0
    assert stats["deleted"] == 0
    assert not (dir_c / "importante.txt").exists()
    assert c.list_entries("")[0]["state"] == "cloud"
    run(c.materialize("importante.txt"))
    assert (dir_c / "importante.txt").read_text() == "não apague"


def test_index_encrypted_roundtrip(tmp_path):
    master = os.urandom(32)
    state = store.empty_state("dev1")
    state["files"]["Segredos/a.txt"] = {"size": 1}
    path = tmp_path / "index.enc"
    store.save_index(state, master, path)
    assert b"Segredos" not in path.read_bytes()
    assert store.load_index(master, path)["files"].keys() == {"Segredos/a.txt"}
    try:
        store.load_index(os.urandom(32), path)
        raise AssertionError("chave errada deveria falhar")
    except crypto.IntegrityError:
        pass


def test_copy_path_reuses_blob_and_copies_tree(tmp_path):
    gateway = FakeGateway()
    master = os.urandom(32)
    a, dir_a = make_engine(tmp_path, gateway, master, "linux")
    b, dir_b = make_engine(tmp_path, gateway, master, "mac")

    run(a.write_bytes("Pasta/doc.txt", b"conteudo"))
    run(a.mkdir("Pasta/vazia"))
    run(a.write_bytes("foto.bin", b"z" * 500))
    uploads_before = len(gateway.blob_uploads)

    # Copiar arquivo: deduplica o conteúdo, não sobe nada de novo.
    run(a.copy_path("foto.bin", "foto-copia.bin"))
    assert len(gateway.blob_uploads) == uploads_before
    assert a.file_record("foto-copia.bin") is not None

    # Copiar pasta: preserva a subpasta vazia e o arquivo.
    run(a.copy_path("Pasta", "Pasta-copia"))
    assert a.is_dir("Pasta-copia/vazia")
    assert a.file_record("Pasta-copia/doc.txt") is not None

    # O outro computador enxerga as cópias, sem baixar nada de imediato.
    run(b.rebuild_from_remote())
    run(b.sync_once())
    names = {e["name"] for e in b.list_entries("")}
    assert "foto-copia.bin" in names and "Pasta-copia" in names
    run(b.materialize("Pasta-copia/doc.txt"))
    assert (dir_b / "Pasta-copia" / "doc.txt").read_text() == "conteudo"
    run(b.materialize("foto-copia.bin"))
    assert (dir_b / "foto-copia.bin").read_bytes() == b"z" * 500
