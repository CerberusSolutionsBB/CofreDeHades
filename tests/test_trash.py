from unittest.mock import AsyncMock, Mock
from types import SimpleNamespace
import pytest

from hades import envelope
from hades.trash import DAY, deadline
from hades.telegram_gateway import TelegramGateway
from test_cache import seed
from test_engine import run, make_engine


def setup(tmp_path, files):
    gateway, master, other, _, engine, cache = seed(tmp_path, files)

    async def remove(blob):
        for part in blob["parts"]:
            gateway.files.pop(part["message_id"], None)

    gateway.delete_verified = AsyncMock(side_effect=remove)
    return gateway, master, other, engine, cache


def test_tree_roundtrip_and_rebuild(tmp_path):
    g, master, a, b, cache = setup(tmp_path, {"a/x": b"old", "a/b/y": b"new"})
    run(b.mkdir("a/empty"))
    run(b.pin("a"))
    uid = run(b.delete_path("a"))
    item = b.state["trash"][uid]
    assert deadline(item, b.policy) == item["deleted_at"] + 30 * DAY
    assert not (cache / "a").exists()
    run(a.sync_once())
    assert uid in a.state["trash"] and not a.is_dir("a")
    assert not (a.sync_dir / "a/x").exists()
    run(a.publish_manifest())
    c, _ = make_engine(tmp_path, g, master, "third")
    run(c.rebuild_from_remote())
    run(c.mkdir("archive"))
    run(c.restore_item(uid, "archive"))
    run(b.sync_once())
    assert not b.state["trash"] and b.is_dir("archive/a/empty")
    assert run(b.materialize("archive/a/b/y")).read_bytes() == b"new"
    assert len(g.blob_uploads) == 2


def test_reused_name_and_restore(tmp_path):
    g, _, a, b, cache = setup(tmp_path, {"d/x": b"old"})
    uid = run(b.delete_path("d/x"))
    run(b.write_bytes("d/x", b"new"))
    with pytest.raises(ValueError):
        run(b.restore_item(uid))
    run(b.restore_item(uid, ""))
    assert run(b.materialize("x")).read_bytes() == b"old"
    assert (cache / "d/x").read_bytes() == b"new"
    assert not b.state["trash"]


def test_expiry_shared_content_and_reupload(tmp_path, monkeypatch):
    g, master, a, b, cache = setup(tmp_path, {"x": b"same", "y": b"same"})
    uid = run(b.delete_path("x"))
    end = deadline(b.state["trash"][uid], b.policy)
    monkeypatch.setattr("hades.trash.time.time", lambda: end - 1)
    run(b.sync_once())
    assert uid in b.state["trash"]
    monkeypatch.setattr("hades.trash.time.time", lambda: end)
    run(b.sync_once())
    assert b.state["history"][uid]["shared"] == 1
    g.delete_verified.assert_not_called()
    assert run(b.materialize("y")).read_bytes() == b"same"
    last = run(b.delete_path("y"))
    reports = run(b.purge_items([last]))
    assert reports[0]["verified"] == 1 and not b.state["blobs"]
    run(a.sync_once())
    assert last in a.state["history"] and not a.state["blobs"]
    run(b.write_bytes("x", b"same"))
    assert len(g.blob_uploads) == 2


def test_policy_and_retry(tmp_path):
    g, master, a, b, _ = setup(tmp_path, {"x": b"data" * 400})
    run(b.configure_trash(0, False, False))
    uid = run(b.delete_path("x"))
    run(a.sync_once())
    assert a.policy == b.policy and deadline(a.state["trash"][uid], a.policy) is None
    original = g.delete_verified
    g.delete_verified = AsyncMock(side_effect=OSError("indisponível"))
    assert run(b.purge_items([uid]))[0]["pending"]
    assert not b.state["history"]
    g.delete_verified = original
    run(a.sync_once())
    assert a.state["history"][uid]["verified"] > 1
    run(b.sync_once())
    assert not b.state["trash"]


def test_manual_move_and_legacy_delete(tmp_path):
    _, _, a, b, cache = setup(tmp_path, {"x": b"data"})
    run(b.rename_path("x", "new"))
    assert not b.state["trash"]
    run(b.materialize("new")).unlink()
    run(b.sync_once())
    assert len(b.state["trash"]) == 1
    uid = next(iter(b.state["trash"]))
    run(b.restore_item(uid))
    assert run(b.materialize("new")).read_bytes() == b"data"


