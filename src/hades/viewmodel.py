"""Modelo de apresentação da interface gráfica (sem janela, testável).

Concentra textos em português simples, estados com ícone+texto (nunca só
cor), atalhos de teclado, busca, estado vazio, confirmações e temas de
alto contraste. A janela (gui.py) só desenha o que está aqui.
"""

from __future__ import annotations

import unicodedata

from .config import format_size

# Estado -> (ícone textual, rótulo, explicação curta). Ícone sempre junto
# do texto: quem não distingue cores entende do mesmo jeito.
STATES = {
    "cloud": ("☁", "Só na nuvem",
              "Está guardado no cofre e não ocupa espaço neste computador. "
              "Baixe para abrir."),
    "cached": ("⬇", "Neste computador",
               "Baixado neste computador. Pode ser liberado quando o "
               "espaço do cache encher."),
    "pinned": ("📌", "Fixado aqui",
               "Sempre neste computador, nunca é liberado sozinho."),
    "dirty": ("✎", "Alterado, enviando",
              "Mudou neste computador e ainda não terminou de enviar."),
    "dir": ("📁", "Pasta", "Pasta do cofre."),
}

# Atalhos: (combinação, ação, descrição para a ajuda e leitores de tela)
SHORTCUTS = [
    ("Ctrl+F", "buscar", "Ir para a busca"),
    ("Ctrl+A", "selecionar_tudo", "Selecionar todos os itens da lista"),
    ("Ctrl+C", "copiar", "Copiar os itens selecionados"),
    ("Ctrl+X", "recortar", "Recortar os itens selecionados"),
    ("Ctrl+V", "colar", "Colar na pasta atual"),
    ("F5 ou Ctrl+R", "atualizar", "Atualizar a lista"),
    ("Enter", "abrir", "Abrir a pasta ou baixar e abrir o arquivo"),
    ("F2", "renomear", "Renomear o arquivo ou pasta selecionado"),
    ("Ctrl+D", "baixar", "Baixar o arquivo para este computador"),
    ("Ctrl+P", "fixar", "Fixar ou desafixar neste computador"),
    ("Ctrl+E", "liberar", "Liberar espaço (sem apagar do cofre)"),
    ("Delete", "apagar", "Mover para a lixeira (no Mac, ⌘+Delete)"),
    ("Backspace ou Alt+↑", "voltar", "Subir uma pasta fora do campo de busca"),
    ("Ctrl++", "aumentar_fonte", "Aumentar o tamanho da letra"),
    ("Ctrl+-", "diminuir_fonte", "Diminuir o tamanho da letra"),
    ("F1", "ajuda", "Mostrar os atalhos de teclado"),
    ("Tab / Shift+Tab", "navegar", "Mover o foco entre os controles"),
    ("Setas ↑ ↓", "selecionar", "Escolher um item da lista"),
]

FONT_SIZES = [10, 11, 12, 14, 16, 18, 21]
DEFAULT_FONT_INDEX = 0  # 10 pt

# Temas com contraste alto (texto sobre fundo sempre >= 7:1 nos pares
# principais). "sistema" usa as cores padrão do Tk/ttk.
THEMES = {
    "claro": {
        "fundo": "#ffffff", "texto": "#1d1d1f", "suave": "#59595e",
        "destaque": "#0062c4", "destaque_texto": "#ffffff",
        "borda": "#767676", "erro": "#b00020", "ok": "#146c2e",
        "selecao": "#0062c4", "selecao_texto": "#ffffff",
    },
    "escuro": {
        "fundo": "#1c1c1e", "texto": "#f5f5f5", "suave": "#c9c9c9",
        "destaque": "#82baff", "destaque_texto": "#0b1c33",
        "borda": "#9a9a9a", "erro": "#ff9d9d", "ok": "#8fe3a8",
        "selecao": "#82baff", "selecao_texto": "#0b1c33",
    },
}


def state_label(state: str) -> str:
    icon, label, _ = STATES.get(state, ("•", state, ""))
    return f"{icon} {label}"


