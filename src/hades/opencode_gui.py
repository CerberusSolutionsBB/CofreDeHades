"""Janela principal do Cofre de Hades — interface OpenCode desktop (v1.0.0).

Layout baseado no menu do OpenCode:
- Sidebar esquerda com lista de itens (ícone + título + metadados à direita)
- Item selecionado com destaque sutil
- Barra superior com busca central
- Fundo preto puro, cores monocromáticas
- Espaçamento consistente, tipografia técnica

Toda a lógica de negócio (sincronização, upload, download, lixeira, etc.)
permanece integrada com o engine existente.
"""

from __future__ import annotations

import asyncio
import queue
import threading
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog
from typing import Callable

import tkinter as tk
from tkinter import ttk

from . import __version__, config as cfgmod, viewmodel as vm
from .background import SYNC_INTERVAL_MS, synchronize
from .cli import IncorrectVaultPassword, log, open_engine, open_with_default_app
from .engine import Engine
from .filegrid import auto_scroll
from .imports import import_files
from .material_app import M3Snackbar, M3Dialog
from .opencode_layout import OpenCodeLayout
from .onboarding import run_access
from .trash import deadline, DAY
from .trash_ui import TrashWindow


class OpenCodeGui:
    """Interface gráfica OpenCode desktop do Cofre de Hades."""

    def __init__(self, root: tk.Tk, args, password: str | None = None,
                 access=None):
        self.root = root
        self.args = args
        self.password = password
        self.access = access
        self.app_layout = OpenCodeLayout(root, self, theme_name="escuro")
        self.engine: Engine | None = None
        self.cfg = None
        self.sync_dir: Path | None = None
        self.worker_thread = None
        self.done: queue.Queue = queue.Queue()
        self.busy = [False]
        self.folder = [""]
        self.rows: dict[str, dict] = {}
        self.clipboard = {"paths": [], "cut": False}
        self.exit_pending = threading.Event()
        self.closing = False

        # Estado da UI (referências ao layout)
        self.section = self.app_layout.section
        self.search_var = self.app_layout.search_var
        self.cache_var = self.app_layout.cache_var
        self.selection_name = self.app_layout.selection_name
        self.detail = self.app_layout.detail
        self.breadcrumb_var = self.app_layout.breadcrumb_var
        self.status_var = self.app_layout.status_var
        self.sync_label = self.app_layout.sync_label
        self.details_visible = self.app_layout.details_visible
        self.update_auto_var = self.app_layout.update_auto_var

        self.tree = self.app_layout.tree
        self.search_entry = self.app_layout.search_entry
        self.inspector = self.app_layout.inspector
        self.info_text = self.app_layout.info_text
        self.actions_frame = self.app_layout.actions_frame

        self._build_actions()
        self._bind_keys()
        self._start_engine()

    # ---------- ações ----------

    def _build_actions(self) -> None:
        app = self.app_layout
        app.clear_actions()

        # Botões que aparecem quando há seleção
        self.action_buttons = {}
        for key, text, cmd, variant in [
            ("abrir", "↗  Abrir", self._do_open, "secondary"),
            ("baixar", "↓  Baixar", self._do_download, "secondary"),
            ("fixar", "📌  Fixar", self._do_pin, "secondary"),
            ("liberar", "☁  Liberar espaço", self._do_release, "secondary"),
            ("apagar", "🗑  Lixeira", self._do_delete, "secondary"),
            ("duplicar", "📋  Duplicar", self._do_duplicate, "secondary"),
            ("renomear", "✏  Renomear", self._do_rename, "secondary"),
            ("propriedades", "ℹ  Propriedades", self._do_properties, "secondary"),
        ]:
            btn = app.add_action_button(text, cmd, variant)
            self.action_buttons[key] = btn

        app.actions_frame.pack_forget()

    def toggle_sidebar(self) -> None:
        app = self.app_layout
        if app.sidebar.winfo_manager():
            app.sidebar.pack_forget()
        else:
            app.sidebar.pack(side="left", fill="y", before=app.content)

    def open_settings(self) -> None:
        recycle = TrashWindow(
            self.root, self.engine, self._run_operation, self.busy,
            update_check_cmd=self._check_update,
            update_auto_var=self.update_auto_var,
            toggle_update_auto=self._toggle_update_auto,
        )
        recycle.open(settings=True)

    def _check_update(self) -> None:
        from .updater import check_for_update
        try:
            info = check_for_update()
            if info and info.available:
                M3Dialog(self.root, title="Atualização disponível",
                         message=f"Nova versão v{info.latest} disponível.\nVocê está na v{__version__}.")
            else:
                M3Dialog(self.root, title="Atualizações",
                         message="Você já está na versão mais recente.")
        except Exception as exc:  # noqa: BLE001
            M3Dialog(self.root, title="Atualizações",
                     message=f"Não foi possível verificar: {exc}")

    def _toggle_update_auto(self) -> None:
        cfg = cfgmod.load_config()
        cfg.update_check_enabled = bool(self.update_auto_var.get())
        cfgmod.save_config(cfg)

    def _start_engine(self) -> None:
        from .engine_thread import EngineThread
        self.worker = EngineThread(
            self.args, password=self.password, access=self.access
        )
        self.worker.start()
        self.root.after(100, self._poll_engine_ready)

    def _poll_engine_ready(self) -> None:
        if self.closing:
            return
        if self.worker.ready():
            if self.worker.error:
                self.status_var.set(f"Erro: {self.worker.error}")
                messagebox.showerror("Erro ao abrir o cofre", str(self.worker.error),
                                     parent=self.root)
                return
            self.engine = self.worker.engine
            self.cfg = self.worker.cfg
            self.sync_dir = self.worker.sync_dir
            self.status_var.set("Cofre aberto.")
            self._refresh(announce=False)
            self.root.after(120, self._poll_done)
            self.root.after(SYNC_INTERVAL_MS, self._periodic_sync)
        else:
            self.root.after(100, self._poll_engine_ready)

    # ---------- seleção ----------

    def _selected(self) -> dict | None:
        selection = self.tree.selection()
        if not selection:
            self.status_var.set("Escolha um item da lista primeiro.")
            return None
        return self.rows.get(selection[0])

    def _selected_paths(self) -> list[str]:
        return [self.rows[iid]["path"] for iid in self.tree.selection()
                if iid in self.rows]

    def _run_operation(self, tag: str, coro, working: str) -> None:
        if self.busy[0]:
            self.status_var.set("Espere a operação atual terminar.")
            return
        self.busy[0] = True
        self.status_var.set(working)
        self.app_layout  # garante estilo
        self.worker.submit(coro, self.done, tag)

    # ---------- operações de arquivo ----------

    def _do_open(self) -> None:
        entry = self._selected()
        if entry is None:
            return
        if entry["is_dir"]:
            self.section.set("home")
            self.folder[0] = entry["path"]
            self.search_var.set("")
            self._refresh()
            return
        self._run_operation("abrir",
                            self.engine.materialize(entry["path"]),
                            f"Abrindo “{entry['name']}”…")

    def _do_download(self) -> None:
        entry = self._selected()
        if entry is None or entry["is_dir"]:
            return
        self._run_operation("baixar",
                            self.engine.materialize(entry["path"]),
                            f"Baixando “{entry['name']}”…")

    def _do_pin(self) -> None:
        entry = self._selected()
        if entry is None:
            return
        pinned = entry["state"] == "pinned"
        if pinned:
            self.engine.unpin(entry["path"])
        else:
            self._run_operation("fixar", self.engine.pin(entry["path"]),
                                f"Fixando “{entry['name']}”…")
        self._refresh()

    def _do_release(self) -> None:
        entry = self._selected()
        if entry is None:
            return
        self.engine.evict(entry["path"])
        self._refresh()

    def _do_delete(self, event=None) -> None:
        paths = self._selected_paths()
        if not paths:
            self.status_var.set("Escolha um ou mais itens para mover para a lixeira.")
            return
        if len(paths) == 1:
            entry = self.rows[next(i for i in self.rows if self.rows[i]["path"] == paths[0])]
            title = "Mover para a lixeira?"
            text = (f"“{entry['name']}” sairá da pasta em todos os dispositivos.")
        else:
            title = f"Mover {len(paths)} itens para a lixeira?"
            text = ("Os itens selecionados e seu conteúdo sairão da pasta em todos os dispositivos. "
                    "Você poderá restaurá-los da lixeira dentro do prazo.")

        if not messagebox.askyesno(title, text, icon="warning", parent=self.root):
            self.status_var.set("Nada foi apagado.")
            return

        async def delete_all():
            for path in paths:
                await self.engine.delete_path(path)

        self._run_operation("apagar", delete_all(),
                            f"Movendo {len(paths)} item(ns) para a lixeira…")

    def _do_duplicate(self) -> None:
        entry = self._selected()
        if entry is None:
            return
        source = entry["path"]
        parent = source.rpartition("/")[0]
        dest = f"{parent}/{entry['name']} (cópia)"
        i = 2
        while self.engine.file_record(dest) or self.engine.is_dir(dest):
            dest = f"{parent}/{entry['name']} (cópia {i})"
            i += 1
        self._run_operation("duplicar", self.engine.copy_path(source, dest),
                            "Duplicando…")

    def _do_rename(self) -> None:
        entry = self._selected()
        if entry is None:
            return
        dialog = tk.Toplevel(self.root)
        dialog.title("Renomear")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.configure(background=self.app_layout.p["bg_base"])

        form = tk.Frame(dialog, background=self.app_layout.p["bg_base"])
        form.pack(padx=24, pady=24)

        tk.Label(form, text="Novo nome", font=("Segoe UI", 9),
                 background=self.app_layout.p["bg_base"],
                 foreground=self.app_layout.p["text_100"]).pack(anchor="w")
        field = tk.Entry(form, width=38, font=("Segoe UI", 9),
                         background=self.app_layout.p["bg_surface"],
                         foreground=self.app_layout.p["text_100"],
                         insertbackground=self.app_layout.p["accent"],
                         relief="solid", bd=1)
        field.insert(0, entry["name"].rstrip("/"))
        field.pack(fill="x", pady=(8, 16))
        field.focus_set()
        field.select_range(0, tk.END)

        def accept():
            new = field.get().strip()
            if not new:
                return
            dialog.destroy()
            self._run_operation("rename",
                                self.engine.rename_item(entry["path"], new),
                                "Renomeando…")

        btn_frame = tk.Frame(form, background=self.app_layout.p["bg_base"])
        btn_frame.pack(fill="x")
        tk.Button(btn_frame, text="Cancelar", command=dialog.destroy,
                  font=("Segoe UI", 9),
                  background=self.app_layout.p["bg_base"],
                  foreground=self.app_layout.p["text_72"],
                  bd=0, relief="flat", cursor="hand2").pack(side="right", padx=(8, 0))
        tk.Button(btn_frame, text="Renomear", command=accept,
                  font=("Segoe UI", 9, "bold"),
                  background=self.app_layout.p["accent"],
                  foreground=self.app_layout.p["bg_base"],
                  bd=0, relief="flat", cursor="hand2").pack(side="right")
        dialog.bind("<Return>", lambda _: accept())
        dialog.bind("<Escape>", lambda _: dialog.destroy())

    def _do_properties(self) -> None:
        entry = self._selected()
        if entry is None:
            return
        lines = ["Propriedades", "", entry["name"].rstrip("/"), ""]
        for label, value in vm.item_details(self.engine, entry):
            lines.append(f"{label}: {value}")
        M3Dialog(self.root, title="Propriedades", message="\n".join(lines))

    def _do_refresh(self) -> None:
        self._run_operation("atualizar", synchronize(self.worker), "Atualizando…")

    def _do_back(self) -> None:
        if self.search_var.get().strip():
            self.search_var.set("")
            self._refresh()
        elif self.folder[0]:
            self.folder[0] = self.folder[0].rsplit("/", 1)[0] \
                if "/" in self.folder[0] else ""
            self.search_var.set("")
            self._refresh()

    def _do_add_file(self) -> None:
        chosen = filedialog.askopenfilenames(
            title="Escolha arquivos para guardar no cofre", parent=self.root)
        if chosen:
            self._run_operation("adicionar",
                                import_files(self.engine, [Path(p) for p in chosen], self.folder[0]),
                                "Importando arquivos…")

    def _do_new_folder(self) -> None:
        name = simpledialog.askstring(
            "Nova pasta", "Nome da nova pasta:", parent=self.root)
        if not name or not name.strip():
            return
        rel = f"{self.folder[0]}/{name.strip()}" if self.folder[0] else name.strip()
        self._run_operation("nova_pasta", self.engine.mkdir(rel), "Criando pasta…")

    def _request_exit(self) -> None:
        if self.busy[0]:
            self.exit_pending.set()
            self.status_var.set("Encerrando após a operação…")
            return
        self._shutdown()

    def _shutdown(self) -> None:
        if self.closing:
            return
        self.closing = True
        self.worker.close()
        self.root.destroy()

    # ---------- renderização / seleção ----------

    def _refresh(self, announce: bool = True) -> None:
        if not self.engine:
            return
        app = self.app_layout
        query = self.search_var.get().strip()
        key = self.section.get()
        locations = bool(query or key != "home")
        entries = (self.engine.list_entries(recursive=True) if locations
                   else self.engine.list_entries(self.folder[0]))

        if not query and key != "home":
            entries = [e for e in entries if not e["is_dir"] and (
                e["state"] == key or
                (key == "cached" and e["state"] != "cloud") or
                vm.file_group(e["name"]) == key
            )]

        visible = vm.filter_entries(entries, query)

        self.tree.delete(*self.tree.get_children())
        self.rows.clear()
        for entry in visible:
            row = vm.entry_row(entry)
            label = ("📁  " if entry["is_dir"] else "📄  ") + entry["name"]
            if locations:
                parent = entry["path"].rpartition("/")[0] or "Meus arquivos"
                label += f"    ·    {parent}"
            iid = self.tree.insert("", "end", values=(
                label, row["state_label"], row["detail"]),
                tags=("alternate",) if len(self.rows) % 2 else ())
            self.rows[iid] = {**entry, **row}

        if visible:
            first = self.tree.get_children()[0]
            self.tree.selection_set(first)
            self.tree.focus(first)
            self.tree.see(first)

        self.breadcrumb_var.set("Resultados" if query else
                                self.folder[0].replace("/", "  ›  ") or "Meus arquivos")
        self._update_selection()
        if announce:
            self.status_var.set(vm.breadcrumb(self.folder[0]))

    def _update_selection(self) -> None:
        app = self.app_layout
        selection = self.tree.selection()
        count = len(selection)
        if count == 0:
            app.selection_name.set("Nenhum item")
            app.detail.set("Selecione na lista")
            app.actions_frame.pack_forget()
            for btn in self.action_buttons.values():
                btn.configure(state="disabled")
            app.hide_inspector()
            return

        entry = self.rows.get(selection[0]) if count == 1 else None
        app.actions_frame.pack(fill="x")

        if count > 1:
            app.selection_name.set(f"{count} itens selecionados")
            app.detail.set("Copiar (Ctrl+C) ou Recortar (Ctrl+X) e Colar (Ctrl+V).")
            for key, btn in self.action_buttons.items():
                btn.configure(state="normal" if key in ("duplicar", "apagar") else "disabled")
            app.hide_inspector()
        else:
            state = entry["state"] if entry else ""
            name = entry["name"] if entry else "Nenhum item"
            app.selection_name.set(name if len(name) <= 32 else name[:19] + "…" + name[-12:])
            app.detail.set(entry["state_label"] if entry else "Selecione na lista")

            enabled = {"abrir", "fixar", "apagar", "duplicar", "renomear", "propriedades"}
            if state == "cloud":
                enabled.add("baixar")
            if state in ("cached", "dir"):
                enabled.add("liberar")
            for key, btn in self.action_buttons.items():
                btn.configure(state="normal" if key in enabled else "disabled")

            # detalhes
            self._render_details(entry)

    def _render_details(self, entry: dict) -> None:
        app = self.app_layout
        if not app.details_visible.get():
            app.hide_inspector()
            return
        app.show_inspector(True)
        app.info_text.configure(state="normal")
        app.info_text.delete("1.0", "end")
        app.info_text.insert("end", entry["name"].rstrip("/") + "\n", "name")
        for label, value in vm.item_details(self.engine, entry):
            app.info_text.insert("end", label + "\n", "key")
            app.info_text.insert("end", value + "\n", "value")
        app.info_text.configure(state="disabled")
        app.info_text.yview_moveto(0)

    # ---------- teclado ----------

    def _bind_keys(self) -> None:
        root = self.root
        root.bind("<Control-f>", lambda _e: self._focus_search())
        root.bind("<Control-a>", self._select_all)
        root.bind("<Control-c>", self._do_copy)
        root.bind("<Control-x>", self._do_cut)
        root.bind("<Control-v>", self._do_paste)
        root.bind("<Delete>", self._do_delete)
        root.bind("<F2>", lambda _e: self._do_rename())
        root.bind("<F5>", lambda _e: self._do_refresh())
        root.bind("<Control-r>", lambda _e: self._do_refresh())
        root.bind("<Control-d>", lambda _e: self._do_download())
        root.bind("<Control-p>", lambda _e: self._do_pin())
        root.bind("<Control-e>", lambda _e: self._do_release())
        root.bind("<BackSpace>", lambda _e: self._do_back())
        root.bind("<F1>", lambda _e: self._show_shortcuts())

    def _select_all(self, event=None) -> None:
        self.tree.selection_set(*self.tree.get_children())
        self._update_selection()
        return "break"

    def _focus_search(self) -> None:
        self.search_entry.focus_set()
        return "break"

    def _show_shortcuts(self) -> None:
        text = "\n".join(f"{k} — {d}" for k, _, d in vm.SHORTCUTS)
        M3Dialog(self.root, title="Atalhos de teclado", message=text)

    # ---------- copiar / recortar / colar ----------

    def _do_copy(self, event=None) -> None:
        paths = self._selected_paths()
        if not paths:
            self.status_var.set("Escolha um ou mais itens para copiar.")
            return
        self.app_layout.clipboard = {"paths": paths, "cut": False}
        self.status_var.set(f"{len(paths)} item(ns) copiado(s). Cole com Ctrl+V.")

    def _do_cut(self, event=None) -> None:
        paths = self._selected_paths()
        if not paths:
            self.status_var.set("Escolha um ou mais itens para recortar.")
            return
        self.app_layout.clipboard = {"paths": paths, "cut": True}
        self.status_var.set(f"{len(paths)} item(ns) recortado(s). Cole com Ctrl+V.")

    def _do_paste(self, event=None) -> None:
        if not self.app_layout.clipboard["paths"]:
            self.status_var.set("Nada para colar. Copie (Ctrl+C) ou recorte (Ctrl+X) primeiro.")
            return
        if self.busy[0]:
            return

        async def paste_all():
            moved = copied = 0
            for source in self.app_layout.clipboard["paths"]:
                parent = source.rpartition("/")[0]
                name = source.rsplit("/", 1)[-1]
                dest = f"{parent}/{name} (movido)" if self.app_layout.clipboard["cut"] else f"{parent}/{name} (cópia)"
                i = 2
                while self.engine.file_record(dest) or self.engine.is_dir(dest):
                    if self.app_layout.clipboard["cut"]:
                        dest = f"{parent}/{name} (movido {i})"
                    else:
                        dest = f"{parent}/{name} (cópia {i})"
                    i += 1
                if self.app_layout.clipboard["cut"]:
                    await self.engine.rename_path(source, dest)
                    moved += 1
                else:
                    await self.engine.copy_path(source, dest)
                    copied += 1
            if self.app_layout.clipboard["cut"]:
                self.app_layout.clipboard["paths"] = []
                self.app_layout.clipboard["cut"] = False
            return moved, copied

        self._run_operation("colar", paste_all(), "Colando…")

    # ---------- polling / sincronia ----------

    def _poll_done(self) -> None:
        try:
            while True:
                tag, ok, result = self.done.get_nowait()
                self.busy[0] = False
                if not ok:
                    self.status_var.set(f"Não deu certo: {result}")
                    messagebox.showerror("Não deu certo", str(result), parent=self.root)
                else:
                    messages = {
                        "atualizar": "Lista atualizada.",
                        "baixar": "Arquivo baixado para este computador.",
                        "abrir": "Arquivo aberto.",
                        "fixar": "Pronto: fixado neste computador.",
                        "desafixar": "Pronto: desafixado.",
                        "liberar": "Espaço liberado.",
                        "apagar": "Movido para a lixeira.",
                        "adicionar": "Arquivo guardado no cofre.",
                        "mover": "Arquivo movido.",
                        "rename": f"Renomeado para {result}" if tag == "rename" else "",
                        "nova_pasta": "Pasta criada.",
                        "colar": "Colado.",
                        "duplicar": "Item duplicado.",
                    }
                    self.status_var.set(messages.get(tag, "Pronto."))
                    if tag == "abrir" and isinstance(result, Path):
                        open_with_default_app(result)
                    if tag == "rename":
                        self._refresh(announce=False, select_path=result)
                    else:
                        self._refresh(announce=False)
                if self.exit_pending.is_set() and ok:
                    self._shutdown()
                    return
        except queue.Empty:
            pass
        self.root.after(120, self._poll_done)

    def _periodic_sync(self) -> None:
        if self.closing or self.exit_pending.is_set():
            return
        if not self.busy[0]:
            self._run_operation("auto", synchronize(self.worker), "Sincronizando…")
        self.root.after(SYNC_INTERVAL_MS, self._periodic_sync)
