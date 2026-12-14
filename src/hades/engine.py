"""Motor de sincronização do Cofre de Hades.

Modelo sob demanda (desenho, seção 17): o índice conhece todos os
arquivos do cofre, mas o conteúdo só ocupa disco quando pedido
(`get`/`open`/`pin`/navegador) ou criado/alterado localmente. Um cache
local com limite (padrão 10 GiB) guarda os arquivos materializados;
quando passa do limite, os limpos e não fixados menos usados são
despejados (LRU) e voltam a ser "só na nuvem" — despejo interno nunca
apaga do Telegram nem gera tombstone. Apagar manualmente um arquivo em
cache da pasta continua significando apagar do cofre.

Estados locais por arquivo (só neste computador, nunca publicados):
- só na nuvem: visível no índice, sem ocupar a pasta;
- em cache: materializado em ~/CofreDeHades, pode ser despejado;
- fixado: materializado e protegido do despejo automático;
- sujo: alterado localmente, ainda não enviado (nunca despejado).

Política de mudança remota: arquivo só na nuvem só atualiza o metadado;
arquivo fixado baixa a nova versão; arquivo em cache limpo tem a cópia
velha despejada (nunca fica fingindo ser atual) e baixa a nova no
próximo clique. Conflito com alteração local guarda as duas versões.

O motor fala com o Telegram só através do protocolo `Gateway`, então os
testes usam um gateway falso em memória, sem rede e sem conta real.
"""

from __future__ import annotations

import copy
import os
import shutil
import tempfile
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Protocol

from . import crypto, envelope, scanner
from .config import DEFAULT_CACHE_LIMIT, DEFAULT_PART_SIZE, format_size
from .scanner import LocalFile
from .trash import KEYS, TrashMixin, apply_change, canonical


@dataclass
class SysMessage:
    id: int
    text: str | None = None
    caption: str | None = None
    has_file: bool = False


class Gateway(Protocol):
    async def list_system_messages(self, min_id: int = 0) -> list[SysMessage]:
        ...

    async def publish_system_text(self, text: str) -> int:
        ...

    async def publish_system_file(self, path: Path, caption: str) -> int:
        ...

    async def download_file(self, message_id: int, dest: Path) -> None:
        ...

    async def create_topic(self, title: str) -> int:
        ...

    async def delete_verified(self, blob: dict) -> None:
        ...

    async def upload_blob(self, topic_id: int, path: Path, caption: str) -> int:
        ...


def root_of(path: str) -> str:
    return path.split("/", 1)[0] if "/" in path else ""


