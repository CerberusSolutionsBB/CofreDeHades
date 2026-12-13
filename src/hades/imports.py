"""Importação de arquivos externos pelo seletor ou pelo gerenciador de arquivos."""
import asyncio
from pathlib import Path
import shutil
import unicodedata

from .scanner import IGNORED_DIRS, is_ignored


def _copy(source: Path, dest: Path) -> None:
    if source.is_symlink() or not source.is_file():
        raise ValueError("selecione um arquivo regular")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as src, dest.open("xb") as out:
        try:
            shutil.copyfileobj(src, out)
            out.flush()
        except OSError:
            dest.unlink(missing_ok=True)
            raise


async def import_files(engine, sources: list[Path], folder: str) -> tuple[int, list[str]]:
    """Copia sem substituir arquivos existentes e envia cada cópia separadamente."""
    if folder and not engine.is_dir(folder):
        raise ValueError("A pasta de destino não existe mais.")
    base = engine.sync_dir.resolve()
    directory = (base / folder).resolve()
    if not directory.is_relative_to(base):
        raise ValueError("Destino fora do cofre.")

    def key(name):
        return unicodedata.normalize("NFC", name).casefold()

    known = {key(item["path"]): item for item in engine.list_entries(folder, recursive=True)}
    errors = []
    saved = 0
    # Percurso iterativo: cada pasta é registrada antes dos filhos, mesmo vazia.
    pending = [(src, folder) for src in reversed(sources)]
    while pending:
        source, parent = pending.pop()
        rel = f"{parent}/{source.name}" if parent else source.name
        try:
            if not source.name or source.name in (".", "..") or source.is_symlink():
                raise ValueError("origem inválida ou link simbólico")
            is_dir = source.is_dir()
            if is_ignored(rel) or (is_dir and source.name in IGNORED_DIRS):
                if source.name != ".DS_Store":
                    errors.append(f"{rel} — ignorado pela sincronização")
                continue
            original = source.resolve()
            if base.is_relative_to(original) or original.is_relative_to(base):
                raise ValueError("a origem não pode conter o cache nem estar dentro dele")
            existing = known.get(key(rel))
            if existing:
                if not (is_dir and existing["is_dir"]):
                    raise ValueError("já existe um item com esse nome")
                rel = existing["path"]
            dest = base / rel
            if dest.resolve() != dest or not dest.is_relative_to(base):
                raise ValueError("destino inválido ou link simbólico")
            if is_dir:
                children = await asyncio.to_thread(sorted, source.iterdir())
                if not existing:
                    if dest.exists() and not dest.is_dir():
                        raise ValueError("já existe um arquivo local com esse nome")
                    await engine.mkdir(rel)
                    known[key(rel)] = {"path": rel, "is_dir": True}
                    saved += 1
                pending.extend((child, rel) for child in reversed(children))
            else:
                await asyncio.to_thread(_copy, source, dest)
                known[key(rel)] = {"path": rel, "is_dir": False}
                await engine.upload_local_path(rel)
                saved += 1
        except Exception as exc:
            errors.append(f"{rel} — {exc}")
    return saved, errors
