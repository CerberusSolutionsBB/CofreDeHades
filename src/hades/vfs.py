"""Pasta virtual do Cofre de Hades (FUSE no Linux, macFUSE no Mac).

A pasta montada (padrão ~/cofre-de-hades no Linux e ~/CofreDeHades
no Mac) mostra
todos os arquivos do cofre, inclusive os que estão só na nuvem. Abrir
um arquivo baixa o conteúdo para o cache interno sob demanda; escrever,
criar, renomear e apagar refletem no cofre (upload criptografado e
tombstone). Liberar espaço do cache nunca apaga do Telegram.

O cache interno (arquivos materializados) fica separado do ponto de
montagem — sem recursão e sem colisão de nome no Mac.

`VaultFS` é a lógica pura (testável sem montar); `mount_vault` liga
essa lógica ao FUSE de verdade quando a biblioteca está instalada.
"""

from __future__ import annotations

import errno
import os
import platform
import stat
import time
from pathlib import Path
from typing import Callable

from . import crypto

# Arquivos de sistema que Finder/gerenciadores criam sozinhos e que não
# devem virar conteúdo do cofre.
IGNORED_NAMES = {".DS_Store", "._.DS_Store", ".Spotlight-V100",
                 ".Trashes", ".fseventsd", "desktop.ini", "Thumbs.db"}


