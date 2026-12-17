"""Layout do Cofre de Hades no estilo OpenCode desktop.

Sidebar esquerda com lista de itens (ícone + título + metadados à direita),
item selecionado com destaque sutil, barra superior com busca central,
fundo preto puro, cores monocromáticas, espaçamento consistente.

Toda a lógica de negócio permanece no gui.py — este módulo apenas
reorganiza a camada visual.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from .opencode_theme import get_palette, ui_font, mono_font, FONT_SIZE_NORMAL


class OpenCodeLayout:
    """Constrói a janela principal no estilo OpenCode.

    Parâmetros:
        root: janela Tk principal
        app: instância da aplicação (para acessar métodos de ação)
        theme_name: "claro" ou "escuro"
    """

    def __init__(self, root: tk.Tk, app, theme_name: str = "escuro"):
        self.root = root
        self.app = app
        self.theme_name = theme_name
        self.p = get_palette(theme_name)

        self.root.configure(background=self.p["bg_base"])

        # ---------- variáveis de estado ----------
        self.section = tk.StringVar(value="home")
        self.search_var = tk.StringVar()
        self.cache_var = tk.StringVar()
        self.selection_name = tk.StringVar(value="Nenhum item")
        self.detail = tk.StringVar(value="Selecione na lista")
        self.breadcrumb_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Conectando e abrindo o cofre…")
        self.sync_label = tk.StringVar(value="Sincronização automática")
        self.details_visible = tk.BooleanVar(value=True)
        self.update_auto_var = tk.BooleanVar()

        # Referências a widgets (preenchidas em build)
        self.nav_items: list[tk.Frame] = []
        self.tree: ttk.Treeview | None = None
        self.search_entry: tk.Entry | None = None
        self.sidebar: tk.Frame | None = None
        self.content: tk.Frame | None = None
        self.inspector: tk.Frame | None = None
        self.actions_frame: tk.Frame | None = None
        self.empty_label: tk.Label | None = None

        self.build()

    # ---------- construção da UI ----------

    def build(self) -> None:
        root = self.root
        p = self.p

        root.minsize(900, 600)
        root.geometry("1152x768")

        # ---------- barra superior ----------
        navbar = tk.Frame(root, background=p["bg_base"], height=56)
        navbar.pack(side="top", fill="x")
        navbar.pack_propagate(False)

        # Botão menu / sidebar
        menu_btn = tk.Button(
            navbar, text="☰", bg=p["bg_base"], fg=p["text_100"],
            activebackground=p["bg_panel"], activeforeground=p["text_100"],
            bd=0, relief="flat", font=ui_font(14, bold=True),
            cursor="hand2", command=self.app.toggle_sidebar if hasattr(self.app, "toggle_sidebar") else lambda: None,
        )
        menu_btn.pack(side="left", padx=(16, 8), pady=12)

        # Marca
        brand = tk.Frame(navbar, background=p["bg_base"])
        brand.pack(side="left", padx=(0, 24))
        tk.Label(brand, text="H", font=mono_font(18, bold=True),
                 background=p["bg_base"], foreground=p["text_100"]).pack(side="left")
        tk.Label(brand, text="Cofre de Hades", font=ui_font(13, bold=True),
                 background=p["bg_base"], foreground=p["text_100"]).pack(side="left", padx=(8, 0))

        # Busca central (estilo OpenCode)
        search_frame = tk.Frame(navbar, background=p["bg_panel"])
        search_frame.pack(side="left", fill="x", expand=True, padx=(24, 0))
        search_inner = tk.Frame(search_frame, background=p["bg_panel"])
        search_inner.pack(fill="x", padx=10, pady=8)
        tk.Label(search_inner, text="🔍", background=p["bg_panel"],
                 foreground=p["text_72"], font=ui_font(11)).pack(side="left")
        self.search_entry = tk.Entry(
            search_inner, textvariable=self.search_var,
            background=p["bg_panel"], foreground=p["text_100"],
            insertbackground=p["accent"], bd=0, relief="flat",
            font=ui_font(11),
        )
        self.search_entry.pack(side="left", fill="x", expand=True, padx=(8, 0))

        # Ações à direita
        actions = tk.Frame(navbar, background=p["bg_base"])
        actions.pack(side="right", padx=(16, 0))
        tk.Button(actions, text="⚙", bg=p["bg_base"], fg=p["text_72"],
                  activebackground=p["bg_panel"], activeforeground=p["text_100"],
                  bd=0, relief="flat", font=ui_font(12),
                  cursor="hand2", command=self.app.open_settings if hasattr(self.app, "open_settings") else lambda: None).pack(side="right", padx=6)
        tk.Button(actions, text="↻", bg=p["bg_base"], fg=p["text_72"],
                  activebackground=p["bg_panel"], activeforeground=p["text_100"],
                  bd=0, relief="flat", font=ui_font(12),
                  cursor="hand2", command=self.app.do_refresh if hasattr(self.app, "do_refresh") else lambda: None).pack(side="right", padx=6)

        # ---------- corpo principal ----------
        body = tk.Frame(root, background=p["bg_base"])
        body.pack(fill="both", expand=True)

        # Sidebar esquerda (lista de itens, estilo OpenCode)
        self.sidebar = tk.Frame(body, background=p["bg_panel"], width=280)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        # Cabeçalho da sidebar
        sidebar_header = tk.Frame(self.sidebar, background=p["bg_panel"])
        sidebar_header.pack(fill="x", padx=16, pady=(16, 12))
        tk.Label(sidebar_header, text="Recentes", font=ui_font(11, bold=True),
                 background=p["bg_panel"], foreground=p["text_72"]).pack(anchor="w")

        # Lista de itens (preenchida pelo app)
        self.list_container = tk.Frame(self.sidebar, background=p["bg_panel"])
        self.list_container.pack(fill="both", expand=True, padx=8, pady=(0, 16))

        # Divisor sutil
        divider = tk.Frame(body, background=p["border"], width=1)
        divider.pack(side="left", fill="y")

        # Conteúdo principal (à direita)
        self.content = tk.Frame(body, background=p["bg_base"])
        self.content.pack(side="left", fill="both", expand=True)

        # ---------- cabeçalho do conteúdo ----------
        content_header = tk.Frame(self.content, background=p["bg_base"])
        content_header.pack(fill="x", padx=24, pady=(16, 12))
        self.breadcrumb_label = tk.Label(
            content_header, textvariable=self.breadcrumb_var,
            font=ui_font(15, bold=True), background=p["bg_base"],
            foreground=p["text_100"], anchor="w",
        )
        self.breadcrumb_label.pack(side="left")
        tk.Label(content_header, textvariable=self.detail,
                 font=ui_font(11), background=p["bg_base"],
                 foreground=p["text_72"], anchor="e").pack(side="right")

        # ---------- área de listagem ----------
        list_frame = tk.Frame(self.content, background=p["bg_base"])
        list_frame.pack(fill="both", expand=True, padx=24, pady=(0, 16))

        self.tree = ttk.Treeview(
            list_frame,
            columns=("nome", "estado", "tamanho"),
            show="headings",
            selectmode="extended",
        )
        self.tree.heading("nome", text="Nome", anchor="w")
        self.tree.heading("estado", text="Disponibilidade", anchor="w")
        self.tree.heading("tamanho", text="Tamanho", anchor="w")
        self.tree.column("nome", width=340, minwidth=200, stretch=True)
        self.tree.column("estado", width=180, minwidth=120, stretch=False)
        self.tree.column("tamanho", width=120, minwidth=100, stretch=False)

        # Scrollbar
        vsb = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        # ---------- painel de detalhes (lateral direito) ----------
        self.inspector = tk.Frame(self.content, background=p["bg_panel"], width=320)
        self.inspector.pack_propagate(False)
        tk.Label(self.inspector, text="DETALHES", font=ui_font(10, bold=True),
                 background=p["bg_panel"], foreground=p["text_72"]).pack(
                     anchor="w", padx=16, pady=(16, 8))
        self.info_text = tk.Text(
            self.inspector, wrap="word", width=34, height=8,
            relief="flat", highlightthickness=0,
            background=p["bg_panel"], foreground=p["text_100"],
            font=ui_font(11),
        )
        self.info_text.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        self.info_text.configure(state="disabled")

        # ---------- barra de ações flutuante ----------
        self.actions_frame = tk.Frame(self.content, background=p["bg_base"])
        self.actions_frame.pack(fill="x", padx=24, pady=(0, 16))
        self.actions_frame.pack_forget()

        # ---------- barra inferior (status) ----------
        footer = tk.Frame(root, background=p["bg_panel"], height=32)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)
        tk.Label(footer, textvariable=self.sync_label, font=ui_font(10),
                 background=p["bg_panel"], foreground=p["text_72"],
                 anchor="e").pack(side="right", padx=16, pady=6)
        tk.Label(footer, textvariable=self.status_var, font=ui_font(10),
                 background=p["bg_panel"], foreground=p["text_72"],
                 anchor="w").pack(side="left", padx=16, pady=6)

    # ---------- métodos auxiliares ----------

    def add_nav_item(self, icon: str, title: str, subtitle: str,
                     command: Callable, selected: bool = False) -> tk.Frame:
        """Adiciona um item à lista da sidebar (estilo OpenCode).

        Item com cantos completamente retos (estilo terminal), padding
        mínimo e destaque monocromático quando selecionado. Sem
        arredondamento de cantos.
        """
        p = self.p
        item = tk.Frame(self.list_container, background=p["bg_panel"])
        item.pack(fill="x", padx=0, pady=0)

        inner = tk.Frame(item, background=p["bg_panel"])
        inner.pack(fill="x", padx=8, pady=2)

        # Ícone
        tk.Label(inner, text=icon, font=ui_font(13),
                 background=p["bg_panel"], foreground=p["accent"]).pack(side="left")

        # Texto e metadados
        text_frame = tk.Frame(inner, background=p["bg_panel"])
        text_frame.pack(side="left", fill="x", expand=True, padx=(8, 0))
        tk.Label(text_frame, text=title, font=ui_font(11, bold=True),
                 background=p["bg_panel"], foreground=p["text_100"],
                 anchor="w").pack(anchor="w")
        tk.Label(text_frame, text=subtitle, font=ui_font(9),
                 background=p["bg_panel"], foreground=p["text_72"],
                 anchor="w").pack(anchor="w")

        # Estado de seleção
        if selected:
            item.configure(background=p["bg_base"])
            inner.configure(background=p["bg_base"])
            for w in inner.winfo_children():
                w.configure(background=p["bg_base"])

        # Clique
        def on_click(_e=None):
            command()
            self.select_nav_item(item)

        item.bind("<Button-1>", on_click)
        inner.bind("<Button-1>", on_click)
        text_frame.bind("<Button-1>", on_click)

        # Hover (cantos retos, sem arredondamento)
        def enter(_e):
            if item.cget("background") != p["bg_base"]:
                item.configure(background=p["bg_surface"])
                inner.configure(background=p["bg_surface"])
                for w in inner.winfo_children():
                    w.configure(background=p["bg_surface"])

        def leave(_e):
            if item.cget("background") != p["bg_base"]:
                item.configure(background=p["bg_panel"])
                inner.configure(background=p["bg_panel"])
                for w in inner.winfo_children():
                    w.configure(background=p["bg_panel"])

        item.bind("<Enter>", enter)
        item.bind("<Leave>", leave)
        inner.bind("<Enter>", enter)
        inner.bind("<Leave>", leave)

        self.nav_items.append(item)
        return item

    def select_nav_item(self, selected_item: tk.Frame) -> None:
        """Marca um item da sidebar como selecionado."""
        p = self.p
        for item in self.nav_items:
            if item is selected_item:
                item.configure(background=p["bg_base"])
                inner = item.winfo_children()[0]
                inner.configure(background=p["bg_base"])
                for w in inner.winfo_children():
                    w.configure(background=p["bg_base"])
            else:
                item.configure(background=p["bg_panel"])
                inner = item.winfo_children()[0]
                inner.configure(background=p["bg_panel"])
                for w in inner.winfo_children():
                    w.configure(background=p["bg_panel"])

    def clear_nav(self) -> None:
        """Remove todos os itens da sidebar."""
        for item in self.nav_items:
            item.destroy()
        self.nav_items.clear()

    def show_inspector(self, show: bool) -> None:
        """Mostra/esconde o painel de detalhes."""
        if show:
            if not self.inspector.winfo_manager():
                self.inspector.pack(side="right", fill="y", padx=(12, 0), pady=(0, 16), before=self.actions_frame)
        else:
            self.inspector.pack_forget()

    def hide_inspector(self) -> None:
        self.inspector.pack_forget()

    def set_actions_frame(self, frame: tk.Frame) -> None:
        """Define o frame de ações flutuantes."""
        self.actions_frame = frame

    def clear_actions(self) -> None:
        for w in self.actions_frame.winfo_children():
            w.destroy()
        self.actions_frame.pack_forget()

    def add_action_button(self, text: str, command: Callable,
                          variant: str = "secondary") -> tk.Button:
        """Adiciona um botão à barra de ações."""
        p = self.p
        if variant == "primary":
            btn = tk.Button(
                self.actions_frame, text=text, command=command,
                bg=p["accent"], fg=p["bg_base"],
                activebackground=p["accent_hover"],
                activeforeground=p["bg_base"],
                bd=0, relief="flat", font=ui_font(10, bold=True),
                cursor="hand2",
            )
        else:
            btn = tk.Button(
                self.actions_frame, text=text, command=command,
                bg=p["bg_panel"], fg=p["text_100"],
                activebackground=p["bg_surface"],
                activeforeground=p["text_100"],
                bd=0, relief="flat", font=ui_font(10),
                cursor="hand2",
            )
        btn.pack(side="left", padx=4, pady=4)
        return btn