def test_gateway_checks_before_and_after():
    client = Mock()
    gw = TelegramGateway(client)
    gw.group = "test"
    msg = SimpleNamespace(id=5, document=True, message=envelope.blob_caption("a", 0, 1))
    blob = {"blob_id":"a", "parts":[{"message_id":5}]}
    client.get_messages = AsyncMock(side_effect=[[msg], [None]])
    client.delete_messages = AsyncMock()
    run(gw.delete_verified(blob))
    client.delete_messages.assert_awaited_once_with("test", [5], revoke=True)
    client.get_messages = AsyncMock(return_value=[msg])
    with pytest.raises(RuntimeError):
        run(gw.delete_verified(blob))
    msg.message = "outro documento"
    client.delete_messages.reset_mock()
    with pytest.raises(ValueError):
        run(gw.delete_verified(blob))
    client.delete_messages.assert_not_called()


def test_network_failure_before_first_message(tmp_path):
    g, _, _, b, _ = setup(tmp_path, {"doc": b"x"})
    uid = run(b.delete_path("doc"))
    saved = g.list_system_messages
    g.list_system_messages = AsyncMock(side_effect=ConnectionError("offline"))
    assert run(b.purge_items([uid]))[0]["pending"]
    assert uid in b.state["purge_queue"]
    g.list_system_messages = saved
    run(b.sync_once())
    assert uid in b.state["history"] and not b.state["purge_queue"]


def test_empty_trash_batch_keeps_external_duplicate(tmp_path):
    g, _, _, b, _ = setup(tmp_path, {"x": b"x", "y": b"x", "keep": b"x", "z": b"z"})
    ids = [run(b.delete_path(p)) for p in ("x", "y", "z")]
    assert len(run(b.purge_items(ids))) == 3
    assert not b.state["trash"]
    assert run(b.materialize("keep")).read_bytes() == b"x"
    g.delete_verified.assert_awaited_once()


def test_remote_edit_before_delete_is_preserved(tmp_path):
    _, _, a, b, _ = setup(tmp_path, {"doc": b"x"})
    run(a.write_bytes("doc", b"changed"))
    with pytest.raises(ValueError, match="conteúdo mudou"):
        run(b.delete_path("doc"))
    assert not b.state["trash"]
    assert run(b.materialize("doc")).read_bytes() == b"changed"


def test_independent_write_cannot_skip_trash_events(tmp_path):
    _, _, a, b, _ = setup(tmp_path, {"x": b"x"})
    uid = run(a.delete_path("x"))
    run(b.write_bytes("other", b"other"))
    run(b.sync_once())
    assert uid in b.state["trash"]
    assert b.file_record("x") is None
    run(a.restore_item(uid))
    run(b.mkdir("folder"))
    run(b.sync_once())
    assert not b.state["trash"] and b.file_record("x")


def test_history_recovery_after_failed_confirmation(tmp_path):
    g, master, _, b, _ = setup(tmp_path, {"big": b"file" * 500})
    uid = run(b.delete_path("big"))
    original = g.delete_verified

    async def fail_after_delete(blob):
        await original(blob)
        raise OSError("falha após o envio")

    g.delete_verified = fail_after_delete
    run(b.purge_items([uid]))
    assert uid in b.state["trash"] and uid not in b.state["history"]
    run(b.publish_manifest())
    c, _ = make_engine(tmp_path, g, master, "recover")
    run(c.rebuild_from_remote())
    g.delete_verified = original
    run(c.sync_once())
    assert c.state["history"][uid]["verified"] > 1
    assert not c.state["trash"]


def test_legacy_tombstone_has_no_deadline(tmp_path):
    g, _, _, b, _ = setup(tmp_path, {"f": b"abc"})
    run(b._publish_delete("f", b.file_record("f")))
    run(b.sync_once())
    assert not b.state["trash"] and not b.state["history"]
    g.delete_verified.assert_not_called()


def test_pending_cannot_be_restored_or_reused(tmp_path):
    g, _, _, b, _ = setup(tmp_path, {"old": b"hello"})
    uid = run(b.delete_path("old"))
    g.delete_verified = AsyncMock(side_effect=OSError("rede"))
    run(b.purge_items([uid]))
    with pytest.raises(ValueError):
        run(b.restore_item(uid))
    run(b.write_bytes("new", b"hello"))
    assert len(g.blob_uploads) == 2


def test_empty_folder_and_settings(tmp_path):
    _, _, a, b, _ = setup(tmp_path, {})
    run(b.configure_trash(45))
    with pytest.raises(ValueError):
        run(b.configure_trash(-1))
    run(b.mkdir("vazia"))
    uid = run(b.delete_path("vazia"))
    run(a.sync_once())
    assert a.policy["days"] == 45
    run(a.restore_item(uid))
    run(b.sync_once())
    assert b.is_dir("vazia")
