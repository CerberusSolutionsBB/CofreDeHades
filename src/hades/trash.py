"""Lixeira do cofre. Cada operação é um evento criptografado indivisível."""
from __future__ import annotations

import time
import unicodedata
import uuid
from pathlib import Path

from . import crypto

DAY = 86400
DEFAULT_POLICY = {"days": 30, "warn": True, "confirm_empty": True}
KEYS = ("trash", "history", "retention")


def deadline(item, policy):
    days = policy.get("days", 30)
    return item["deleted_at"] + days * DAY if days else None


def apply_change(state, event):
    """Usado também ao reconstruir o índice em outro computador."""
    op = event["op"]
    trash = state.setdefault("trash", {})
    uid = event.get("uid")
    if op == "retention":
        state["retention"] = event["policy"]
    elif op == "trash":
        trash[uid] = event["item"]
        removed = set(event["item"]["dirs"])
        state["dirs"] = [d for d in state.get("dirs", []) if d not in removed]
    elif op == "restore":
        trash.pop(uid, None)
        state["dirs"] = sorted(set(state.get("dirs", [])) | set(event["dirs"]))
    elif op == "pending":
        if uid in trash:
            trash[uid]["pending"] = True
    elif op == "purge":
        trash.pop(uid, None)
        state.setdefault("history", {})[uid] = event["report"]
        for blob_id in event["removed"]:
            state["blobs"].pop(blob_id, None)
    state["files"].update(event.get("changes", {}))


def canonical(path):
    return unicodedata.normalize("NFC", path).casefold()