class VaultFS:
    """Operações de sistema de arquivos sobre o motor do cofre.

    `run_async` executa uma corrotina do motor e espera o resultado
    (na montagem real, agenda no loop que mantém a conexão; nos testes,
    é asyncio.run).
    """

    def __init__(self, engine, run_async: Callable):
        self.engine = engine
        self.run_async = run_async
        self._open: dict[int, dict] = {}
        self._next_fh = 1

    # ---------- utilidades ----------

    @staticmethod
    def _rel(path: str) -> str:
        return path.strip("/")

    def _backing(self, rel: str) -> Path:
        return self.engine.sync_dir / rel

    # ---------- leitura de metadados ----------

    def getattr(self, path: str) -> dict:
        rel = self._rel(path)
        now = time.time()
        if rel == "" or self.engine.is_dir(rel):
            return {
                "st_mode": stat.S_IFDIR | 0o755,
                "st_nlink": 2,
                "st_size": 0,
                "st_mtime": now,
                "st_atime": now,
                "st_ctime": now,
                "st_uid": os.getuid() if hasattr(os, "getuid") else 0,
                "st_gid": os.getgid() if hasattr(os, "getgid") else 0,
            }
        record = self.engine.file_record(rel)
        if record is None:
            raise FileNotFoundError(errno.ENOENT, "não está no cofre", path)
        mtime = float(record.get("mtime") or now)
        return {
            "st_mode": stat.S_IFREG | 0o644,
            "st_nlink": 1,
            "st_size": int(record.get("size") or 0),
            "st_mtime": mtime,
            "st_atime": mtime,
            "st_ctime": mtime,
            "st_uid": os.getuid() if hasattr(os, "getuid") else 0,
            "st_gid": os.getgid() if hasattr(os, "getgid") else 0,
        }

    def readdir(self, path: str) -> list[str]:
        rel = self._rel(path)
        if rel and not self.engine.is_dir(rel):
            raise FileNotFoundError(errno.ENOENT, "pasta não existe", path)
        names = [".", ".."]
        for entry in self.engine.list_entries(rel):
            names.append(entry["name"])
        return names

    # ---------- abrir / ler / escrever ----------

    def open(self, path: str, flags: int) -> int:
        rel = self._rel(path)
        if Path(rel).name in IGNORED_NAMES:
            raise FileNotFoundError(errno.ENOENT, "ignorado", path)
        record = self.engine.file_record(rel)
        creating = bool(flags & os.O_CREAT)
        if record is None and not creating:
            raise FileNotFoundError(errno.ENOENT, "não está no cofre", path)
        if record is not None and not (flags & os.O_TRUNC):
            # Abrir baixa sob demanda para o cache interno.
            backing = self.run_async(self.engine.materialize(rel))
        else:
            backing = self._backing(rel)
            backing.parent.mkdir(parents=True, exist_ok=True)
            if flags & os.O_TRUNC or not backing.exists():
                backing.write_bytes(b"")
        fd = os.open(backing, flags & ~os.O_CREAT)
        fh = self._next_fh
        self._next_fh += 1
        self._open[fh] = {"fd": fd, "rel": rel, "dirty": bool(flags & os.O_TRUNC)}
        return fh

    def create(self, path: str, mode: int = 0o644) -> int:
        rel = self._rel(path)
        if Path(rel).name in IGNORED_NAMES:
            # Finder cria .DS_Store: aceita e descarta, sem subir ao cofre.
            fh = self._next_fh
            self._next_fh += 1
            self._open[fh] = {"fd": None, "rel": rel, "dirty": False,
                              "ignored": True}
            return fh
        return self.open(path, os.O_CREAT | os.O_RDWR | os.O_TRUNC)

    def read(self, path: str, size: int, offset: int, fh: int) -> bytes:
        info = self._open[fh]
        if info.get("ignored") or info["fd"] is None:
            return b""
        return os.pread(info["fd"], size, offset)

    def write(self, path: str, data: bytes, offset: int, fh: int) -> int:
        info = self._open[fh]
        if info.get("ignored") or info["fd"] is None:
            return len(data)
        written = os.pwrite(info["fd"], data, offset)
        info["dirty"] = True
        return written

    def truncate(self, path: str, length: int, fh: int | None = None) -> None:
        rel = self._rel(path)
        if fh is not None and fh in self._open:
            info = self._open[fh]
            if info.get("ignored") or info["fd"] is None:
                return
            os.ftruncate(info["fd"], length)
            info["dirty"] = True
            return
        if self.engine.file_record(rel) is not None:
            backing = self.run_async(self.engine.materialize(rel))
        else:
            backing = self._backing(rel)
            backing.parent.mkdir(parents=True, exist_ok=True)
            backing.touch()
        with open(backing, "r+b") as handle:
            handle.truncate(length)
        self.run_async(self.engine.upload_local_path(rel))

    def flush(self, path: str, fh: int) -> None:
        info = self._open.get(fh)
        if not info or info.get("ignored") or not info.get("dirty"):
            return
        os.fsync(info["fd"])
        self.run_async(self.engine.upload_local_path(info["rel"]))
        info["dirty"] = False

    def release(self, path: str, fh: int) -> None:
        info = self._open.pop(fh, None)
        if not info:
            return
        try:
            if info.get("dirty") and not info.get("ignored"):
                os.fsync(info["fd"])
                self.run_async(self.engine.upload_local_path(info["rel"]))
        finally:
            if info.get("fd") is not None:
                os.close(info["fd"])

    # ---------- estrutura ----------

    def mkdir(self, path: str, mode: int = 0o755) -> None:
        rel = self._rel(path)
        if Path(rel).name in IGNORED_NAMES:
            return
        self.run_async(self.engine.mkdir(rel))

    def rmdir(self, path: str) -> None:
        rel = self._rel(path)
        if Path(rel).name in IGNORED_NAMES:
            return
        try:
            self.run_async(self.engine.rmdir(rel))
        except crypto.VaultError as exc:
            raise OSError(errno.ENOTEMPTY, str(exc), path) from exc

    def unlink(self, path: str) -> None:
        rel = self._rel(path)
        if Path(rel).name in IGNORED_NAMES:
            return
        try:
            self.run_async(self.engine.delete_path(rel))
        except crypto.VaultError as exc:
            raise FileNotFoundError(errno.ENOENT, str(exc), path) from exc

    def rename(self, old: str, new: str) -> None:
        try:
            self.run_async(
                self.engine.rename_path(self._rel(old), self._rel(new))
            )
        except crypto.VaultError as exc:
            raise OSError(errno.EINVAL, str(exc), old) from exc

    def statfs(self, path: str) -> dict:
        info = self.engine.cache_info()
        block = 1024 * 1024
        total = max(info["limit"] // block, 1)
        used = min(info["usage"] // block, total)
        return {
            "f_bsize": block,
            "f_frsize": block,
            "f_blocks": total,
            "f_bfree": total - used,
            "f_bavail": total - used,
            "f_files": 1_000_000,
            "f_ffree": 1_000_000,
        }

    # Operações sem efeito real neste modelo (permissões são fixas).
    def chmod(self, path: str, mode: int) -> None:
        return None

    def chown(self, path: str, uid: int, gid: int) -> None:
        return None

    def utimens(self, path: str, times=None) -> None:
        return None


def fuse_missing_message() -> str:
    if platform.system() == "Darwin":
        return (
            "Para montar a pasta CofreDeHades no Mac é preciso o "
            "macFUSE (gratuito): instale de https://macfuse.github.io/, "
            "autorize a extensão em Ajustes > Privacidade e Segurança, "
            "reinicie se ele pedir e rode `hades mount` de novo. "
            "Também instale o suporte no programa: "
            "`~/.local/share/cofre-de-hades/venv/bin/pip install mfusepy` "
            "(o instalador já tenta fazer isso)."
        )
    return (
        "Para montar a pasta cofre-de-hades no Linux é preciso o FUSE: "
        "no Debian/Ubuntu, `sudo apt install fuse3 libfuse2` (ou "
        "`sudo apt install fuse libfuse2`), e o suporte no programa: "
        "`~/.local/share/cofre-de-hades/venv/bin/pip install mfusepy` "
        "(o instalador já tenta fazer isso)."
    )


def fuse_unavailable_reason() -> str | None:
    """None se dá para montar; senão, a orientação para instalar."""
    try:
        try:
            import mfusepy  # noqa: F401
        except ImportError:
            import fuse  # noqa: F401
    except (ImportError, OSError):
        return fuse_missing_message()
    return None


def mount_vault(engine, run_async: Callable, mount_point: Path,
                foreground: bool = True) -> None:
    """Monta de verdade via FUSE/macFUSE. Bloqueia até desmontar."""
    try:
        try:
            from mfusepy import FUSE, FuseOSError, Operations
        except ImportError:
            from fuse import FUSE, FuseOSError, Operations
    except (ImportError, OSError) as exc:
        # mfusepy levanta OSError quando a libfuse/macFUSE não existe.
        raise RuntimeError(fuse_missing_message()) from exc

    vault_fs = VaultFS(engine, run_async)

    class FuseOps(Operations):
        def _call(self, name, *args):
            try:
                return getattr(vault_fs, name)(*args)
            except FileNotFoundError as exc:
                raise FuseOSError(errno.ENOENT) from exc
            except OSError as exc:
                raise FuseOSError(exc.errno or errno.EIO) from exc
            except Exception as exc:  # erro do cofre/rede vira EIO
                raise FuseOSError(errno.EIO) from exc

        def getattr(self, path, fh=None):
            return self._call("getattr", path)

        def readdir(self, path, fh):
            return self._call("readdir", path)

        def open(self, path, flags):
            return self._call("open", path, flags)

        def create(self, path, mode, fi=None):
            return self._call("create", path, mode)

        def read(self, path, size, offset, fh):
            return self._call("read", path, size, offset, fh)

        def write(self, path, data, offset, fh):
            return self._call("write", path, data, offset, fh)

        def truncate(self, path, length, fh=None):
            return self._call("truncate", path, length, fh)

        def flush(self, path, fh):
            return self._call("flush", path, fh)

        def release(self, path, fh):
            return self._call("release", path, fh)

        def mkdir(self, path, mode):
            return self._call("mkdir", path, mode)

        def rmdir(self, path):
            return self._call("rmdir", path)

        def unlink(self, path):
            return self._call("unlink", path)

        def rename(self, old, new):
            return self._call("rename", old, new)

        def statfs(self, path):
            return self._call("statfs", path)

        def chmod(self, path, mode):
            return None

        def chown(self, path, uid, gid):
            return None

        def utimens(self, path, times=None):
            return None

    mount_point.mkdir(parents=True, exist_ok=True)
    options = {
        "foreground": foreground,
        "nothreads": False,
        "volname": "Cofre de Hades",
    }
    if platform.system() != "Darwin":
        options.pop("volname")  # volname é opção do macFUSE
    FUSE(FuseOps(), str(mount_point), **options)
