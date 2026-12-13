"""Importação de arquivos externos pelo seletor ou pelo gerenciador de arquivos."""
import asyncio
from pathlib import Path
import shutil
import unicodedata

from .scanner import is_ignored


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

    taken = {key(item["name"]) for item in engine.list_entries(folder)}
    errors = []
    saved = 0
    for source in sources:
        rel = f"{folder}/{source.name}" if folder else source.name
        try:
            if key(source.name) in taken:
                raise ValueError("já existe um item com esse nome")
            if is_ignored(rel):
                raise ValueError("arquivo ignorado pela sincronização")
            await asyncio.to_thread(_copy, source, directory / source.name)
            taken.add(key(source.name))
            await engine.upload_local_path(rel)
            saved += 1
        except Exception as exc:
            errors.append(f"{source.name} — {exc}")
    return saved, errors