class Engine(TrashMixin):
    def __init__(
        self,
        gateway: Gateway,
        sync_dir: Path,
        state: dict,
        master_key: bytes,
        device_id: str,
        part_size: int = DEFAULT_PART_SIZE,
        chunk_size: int = crypto.DEFAULT_CHUNK_SIZE,
        cache_limit: int = DEFAULT_CACHE_LIMIT,
        tmp_dir: Path | None = None,
        log: Callable[[str], None] = lambda msg: None,
        save_state: Callable[[dict], None] | None = None,
    ) -> None:
        self.account_id: int | None = None
        self.account_name = "Meu perfil"
        self.gateway = gateway
        self.sync_dir = sync_dir
        self.state = state
        self.master_key = master_key
        self.device_id = device_id
        self.part_size = part_size
        self.chunk_size = chunk_size
        self.cache_limit = cache_limit
        self.tmp_dir = tmp_dir or Path(tempfile.gettempdir()) / "hades-tmp"
        self.tmp_dir.mkdir(parents=True, exist_ok=True)
        self.log = log
        self.save_state = save_state or (lambda state: None)
        for key in KEYS:
            self.state.setdefault(key, {})
        self._migrate_local_state()

    # ---------- estado local / migração ----------

    def _migrate_local_state(self) -> None:
        """Migração suave do índice v0.1: presente = em cache; ausente =
        só na nuvem. Índices v0.2 já trazem o estado local."""
        self.state.setdefault("files", {})
        self.state.setdefault("blobs", {})
        self.state.setdefault("topics", {})
        # Pastas vazias (criadas pela pasta montada/GUI) também existem
        # no cofre a partir da v0.3; antes só pastas com arquivo.
        self.state.setdefault("dirs", [])
        if "local" not in self.state:
            local: dict[str, dict] = {}
            for path, record in self.state["files"].items():
                present = (self.sync_dir / path).is_file()
                if record.get("deleted"):
                    presence = "cloud"
                else:
                    presence = "cached" if present else "cloud"
                local[path] = {
                    "presence": presence,
                    "pinned": False,
                    "dirty": False,
                    "last_access": float(record.get("mtime") or 0),
                    "cached_size": int(record.get("size") or 0)
                    if presence == "cached"
                    else 0,
                    "cached_hash": record.get("content_hash")
                    if presence == "cached"
                    else None,
                }
            self.state["local"] = local
        self.state["v"] = 2

    def _local_entry(self, path: str) -> dict:
        return self.state.setdefault("local", {}).setdefault(
            path,
            {
                "presence": "cloud",
                "pinned": False,
                "dirty": False,
                "last_access": 0.0,
                "cached_size": 0,
                "cached_hash": None,
            },
        )

    def _set_cached(
        self,
        path: str,
        size: int,
        content_hash: str | None,
        touch: bool = True,
    ) -> dict:
        entry = self._local_entry(path)
        entry["presence"] = "cached"
        entry["dirty"] = False
        entry["cached_size"] = int(size)
        entry["cached_hash"] = content_hash
        if touch:
            entry["last_access"] = time.time()
        return entry

    def _set_cloud(self, path: str, keep_pinned: bool = False) -> dict:
        entry = self._local_entry(path)
        entry["presence"] = "cloud"
        entry["dirty"] = False
        entry["cached_size"] = 0
        entry["cached_hash"] = None
        if not keep_pinned:
            entry["pinned"] = False
        return entry

    def derived_state(self, path: str) -> str:
        """'cloud' | 'cached' | 'pinned' | 'dirty' | 'deleted'."""
        record = self.state.get("files", {}).get(path)
        if record is not None and record.get("deleted"):
            return "deleted"
        entry = self.state.get("local", {}).get(path, {})
        present = (self.sync_dir / path).is_file()
        if entry.get("dirty") and present:
            return "dirty"
        if present and entry.get("presence") == "cached":
            return "pinned" if entry.get("pinned") else "cached"
        if present and record is None:
            return "dirty"  # arquivo local ainda não enviado
        return "cloud"

    # ---------- cache ----------

    def cache_usage(self) -> int:
        total = 0
        for path, entry in self.state.get("local", {}).items():
            if entry.get("presence") == "cached" and (
                self.sync_dir / path
            ).is_file():
                total += int(entry.get("cached_size") or 0)
        return total

    def cache_info(self) -> dict:
        counts = {"cloud": 0, "cached": 0, "pinned": 0, "dirty": 0}
        pinned_bytes = 0
        for path, record in self.state.get("files", {}).items():
            if record.get("deleted"):
                continue
            state = self.derived_state(path)
            if state in counts:
                counts[state] += 1
            if state == "pinned":
                pinned_bytes += int(
                    self.state["local"][path].get("cached_size") or 0
                )
        return {
            "limit": self.cache_limit,
            "usage": self.cache_usage(),
            "pinned_bytes": pinned_bytes,
            "counts": counts,
        }

    def enforce_cache_limit(
        self, exclude: set[str] | None = None
    ) -> list[str]:
        """Despeja (LRU) arquivos limpos e não fixados até caber no limite.

        Nunca despeja fixado, sujo, em uso (exclude) ou arquivo maior que
        o próprio limite — esse fica como exceção até despejo manual,
        com aviso. Despejo é só local: nada é apagado do Telegram.
        """
        exclude = exclude or set()
        evicted: list[str] = []
        while self.cache_usage() > self.cache_limit:
            candidates = []
            for path, entry in self.state.get("local", {}).items():
                if path in exclude:
                    continue
                if entry.get("presence") != "cached":
                    continue
                if entry.get("pinned") or entry.get("dirty"):
                    continue
                size = int(entry.get("cached_size") or 0)
                if size > self.cache_limit:
                    continue  # exceção: maior que o cache inteiro
                record = self.state.get("files", {}).get(path)
                if record is None or record.get("deleted"):
                    continue
                if entry.get("cached_hash") != record.get("content_hash"):
                    continue  # cópia não confere com o cofre: não despejar
                if not (self.sync_dir / path).is_file():
                    continue
                candidates.append((float(entry.get("last_access") or 0), path))
            if not candidates:
                break
            candidates.sort()
            path = candidates[0][1]
            self._evict_local(path)
            evicted.append(path)
            self.log(f"cache: despejado (só na nuvem agora): {path}")
        usage = self.cache_usage()
        if usage > self.cache_limit:
            self.log(
                f"aviso: cache com {format_size(usage)}, acima do limite de "
                f"{format_size(self.cache_limit)} — o excedente é de "
                "arquivos fixados, sujos ou maiores que o limite, que não "
                "são despejados automaticamente. Use `hades evict` para "
                "liberar manualmente."
            )
        if evicted:
            self._save()
        return evicted

    def _evict_local(self, path: str) -> None:
        # Marca como só-na-nuvem e salva ANTES de apagar o arquivo local,
        # para o vigia/sincronização nunca interpretar como exclusão.
        self._set_cloud(path)
        self._save()
        target = self.sync_dir / path
        try:
            target.unlink()
        except FileNotFoundError:
            pass

    def _paths_under(self, path: str) -> list[str]:
        path = path.strip("/")
        records = self.state.get("files", {})
        if path in records and not records[path].get("deleted"):
            return [path]
        prefix = path + "/" if path else ""
        return sorted(
            p
            for p, r in records.items()
            if p.startswith(prefix) and not r.get("deleted")
        )

    async def materialize(self, path: str) -> Path:
        """Baixa o arquivo para o cache (se preciso) e devolve o caminho."""
        record = self.state.get("files", {}).get(path)
        if record is None or record.get("deleted"):
            raise crypto.VaultError(f"arquivo não está no cofre: {path}")
        target = self.sync_dir / path
        entry = self._local_entry(path)
        if target.is_file():
            digest = crypto.sha256_file(target)
            if digest == record.get("content_hash"):
                self._set_cached(path, target.stat().st_size, digest)
                self._save()
                return target
            entry["dirty"] = True
            self._save()
            raise crypto.VaultError(
                f"{path} tem alterações locais ainda não enviadas; "
                "rode `hades` para sincronizar antes de baixar por cima"
            )
        await self._download(path, record)
        self._set_cached(path, int(record.get("size") or 0),
                         record.get("content_hash"))
        self._save()
        if int(record.get("size") or 0) > self.cache_limit:
            self.log(
                f"aviso: {path} ({format_size(int(record.get('size') or 0))}) "
                f"é maior que o limite do cache "
                f"({format_size(self.cache_limit)}); ele fica local como "
                "exceção até você despejar com `hades evict`."
            )
        self.enforce_cache_limit(exclude={path})
        return target

    async def pin(self, path: str) -> list[str]:
        paths = self._paths_under(path)
        if not paths:
            raise crypto.VaultError(f"nada no cofre em: {path}")
        for item in paths:
            self._local_entry(item)["pinned"] = True
            self._save()
            await self.materialize(item)
            self._local_entry(item)["pinned"] = True
            self._save()
            self.log(f"fixado (sempre neste computador): {item}")
        self.enforce_cache_limit()
        return paths

    def unpin(self, path: str) -> list[str]:
        paths = self._paths_under(path)
        if not paths:
            raise crypto.VaultError(f"nada no cofre em: {path}")
        for item in paths:
            self._local_entry(item)["pinned"] = False
            self.log(f"desafixado: {item}")
        self._save()
        self.enforce_cache_limit()
        return paths

    def evict(self, path: str) -> list[str]:
        """Libera espaço local sem apagar do cofre (despejo manual)."""
        paths = self._paths_under(path)
        if not paths:
            raise crypto.VaultError(f"nada no cofre em: {path}")
        evicted = []
        for item in paths:
            record = self.state["files"][item]
            target = self.sync_dir / item
            if not target.is_file():
                self._set_cloud(item)
                continue
            digest = crypto.sha256_file(target)
            if digest != record.get("content_hash"):
                raise crypto.VaultError(
                    f"{item} tem alterações locais ainda não enviadas; "
                    "sincronize antes de despejar para não perder nada"
                )
            was_pinned = bool(self._local_entry(item).get("pinned"))
            self._evict_local(item)
            evicted.append(item)
            self.log(
                f"despejado do cache (continua no cofre): {item}"
                + ("; também desafixado" if was_pinned else "")
            )
        self._save()
        return evicted

    def list_entries(self, folder: str = "", *, recursive: bool = False) -> list[dict]:
        """Lista uma pasta ou toda a sua árvore sem baixar conteúdo."""
        folder = folder.strip("/")
        prefix = folder + "/" if folder else ""
        dirs: dict[str, dict] = {}
        files: list[dict] = []

        def add_parents(relative: str, size: int | None = None) -> None:
            parts = relative.split("/")
            if size is not None:
                parts.pop()
            parent = folder
            for name in parts:
                parent = f"{parent}/{name}" if parent else name
                entry = dirs.setdefault(parent, {
                    "name": name, "path": parent, "is_dir": True,
                    "size": 0, "count": 0, "state": "dir",
                })
                if size is not None:
                    entry["size"] += size
                    entry["count"] += 1
                if not recursive:
                    break

        def add_file(path: str, size: int, local: bool = False) -> None:
            rest = path[len(prefix):]
            if "/" in rest:
                add_parents(rest, size)
                if not recursive:
                    return
            files.append({
                "name": rest.rsplit("/", 1)[-1], "path": path,
                "is_dir": False, "size": size,
                "state": "dirty" if local else self.derived_state(path),
            })

        records = self.state.get("files", {})
        for path, record in records.items():
            if not record.get("deleted") and path.startswith(prefix):
                add_file(path, int(record.get("size") or 0))
        for path in self.state.get("dirs", []):
            if path.startswith(prefix) and path != prefix:
                add_parents(path[len(prefix):])
        for path, entry in self.state.get("local", {}).items():
            if (path not in records and path.startswith(prefix)
                    and entry.get("presence") == "cached"):
                add_file(path, int(entry.get("cached_size") or 0), local=True)
        return sorted([*dirs.values(), *files], key=lambda e: (
            not e["is_dir"], e["name"].casefold(), e["path"]
        ))

    # ---------- operações diretas (GUI / pasta montada) ----------

    def directories(self) -> set[str]:
        """Todas as pastas do cofre (com arquivo ou vazias)."""
        result = {""}
        for path in self.state.get("dirs", []):
            parts = path.split("/")
            for i in range(1, len(parts) + 1):
                result.add("/".join(parts[:i]))
        for path, record in self.state.get("files", {}).items():
            if record.get("deleted") or "/" not in path:
                continue
            parts = path.split("/")[:-1]
            for i in range(1, len(parts) + 1):
                result.add("/".join(parts[:i]))
        return result

    def is_dir(self, path: str) -> bool:
        return path.strip("/") in self.directories()

    def file_record(self, path: str) -> dict | None:
        record = self.state.get("files", {}).get(path.strip("/"))
        if record is None or record.get("deleted"):
            return None
        return record

    async def mkdir(self, path: str) -> None:
        path = path.strip("/")
        if not path or self.is_dir(path):
            return
        if self.file_record(path) is not None:
            raise crypto.VaultError(f"já existe um arquivo com esse nome: {path}")
        parts = path.split("/")
        for i in range(1, len(parts) + 1):
            sub = "/".join(parts[:i])
            if sub not in self.state.setdefault("dirs", []):
                self.state["dirs"].append(sub)
                await self._publish_event(
                    {"v": 1, "op": "mkdir", "path": sub,
                     "device": self.device_id}
                )
        (self.sync_dir / path).mkdir(parents=True, exist_ok=True)
        self._save()
        self.log(f"pasta criada: {path}")

    async def rmdir(self, path: str) -> None:
        path = path.strip("/")
        if not path or not self.is_dir(path):
            raise crypto.VaultError(f"pasta não existe no cofre: {path}")
        if self.list_entries(path):
            raise crypto.VaultError(f"a pasta não está vazia: {path}")
        await self.delete_path(path)

    @staticmethod
    def can_move(source: str, folder: str) -> bool:
        path, dest = canonical(source), canonical(folder)
        return bool(path and dest != path and not dest.startswith(path + "/")
                    and dest != path.rpartition("/")[0])

    async def move_item(self, source: str, folder: str) -> None:
        """Move o item inteiro, sem substituir ou mesclar itens existentes."""
        if not self.can_move(source, folder):
            raise crypto.VaultError("Escolha outra pasta fora da origem.")
        await self.sync_once(maintenance=False)
        if folder and not self.is_dir(folder):
            raise crypto.VaultError("A pasta de destino não existe mais.")
        name = source.rsplit("/", 1)[-1]
        if any(canonical(e["name"]) == canonical(name) for e in self.list_entries(folder)):
            raise crypto.VaultError("Já existe um item com esse nome na pasta de destino.")
        dest = f"{folder}/{name}" if folder else name
        await self.rename_path(source, dest)

    async def rename_item(self, old: str, name: str) -> str:
        """Renomeia no mesmo diretório, conferindo o destino após sincronizar."""
        name = name.strip()
        if (not name or name in {".", ".."} or "/" in name or "\\" in name
                or any(ord(c) < 32 for c in name) or len(name.encode()) > 255):
            raise ValueError("Digite um nome válido, sem barras ou quebras de linha.")
        parent, _, current = old.rpartition("/")
        new = f"{parent}/{name}" if parent else name
        if name == current:
            return old
        if scanner.is_ignored(new) or name in scanner.IGNORED_DIRS:
            raise ValueError("Esse nome é reservado pela sincronização.")
        await self.sync_once(maintenance=False)
        for entry in self.list_entries(parent):
            if entry["path"] != old and canonical(entry["name"]) == canonical(name):
                raise ValueError("Já existe um item com esse nome nesta pasta.")
        await self.rename_path(old, new)
        return new

    async def rename_path(self, old: str, new: str) -> None:
        """Renomeia sem baixar: mesmo blob, novo registro + tombstone."""
        old = old.strip("/")
        new = new.strip("/")
        if not old or not new or old == new:
            return
        source = self._safe_target(old)
        destination = self._safe_target(new)
        if new.startswith(old + "/"):
            raise crypto.VaultError("Uma pasta não pode ser movida para dentro dela mesma.")
        same_item = (canonical(old) == canonical(new) and source.exists()
                     and destination.exists() and source.samefile(destination))
        if (self.file_record(new) is not None or self.is_dir(new)
                or (destination.exists() and not same_item)):
            raise crypto.VaultError(f"já existe algo com esse nome: {new}")
        record = self.file_record(old)
        if record is not None:
            moved = {
                **record,
                "path": new,
                "version": uuid.uuid4().hex,
                "parent_version": record.get("version"),
            }
            root = root_of(new)
            topic_id = await self._ensure_topic(root)
            await self._publish_event(
                {"v": 1, "op": "put", "path": new, "root": root,
                 "topic_id": topic_id, "device": self.device_id,
                 "record": moved,
                 "blob": self.state.get("blobs", {}).get(record["blob_id"])}
            )
            self.state["files"][new] = moved
            entry = self.state.get("local", {}).pop(old, None)
            if entry is not None:
                self.state.setdefault("local", {})[new] = entry
            local_old = self.sync_dir / old
            if local_old.is_file():
                local_new = self.sync_dir / new
                local_new.parent.mkdir(parents=True, exist_ok=True)
                os.replace(local_old, local_new)
            await self._publish_delete(old, record)
            # _publish_delete marca o estado local do caminho antigo;
            # o novo mantém o estado transferido acima.
            self._save()
            await self.publish_manifest()
            self.log(f"renomeado: {old} → {new}")
            return
        if self.is_dir(old):
            # Registra a árvore em um evento para evitar renomeações parciais.
            prefix = old + "/"
            removed = sorted(d for d in self.directories() if d == old or d.startswith(prefix))
            added = [new + d[len(old):] for d in removed]
            parent = old.rpartition("/")[0]
            if parent and parent != new.rpartition("/")[0]:
                added.append(parent)
            changes = {}
            moves = {}
            for path, child in self.state["files"].items():
                if not path.startswith(prefix) or child.get("deleted"):
                    continue
                dest = new + path[len(old):]
                moves[path] = dest
                changes[path] = dict(child, deleted=True, version=uuid.uuid4().hex,
                                     parent_version=child["version"])
                changes[dest] = dict(child, path=dest, version=uuid.uuid4().hex,
                                     parent_version=child["version"])
            event = dict(v=2, op="rename_tree", device=self.device_id,
                         removed_dirs=removed, dirs=added, changes=changes)
            moved = source.is_dir()
            if moved:
                destination.parent.mkdir(parents=True, exist_ok=True)
                source.rename(destination)
            try:
                await self._publish_event(event)
            except Exception:
                if moved:
                    destination.rename(source)
                raise
            self._apply_event_to(self.state, event)
            for path, dest in moves.items():
                self.state["local"][dest] = self.state["local"].pop(path, {})
                self._set_cloud(path)
            self._save()
            await self.publish_manifest()
            return
        raise crypto.VaultError(f"não está no cofre: {old}")

    async def copy_path(self, source: str, dest: str) -> str:
        """Copia um arquivo ou pasta para outro caminho.

        Reutiliza o blob já enviado (deduplicação por conteúdo): nada
        sobe de novo para o Telegram, só o registro de metadados do novo
        caminho. O destino nasce "só na nuvem" e baixa quando pedido.
        """
        source = source.strip("/")
        dest = dest.strip("/")
        if not source:
            raise crypto.VaultError("escolha o que copiar")
        if source == dest:
            raise crypto.VaultError("origem e destino são o mesmo lugar")
        if dest.startswith(source + "/"):
            raise crypto.VaultError(
                "Uma pasta não pode ser copiada para dentro dela mesma."
            )
        if self.file_record(dest) is not None or self.is_dir(dest):
            raise crypto.VaultError(f"já existe algo com esse nome: {dest}")

        if self.file_record(source) is not None:
            await self._copy_file(source, dest)
        elif self.is_dir(source):
            await self._copy_tree(source, dest)
        else:
            raise crypto.VaultError(f"não está no cofre: {source}")
        self._save()
        await self.publish_manifest()
        self.log(f"copiado: {source} → {dest}")
        return dest

    async def _copy_file(self, source: str, dest: str) -> None:
        record = self.file_record(source)
        if record is None:
            raise crypto.VaultError(f"não está no cofre: {source}")
        new_record = {
            **record,
            "path": dest,
            "file_id": uuid.uuid4().hex,
            "version": uuid.uuid4().hex,
            "parent_version": record.get("version"),
        }
        root = root_of(dest)
        topic_id = await self._ensure_topic(root)
        await self._publish_event(
            {
                "v": 1,
                "op": "put",
                "path": dest,
                "root": root,
                "topic_id": topic_id,
                "device": self.device_id,
                "record": new_record,
                "blob": self.state.get("blobs", {}).get(record["blob_id"]),
            }
        )
        self.state.setdefault("files", {})[dest] = new_record
        self._set_cloud(dest)

    async def _copy_tree(self, source: str, dest: str) -> None:
        prefix = source + "/"
        # Recria a árvore de pastas (inclusive as vazias) no destino.
        dirs = sorted(
            d
            for d in self.directories()
            if d == source or d.startswith(prefix)
        )
        for directory in dirs:
            target = dest + directory[len(source):]
            if target not in self.state.setdefault("dirs", []):
                self.state["dirs"].append(target)
                await self._publish_event(
                    {"v": 1, "op": "mkdir", "path": target,
                     "device": self.device_id}
                )
        for path in sorted(self._paths_under(source)):
            target = dest + path[len(source):]
            await self._copy_file(path, target)

    async def upload_local_path(self, path: str) -> dict:
        """Envia o arquivo já gravado no cache interno (GUI/montagem)."""
        path = path.strip("/")
        target = self.sync_dir / path
        if not target.is_file():
            raise crypto.VaultError(f"arquivo local não encontrado: {path}")
        local = LocalFile(
            path=path,
            size=target.stat().st_size,
            mtime=target.stat().st_mtime,
            content_hash=crypto.sha256_file(target),
        )
        base = self.state.get("files", {}).get(path)
        if base is not None and not base.get("deleted") and \
                base.get("content_hash") == local.content_hash:
            self._set_cached(path, local.size, local.content_hash)
            self._save()
            return base
        record = await self._upload(path, local, base)
        self._save()
        await self.publish_manifest()
        self.enforce_cache_limit(exclude={path})
        return record

    async def write_bytes(self, path: str, data: bytes) -> dict:
        path = path.strip("/")
        target = self.sync_dir / path
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp-hades")
        tmp.write_bytes(data)
        os.replace(tmp, target)
        return await self.upload_local_path(path)

    # ---------- utilidades ----------

    def _save(self) -> None:
        self.save_state(self.state)

    def _tmp(self, suffix: str = ".bin") -> Path:
        return self.tmp_dir / f"{uuid.uuid4().hex}{suffix}"

    async def _ensure_topic(self, root: str) -> int:
        topics = self.state.setdefault("topics", {})
        if root in topics:
            return int(topics[root])
        title = f"cofre-{uuid.uuid4().hex[:6]}"
        topic_id = await self.gateway.create_topic(title)
        topics[root] = topic_id
        self._save()
        return topic_id

    async def _publish_event(self, event: dict) -> int:
        text = envelope.encode_event(self.master_key, event)
        if len(text) <= envelope.MAX_EVENT_TEXT:
            msg_id = await self.gateway.publish_system_text(text)
        else:
            tmp = self._tmp()
            try:
                tmp.write_text(text, encoding="utf-8")
                msg_id = await self.gateway.publish_system_file(
                    tmp, f"{envelope.PREFIX} EVENT-FILE"
                )
            finally:
                tmp.unlink(missing_ok=True)
        # O cursor só avança sobre mensagens efetivamente lidas. Uma escrita
        # local pode ter sido precedida por exclusões em outro dispositivo.
        return msg_id

    async def _parse_event(self, msg: SysMessage) -> dict | None:
        if msg.text and msg.text.startswith(f"{envelope.PREFIX} EVENT\n"):
            return envelope.decode_event(self.master_key, msg.text)
        if msg.caption == f"{envelope.PREFIX} EVENT-FILE" and msg.has_file:
            tmp = self._tmp()
            try:
                await self.gateway.download_file(msg.id, tmp)
                return envelope.decode_event(
                    self.master_key, tmp.read_text(encoding="utf-8")
                )
            finally:
                tmp.unlink(missing_ok=True)
        return None

    @staticmethod
    def _apply_event_to(state: dict, event: dict) -> None:
        if event.get("op") == "rename_tree":
            remaining = set(state.get("dirs", [])) - set(event["removed_dirs"])
            state["dirs"] = sorted(remaining | set(event["dirs"]))
            state["files"].update(event["changes"])
            return
        if event.get("op") in ("trash", "restore", "pending", "purge", "retention"):
            apply_change(state, event)
            return
        if event.get("op") in ("mkdir", "rmdir"):
            dirs = state.setdefault("dirs", [])
            path = event.get("path")
            if path:
                if event["op"] == "mkdir" and path not in dirs:
                    dirs.append(path)
                elif event["op"] == "rmdir" and path in dirs:
                    dirs.remove(path)
            return
        record = event.get("record") or {}
        path = event.get("path") or record.get("path")
        if not path:
            return
        state.setdefault("files", {})[path] = record
        blob = event.get("blob")
        if blob:
            state.setdefault("blobs", {})[blob["blob_id"]] = blob
        root = event.get("root")
        topic_id = event.get("topic_id")
        if root is not None and topic_id:
            state.setdefault("topics", {}).setdefault(root, topic_id)

    # ---------- reconstrução (computador novo) ----------

    async def rebuild_from_remote(self) -> dict:
        """Reconstrói o índice a partir do manifesto + eventos posteriores.

        Só metadados: nenhum arquivo é baixado aqui. O que já estiver na
        pasta local continua em cache; o resto fica só na nuvem.
        """
        old_local = copy.deepcopy(self.state.get("local", {}))
        messages = await self.gateway.list_system_messages(0)
        messages.sort(key=lambda m: m.id)
        manifest_msg = None
        for msg in messages:
            if msg.caption == f"{envelope.PREFIX} MANIFEST" and msg.has_file:
                manifest_msg = msg  # fica o mais recente
        if manifest_msg is not None:
            tmp = self._tmp()
            try:
                await self.gateway.download_file(manifest_msg.id, tmp)
                manifest = envelope.decode_manifest(
                    self.master_key, tmp.read_bytes()
                )
            finally:
                tmp.unlink(missing_ok=True)
            self.state["files"] = manifest.get("files", {})
            self.state["blobs"] = manifest.get("blobs", {})
            self.state["topics"] = manifest.get("topics", {})
            self.state["dirs"] = manifest.get("dirs", [])
            for key in KEYS:
                self.state[key] = manifest.get(key, {})
            since = int(manifest.get("last_event_id", 0))
            self.log("índice reconstruído a partir do manifesto")
        else:
            since = 0
            self.log("sem manifesto; reconstruindo a partir dos eventos")
        for msg in messages:
            if msg.id <= since:
                continue
            event = await self._parse_event(msg)
            if event:
                self._apply_event_to(self.state, event)
        if messages:
            self.state["last_event_id"] = max(m.id for m in messages)
        # Estado local: presente na pasta = em cache; ausente = só na nuvem.
        self.state["local"] = {}
        for path, record in self.state.get("files", {}).items():
            previous = old_local.get(path, {})
            present = (self.sync_dir / path).is_file()
            if present and not record.get("deleted"):
                entry = self._set_cached(
                    path,
                    (self.sync_dir / path).stat().st_size,
                    record.get("content_hash"),
                    touch=False,
                )
                entry["pinned"] = bool(previous.get("pinned"))
                entry["last_access"] = float(previous.get("last_access") or 0)
            else:
                self._set_cloud(path)
        self.state.pop("local_known", None)
        self._save()
        return self.state

    # ---------- envio / recebimento de um arquivo ----------

    async def _upload(self, path: str, local: LocalFile, base: dict | None) -> dict:
        entry = self._local_entry(path)
        entry["presence"] = "cached"
        entry["dirty"] = True
        entry["cached_size"] = local.size
        entry["cached_hash"] = local.content_hash
        self._save()
        # Deduplicação: conteúdo já conhecido não sobe de novo.
        blob = None
        pending = {r["blob_id"] for item in self.state["trash"].values()
                   if item.get("pending") for r in item["files"].values()}
        for candidate in self.state.get("blobs", {}).values():
            if candidate["blob_id"] in pending:
                continue
            if candidate.get("content_hash") == local.content_hash:
                blob = candidate
                break
        root = root_of(path)
        topic_id = await self._ensure_topic(root)
        if blob is None:
            blob_id = uuid.uuid4().hex
            file_key = os.urandom(crypto.KEY_SIZE)
            cipher_tmp = self._tmp()
            part_dir = Path(tempfile.mkdtemp(dir=self.tmp_dir))
            try:
                cipher_size = crypto.encrypt_file_stream(
                    self.sync_dir / path,
                    cipher_tmp,
                    file_key,
                    blob_id,
                    self.chunk_size,
                )
                parts = crypto.split_file(
                    cipher_tmp, self.part_size, part_dir, uuid.uuid4().hex
                )
                if len(parts) > 1:
                    self.log(
                        f"{path}: enviando em {len(parts)} partes de até "
                        f"{format_size(self.part_size)}"
                    )
                part_records = []
                for i, part in enumerate(parts):
                    # Nome aleatório: nada do nome original vaza.
                    upload_name = part_dir / f"{uuid.uuid4().hex}.bin"
                    part.rename(upload_name)
                    msg_id = await self.gateway.upload_blob(
                        topic_id,
                        upload_name,
                        envelope.blob_caption(blob_id, i, len(parts)),
                    )
                    part_records.append(
                        {
                            "topic_id": topic_id,
                            "message_id": msg_id,
                            "size": upload_name.stat().st_size,
                        }
                    )
            finally:
                cipher_tmp.unlink(missing_ok=True)
                shutil.rmtree(part_dir, ignore_errors=True)
            blob = {
                "blob_id": blob_id,
                "content_hash": local.content_hash,
                "plain_size": local.size,
                "cipher_size": cipher_size,
                "chunk_size": self.chunk_size,
                "wrapped_key": crypto.wrap_file_key(
                    self.master_key, file_key, blob_id
                ),
                "parts": part_records,
            }
            self.state.setdefault("blobs", {})[blob_id] = blob
        record = {
            "path": path,
            "file_id": (base or {}).get("file_id") or uuid.uuid4().hex,
            "version": uuid.uuid4().hex,
            "parent_version": (base or {}).get("version"),
            "blob_id": blob["blob_id"],
            "content_hash": local.content_hash,
            "size": local.size,
            "mtime": local.mtime,
            "deleted": False,
        }
        await self._publish_event(
            {
                "v": 1,
                "op": "put",
                "path": path,
                "root": root,
                "topic_id": topic_id,
                "device": self.device_id,
                "record": record,
                "blob": blob,
            }
        )
        self.state.setdefault("files", {})[path] = record
        self._set_cached(path, local.size, local.content_hash)
        self.log(f"enviado: {path}")
        return record

    async def _download(self, path: str, record: dict) -> None:
        blob = self.state.get("blobs", {}).get(record["blob_id"])
        if blob is None:
            raise crypto.VaultError(f"blob desconhecido para {path}")
        part_dir = Path(tempfile.mkdtemp(dir=self.tmp_dir))
        cipher_tmp = self._tmp()
        plain_tmp = self._tmp()
        try:
            part_paths = []
            for i, part in enumerate(blob["parts"]):
                dest = part_dir / f"part{i:04d}.bin"
                await self.gateway.download_file(part["message_id"], dest)
                part_paths.append(dest)
            crypto.join_parts(part_paths, cipher_tmp)
            file_key = crypto.unwrap_file_key(
                self.master_key, blob["wrapped_key"], blob["blob_id"]
            )
            crypto.decrypt_file_stream(
                cipher_tmp,
                plain_tmp,
                file_key,
                blob["blob_id"],
                int(blob.get("chunk_size", self.chunk_size)),
            )
            digest = crypto.sha256_file(plain_tmp)
            if digest != record["content_hash"]:
                raise crypto.IntegrityError(
                    f"hash não confere após baixar {path}; arquivo não entregue"
                )
            dest = self.sync_dir / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.replace(plain_tmp, dest)
            if record.get("mtime"):
                os.utime(dest, (record["mtime"], record["mtime"]))
        finally:
            cipher_tmp.unlink(missing_ok=True)
            plain_tmp.unlink(missing_ok=True)
            shutil.rmtree(part_dir, ignore_errors=True)
        self._set_cached(
            path, int(record.get("size") or 0), record.get("content_hash")
        )
        self.log(f"baixado: {path}")

    async def _publish_delete(self, path: str, base: dict) -> dict:
        record = {
            **base,
            "path": path,
            "version": uuid.uuid4().hex,
            "parent_version": base.get("version"),
            "deleted": True,
        }
        await self._publish_event(
            {
                "v": 1,
                "op": "delete",
                "path": path,
                "device": self.device_id,
                "record": record,
            }
        )
        self.state.setdefault("files", {})[path] = record
        self._set_cloud(path)
        self.log(f"apagado do cofre (tombstone): {path}")
        return record

    def _conflict_path(self, path: str) -> str:
        stamp = datetime.now().strftime("%Y-%m-%d %Hh%M")
        p = Path(path)
        candidate = p.with_name(f"{p.stem} (conflito {stamp}){p.suffix}")
        counter = 2
        while (self.sync_dir / candidate).exists():
            candidate = p.with_name(
                f"{p.stem} (conflito {stamp} {counter}){p.suffix}"
            )
            counter += 1
        return candidate.as_posix()

    async def publish_manifest(self) -> int:
        manifest = {
            **{k: self.state[k] for k in KEYS},
            "v": 1,
            "files": self.state.get("files", {}),
            "blobs": self.state.get("blobs", {}),
            "topics": self.state.get("topics", {}),
            "dirs": self.state.get("dirs", []),
            "last_event_id": int(self.state.get("last_event_id", 0)),
            "device": self.device_id,
        }
        tmp = self._tmp()
        try:
            tmp.write_bytes(envelope.encode_manifest(self.master_key, manifest))
            msg_id = await self.gateway.publish_system_file(
                tmp, f"{envelope.PREFIX} MANIFEST"
            )
        finally:
            tmp.unlink(missing_ok=True)
        self._save()
        return msg_id

    # ---------- sincronização ----------

    async def sync_once(self, publish_manifest: bool = True, *, maintenance=True) -> dict:
        stats = {
            "uploaded": 0,
            "downloaded": 0,
            "deleted": 0,
            "conflicts": 0,
            "remote_events": 0,
            "evicted": 0,
        }
        self.sync_dir.mkdir(parents=True, exist_ok=True)
        last_id = int(self.state.get("last_event_id", 0))
        messages = await self.gateway.list_system_messages(last_id)
        messages = [m for m in messages if m.id > last_id]
        messages.sort(key=lambda m: m.id)

        remote_state = {
            **{k: copy.deepcopy(self.state[k]) for k in KEYS},
            "files": copy.deepcopy(self.state.get("files", {})),
            "blobs": copy.deepcopy(self.state.get("blobs", {})),
            "topics": copy.deepcopy(self.state.get("topics", {})),
            "dirs": copy.deepcopy(self.state.get("dirs", [])),
        }
        removed_dirs = set()
        max_seen = last_id
        for msg in messages:
            max_seen = max(max_seen, msg.id)
            event = await self._parse_event(msg)
            if not event:
                continue
            stats["remote_events"] += 1
            self._apply_event_to(remote_state, event)
            removed_dirs.update(event.get("removed_dirs", []))
            if event.get("op") == "trash":
                removed_dirs.update(event["item"]["dirs"])
        remote_changed = {p for p, r in remote_state["files"].items()
                          if r != self.state["files"].get(p)}
        # Blobs/tópicos/pastas remotos passam a ser conhecidos localmente.
        for key in KEYS:
            self.state[key] = remote_state[key]
        for uid in list(self.state.get("purge_queue", {})):
            if uid not in self.state["trash"]:
                self.state["purge_queue"].pop(uid)
        self.state["blobs"] = remote_state["blobs"]
        self.state["dirs"] = remote_state["dirs"]
        for root, topic_id in remote_state["topics"].items():
            self.state.setdefault("topics", {}).setdefault(root, topic_id)

        local = scanner.scan(self.sync_dir, log=self.log)
        base_files: dict = self.state.get("files", {})
        paths = set(base_files) | set(local) | set(remote_state["files"])

        for path in sorted(paths):
            base = base_files.get(path)
            remote = remote_state["files"].get(path)
            local_file = local.get(path)
            local_hash = local_file.content_hash if local_file else None
            entry = self._local_entry(path)
            presence = entry.get("presence", "cloud")
            manual_deleted = (
                local_file is None
                and presence == "cached"
                and base is not None
                and not base.get("deleted")
            )
            dirty_present = local_file is not None and (
                base is None
                or base.get("deleted")
                or local_hash != base.get("content_hash")
            )
            local_changed = manual_deleted or dirty_present
            is_remote_changed = path in remote_changed

            if is_remote_changed and local_changed:
                remote_hash = (
                    None
                    if (remote is None or remote.get("deleted"))
                    else remote.get("content_hash")
                )
                if local_hash == remote_hash:
                    # Mudou dos dois lados para o mesmo conteúdo (ou ambos
                    # apagaram): adota a versão remota.
                    if remote is not None:
                        base_files[path] = remote
                    if local_file is not None:
                        self._set_cached(path, local_file.size, local_hash)
                    else:
                        self._set_cloud(path)
                    continue
                if remote_hash is None and local_file is not None:
                    # Apagado remotamente, editado aqui: a edição vence.
                    self.log(f"conflito apagar×editar em {path}: mantendo a edição")
                    await self._upload(path, local_file, base)
                    stats["uploaded"] += 1
                    stats["conflicts"] += 1
                    continue
                if local_file is None and remote is not None:
                    # Apagado aqui, editado remotamente: a edição vence,
                    # mas sem baixar — volta como só na nuvem.
                    self.log(
                        f"conflito apagar×editar em {path}: edição remota "
                        "mantida como só na nuvem"
                    )
                    base_files[path] = remote
                    self._set_cloud(path)
                    stats["conflicts"] += 1
                    continue
                # Editado dos dois lados com conteúdo diferente: guarda os dois.
                conflict = self._conflict_path(path)
                (self.sync_dir / conflict).parent.mkdir(
                    parents=True, exist_ok=True
                )
                os.replace(self.sync_dir / path, self.sync_dir / conflict)
                self.log(
                    f"conflito em {path}: versão local guardada como {conflict}"
                )
                await self._download(path, remote)
                base_files[path] = remote
                stats["downloaded"] += 1
                conflict_local = LocalFile(
                    path=conflict,
                    size=(self.sync_dir / conflict).stat().st_size,
                    mtime=(self.sync_dir / conflict).stat().st_mtime,
                    content_hash=crypto.sha256_file(self.sync_dir / conflict),
                )
                await self._upload(conflict, conflict_local, None)
                stats["uploaded"] += 1
                stats["conflicts"] += 1
                continue

            if is_remote_changed:
                if remote is None:
                    continue
                if remote.get("deleted"):
                    target = self.sync_dir / path
                    if target.exists():
                        target.unlink()
                    base_files[path] = remote
                    self._set_cloud(path)
                    stats["deleted"] += 1
                    self.log(f"apagado remotamente: {path}")
                elif local_file is not None and local_hash == remote.get(
                    "content_hash"
                ):
                    base_files[path] = remote
                    self._set_cached(path, local_file.size, local_hash,
                                     touch=False)
                elif local_file is not None and entry.get("pinned"):
                    # Fixado: baixa a nova versão para continuar sempre local.
                    await self._download(path, remote)
                    base_files[path] = remote
                    self._local_entry(path)["pinned"] = True
                    stats["downloaded"] += 1
                elif local_file is not None:
                    # Em cache limpo: despeja a cópia velha em vez de baixar
                    # a nova; ela baixa no próximo clique.
                    self._evict_local(path)
                    base_files[path] = remote
                    stats["evicted"] += 1
                    self.log(
                        f"atualizado remotamente; cópia local antiga "
                        f"despejada, baixe com `hades get {path}`"
                    )
                elif entry.get("pinned"):
                    # Fixado mas ausente localmente: baixa para manter a
                    # promessa de "sempre neste computador".
                    await self._download(path, remote)
                    base_files[path] = remote
                    self._local_entry(path)["pinned"] = True
                    stats["downloaded"] += 1
                else:
                    # Só na nuvem: só o metadado muda, nada é baixado.
                    base_files[path] = remote
                    self._set_cloud(path)
                    self.log(f"novo/atualizado no cofre (só na nuvem): {path}")
                continue

            if local_changed:
                if local_file is None:
                    if base is not None and not base.get("deleted"):
                        self.log(
                            f"apagado manualmente da pasta: {path} — isso "
                            "apaga do cofre. Para só liberar espaço, use "
                            f"`hades evict {path}`."
                        )
                        await self.delete_path(path, manual=True)
                        stats["deleted"] += 1
                    else:
                        self._set_cloud(path)
                    continue
                await self._upload(path, local_file, base)
                stats["uploaded"] += 1
                continue

            # Sem mudança: registra presença sem baixar nada.
            if local_file is not None:
                entry = self._set_cached(
                    path, local_file.size, local_hash, touch=False
                )
                if not entry.get("last_access"):
                    entry["last_access"] = local_file.mtime
            elif base is not None and not base.get("deleted"):
                if entry.get("pinned"):
                    await self._download(path, base)
                    self._local_entry(path)["pinned"] = True
                    stats["downloaded"] += 1
                elif entry.get("presence") != "cached":
                    self._set_cloud(path)

        self.state["last_event_id"] = max(
            int(self.state.get("last_event_id", 0)), max_seen
        )
        self.state.pop("local_known", None)
        for directory in sorted(removed_dirs, reverse=True):
            try:
                self._safe_target(directory).rmdir()
            except OSError:
                pass
        # Cache: despeja o excedente após envios/downloads desta rodada.
        stats["evicted"] += len(self.enforce_cache_limit())
        self._save()
        changed = any(
            stats[k] for k in ("uploaded", "deleted", "conflicts")
        )
        if maintenance:
            reports = await self.cleanup_trash()
            if reports:
                stats["trash_processed"] = len(reports)
        if publish_manifest and changed:
            await self.publish_manifest()
        return stats