def entry_row(entry: dict) -> dict:
    """Linha pronta para a lista, com nome acessível completo."""
    name = entry["name"] + ("/" if entry["is_dir"] else "")
    size = format_size(entry["size"])
    if entry["is_dir"]:
        detail = f"{entry.get('count', 0)} arquivo(s)"
    else:
        detail = size
    label = state_label(entry["state"])
    return {
        "path": entry["path"],
        "name": name,
        "is_dir": entry["is_dir"],
        "state": entry["state"],
        "state_label": label,
        "detail": detail,
        "accessible_name": f"{name}, {label}, {detail}",
    }


def filter_entries(entries: list[dict], query: str) -> list[dict]:
    """Compara nomes ou caminhos, inclusive acentos decompostos do macOS."""
    def normalize(value: str) -> str:
        return "".join(c for c in unicodedata.normalize("NFD", value.casefold())
                       if not unicodedata.combining(c))

    text = normalize(query.strip())
    if not text:
        return list(entries)
    key = "path" if "/" in text else "name"
    return [e for e in entries if text in normalize(e[key])]


def search_result_text(query: str, found: int, folder: str) -> str:
    where = f"em /{folder}" if folder else "na raiz do cofre"
    if not (query or "").strip():
        return ""
    if found == 0:
        return f"Nenhum resultado para “{query}” {where}. Limpe a busca para ver tudo."
    if found == 1:
        return f"1 resultado para “{query}” {where}."
    return f"{found} resultados para “{query}” {where}."


def empty_state_text(folder: str, query: str = "") -> str:
    if (query or "").strip():
        return ("Nada encontrado com esse nome aqui.\n"
                "Confira a escrita ou limpe a busca.")
    if folder:
        return ("Esta pasta está vazia.\n"
                "Use “Adicionar arquivo…” para colocar algo aqui, "
                "ou volte para a pasta anterior (Alt+↑).")
    return ("Seu cofre ainda está vazio.\n"
            "Use “Adicionar arquivo…” para guardar o primeiro arquivo, "
            "ou copie arquivos para a pasta montada do cofre.")


def breadcrumb(folder: str) -> str:
    if not folder:
        return "Cofre de Hades"
    return "Cofre de Hades  ›  " + "  ›  ".join(folder.split("/"))


def cache_text(info: dict) -> str:
    counts = info.get("counts", {})
    return (
        f"Espaço neste computador: {format_size(info.get('usage', 0))} "
        f"de {format_size(info.get('limit', 0))} · "
        f"{counts.get('cloud', 0)} só na nuvem · "
        f"{counts.get('pinned', 0)} fixado(s)"
    )


def cache_fraction(info: dict) -> float:
    limit = info.get("limit") or 0
    if limit <= 0:
        return 0.0
    return min(1.0, max(0.0, info.get("usage", 0) / limit))


def confirm_release_space(name: str) -> tuple[str, str]:
    """Liberar espaço NÃO apaga do cofre — deixar isso óbvio."""
    return (
        "Liberar espaço neste computador?",
        f"“{name}” sai deste computador para liberar espaço, mas "
        "continua guardado no cofre. Você pode baixar de novo quando "
        "quiser. Nada é apagado do cofre.",
    )


def confirm_delete(name: str, days: int = 30) -> tuple[str, str]:
    retention = (f"Você terá {days} dia(s) para restaurar o item."
                 if days else "A exclusão automática está desativada.")
    return ("Mover para a lixeira?",
            f"“{name}” e seu conteúdo sairão da pasta em todos os dispositivos. "
            f"{retention} Para remover só a cópia local, use Liberar espaço.")


def confirm_pin(name: str, pinned: bool) -> tuple[str, str]:
    if pinned:
        return (
            "Desafixar?",
            f"“{name}” deixa de ficar sempre neste computador e pode "
            "ser liberado quando o espaço encher. Continua no cofre.",
        )
    return (
        "Fixar neste computador?",
        f"“{name}” será baixado e ficará sempre neste computador, "
        "mesmo sem internet.",
    )