class TrashMixin:
    @property
    def policy(self):
        return {**DEFAULT_POLICY, **self.state.get("retention", {})}

    def _safe_target(self, path):
        if not path or any(p in ("", ".", "..") for p in path.split("/")):
            raise ValueError("Caminho inválido no cofre.")
        target = self.sync_dir.resolve() / path
        if target.resolve() != target:
            raise ValueError("O caminho contém um link simbólico.")
        return target

    async def _change(self, op, **fields):
        event = dict(v=2, op=op, device=self.device_id, **fields)
        await self._publish_event(event)
        apply_change(self.state, event)
        self._save()

    async def configure_trash(self, days=30, warn=True, confirm_empty=True):
        if type(days) is not int or not 0 <= days <= 36500:
            raise ValueError("Use de 1 a 36500 dias ou 0 para nunca.")
        await self.sync_once(maintenance=False)
        await self._change("retention", policy=dict(days=days, warn=warn,
                                                    confirm_empty=confirm_empty))

    async def delete_path(self, path, *, manual=False):
        """Guarda uma árvore completa, inclusive subpastas vazias."""
        path = path.strip("/")
        self._safe_target(path)
        if not manual:
            def versions():
                return {p: r["version"] for p, r in self.state["files"].items()
                        if (p == path or p.startswith(path + "/")) and not r.get("deleted")}

            before = versions()
            await self.sync_once(maintenance=False)
            if before != versions():
                raise ValueError("O conteúdo mudou durante a sincronização. Confira e tente novamente.")
        dirs = sorted(d for d in self.directories() if d == path or d.startswith(path + "/"))
        files = {p: r for p, r in self.state["files"].items()
                 if (p == path or p.startswith(path + "/")) and not r.get("deleted")}
        if not files and not dirs:
            raise ValueError("Este item não está mais disponível. Atualize a lista.")
        changes = {}
        for p, record in files.items():
            target = self._safe_target(p)
            if target.exists() and crypto.sha256_file(target) != record["content_hash"]:
                raise ValueError(f"Alteração local em {p}. Sincronize antes de excluir.")
            changes[p] = dict(record, deleted=True, version=uuid.uuid4().hex,
                              parent_version=record["version"])
        uid = uuid.uuid4().hex
        item = dict(path=path, deleted_at=time.time(), dirs=dirs, files=files,
                    size=sum(r["size"] for r in files.values()))
        await self._change("trash", uid=uid, item=item, changes=changes)
        for p, record in files.items():
            target = self._safe_target(p)
            if target.exists() and crypto.sha256_file(target) == record["content_hash"]:
                target.unlink()
            self._set_cloud(p)
        for d in reversed(dirs):
            try:
                self._safe_target(d).rmdir()
            except OSError:
                pass  # Nunca remover arquivos alheios ao índice.
        self._save()
        return uid

    async def restore_item(self, uid, destination=None):
        await self.sync_once(maintenance=False)
        item = self.state["trash"].get(uid)
        if not item or item.get("pending") or uid in self.state.get("purge_queue", {}):
            raise ValueError("Item indisponível ou com exclusão definitiva em andamento.")
        old = item["path"]
        new = old
        if destination is not None:
            if destination and not self.is_dir(destination):
                raise ValueError("Escolha uma pasta existente.")
            new = "/".join(filter(None, (destination, old.split("/")[-1])))
        target = self._safe_target(new)
        existing = {canonical(e["path"]) for e in self.list_entries(recursive=True)}
        if canonical(new) in existing or (target.exists() and not (
                item["dirs"] and target.is_dir() and not any(target.iterdir()))):
            raise ValueError(f"Já existe um item em {new}. Escolha outra pasta.")
        for parent in Path(new).parents:
            if str(parent) != "." and (self.file_record(str(parent)) or
                                      (self.sync_dir / parent).is_file()):
                raise ValueError("Um arquivo ocupa o caminho de destino.")
        changes = {}
        for p, r in item["files"].items():
            if r["blob_id"] not in self.state["blobs"]:
                raise ValueError("Conteúdo indisponível. Nada foi restaurado.")
            dest = new + p[len(old):]
            self._safe_target(dest)
            changes[dest] = dict(r, path=dest, version=uuid.uuid4().hex,
                                 parent_version=r["version"])
        dirs = [new + d[len(old):] for d in item["dirs"]]
        await self._change("restore", uid=uid, changes=changes, dirs=dirs)
        for p in changes:
            self._set_cloud(p)
        self._save()
        return new

    async def purge_items(self, ids):
        # O pedido confirmado sobrevive a uma falha antes da primeira publicação.
        queue = self.state.setdefault("purge_queue", {})
        selected = {uid: self.state["trash"][uid]["path"] for uid in ids
                    if uid in self.state["trash"]}
        queue.update(selected)
        self._save()
        try:
            await self.sync_once(maintenance=False)
        except Exception as exc:
            return [dict(path=p, pending=True, error=str(exc)) for p in selected.values()]
        return await self._purge(list(selected))

    async def cleanup_trash(self):
        now = time.time()
        queue = self.state.get("purge_queue", {})
        ids = [uid for uid, item in self.state["trash"].items()
               if uid in queue or item.get("pending")
               or (deadline(item, self.policy) or float("inf")) <= now]
        return await self._purge(ids) if ids else []

    async def _purge(self, ids):
        reports = []
        remote = dict(files={}, blobs={}, dirs=[], trash={})
        cursor = 0
        queue = self.state.setdefault("purge_queue", {})
        for uid in ids:
            item = self.state["trash"].get(uid)
            if not item:
                queue.pop(uid, None)
                continue
            try:
                if not item.get("pending"):
                    await self._change("pending", uid=uid)
                # Uma leitura do histórico por lote, seguida apenas de atualizações.
                messages = await self.gateway.list_system_messages(cursor)
                for msg in sorted(messages, key=lambda m: m.id):
                    event = await self._parse_event(msg)
                    if event:
                        self._apply_event_to(remote, event)
                    cursor = max(cursor, msg.id)
                report = await self._purge_one(uid, item, remote)
                queue.pop(uid, None)
            except Exception as exc:
                self.log(f"Exclusão pendente: {exc}")
                report = dict(path=item["path"], pending=True, error=str(exc))
            reports.append(report)
        self._save()
        return reports

    async def _purge_one(self, uid, item, remote):
        if not remote["trash"].get(uid, {}).get("pending"):
            raise ValueError("Não foi possível confirmar a exclusão pendente no grupo.")
        protected = set()
        for state in (remote, self.state):
            protected.update(r["blob_id"] for r in state["files"].values() if not r.get("deleted"))
            for other, saved in state["trash"].items():
                if other != uid:
                    protected.update(r["blob_id"] for r in saved["files"].values())
        ids = {r["blob_id"] for r in item["files"].values()}
        removed = sorted(ids - protected)
        local_remaining = []
        for path in item["files"]:
            if self._safe_target(path).exists():
                local_remaining.append(path)
        count = 0
        for blob_id in removed:
            blob = self.state["blobs"][blob_id]
            if not blob.get("parts") or remote["blobs"].get(blob_id) != blob:
                raise ValueError("Não foi possível confirmar as partes no Telegram.")
            await self.gateway.delete_verified(blob)
            count += len(blob["parts"])
        report = dict(path=item["path"], deleted_at=item["deleted_at"],
                      finished_at=time.time(), size=item["size"], verified=count,
                      shared=len(ids & protected), device=self.device_id,
                      local_remaining=len(local_remaining))
        await self._change("purge", uid=uid, removed=removed, report=report)
        return report
