"""Janela principal do Cofre de Hades — interface Material Design 3.

Layout melhorado: navegação lateral estendida com rótulos, barra superior com
busca integrada, área principal em **cards em grid** responsivo, painel de
detalhes colapsível à direita e barra de ações contextual inferior.
Cores suaves (off-white claro e cinza-azulado escuro) que não cansam a vista.
"""

from __future__ import annotations

import asyncio
import queue
import threading
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Callable

import tkinter as tk
from tkinter import simpledialog, ttk

from . import __version__, config as cfgmod, viewmodel as vm
from .background import SYNC_INTERVAL_MS, synchronize
from .cli import IncorrectVaultPassword, log, open_engine, open_with_default_app
from .design_system import Dp, M3_TYPE_SCALE, Theme, _alpha_overlay
from .engine import Engine
from .imports import import_files
from .material_app import (
    M3BottomAppBar,
    M3Button,
    M3Card,
    M3Checkbox,
    M3Dialog,
    M3ListItem,
    M3NavigationRail,
    M3Snackbar,
    M3Switch,
    M3TextField,
    M3TopAppBar,
    MaterialApp,
)
from .onboarding import run_access
from .trash import deadline, DAY
from .trash_ui import TrashWindow


class MaterialGui:
    """Interface gráfica Material Design 3 do Cofre de Hades."""

    def __init__(self, root: tk.Tk, args, password: str | None = None,
                 access=None):
        self.root = root
        self.args = args
        self.password = password
        self.access = access
        self.app = MaterialApp(root, theme="claro", scale_factor=1.0)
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

        # Estado da UI
        self.section = tk.StringVar(value="home")
        self.search_var = tk.StringVar()
        self.cache_var = tk.StringVar()
        self.selection_name = tk.StringVar(value="Nenhum item")
        self.detail = tk.StringVar(value="Selecione na lista")
        self.breadcrumb_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Conectando e abrindo o cofre…")
        self.sync_label = tk.StringVar(value="Sincronização automática")
        self.details_visible = tk.BooleanVar(value=True)
        self.update_auto_var = tk.BooleanVar(
            value=cfgmod.load_config().update_check_enabled)

        # Layout de cards em grid
        self.grid_frame: tk.Frame | None = None
        self.card_widgets: list[tk.Frame] = []
        self.grid_columns = 4
        self.cell_size = 200

        self._build_ui()
        self._start_engine()

    # ---------- construção da UI ----------

    def _build_ui(self) -> None:
        root = self.root
        app = self.app
        theme = self.app.theme

        root.title(f"Cofre de Hades — v{__version__}")
        root.minsize(1000, 700)
        root.geometry("1280x800")
        root.configure(background=theme.roles.background)

        # ===== Barra superior =====
        self.top_bar = app.top_app_bar(root, title="Cofre de Hades")
        self.top_bar.pack(fill="x")
        self.top_bar.add_action("Configurações", self._open_settings, icon="⚙")
        self.top_bar.add_action("Tema", self._toggle_theme, icon="🌓")
        self.top_bar.add_action("Atualizar", self._do_refresh, icon="↻")
        self.top_bar.add_action("Sair", self._request_exit, icon="⏻")

        # ===== Área principal: navegação + conteúdo =====
        main = tk.Frame(root, background=theme.roles.background)
        main.pack(fill="both", expand=True)

        # ---- Navegação lateral estendida (Material rail) ----
        self.rail = app.navigation_rail(
            main,
            destinations=[
                {"label": "Meus arquivos", "icon": "📁"},
                {"label": "Fixados", "icon": "📌"},
                {"label": "Neste computador", "icon": "💻"},
                {"label": "Documentos", "icon": "📄"},
                {"label": "Imagens", "icon": "🖼️"},
                {"label": "Áudio e vídeo", "icon": "🎵"},
            ],
            selected_index=0,
            on_select=self._on_nav_select,
            extended=False,
        )
        self.rail.pack(side="left", fill="y")

        # Separador sutil
        sep = tk.Frame(main, background=theme.roles.outline_variant, width=1)
        sep.pack(side="left", fill="y")

        # ---- Conteúdo principal ----
        content = tk.Frame(main, background=theme.roles.background)
        content.pack(side="left", fill="both", expand=True)

        # Barra de busca + cabeçalho da seção
        header_bar = tk.Frame(content, background=theme.roles.background)
        header_bar.pack(fill="x", padx=24, pady=(20, 12))

        self.section_label = tk.Label(
            header_bar, text="Meus arquivos",
            font=M3_TYPE_SCALE.headline_medium,
            background=theme.roles.background,
            foreground=theme.roles.on_background,
            anchor="w",
        )
        self.section_label.pack(side="left")

        search_frame = tk.Frame(header_bar, background=theme.roles.background)
        search_frame.pack(side="right")

        tk.Label(search_frame, text="Buscar", font=M3_TYPE_SCALE.label_medium,
                 background=theme.roles.background,
                 foreground=theme.roles.on_surface_variant).pack(side="left",
                                                                  padx=(0, 8))
        self.search_field = app.text_field(search_frame, label="",
                                           variable=self.search_var,
                                           width=260)
        self.search_field.pack(side="left")
        self.search_field.entry.bind("<KeyRelease>", lambda _e: self._refresh())

        # Área de cards em grid (scrollável)
        self.grid_frame = tk.Frame(content, background=theme.roles.background)
        self.grid_frame.pack(fill="both", expand=True, padx=24, pady=(0, 16))

        self.canvas = tk.Canvas(
            self.grid_frame,
            background=theme.roles.background,
            highlightthickness=0,
            bd=0,
        )
        self.scrollbar = ttk.Scrollbar(
            self.grid_frame, orient="vertical", command=self.canvas.yview,
            style="M3.Vertical.TScrollbar",
        )
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.cards_container = tk.Frame(
            self.canvas, background=theme.roles.background,
        )
        self.canvas_window = self.canvas.create_window(
            (0, 0), window=self.cards_container, anchor="nw"
        )
        self.cards_container.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(
                scrollregion=self.canvas.bbox("all")
            ),
        )
        self.canvas.bind("<Configure>", self._on_canvas_configure)

        # Estado vazio (mostrado quando não há itens)
        self.empty_frame = tk.Frame(
            content, background=theme.roles.background,
        )
        self.empty_label = tk.Label(
            self.empty_frame, text="",
            font=M3_TYPE_SCALE.body_medium,
            background=theme.roles.background,
            foreground=theme.roles.on_surface_variant,
            justify="center",
        )
        self.empty_label.pack(expand=True)

        # Painel de detalhes (lateral direito, colapsível)
        self.inspector = tk.Frame(
            content, background=theme.roles.surface,
            width=360,
            highlightbackground=theme.roles.outline_variant,
            highlightthickness=1,
        )
        self.inspector.pack_propagate(False)

        inspector_header = tk.Frame(
            self.inspector, background=theme.roles.surface_variant,
        )
        inspector_header.pack(fill="x")

        self.inspector_title = tk.Label(
            inspector_header, text="Detalhes",
            font=M3_TYPE_SCALE.title_medium,
            background=theme.roles.surface_variant,
            foreground=theme.roles.on_surface,
            anchor="w",
        )
        self.inspector_title.pack(side="left", padx=16, pady=12)

        self.btn_toggle_details = tk.Button(
            inspector_header, text="◀", font=("Segoe UI Symbol", 12),
            background=theme.roles.surface_variant,
            foreground=theme.roles.on_surface_variant,
            bd=0, relief="flat", cursor="hand2",
            command=self._toggle_details,
        )
        self.btn_toggle_details.pack(side="right", padx=12, pady=8)

        self.info_text = tk.Text(
            self.inspector, wrap="word",
            relief="flat", highlightthickness=0,
            background=theme.roles.surface,
            foreground=theme.roles.on_surface,
            font=M3_TYPE_SCALE.body_medium,
            padx=16, pady=16,
        )
        self.info_text.pack(fill="both", expand=True)
        self.info_text.configure(state="disabled")

        # Barra de ações contextual (inferior, mostra ao selecionar)
        self.actions_frame = tk.Frame(
            content, background=theme.roles.surface,
            highlightbackground=theme.roles.outline_variant,
            highlightthickness=1,
        )
        self.actions_frame.pack_propagate(False)
        self.actions_frame.pack_forget()  # oculto até selecionar algo

        actions_inner = tk.Frame(
            self.actions_frame, background=theme.roles.surface,
        )
        actions_inner.pack(fill="x", padx=16, pady=12)

        self._build_action_buttons(actions_inner)

        # ===== Barra inferior com status =====
        bottom = app.bottom_app_bar(root)
        bottom.pack(side="bottom", fill="x")

        self.sync_btn = bottom.add_action(
            "Sincronizar agora", self._do_refresh, icon="↻"
        )
        tk.Label(bottom.actions, textvariable=self.sync_label,
                 font=M3_TYPE_SCALE.body_small,
                 background=theme.roles.surface,
                 foreground=theme.roles.on_surface_variant).pack(
            side="right", padx=(0, 12)
        )

        # Status na barra inferior (à esquerda)
        status_frame = tk.Frame(root, background=theme.roles.surface_variant,
                                height=34)
        status_frame.pack(side="bottom", fill="x")
        status_frame.pack_propagate(False)
        tk.Label(status_frame, textvariable=self.status_var,
                 font=M3_TYPE_SCALE.body_small,
                 background=theme.roles.surface_variant,
                 foreground=theme.roles.on_surface_variant,
                 anchor="w").pack(side="left", padx=16, pady=7)

        # Atalhos de teclado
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

    def _on_canvas_configure(self, event) -> None:
        """Ajusta a largura do container de cards ao canvas e recalcula colunas."""
        canvas_width = event.width
        # Largura mínima de cada card + espaçamento
        min_card_w = self._scaled(220)
        cols = max(1, canvas_width // min_card_w)
        if cols != self.grid_columns:
            self.grid_columns = cols
            self._refresh(announce=False)
        # Faz o container ocupar a largura do canvas
        self.canvas.itemconfig(self.canvas_window, width=canvas_width)

    def _toggle_details(self) -> None:
        """Colapsa ou expande o painel de detalhes."""
        self.details_visible.set(not self.details_visible.get())
        if self.rows:
            entry = next(iter(self.rows.values()))
            if self.details_visible.get():
                self._render_details(entry)
            else:
                self.inspector.pack_forget()

    # ---------- ações / helpers ----------

    def _scaled(self, value: int) -> int:
        return max(1, int(value * self.app.scale_factor))

    def _build_action_buttons(self, parent: tk.Frame) -> None:
        app = self.app
        theme = self.app.theme

        btns = [
            ("abrir", "↗  Abrir", self._do_open, "filled"),
            ("baixar", "↓  Baixar", self._do_download, "tonal"),
            ("fixar", "📌  Fixar", self._do_pin, "tonal"),
            ("liberar", "☁  Liberar espaço", self._do_release, "outline"),
            ("apagar", "🗑  Lixeira", self._do_delete, "danger"),
            ("duplicar", "📋  Duplicar", self._do_duplicate, "text"),
            ("renomear", "✏  Renomear", self._do_rename, "text"),
            ("propriedades", "ℹ  Propriedades", self._do_properties, "text"),
        ]

        self.action_buttons = {}
        for key, text, cmd, variant in btns:
            btn = app.button(parent, text, command=cmd, variant=variant)
            btn.pack(side="left", padx=4, pady=4)
            self.action_buttons[key] = btn

    # ---------- motor / engine ----------

    def _start_engine(self) -> None:
        from .engine_thread import EngineThread  # import local para evitar ciclo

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

    # ---------- operações ----------

    def _selected(self) -> dict | None:
        if not self.rows:
            self.status_var.set("Escolha um item primeiro.")
            return None
        return next(iter(self.rows.values()))

    def _selected_paths(self) -> list[str]:
        return [v["path"] for v in self.rows.values()]

    def _run_operation(self, tag: str, coro, working: str) -> None:
        if self.busy[0]:
            self.status_var.set("Espere a operação atual terminar.")
            return
        self.busy[0] = True
        self.status_var.set(working)
        self.app.material  # garante estilo
        # submeto corrotina ao loop do engine thread
        self.worker.submit(coro, self.done, tag)

    # ---------- ações ----------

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
            title = "Mover para a lixeira?"
            text = (f"“{self.rows[next(i for i in self.rows if self.rows[i]['path'] == paths[0])]['name']}” "
                    "sairá da pasta em todos os dispositivos.")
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
        # evita colisão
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
        dialog.configure(background=self.app.theme.roles.background)

        form = tk.Frame(dialog, background=self.app.theme.roles.background)
        form.pack(padx=24, pady=24)

        tk.Label(form, text="Novo nome", font=M3_TYPE_SCALE.label_large,
                 background=self.app.theme.roles.background,
                 foreground=self.app.theme.roles.on_surface).pack(anchor="w")
        field = tk.Entry(form, width=38, font=M3_TYPE_SCALE.body_medium,
                         background=self.app.theme.roles.surface,
                         foreground=self.app.theme.roles.on_surface,
                         insertbackground=self.app.theme.primary,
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

        btn_frame = tk.Frame(form, background=self.app.theme.roles.background)
        btn_frame.pack(fill="x")
        tk.Button(btn_frame, text="Cancelar", command=dialog.destroy,
                  font=M3_TYPE_SCALE.label_medium,
                  background=self.app.theme.roles.background,
                  foreground=self.app.theme.roles.on_surface_variant,
                  bd=0, relief="flat", cursor="hand2").pack(side="right", padx=(8, 0))
        tk.Button(btn_frame, text="Renomear", command=accept,
                  font=M3_TYPE_SCALE.label_medium,
                  background=self.app.theme.primary,
                  foreground=self.app.theme.on_primary,
                  bd=0, relief="flat", cursor="hand2").pack(side="right")
        dialog.bind("<Return>", lambda _: accept())
        dialog.bind("<Escape>", lambda _: dialog.destroy())

    def _do_properties(self) -> None:
        entry = self._selected()
        if entry is None:
            return
        lines = ["Propriedades", "", entry["name"].rstrip("/"), ""]
        from .viewmodel import item_details
        for label, value in item_details(self.engine, entry):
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

    def _do_copy(self, event=None) -> None:
        paths = self._selected_paths()
        if not paths:
            self.status_var.set("Escolha um ou mais itens para copiar.")
            return
        self.clipboard["paths"] = paths
        self.clipboard["cut"] = False
        self.status_var.set(f"{len(paths)} item(ns) copiado(s). Cole com Ctrl+V.")

    def _do_cut(self, event=None) -> None:
        paths = self._selected_paths()
        if not paths:
            self.status_var.set("Escolha um ou mais itens para recortar.")
            return
        self.clipboard["paths"] = paths
        self.clipboard["cut"] = True
        self.status_var.set(f"{len(paths)} item(ns) recortado(s). Cole com Ctrl+V.")

    def _do_paste(self, event=None) -> None:
        if not self.clipboard["paths"]:
            self.status_var.set("Nada para colar. Copie (Ctrl+C) ou recorte (Ctrl+X) primeiro.")
            return
        if self.busy[0]:
            return

        async def paste_all():
            moved = copied = 0
            for source in self.clipboard["paths"]:
                parent = source.rpartition("/")[0]
                name = source.rsplit("/", 1)[-1]
                dest = f"{parent}/{name} (movido)" if self.clipboard["cut"] else f"{parent}/{name} (cópia)"
                i = 2
                while self.engine.file_record(dest) or self.engine.is_dir(dest):
                    if self.clipboard["cut"]:
                        dest = f"{parent}/{name} (movido {i})"
                    else:
                        dest = f"{parent}/{name} (cópia {i})"
                    i += 1
                if self.clipboard["cut"]:
                    await self.engine.rename_path(source, dest)
                    moved += 1
                else:
                    await self.engine.copy_path(source, dest)
                    copied += 1
            if self.clipboard["cut"]:
                self.clipboard["paths"] = []
                self.clipboard["cut"] = False
            return moved, copied

        self._run_operation("colar", paste_all(), "Colando…")

    def _do_add_file(self) -> None:
        chosen = filedialog.askopenfilenames(
            title="Escolha arquivos para guardar no cofre", parent=self.root)
        if chosen:
            self._run_operation("adicionar",
                                import_files(self.engine, [Path(p) for p in chosen], self.folder[0]),
                                "Importando arquivos…")

    def _do_new_folder(self) -> None:
        name = tk.simpledialog.askstring(
            "Nova pasta", "Nome da nova pasta:", parent=self.root)
        if not name or not name.strip():
            return
        rel = f"{self.folder[0]}/{name.strip()}" if self.folder[0] else name.strip()
        self._run_operation("nova_pasta", self.engine.mkdir(rel), "Criando pasta…")

    def _open_settings(self) -> None:
        # Abre a janela de configurações/lixeira existente
        recycle = TrashWindow(self.root, self.engine,
                              self._run_operation, self.busy,
                              update_check_cmd=self._check_update,
                              update_auto_var=self.update_auto_var,
                              toggle_update_auto=self._toggle_update_auto)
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

        # Limpa cards antigos
        for card in self.card_widgets:
            card.destroy()
        self.card_widgets.clear()
        self.rows.clear()

        # Atualiza rótulo da seção
        section_titles = {
            "home": "Meus arquivos",
            "pinned": "Fixados",
            "cached": "Neste computador",
            "docs": "Documentos",
            "images": "Imagens",
            "media": "Áudio e vídeo",
        }
        self.section_label.text = section_titles.get(key, "Meus arquivos")
        self.section_label.configure(text=self.section_label.text)

        # Estado vazio
        if not visible:
            self.canvas.pack_forget()
            self.scrollbar.pack_forget()
            self.empty_frame.pack(fill="both", expand=True, padx=24, pady=40)
            self.empty_label.configure(text=vm.empty_state_text(
                self.folder[0] if key == "home" else "", query))
            self.actions_frame.pack_forget()
            self.inspector.pack_forget()
            self.selection_name.set("Nenhum item")
            self.detail.set("Selecione na lista")
            for btn in self.action_buttons.values():
                btn.configure(state="disabled")
            if announce:
                self.status_var.set(vm.search_result_text(
                    query, len(visible), self.folder[0]))
            return

        # Mostra grid de cards
        self.empty_frame.pack_forget()
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        # Cria um card por item
        theme = self.app.theme
        for entry in visible:
            card = self._build_card(entry)
            self.card_widgets.append(card)

        # Layout em grid responsivo
        self._relayout_grid()

        if announce:
            self.status_var.set(vm.search_result_text(
                query, len(visible), self.folder[0]))

    def _build_card(self, entry: dict) -> tk.Frame:
        """Cria um card Material para um arquivo/pasta."""
        theme = self.app.theme
        row = vm.entry_row(entry)
        is_dir = entry["is_dir"]
        name = entry["name"]

        card = tk.Frame(
            self.cards_container,
            background=theme.roles.surface,
            highlightbackground=theme.roles.outline_variant,
            highlightthickness=1,
            bd=0,
            relief="flat",
            cursor="hand2",
            width=self._scaled(200),
            height=self._scaled(240),
        )
        card.pack_propagate(False)

        # Ícone tipo arquivo
        icon_label = tk.Label(
            card, text="📁" if is_dir else "📄",
            font=("Segoe UI Symbol", self._scaled(32)),
            background=theme.roles.surface,
            foreground=theme.primary,
        )
        icon_label.pack(pady=(self._scaled(14), self._scaled(8)))

        # Nome do arquivo (truncado)
        display_name = name
        if len(display_name) > 22:
            display_name = display_name[:19] + "…"
        name_label = tk.Label(
            card, text=display_name,
            font=M3_TYPE_SCALE.title_medium,
            background=theme.roles.surface,
            foreground=theme.roles.on_surface,
            wraplength=self._scaled(170),
            justify="center",
        )
        name_label.pack(pady=(0, self._scaled(6)))

        # Estado (ex: "Só na nuvem")
        state_label = tk.Label(
            card, text=row["state_label"],
            font=M3_TYPE_SCALE.body_small,
            background=theme.roles.surface,
            foreground=theme.roles.on_surface_variant,
        )
        state_label.pack()

        # Tamanho / detalhe
        detail_label = tk.Label(
            card, text=row["detail"],
            font=M3_TYPE_SCALE.label_small,
            background=theme.roles.surface,
            foreground=theme.roles.on_surface_variant,
        )
        detail_label.pack(pady=(self._scaled(4), self._scaled(12)))

        # Estado visual do card (selecionado / hover)
        card.selected = False

        def _set_selected(selected: bool) -> None:
            card.selected = selected
            if selected:
                card.configure(
                    highlightbackground=theme.primary,
                    highlightthickness=2,
                    background=theme.primary_container,
                )
                for w in card.winfo_children():
                    if isinstance(w, tk.Label):
                        w.configure(background=theme.primary_container)
            else:
                card.configure(
                    highlightbackground=theme.roles.outline_variant,
                    highlightthickness=1,
                    background=theme.roles.surface,
                )
                for w in card.winfo_children():
                    if isinstance(w, tk.Label):
                        w.configure(background=theme.roles.surface)

        def _on_click(_e) -> None:
            # Desseleciona todos
            for c in self.card_widgets:
                _set_selected_card(c, False)
            _set_selected(True)
            self.rows.clear()
            self.rows[id(card)] = {**entry, **row}
            self._update_selection_from_card(entry)

        def _on_double(_e) -> None:
            self._do_open()

        card.bind("<Button-1>", _on_click)
        card.bind("<Double-1>", _on_double)
        for w in (icon_label, name_label, state_label, detail_label):
            w.bind("<Button-1>", _on_click)
            w.bind("<Double-1>", _on_double)

        # Armazena referência para selecionar programaticamente
        card._set_selected = _set_selected
        self.rows[id(card)] = {**entry, **row}

        return card

    def _relayout_grid(self) -> None:
        """Posiciona os cards em grid responsivo dentro do container."""
        if not self.card_widgets:
            return
        theme = self.app.theme
        container_w = self.cards_container.winfo_width()
        if container_w <= 1:
            container_w = 900  # fallback até ser renderizado
        card_w = self._scaled(200)
        gap = self._scaled(16)
        cols = max(1, (container_w + gap) // (card_w + gap))

        for i, card in enumerate(self.card_widgets):
            r, c = divmod(i, cols)
            x = c * (card_w + gap) + gap // 2
            y = r * (self._scaled(250) + gap) + gap // 2
            card.place(x=x, y=y, width=card_w, height=self._scaled(240))

        # Atualiza scroll region
        rows_needed = (len(self.card_widgets) + cols - 1) // cols
        total_h = rows_needed * (self._scaled(250) + gap) + gap
        self.cards_container.configure(
            width=container_w, height=total_h
        )
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _set_selected_card(self, card: tk.Frame, selected: bool) -> None:
        fn = getattr(card, "_set_selected", None)
        if fn:
            fn(selected)

    def _update_selection_from_card(self, entry: dict) -> None:
        """Atualiza painel de detalhes e ações a partir de um card selecionado."""
        theme = self.app.theme
        count = 1
        self.selection_name.set(entry["name"])
        state = entry["state"]
        self.detail.set(vm.state_label(state))

        # Atualiza botões de ação
        enabled = {"abrir", "fixar", "apagar", "duplicar", "renomear",
                   "propriedades"}
        if state == "cloud":
            enabled.add("baixar")
        if state in ("cached", "dir"):
            enabled.add("liberar")
        for key, btn in self.action_buttons.items():
            btn.configure(state="normal" if key in enabled else "disabled")

        # Mostra barra de ações
        self.actions_frame.pack(fill="x", padx=24, pady=(0, 16))

        # Painel de detalhes
        if self.details_visible.get():
            self.inspector.pack(side="right", fill="y", padx=(12, 0),
                                pady=(0, 16), before=self.actions_frame)
            self._render_details(entry)
        else:
            self.inspector.pack_forget()

    def _render_details(self, entry: dict) -> None:
        if not self.details_visible.get():
            self.inspector.pack_forget()
            return
        if not self.inspector.winfo_manager():
            self.inspector.pack(side="right", fill="y", padx=(12, 0),
                                pady=(0, 16), before=self.actions_frame)
        self.info_text.configure(state="normal")
        self.info_text.delete("1.0", "end")
        self.info_text.insert("end", entry["name"].rstrip("/") + "\n", "name")
        from .viewmodel import item_details
        for label, value in item_details(self.engine, entry):
            self.info_text.insert("end", label + "\n", "key")
            self.info_text.insert("end", value + "\n", "value")
        self.info_text.configure(state="disabled")
        self.info_text.yview_moveto(0)

    def _clear_selection(self) -> None:
        for c in self.card_widgets:
            self._set_selected_card(c, False)
        self.rows.clear()
        self.selection_name.set("Nenhum item")
        self.detail.set("Selecione na lista")
        self.actions_frame.pack_forget()
        self.inspector.pack_forget()
        for btn in self.action_buttons.values():
            btn.configure(state="disabled")

    # ---------- teclado / util ----------

    def _select_all(self, event=None) -> None:
        # Seleciona o primeiro card (navegação simples por card)
        if self.card_widgets:
            first = self.card_widgets[0]
            for c in self.card_widgets:
                self._set_selected_card(c, False)
            self._set_selected_card(first, True)
            entry = self.rows.get(id(first))
            if entry:
                self._update_selection_from_card(entry)
        return "break"

    def _focus_search(self) -> None:
        self.search_field.entry.focus_set()
        return "break"

    def _on_nav_select(self, index: int) -> None:
        keys = ["home", "pinned", "cached", "docs", "images", "media"]
        if index < len(keys):
            self.section.set(keys[index])
            self.folder[0] = ""
            self.search_var.set("")
            self._refresh()

    def _show_shortcuts(self) -> None:
        text = "\n".join(f"{k} — {d}" for k, _, d in vm.SHORTCUTS)
        M3Dialog(self.root, title="Atalhos de teclado", message=text)

    def _show_snackbar(self, message: str) -> None:
        M3Snackbar(self.root, message=message)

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