def shortcut_help_text() -> str:
    lines = ["Atalhos de teclado", ""]
    for keys, _action, description in SHORTCUTS:
        lines.append(f"{keys} — {description}")
    lines += [
        "",
        "Tudo pode ser feito só com o teclado: Tab move o foco, "
        "as setas escolhem na lista e Enter abre.",
    ]
    return "\n".join(lines)


def font_size(index: int) -> int:
    index = max(0, min(len(FONT_SIZES) - 1, index))
    return FONT_SIZES[index]


def next_font_index(index: int, delta: int) -> int:
    return max(0, min(len(FONT_SIZES) - 1, index + delta))


def file_group(name: str) -> str:
    suffix = name.rpartition(".")[2].casefold()
    if suffix in ("jpg", "jpeg", "png", "webp", "gif", "bmp", "tiff", "heic", "avif"):
        return "images"
    if suffix in ("mp4", "mov", "mkv", "avi", "mp3", "wav", "m4a", "ogg", "flac"):
        return "media"
    if suffix in ("pdf", "doc", "docx", "txt", "rtf", "xls", "xlsx", "csv",
                  "ppt", "pptx", "odt", "ods", "odp", "pages", "numbers", "md"):
        return "docs"
    return "other"


def item_details(engine, item: dict) -> list[tuple[str, str]]:
    """Informações da seleção sem materializar arquivos ou tocar o último acesso."""
    from datetime import datetime
    from pathlib import Path

    def size(n):
        exact = format(n, ",").replace(",", ".")
        return format_size(n) if n < 1024 else f"{format_size(n)} ({exact} bytes)"

    def date(timestamp):
        return datetime.fromtimestamp(timestamp).strftime("%d/%m/%Y às %H:%M")

    path = item["path"]
    fields = [("Caminho no cofre", "/" + path)]
    if item["is_dir"]:
        children = engine.list_entries(path, recursive=True)
        files = [e for e in children if not e["is_dir"]]
        available = [e for e in files if e["state"] != "cloud"]
        total = sum(e["size"] for e in files)
        local_bytes = sum(engine.state["local"].get(e["path"], {}).get(
            "cached_size", e["size"]) for e in available)
        fields.extend([
            ("Tamanho total", size(total)),
            ("Neste computador", f"{len(available)} de {len(files)} arquivos"),
            ("Tamanho das cópias locais", size(local_bytes)),
            ("Somente na nuvem", str(len(files) - len(available))),
            ("Arquivos fixados", str(sum(e["state"] == "pinned" for e in files))),
            ("Subpastas", str(len(children) - len(files))),
        ])
        return fields

    record = engine.file_record(path) or {}
    local = engine.state["local"].get(path, {})
    blob = engine.state["blobs"].get(record.get("blob_id"), {})
    target = engine.sync_dir / path
    present = target.is_file()
    fields.extend([
        ("Disponibilidade", state_label(item["state"])),
        ("Tamanho", size(item["size"])),
        ("Neste computador", "Sim" if present else "Não"),
        ("Formato", Path(path).suffix[1:].upper() or "Sem extensão"),
        ("Fixado para uso offline", "Sim" if local.get("pinned") else "Não"),
    ])
    if record.get("mtime"):
        fields.append(("Modificação registrada", date(record["mtime"])))
    if present:
        try:
            stat = target.stat()
        except OSError:
            pass
        else:
            fields.extend([("Tamanho local", size(stat.st_size)),
                           ("Modificação local", date(stat.st_mtime)),
                           ("Local no computador", str(target))])
    if local.get("last_access"):
        fields.append(("Último acesso pelo cofre", date(local["last_access"])))
    if "cipher_size" in blob:
        fields.append(("Tamanho criptografado", size(blob["cipher_size"])))
    parts = len(blob.get("parts", []))
    if parts:
        storage = ("Arquivo inteiro, sem divisão." if parts == 1 else
                   f"Dividido em {parts} partes. O Cofre reúne todas ao baixar o arquivo.")
        fields.append(("Como está guardado no Telegram", storage))
    if record.get("content_hash"):
        fields.append(("SHA-256 registrado", record["content_hash"]))
    return fields
