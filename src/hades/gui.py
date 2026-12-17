"""Interface gráfica do Cofre de Hades (Tkinter, v0.26.0).

Foco em UI/UX e acessibilidade:
- linguagem simples em português, sem jargão na tela;
- estados com ícone + texto (nunca só cor);
- tudo por teclado, foco visível, atalhos documentados (F1);
- letra ajustável (Ctrl++ / Ctrl+-), tema claro/escuro de alto
  contraste, alvos de clique generosos;
- confirmação clara antes de apagar do cofre, deixando óbvia a
  diferença para "liberar espaço" (que mantém o arquivo guardado);
- progresso e resultado sempre em texto na barra de status.

Limitação honesta: o Tkinter tem suporte limitado a leitores de tela
(nomes acessíveis nem sempre são anunciados). Por isso todos os
controles têm rótulo textual visível, a ordem de tabulação é lógica e
nenhuma ação essencial depende de passar o mouse por cima.
"""

from __future__ import annotations

import asyncio
import platform
import queue
from types import SimpleNamespace
import threading
import webbrowser
from pathlib import Path

from . import __version__, config as cfgmod, desktop, updater, viewmodel as vm
from .imports import import_files
from .background import SYNC_INTERVAL_MS, sign_out, synchronize
from datetime import datetime
from .cli import (IncorrectVaultPassword, log, open_engine,
                  open_with_default_app, reveal_in_file_manager)


def tkinter_missing_message() -> str:
    if platform.system() == "Darwin":
        return (
            "A interface gráfica precisa do Tkinter, que não veio "
            "neste Python. Instale um Python atual de "
            "https://www.python.org/downloads/ (ele já traz o Tkinter) "
            "ou com `brew install python-tk`, rode o instalador de novo "
            "e tente `hades gui`. Enquanto isso, `hades browse` e "
            "`hades mount` funcionam no terminal."
        )
    return (
        "A interface gráfica precisa do Tkinter. No Debian/Ubuntu: "
        "`sudo apt install python3-tk`. Depois rode `hades gui` de "
        "novo. Enquanto isso, `hades browse` e `hades mount` "
        "funcionam no terminal."
    )


class EngineThread:
    """Loop asyncio próprio mantendo a conexão; a janela nunca congela."""

    def __init__(self, args, password: str | None, access=None):
        self.access = access
        self._opening = None
        self._cancelled = threading.Event()
        self.args = args
        self.password = password
        self.loop = asyncio.new_event_loop()
        self.engine = None
        self.cfg = None
        self.sync_dir = None
        self.error: BaseException | None = None
        self._context = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)

        async def enter() -> None:
            self._context = open_engine(
                self.args, vault_password=self.password, interactive=False, access=self.access
            )
            self.engine, self.cfg, self.sync_dir, _ = \
                await self._context.__aenter__()

        try:
            self._opening = self.loop.create_task(enter())
            if self._cancelled.is_set():
                self._opening.cancel()
            self.loop.run_until_complete(self._opening)
        except BaseException as exc:  # noqa: BLE001 - mostrado na janela
            self.error = exc
            self.loop.close()
            return
        finally:
            self.password = None
            self._ready.set()
        try:
            self.loop.run_forever()
        finally:
            self.loop.run_until_complete(self.loop.shutdown_asyncgens())
            self.loop.run_until_complete(self.loop.shutdown_default_executor())
            self.loop.close()

    def start(self) -> None:
        self._thread.start()

    def cancel_access(self):
        self._cancelled.set()
        if not self._ready.is_set() and self._opening and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self._opening.cancel)

    def ready(self) -> bool:
        return self._ready.is_set()

    def submit(self, coro, done: queue.Queue, tag: str) -> None:
        future = asyncio.run_coroutine_threadsafe(coro, self.loop)

        def callback(fut) -> None:
            try:
                done.put((tag, True, fut.result()))
            except BaseException as exc:  # noqa: BLE001
                done.put((tag, False, exc))

        future.add_done_callback(callback)

    def close(self) -> None:
        if self._context is not None and self.error is None:
            try:
                future = asyncio.run_coroutine_threadsafe(
                    self._context.__aexit__(None, None, None), self.loop
                )
                future.result(timeout=15)
            except Exception as exc:
                log(f"Falha ao desconectar: {exc}")
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(timeout=5)


def run_gui(args) -> int:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, simpledialog, ttk
    except ImportError:
        print(tkinter_missing_message())
        return 2

    from tkinter.font import nametofont

    from . import ubuntu
    deb = ubuntu.installed()
    root = tk.Tk(className="CofreDeHades") if deb else tk.Tk()
    if deb:
        try:
            ubuntu.migrate_launcher()
        except OSError as exc:
            log(f"Não foi possível arquivar o atalho anterior: {exc}")
        from .webui import logo, PALETTES
        root.app_icon = logo(128, PALETTES["claro"])
        root.iconphoto(True, root.app_icon)

    def button_cursor(event):
        widget = event.widget
        widget.configure(cursor="" if widget.instate(["disabled"]) else "hand2")

    for kind in ("TButton", "TCheckbutton", "TRadiobutton", "TMenubutton"):
        root.bind_class(kind, "<Enter>", button_cursor, add="+")

    def row_cursor(event):
        widget = event.widget
        region = widget.identify_region(event.x, event.y)
        if region == "separator":
            return  # O Tk controla o cursor de redimensionamento.
        clickable = region in ("tree", "cell") and widget.identify_row(event.y)
        widget.configure(cursor="hand2" if clickable else "")

    root.bind_class("Treeview", "<Motion>", row_cursor, add="+")
    root.tk.call("tk", "appname", "Cofre de Hades")
    from .opencode_theme import get_palette, ui_font, mono_font, FONT_SIZE_NORMAL
    from .mac_visuals import dark_appearance, symbol
    theme_name = ["escuro" if dark_appearance() else "claro"]
    p = get_palette(theme_name[0])

    root.title(f"Cofre de Hades — v1.0.0")
    root.minsize(800, 580)
    root.geometry("1080x710")
    root.configure(background=p["bg_base"])

    font_index = [vm.DEFAULT_FONT_INDEX]

    def font(bold: bool = False, bigger: int = 0):
        # 9pt base, negrito para destaque (sem variações de tamanho)
        return ui_font(FONT_SIZE_NORMAL, bold)

    # ---------- senha do cofre ----------
    worker: EngineThread | None = None
    root.withdraw()
    mac = platform.system() == "Darwin"
    login = tk.BooleanVar(root, value=mac and desktop.login_enabled())
    native = None

    def toggle_login():
        try:
            desktop.set_login_enabled(not desktop.login_enabled())
        except Exception as exc:
            messagebox.showerror("Não foi possível mudar o início automático", str(exc))
        login.set(desktop.login_enabled())
        if native:
            native.login.setState_(int(login.get()))

    def setup_menu(commands):
        from .mac_status import StatusMenu
        menu = StatusMenu([
            (label, (lambda fn=fn: root.after_idle(fn)) if fn else None)
            for label, fn in commands
        ])
        menu.add_login_option(lambda: root.after_idle(toggle_login), login.get())
        return menu

    if mac and getattr(args, "background", False):
        # Nenhuma conexão ou acesso ao índice enquanto o cofre estiver bloqueado.
        choice = tk.StringVar(root)
        try:
            native = setup_menu([
                ("Desbloquear o cofre…", lambda: choice.set("open")),
                ("Encerrar o Cofre", lambda: choice.set("quit")),
            ])
        except Exception as exc:
            log(f"Não foi possível iniciar o menu em segundo plano: {exc}")
            root.destroy()
            return 2
        native.update("Bloqueado · sincronização pausada")
        root.createcommand("::tk::mac::Quit", lambda: choice.set("quit"))
        root.createcommand("::tk::mac::ReopenApplication", lambda: choice.set("open"))
        root.wait_variable(choice)
        if choice.get() == "open":
            native.activate()
        native.close()
        native = None
        root.tk.deletecommand("::tk::mac::Quit")
        root.tk.deletecommand("::tk::mac::ReopenApplication")
        if choice.get() != "open":
            root.destroy()
            return 0

    from .onboarding import run_access
    from .webui import PALETTES, logo, Skin, apply_buttons, apply_tabs, web_family
    family = web_family(nametofont("TkDefaultFont").actual("family"))

    def access_font(bold=False, bigger=0):
        return (family, vm.font_size(font_index[0]) + bigger, "bold" if bold else "normal")

    worker = run_access(root, args, EngineThread, access_font, __version__)
    if worker is None:
        root.destroy()
        return 0
    root.deiconify()
    # Aplica o tema OpenCode desktop (monocromático, claro ou escuro)
    # depois do fluxo de onboarding para não interferir nos estilos
    # criados dinamicamente pela tela de primeiro acesso.
    from .opencode_theme import apply_opencode_theme
    apply_opencode_theme(root, theme_name[0])
    if root.tk.call("tk", "windowingsystem") == "x11":
        root.attributes("-zoomed", True)
    else:
        root.state("zoomed")
    root.lift()
    root.focus_force()

    status_var = tk.StringVar(value="Conectando e abrindo o cofre…")
    engine = worker.engine
    done: queue.Queue = queue.Queue()
    folder = [""]
    rows: dict[str, dict] = {}
    busy = [False]

    # ---------- estrutura da janela (ordem lógica de tabulação) ----------
    from .profile_ui import profile_button
    from .filegrid import FileGrid, auto_scroll
    from .icons import toolbar_icon
    from .trash_ui import TrashWindow, report_text
    from .trash import deadline, DAY
    import time

    style = ttk.Style(root)
    style.theme_use("clam")
    skin = Skin(style)

    def palette():
        return PALETTES[theme_name[0]]

    # Barra superior no estilo de site: marca, busca central e perfil.
    navbar = ttk.Frame(root, style="Navbar.TFrame", padding=(12, 10))
    navbar.pack(side="top", fill="x")
    ttk.Frame(root, style="Line.TFrame", height=1).pack(side="top", fill="x")
    footer = ttk.Frame(root, style="Footer.TFrame", padding=(14, 4))
    footer.pack(side="bottom", fill="x")
    ttk.Frame(root, style="Line.TFrame", height=1).pack(side="bottom", fill="x")
    body = ttk.Frame(root)
    body.pack(fill="both", expand=True)
    sidebar = ttk.Frame(body, style="Panel.TFrame")
    sidebar.pack(side="left", fill="y")
    ttk.Frame(sidebar, style="Line.TFrame", width=1).pack(side="right", fill="y")
    panel = ttk.Frame(sidebar, style="Panel.TFrame", padding=(10, 12))
    panel.pack(side="left", fill="y")
    content = ttk.Frame(body)
    content.pack(side="left", fill="both", expand=True)
    # Lista de arquivos e páginas internas (Lixeira, Configurações, Sobre)
    # dividem a mesma área, como rotas de um site.
    files_view = ttk.Frame(content)
    files_view.pack(fill="both", expand=True)
    page_host = ttk.Frame(content)
    current_page = [None]
    section = tk.StringVar(value="home")
    sections = {"home": "Meus arquivos", "pinned": "Fixados", "cached": "Neste computador",
                "docs": "Documentos", "images": "Imagens", "media": "Áudio e vídeo"}
    nav = {}
    def navigate(key):
        show_files(refresh_now=False)
        section.set(key)
        tree.selection_remove(*tree.selection())
        folder[0] = ""
        search_var.set("")
        focus_files()

    for key, icon in zip(sections, ("☁", "★", "▣", "▤", "▧", "▶")):
        if key == "home":
            ttk.Label(panel, text="NAVEGAÇÃO", style="Caption.TLabel").pack(
                anchor="w", padx=8, pady=(0, 3))
        if key == "docs":
            ttk.Label(panel, text="CATEGORIAS", style="Caption.TLabel").pack(
                anchor="w", padx=8, pady=(12, 3))
        nav[key] = ttk.Button(panel, text=f"{icon}    {sections[key]}", style="Nav.TButton",
                              command=lambda k=key: navigate(k))
        nav[key].pack(fill="x")
    ttk.Label(panel, text="SISTEMA", style="Caption.TLabel").pack(
        anchor="w", padx=8, pady=(12, 3))
    trash_button = ttk.Button(panel, text="Lixeira", style="Nav.TButton",
                              command=lambda: recycle.open())
    trash_button.pack(fill="x")
    settings_button = ttk.Button(panel, text="⚙    Configurações", style="Nav.TButton",
               command=lambda: recycle.open(settings=True))
    settings_button.pack(fill="x")
    about_button = ttk.Button(panel, text="ⓘ    Sobre", style="Nav.TButton",
                              command=lambda: about.open())
    about_button.pack(fill="x")
    update_auto_var = tk.BooleanVar(
        value=cfgmod.load_config().update_check_enabled)

    def toggle_update_auto():
        cfg = cfgmod.load_config()
        cfg.update_check_enabled = bool(update_auto_var.get())
        cfgmod.save_config(cfg)
        set_status("Verificação automática de atualização "
                   + ("ligada (1 vez por dia, só avisa)."
                      if cfg.update_check_enabled else "desligada."))

    ttk.Frame(panel, style="Line.TFrame", height=1).pack(fill="x", pady=8, padx=6)
    breadcrumb_var = tk.StringVar()
    subtitle_var = tk.StringVar()
    search_var = tk.StringVar()
    cache_var = tk.StringVar()
    empty_var = tk.StringVar()
    action_buttons = {}

    def add_button(parent, key, title, command, kind="TButton"):
        button = ttk.Button(parent, text=title, style=kind, command=command)
        action_buttons[key] = button
        return button

    def toggle_sidebar():
        if sidebar.winfo_manager():
            sidebar.pack_forget()
        else:
            sidebar.pack(side="left", fill="y", before=content)

    # ---------- barra superior ----------
    sidebar_button = ttk.Button(navbar, text="☰", style="Icon.TButton", command=toggle_sidebar)
    sidebar_button.pack(side="left")
    brand = ttk.Frame(navbar, style="Navbar.TFrame")
    brand.pack(side="left", padx=(8, 24))
    brand_logo = ttk.Label(brand, style="Navbar.TLabel")
    brand_logo.pack(side="left")
    brand_name = ttk.Label(brand, text="Cofre de Hades", style="Brand.TLabel")
    brand_name.pack(side="left", padx=(10, 0))
    for widget in (brand_logo, brand_name):
        widget.configure(cursor="hand2")
        widget.bind("<Button-1>", lambda _: navigate("home"))
    avatar_button = profile_button(navbar, engine, font)
    avatar_button.pack(side="right", padx=(10, 0))
    help_button = ttk.Button(navbar, text="Sobre", style="Icon.TButton",
                             command=lambda: about.open())
    help_button.pack(side="right")
    search_box = ttk.Frame(navbar, style="Search.TFrame", padding=(12, 2))
    search_box.pack(side="left", fill="x", expand=True, padx=(0, 24))
    magnifier = ttk.Label(search_box, text="Buscar", style="Search.TLabel")
    magnifier.pack(side="left", padx=(0, 6))
    clear_button = ttk.Button(search_box, text="×", style="Search.Icon.TButton",
                              command=lambda: search_var.set(""))
    clear_button.pack(side="right")
    shortcut_hint = ttk.Label(search_box, text="⌘ F" if mac else "Ctrl F",
                              style="Kbd.TLabel")
    shortcut_hint.pack(side="right", padx=(6, 4))
    search_entry = ttk.Entry(search_box, textvariable=search_var, width=8, style="Search.TEntry")
    search_entry.pack(side="left", fill="x", expand=True, ipady=4)
    hint = ttk.Label(search_entry, text="Buscar em todo o cofre", style="Search.TLabel")
    hint.configure(cursor="xterm")
    hint.bind("<Button-1>", lambda _: search_entry.focus_set())

    def search_hint(*_):
        if search_var.get() or root.focus_get() == search_entry:
            hint.place_forget()
        else:
            hint.place(x=5, rely=.5, anchor="w")
        clear_button.state(["!disabled" if search_var.get() else "disabled"])

    search_entry.bind("<FocusIn>", search_hint)
    search_entry.bind("<FocusOut>", search_hint)
    search_var.trace_add("write", search_hint)
    search_hint()

    # ---------- cabeçalho da página: título e ações ----------
    header = ttk.Frame(files_view, padding=(24, 18, 20, 14))
    header.pack(fill="x")
    back_button = add_button(header, "voltar", "Voltar", lambda: do_back(), "Icon.TButton")
    back_button.pack(side="left", padx=(0, 10))
    titles = ttk.Frame(header)
    titles.pack(side="left", fill="x", expand=True)
    ttk.Label(titles, textvariable=breadcrumb_var, width=1, style="Title.TLabel",
              anchor="w").pack(fill="x")
    ttk.Label(titles, textvariable=subtitle_var, style="Subtitle.TLabel",
              anchor="w").pack(fill="x")
    view_box = ttk.Frame(header)
    view_box.pack(side="right", padx=(12, 0))
    details_visible = tk.BooleanVar(value=True)
    theme_state = {}
    info_button = ttk.Button(header, text="Informações", style="On.Icon.TButton",
                             command=lambda: toggle_details())
    info_button.pack(side="right", padx=(10, 0))
    upload_button = add_button(header, "adicionar", "Enviar arquivos",
                               lambda: do_add_file(), "Accent.TButton")
    upload_button.pack(side="right")
    folder_button = add_button(header, "nova_pasta", "Nova pasta",
                               lambda: do_new_folder(), "TButton")
    folder_button.pack(side="right", padx=8)

    # Aviso de atualização: escondido até haver versão nova. Ícone +
    # texto (nunca só cor), botões com rótulo claro e alcançáveis por
    # teclado; "Agora não" dispensa aquela versão.
    update_banner = ttk.Frame(files_view, style="Update.TFrame", padding=(14, 4))
    warning = ttk.Label(update_banner, text="⚠", style="Warning.TLabel")
    warning.pack(side="left", padx=(0, 10))
    update_var = tk.StringVar()
    ttk.Button(update_banner, text="Agora não", style="Later.TButton",
               command=lambda: dismiss_update()).pack(side="right", padx=(5, 0))
    update_action = "Baixar .deb" if deb else "Ver novidades"
    ttk.Button(update_banner, text=update_action, style="Release.TButton",
               command=lambda: open_update_page()).pack(side="right", pady=9)
    update_text = ttk.Label(update_banner, textvariable=update_var, justify="left",
                            style="Update.TLabel", anchor="w", width=1)
    update_text.pack(side="left", fill="x", expand=True, padx=(0, 8), pady=9)
    update_text.bind("<Configure>", lambda e: update_text.configure(wraplength=max(1, e.width - 4)))

    # ---------- rodapé no estilo de site ----------
    progress = ttk.Progressbar(footer, mode="indeterminate", length=48)
    version_label = ttk.Label(footer, text=f"v{__version__}", style="Footer.TLabel")
    version_label.pack(side="right", padx=(6, 0))
    session_button = ttk.Menubutton(footer, text="Sessão", style="Footer.TMenubutton")
    session_button.pack(side="right")
    session_menu = tk.Menu(session_button, tearoff=False)
    session_button.configure(menu=session_menu)
    settings = ttk.Menubutton(footer, text="Visualização", style="Footer.TMenubutton")
    settings.pack(side="right", padx=4)
    footer_links = {}
    for key, label in (("atalhos", "Atalhos"), ("novidades", "Novidades"), ("geral", "Sobre")):
        link = ttk.Button(footer, text=label, style="Footer.TButton",
                          command=lambda k=key: about.open(k))
        link.pack(side="right")
        footer_links[key] = link
    ttk.Separator(footer, orient="vertical").pack(side="right", fill="y", padx=8, pady=5)
    refresh_button = add_button(footer, "atualizar", "↻", lambda: do_refresh(), "Footer.TButton")
    refresh_button.pack(side="right")
    sync_label = tk.StringVar(value="Sincronização automática")
    sync_dot = ttk.Label(footer, text="●", style="Ok.TLabel")
    sync_dot.pack(side="left", padx=(0, 6))
    sync_text = ttk.Label(footer, textvariable=sync_label, style="Footer.TLabel")
    sync_text.pack(side="left")
    search_info_var = tk.StringVar()
    ttk.Separator(footer, orient="vertical").pack(side="left", fill="y", padx=10, pady=5)
    status_label = ttk.Label(footer, anchor="w", width=1,
                             style="Footer.TLabel")
    status_label.pack(fill="x", expand=True, side="left", padx=(0, 6))
    from tkinter.font import Font
    footer_font = Font(font=font(False, -1))

    def fit_status(*_):
        text = status_var.get()
        width = status_label.winfo_width() - 4
        if footer_font.measure(text) > width:
            lo, hi = 0, len(text)
            while lo < hi:
                mid = (lo + hi + 1) // 2
                if footer_font.measure(text[:mid] + "…") <= width:
                    lo = mid
                else:
                    hi = mid - 1
            text = text[:lo].rstrip() + "…"
        status_label.configure(text=text)

    status_label.bind("<Configure>", fit_status)
    status_var.trace_add("write", fit_status)
    main = ttk.Frame(files_view)
    main.pack(fill="both", expand=True, padx=(24, 20), pady=(0, 16))

    def show_page(frame, name):
        """Mostra uma página interna no lugar da lista de arquivos."""
        for child in page_host.winfo_children():
            if child is not frame:
                child.pack_forget()
        files_view.pack_forget()
        frame.pack(fill="both", expand=True)
        page_host.pack(fill="both", expand=True)
        current_page[0] = name
        paint_pages()
        set_status({"trash": "Lixeira", "settings": "Configurações",
                    "about": "Sobre o Cofre de Hades"}[name]
                   + " · Backspace ou um item da barra lateral volta aos arquivos.")

    def show_files(refresh_now=True):
        if current_page[0] is None:
            return
        page_host.pack_forget()
        files_view.pack(fill="both", expand=True)
        current_page[0] = None
        paint_pages()
        if refresh_now:
            refresh()
        focus_files()

    def paint_pages():
        for name, button in (("trash", trash_button), ("settings", settings_button),
                             ("about", about_button)):
            button.configure(style="Active.TButton" if current_page[0] == name
                             else "Nav.TButton")
        query = search_var.get().strip()
        for k, button in nav.items():
            button.configure(style="Active.TButton" if section.get() == k and not query
                             and current_page[0] is None else "Nav.TButton")
        paint_nav()
    tree_frame = ttk.Frame(main)
    tree_frame.pack(fill="both", expand=True)
    inspector = ttk.Frame(tree_frame, style="Card.TFrame", padding=(18, 16))
    ttk.Label(inspector, text="DETALHES", style="CardCaption.TLabel").pack(anchor="w", pady=(0, 8))
    info_text = tk.Text(inspector, wrap="word", width=30, height=5, relief="flat",
                        highlightthickness=0, state="disabled", exportselection=False)
    auto_scroll(info_text)
    info_text.pack(fill="both", expand=True)
    listing = ttk.Frame(tree_frame)
    tree = ttk.Treeview(listing, columns=("nome", "estado", "tamanho"),
                        show="headings", selectmode="extended", height=5)
    for key, title, width in (("nome", "Nome", 200), ("estado", "Disponibilidade", 158),
                              ("tamanho", "Tamanho", 100)):
        tree.heading(key, text=title, anchor="w")
        tree.column(key, width=width, minwidth=90, stretch=key == "nome")
    auto_scroll(tree)
    auto_scroll(tree, "x")
    tree.pack(fill="both", expand=True)
    grid = FileGrid(tree_frame, tree, rows, engine.sync_dir)
    grid.pack(fill="both", expand=True)
    mode = tk.StringVar(value="grid")

    pending_details = None

    def render_details():
        nonlocal pending_details
        pending_details = None
        selection = tree.selection()
        if not details_visible.get() or not selection:
            inspector.pack_forget()
            return
        if len(selection) > 1:
            if not inspector.winfo_manager():
                active = grid if mode.get() == "grid" else listing
                inspector.pack(side="right", fill="y", padx=(14, 0), before=active)
            info_text.configure(state="normal")
            info_text.delete("1.0", "end")
            info_text.insert("end", f"{len(selection)} itens selecionados\n", "name")
            for label, value in (("Copiar", "Ctrl+C"), ("Recortar", "Ctrl+X"),
                                 ("Colar", "Ctrl+V")):
                info_text.insert("end", label + "\n", "key")
                info_text.insert("end", value + "\n", "value")
            info_text.configure(state="disabled")
            info_text.yview_moveto(0)
            return
        entry = rows.get(selection[0])
        if not entry:
            inspector.pack_forget()
            return
        if not inspector.winfo_manager():
            active = grid if mode.get() == "grid" else listing
            inspector.pack(side="right", fill="y", padx=(14, 0), before=active)
        info_text.configure(state="normal")
        info_text.delete("1.0", "end")
        info_text.insert("end", entry["name"].rstrip("/") + "\n", "name")
        for label, value in vm.item_details(engine, entry):
            info_text.insert("end", label + "\n", "key")
            info_text.insert("end", value + "\n", "value")
        info_text.configure(state="disabled")
        info_text.yview_moveto(0)

    def toggle_details():
        details_visible.set(not details_visible.get())
        info_button.configure(style="On.Icon.TButton" if details_visible.get() else "Icon.TButton")
        render_details()

    def tooltip(widget, description):
        pending = popup = None

        def dismiss(*_):
            nonlocal pending, popup
            if pending:
                widget.after_cancel(pending)
                pending = None
            if popup:
                popup.destroy()
                popup = None

        def show():
            nonlocal pending, popup
            pending = None
            if not widget.winfo_viewable():
                return
            popup = tk.Toplevel(widget, takefocus=False)
            popup.withdraw()
            popup.overrideredirect(True)
            tk.Label(popup, text=description(), font=font(), background="#263448",
                     foreground="white", padx=10, pady=6).pack()
            popup.update_idletasks()
            x = min(widget.winfo_rootx(), widget.winfo_screenwidth() - popup.winfo_reqwidth() - 8)
            y = widget.winfo_rooty() + widget.winfo_height() + 5
            if y + popup.winfo_reqheight() > widget.winfo_screenheight() - 30:
                y = widget.winfo_rooty() - popup.winfo_reqheight() - 5
            popup.geometry(f"+{max(0, x)}+{max(0, y)}")
            popup.deiconify()
            popup.lift()

        def schedule(*_):
            nonlocal pending
            dismiss()
            pending = widget.after(450, show)

        for event in ("<Enter>", "<FocusIn>"):
            widget.bind(event, schedule, add="+")
        for event in ("<Leave>", "<FocusOut>", "<ButtonPress>", "<KeyPress>", "<Unmap>"):
            widget.bind(event, dismiss, add="+")

    def back_hint():
        if search_var.get().strip():
            return "Sair da busca e voltar à pasta anterior (Esc na busca)"
        if section.get() != "home":
            return "Voltar a Meus arquivos (Backspace)"
        if folder[0]:
            return "Subir uma pasta (Backspace)"
        return "Voltar · Você já está na pasta principal"

    tooltip(refresh_button, lambda: "Atualizar arquivos (F5)")
    tooltip(status_label, status_var.get)
    tooltip(sidebar_button, lambda: "Ocultar barra lateral" if panel.winfo_manager() else "Mostrar barra lateral")
    tooltip(clear_button, lambda: "Limpar busca (Esc)")
    tooltip(avatar_button, lambda: avatar_button.cget("text"))
    tooltip(folder_button, lambda: "Criar uma nova pasta")
    tooltip(upload_button, lambda: "Adicionar um ou mais arquivos ao cofre")
    tooltip(back_button, back_hint)
    tooltip(help_button, lambda: "Sobre o Cofre de Hades, autoria e novidades")
    tooltip(info_button, lambda: ("Ocultar" if details_visible.get() else "Mostrar")
            + " informações do item selecionado")

    def focus_files():
        (grid.canvas if mode.get() == "grid" else tree).focus_set()

    def switch():
        if mode.get() == "grid":
            listing.pack_forget()
            grid.pack(fill="both", expand=True)
            grid.after_idle(grid.reveal)
            grid.redraw()
        else:
            grid.pack_forget()
            listing.pack(fill="both", expand=True)
            if tree.focus():
                tree.see(tree.focus())
        focus_files()

    modes = {}
    for value, label in [("list", "Lista"), ("grid", "Grade")]:
        control = ttk.Radiobutton(view_box, text=label, value=value, variable=mode,
                                  style="View.TRadiobutton", command=switch)
        control.pack(side="right")
        modes[value] = control
        tooltip(control, lambda title=label: "Mostrar em " + title.lower())
    empty_label = ttk.Label(tree_frame, textvariable=empty_var, justify="center",
                            style="Empty.TLabel", wraplength=350)

    actions = ttk.Frame(panel, style="Panel.TFrame")

    ttk.Label(actions, text="ITEM SELECIONADO", style="Caption.TLabel").pack(anchor="w", padx=8, pady=(0, 4))
    for key, title, callback, kind in [
        ("abrir", "Abrir", lambda: do_open(), "TButton"),
        ("baixar", "Baixar", lambda: do_download(), "TButton"),
        ("fixar", "Fixar", lambda: do_pin(), "TButton"),
        ("liberar", "Liberar espaço", lambda: do_release(), "TButton"),
        ("apagar", "Mover para a lixeira…", lambda: do_delete(), "NavDanger.TButton"),
    ]:
        add_button(actions, key, title, callback,
                   "Action.TButton" if kind == "TButton" else kind).pack(
            fill="x")
    storage = ttk.Frame(panel, style="Storage.TFrame", padding=(12, 10))
    storage.pack(side="bottom", fill="x", pady=(10, 0))
    ttk.Label(storage, text="Armazenamento local", style="StorageTitle.TLabel").pack(anchor="w")
    ttk.Label(storage, textvariable=cache_var, style="StorageText.TLabel").pack(
        anchor="w", pady=(2, 8))
    cache_bar = ttk.Progressbar(storage, maximum=100, length=185, style="Cache.Horizontal.TProgressbar")
    cache_bar.pack(fill="x")

    def update_selection(*_):
        nonlocal pending_details
        if pending_details:
            root.after_cancel(pending_details)
        pending_details = root.after(70, render_details)
        grid.redraw()
        selection = tree.selection()
        count = len(selection)
        entry = rows.get(selection[0]) if count == 1 else None
        if entry and not actions.winfo_manager():
            actions.pack(fill="x")
        elif not entry:
            actions.pack_forget()
        if entry:
            if search_var.get().strip() or section.get() != "home":
                status_var.set(entry["path"])
            label = "Desafixar" if entry["state"] == "pinned" else "Fixar"
            pin = action_buttons["fixar"]
            pin.configure(text=("  " if hasattr(pin, "symbol") else "") + label)
        enabled = {"adicionar", "nova_pasta", "atualizar"}
        if folder[0] or section.get() != "home" or search_var.get().strip():
            enabled.add("voltar")
        if entry:
            enabled.update(("abrir", "fixar", "apagar"))
            if entry["state"] == "cloud":
                enabled.add("baixar")
            if entry["state"] in ("cached", "dir"):
                enabled.add("liberar")
        for key, button in action_buttons.items():
            button.configure(state="normal" if key in enabled and not busy[0] else "disabled")

    # ---------- operações ----------
    def set_status(text: str) -> None:
        status_var.set(text)

    # ---------- verificador de atualização ----------
    pending_update: list = [None]

    def show_update(info) -> None:
        pending_update[0] = info
        update_var.set(
            f"Atualização disponível · v{info.latest}\n"
            f"Versão instalada · v{info.current}")
        if not update_banner.winfo_manager():
            update_banner.pack(fill="x", after=header, padx=16, pady=(0, 10))
        set_status(f"Nova versão do Cofre de Hades disponível: "
                   f"v{info.latest}. Use o botão {update_action}.")

    def open_update_page() -> None:
        info = pending_update[0]
        if deb:
            url = ubuntu.download_url(info.latest) if info and info.source == "release" else ubuntu.SITE
            webbrowser.open(url)
            set_status("Abra o .deb no instalador do Ubuntu e confirme a atualização.")
            return
        webbrowser.open(info.url if info else updater.RELEASES_PAGE_URL)
        set_status("Página da nova versão aberta no navegador.")

    def dismiss_update() -> None:
        info = pending_update[0]
        if info is not None:
            updater.dismiss_version(info.latest)
            set_status(f"Tudo bem: não aviso de novo sobre a v{info.latest}.")
        pending_update[0] = None
        update_banner.pack_forget()

    def start_update_check(manual: bool = False) -> None:
        if manual:
            set_status("Verificando atualizações no GitHub…")

        def work() -> None:
            try:
                if manual:
                    info = updater.check_for_update()
                    updater.record_check()
                else:
                    info = updater.check_automatic(
                        enabled=bool(update_auto_var.get()))
            except updater.UpdateError as exc:
                if manual:
                    root.after(0, lambda: set_status(
                        f"Não deu para verificar atualizações: {exc}"))
                return
            except Exception:  # verificação nunca pode quebrar a janela
                if manual:
                    root.after(0, lambda: set_status(
                        "Não deu para verificar atualizações agora."))
                return
            if info is None:
                return
            if info.available:
                root.after(0, lambda: show_update(info))
            elif manual:
                root.after(0, lambda: set_status(
                    f"Você já está na versão mais recente (v{info.latest})."))

        threading.Thread(target=work, daemon=True,
                         name="verificar-atualizacao").start()

    def set_busy(value: bool, text: str = "") -> None:
        busy[0] = value
        update_selection()
        if value:
            progress.pack(side="right")
            progress.start(12)
            set_status(text or "Trabalhando…")
        else:
            progress.stop()
            progress.pack_forget()

    def selected() -> dict | None:
        selection = tree.selection()
        if not selection:
            set_status("Escolha um item da lista primeiro (setas ↑ ↓).")
            return None
        if len(selection) > 1:
            set_status("Esta ação vale para um item de cada vez.")
            return None
        return rows.get(selection[0])

    def selected_paths() -> list[str]:
        return [rows[iid]["path"] for iid in tree.selection() if iid in rows]

    # ---------- selecionar tudo / copiar / recortar / colar ----------
    clipboard = {"paths": [], "cut": False}

    def text_widget_focused(event) -> bool:
        widget = getattr(event, "widget", None)
        return widget is not None and widget.winfo_class() in (
            "Entry", "Text", "TEntry", "TCombobox")

    def select_all(event=None):
        if current_page[0] is not None:
            return  # atalhos de arquivos não valem nas páginas internas
        if text_widget_focused(event):
            return
        tree.selection_set(*tree.get_children())
        update_selection()
        return "break"

    def unique_dest(source: str, dest_folder: str, *, copy: bool = True) -> str:
        """Caminho de destino sem colidir com o que já existe no cofre."""
        name = source.rsplit("/", 1)[-1]
        p = Path(name)
        stem, suffix = p.stem, p.suffix

        def join(n: str) -> str:
            return f"{dest_folder}/{n}" if dest_folder else n

        if not (engine.file_record(join(name)) is not None
                or engine.is_dir(join(name))):
            return join(name)
        i = 2
        while True:
            if copy:
                attempt = join(f"{stem} (cópia {i}){suffix}")
            else:
                attempt = join(f"{stem} {i}{suffix}")
            if not (engine.file_record(attempt) is not None
                    or engine.is_dir(attempt)):
                return attempt
            i += 1

    def do_copy(event=None):
        if current_page[0] is not None:
            return  # atalhos de arquivos não valem nas páginas internas
        if text_widget_focused(event):
            return
        paths = selected_paths()
        if not paths:
            set_status("Escolha um ou mais itens para copiar.")
            return
        clipboard["paths"] = paths
        clipboard["cut"] = False
        set_status(f"{len(paths)} item(ns) copiado(s). Cole com Ctrl+V.")

    def do_cut(event=None):
        if current_page[0] is not None:
            return  # atalhos de arquivos não valem nas páginas internas
        if text_widget_focused(event):
            return
        paths = selected_paths()
        if not paths:
            set_status("Escolha um ou mais itens para recortar.")
            return
        clipboard["paths"] = paths
        clipboard["cut"] = True
        set_status(f"{len(paths)} item(ns) recortado(s). Cole com Ctrl+V.")

    async def paste_coro(dest_folder: str):
        sources = list(clipboard["paths"])
        cut = clipboard["cut"]
        moved = copied = 0
        for source in sources:
            dest = unique_dest(source, dest_folder, copy=not cut)
            if cut and dest == source:
                continue  # colado no mesmo lugar: nada a fazer
            if cut:
                await engine.rename_path(source, dest)
                moved += 1
            else:
                await engine.copy_path(source, dest)
                copied += 1
        if cut:
            clipboard["paths"] = []
            clipboard["cut"] = False
        return moved, copied

    def do_paste(event=None, destination=None):
        if current_page[0] is not None:
            return  # atalhos de arquivos não valem nas páginas internas
        if text_widget_focused(event):
            return
        if busy[0]:
            return
        if not clipboard["paths"]:
            set_status("Nada para colar. Copie (Ctrl+C) ou recorte (Ctrl+X) primeiro.")
            return
        dest_folder = folder[0] if destination is None else destination
        run_operation("colar", paste_coro(dest_folder), "Colando…")

    def do_duplicate(path):
        dest = unique_dest(path, path.rpartition("/")[0], copy=True)
        run_operation("duplicar", engine.copy_path(path, dest), "Duplicando…")

    info_popover = [None]
    context_pos = [None]

    def show_item_info(path):
        entry = next((r for r in rows.values() if r["path"] == path), None)
        if not entry:
            return
        if info_popover[0] is not None and info_popover[0].winfo_exists():
            info_popover[0].destroy()
        popover = tk.Toplevel(root)
        info_popover[0] = popover
        popover.withdraw()
        popover.title("Propriedades")
        popover.transient(root)
        popover.resizable(False, False)
        card = ttk.Frame(popover, style="Card.TFrame", padding=(18, 16))
        card.pack(fill="both", expand=True)
        ttk.Label(card, text="PROPRIEDADES", style="CardCaption.TLabel").pack(
            anchor="w", pady=(0, 8))
        ttk.Label(card, text=entry["name"].rstrip("/"), style="CardTitle.TLabel",
                  wraplength=340).pack(anchor="w")
        text = tk.Text(card, wrap="word", width=44, height=8, relief="flat",
                       highlightthickness=0, state="disabled")
        text.pack(fill="both", expand=True, pady=(10, 0))
        text.configure(state="normal",
                       background=theme_state.get("tint", "white"),
                       foreground=theme_state.get("fg", "black"),
                       font=font(),
                       selectbackground=theme_state.get("soft", "#cfe0ff"))
        text.tag_configure("key", font=font(True, -1),
                           foreground=theme_state.get("muted", "#666666"),
                           spacing1=10)
        text.tag_configure("value", spacing1=2, spacing3=4)
        for label, value in vm.item_details(engine, entry):
            text.insert("end", label + "\n", "key")
            text.insert("end", value + "\n", "value")
        text.configure(state="disabled")
        text.yview_moveto(0)
        ttk.Button(card, text="Fechar", command=popover.destroy).pack(
            anchor="e", pady=(12, 0))
        popover.update_idletasks()
        x, y = context_pos[0] or (root.winfo_rootx() + 120, root.winfo_rooty() + 90)
        x = min(x, root.winfo_screenwidth() - popover.winfo_reqwidth() - 12)
        y = min(y, root.winfo_screenheight() - popover.winfo_reqheight() - 48)
        popover.geometry(f"+{max(0, x)}+{max(0, y)}")
        popover.deiconify()
        popover.lift()

        def close_on_focus_out(event):
            if event.widget is not popover:
                return
            # Só fecha quando o foco foi para fora do cartão (clique fora).
            popover.after_idle(lambda: popover.winfo_exists()
                               and popover.focus_displayof() is None
                               and popover.destroy())

        popover.bind("<FocusOut>", close_on_focus_out)
        popover.bind("<Escape>", lambda _event: popover.destroy())

    def update_trash():
        items = engine.state["trash"]
        policy = engine.policy
        queue = engine.state.get("purge_queue", {})
        pending = sum(1 for uid, t in items.items() if uid in queue or t.get("pending"))
        due = sum(1 for t in items.values() if policy["warn"] and not t.get("pending")
                  and (deadline(t, policy) or float("inf")) <= time.time() + DAY)
        label = f"🗑    Lixeira ({len(items)})"
        if pending or due:
            label += "  ⚠"
        trash_button.configure(text=label.replace("🗑  ", "") if hasattr(trash_button, "symbol") else label)
        recycle.refresh()
        if pending:
            sync_status(f"Lixeira · {pending} exclusão(ões) pendente(s)")
        elif due:
            sync_status(f"Lixeira · {due} item(ns) vencem em até 24 h")

    def refresh(announce: bool = True, select_path=None) -> None:
        update_trash()
        query = search_var.get().strip()
        key = section.get()
        locations = bool(query or key != "home")
        entries = engine.list_entries(recursive=True) if locations else engine.list_entries(folder[0])
        if query and current_page[0] is not None:
            show_files(refresh_now=False)
        paint_pages()
        if not query and key != "home":
            entries = [e for e in entries if not e["is_dir"] and (
                e["state"] == key or (key == "cached" and e["state"] != "cloud")
                or vm.file_group(e["name"]) == key)]
        tree.heading("nome", text="Nome e localização" if locations else "Nome")
        visible = vm.filter_entries(entries, query)
        previous = select_path or rows.get(next(iter(tree.selection()), ""), {}).get("path")
        keep = None
        tree.delete(*tree.get_children())
        rows.clear()
        for entry in visible:
            row = vm.entry_row(entry)
            label = entry["name"]
            if locations:
                parent = entry["path"].rpartition("/")[0] or "Meus arquivos"
                label += f"    ·    {parent}"
            iid = tree.insert(
                "", "end", values=(("📁  " if entry["is_dir"] else "📄  ") + label,
                                   row["state_label"], row["detail"]),
                tags=("alternate",) if len(rows) % 2 else ())
            rows[iid] = {**entry, **row}
            if entry["path"] == previous:
                keep = iid
        breadcrumb_var.set("Resultados" if query else folder[0].replace("/", "  ›  ") or sections[key])
        count = len(visible)
        labels = ("resultado", "resultados") if query.strip() else ("item", "itens")
        search_info_var.set(f"{count} {labels[0] if count == 1 else labels[1]}")
        subtitle_var.set(search_info_var.get() + (f" para “{query}”" if query else
                         "  ·  criptografados de ponta a ponta"))
        if visible:
            empty_label.place_forget()
        else:
            empty_var.set("Nenhum resultado\nTente outro nome ou limpe a busca." if query.strip()
                          else "Nenhum arquivo nesta categoria." if locations
                          else "Pasta vazia\nAdicione um arquivo ou crie uma pasta.")
            empty_label.lift()
            empty_label.place(relx=.5, rely=.53, anchor="center", relwidth=.95)
        info = engine.cache_info()
        cache_var.set(f"{vm.format_size(info['usage'])} de {vm.format_size(info['limit'])} usados")
        cache_bar.configure(value=vm.cache_fraction(info) * 100)
        children = tree.get_children()
        if children:
            current = keep or children[0]
            tree.selection_set(current)
            tree.focus(current)
            tree.see(current)
        grid.reload(locations)
        update_selection()
        if announce:
            set_status(vm.breadcrumb(folder[0]))

    def run_operation(tag: str, coro, working: str) -> None:
        if busy[0]:
            coro.close()
            set_status("Espere a operação atual terminar.")
            return
        set_busy(True, working)
        worker.submit(coro, done, tag)

    theme_var = tk.StringVar(value=theme_name[0])
    font_label = tk.StringVar(value=f"{vm.font_size(font_index[0])} pt")
    extras = {"theme_var": theme_var, "set_theme": lambda: set_theme(theme_var.get()),
              "change_font": lambda delta: change_font(delta), "font_label": font_label,
              "font": font, "quit": lambda: request_exit(),
              "logout": lambda: request_logout()}
    if mac:
        extras.update(login_var=login, toggle_login=lambda: toggle_login())
    if deb:
        extras["ubuntu"] = lambda section: ubuntu.settings(root, section, busy, request_exit)
    recycle = TrashWindow(root, engine, run_operation, busy,
                          update_check_cmd=lambda: start_update_check(manual=True),
                          update_auto_var=update_auto_var,
                          toggle_update_auto=toggle_update_auto,
                          host=page_host, show=show_page, extras=extras)
    from .about_ui import AboutPage
    about = AboutPage(page_host, palette, font, engine,
                      update_check=lambda: start_update_check(manual=True),
                      show=show_page, back=show_files)

    def poll_done() -> None:
        try:
            while True:
                tag, ok, result = done.get_nowait()
                set_busy(False)
                if tag == "logout" and ok:
                    shutdown()
                    return
                if tag in ("auto", "atualizar"):
                    if ok:
                        sync_status("Sincronizado às " + datetime.now().strftime("%H:%M"))
                    else:
                        sync_status("Falha na sincronização")
                    if tag == "auto":
                        if not ok:
                            set_status(f"Nova tentativa em um minuto. {result}")
                        elif any(result.values()):
                            refresh(announce=False)
                        else:
                            set_status("Cofre atualizado.")
                            update_trash()
                        if exit_pending.is_set():
                            shutdown()
                            return
                        continue
                if not ok:
                    show_window()
                    set_status(f"Não deu certo: {result}")
                    messagebox.showerror("Não deu certo", str(result))
                else:
                    messages = {
                        "atualizar": "Lista atualizada.",
                        "baixar": "Arquivo baixado para este computador.",
                        "abrir": "Arquivo aberto.",
                        "revelar": "Pasta do arquivo aberta no gerenciador de arquivos.",
                        "fixar": "Pronto: fixado neste computador.",
                        "desafixar": "Pronto: desafixado (continua no cofre).",
                        "liberar": "Espaço liberado. O arquivo continua "
                                   "guardado no cofre.",
                        "apagar": "Movido para a lixeira.",
                        "restore": f"Restaurado em /{result}" if tag == "restore" else "",
                        "purge": "Consulte o histórico de exclusões na Lixeira.",
                        "retention": "Configurações da lixeira salvas.",
                        "adicionar": "Arquivo guardado no cofre.",
                        "mover": "Item movido.",
                        "rename": f"Renomeado para {result}" if tag == "rename" else "",
                        "nova_pasta": "Pasta criada.",
                        "colar": "Colado.",
                        "duplicar": "Item duplicado.",
                    }
                    if tag == "purge" and result:
                        summary = report_text(result[0]) if len(result) == 1 else (
                            f"{len(result)} item(ns) processados. "
                            f"{sum(bool(r.get('pending')) for r in result)} pendente(s). "
                            "Consulte o histórico para ver cada verificação.")
                        messagebox.showinfo("Resultado da exclusão", summary, parent=root)
                    if tag == "retention" and recycle.window and recycle.window.winfo_exists():
                        recycle.load_policy()
                    if tag == "adicionar":
                        saved, errors = result
                        messages[tag] = f"Itens guardados: {saved}. Pendências: {len(errors)}."
                        if errors:
                            messagebox.showwarning("Itens não importados",
                                                   messages[tag] + "\n\n" + "\n".join(errors),
                                                   parent=root)
                    if tag == "colar":
                        moved, copied = result
                        messages[tag] = (
                            f"{copied} item(ns) copiado(s), {moved} movido(s)."
                        )
                    set_status(messages.get(tag, "Pronto."))
                    if tag == "abrir" and isinstance(result, Path):
                        open_with_default_app(result)
                    if tag == "revelar" and isinstance(result, Path):
                        reveal_in_file_manager(result)
                if ok and tag == "rename":
                    if search_var.get().strip() or section.get() != "home":
                        section.set("home")
                        folder[0] = result.rpartition("/")[0]
                        search_var.set("")
                    refresh(announce=False, select_path=result)
                    focus_files()
                else:
                    refresh(announce=False)
                if exit_pending.is_set() and ok:
                    shutdown()
                    return
                if not ok:
                    exit_pending.clear()
        except queue.Empty:
            pass
        root.after(120, poll_done)

    def do_open() -> None:
        if busy[0]:
            return
        entry = selected()
        if entry is None:
            return
        if entry["is_dir"]:
            section.set("home")
            folder[0] = entry["path"]
            search_var.set("")
            refresh()
            focus_files()
            return
        run_operation("abrir", engine.materialize(entry["path"]),
                      f"Baixando e abrindo “{entry['name']}”…")

    def do_download() -> None:
        if current_page[0] is not None:
            return  # atalhos de arquivos não valem nas páginas internas
        entry = selected()
        if entry is None or entry["is_dir"]:
            if entry is not None:
                set_status("Pasta não baixa de uma vez; abra a pasta e "
                           "baixe os arquivos, ou use Fixar.")
            return
        run_operation("baixar", engine.materialize(entry["path"]),
                      f"Baixando “{entry['name']}”…")

    def do_reveal() -> None:
        if current_page[0] is not None:
            return  # atalhos de arquivos não valem nas páginas internas
        entry = selected()
        if entry is None or entry["is_dir"]:
            if entry is not None:
                set_status("Pasta não tem cópia única no computador; "
                           "abra-a e revele o arquivo.")
            return
        run_operation("revelar", engine.materialize(entry["path"]),
                      f"Preparando “{entry['name']}”…")

    def do_pin() -> None:
        if current_page[0] is not None:
            return  # atalhos de arquivos não valem nas páginas internas
        entry = selected()
        if entry is None:
            return
        pinned = entry["state"] == "pinned"
        title, text = vm.confirm_pin(entry["path"], pinned)
        if not messagebox.askyesno(title, text):
            return
        if pinned:
            async def unpin_and_sync():
                engine.unpin(entry["path"])
                await engine.sync_once()
            run_operation("desafixar", unpin_and_sync(), "Desafixando…")
        else:
            run_operation("fixar", engine.pin(entry["path"]),
                          f"Baixando e fixando “{entry['name']}”…")

    def do_release() -> None:
        if current_page[0] is not None:
            return  # atalhos de arquivos não valem nas páginas internas
        entry = selected()
        if entry is None:
            return
        title, text = vm.confirm_release_space(entry["path"])
        if not messagebox.askyesno(title, text):
            return

        async def release():
            engine.evict(entry["path"])
        run_operation("liberar", release(), "Liberando espaço…")

    def do_rename(event=None):
        if busy[0] or not (item := selected()):
            return
        old = item["path"]
        name = old.rsplit("/", 1)[-1]
        suffix = "" if item["is_dir"] else Path(name).suffix
        dialog = tk.Toplevel(root)
        dialog.title("Renomear pasta" if item["is_dir"] else "Renomear arquivo")
        dialog.transient(root)
        dialog.resizable(False, False)
        dialog.configure(background=palette()["page"])
        form = ttk.Frame(dialog, padding=26)
        form.pack()
        ttk.Label(form, text="Renomear", style="Section.TLabel").pack(anchor="w")
        ttk.Label(form, text="Novo nome", style="Subtitle.TLabel").pack(anchor="w", pady=(2, 0))
        field = ttk.Entry(form, width=38, font=font(False, 2))
        field.insert(0, name)
        field.pack(fill="x", pady=(10, 16))
        buttons = ttk.Frame(form)
        buttons.pack(fill="x")

        def accept():
            new = field.get().strip()
            if not new:
                field.focus_set()
                return
            if suffix and Path(new).suffix.casefold() != suffix.casefold():
                if not messagebox.askyesno("Alterar extensão?",
                        f"Trocar ou remover {suffix} pode mudar como o arquivo abre. Continuar?",
                        default="no", parent=dialog):
                    return
            dialog.destroy()
            if name != new:
                run_operation("rename", engine.rename_item(old, new), "Renomeando…")

        ttk.Button(buttons, text="Renomear", style="Accent.TButton", command=accept).pack(side="right")
        ttk.Button(buttons, text="Cancelar", command=dialog.destroy).pack(side="right", padx=8)
        dialog.bind("<Return>", lambda _: accept())
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        dialog.update_idletasks()
        root.tk.call("tk::PlaceWindow", dialog, "widget", root)
        dialog.grab_set()
        field.focus_force()
        field.selection_range(0, len(name) - len(suffix))
        field.icursor(len(name) - len(suffix))

    def do_delete(event=None) -> None:
        if current_page[0] is not None:
            return  # atalhos de arquivos não valem nas páginas internas
        if busy[0]:
            return
        paths = selected_paths()
        if not paths:
            set_status("Escolha um ou mais itens para mover para a lixeira.")
            return
        if len(paths) == 1:
            title, text = vm.confirm_delete(paths[0], engine.policy["days"])
        else:
            title = f"Mover {len(paths)} itens para a lixeira?"
            text = ("Os itens selecionados e seu conteúdo sairão da pasta "
                    "em todos os dispositivos. Você poderá restaurá-los "
                    "da lixeira dentro do prazo.")
        if not messagebox.askyesno(title, text, icon="warning"):
            set_status("Nada foi apagado.")
            return

        async def delete_all():
            for path in paths:
                await engine.delete_path(path)
        run_operation("apagar", delete_all(), "Movendo para a lixeira…")

    def do_refresh() -> None:
        run_operation("atualizar", synchronize(worker), "Atualizando…")

    def do_back() -> None:
        if current_page[0] is not None:
            show_files()
        elif search_var.get().strip():
            search_var.set("")
            focus_files()
        elif section.get() != "home":
            navigate("home")
        elif folder[0]:
            folder[0] = folder[0].rsplit("/", 1)[0] \
                if "/" in folder[0] else ""
            search_var.set("")
            refresh()
            focus_files()

    def add_files(paths, destination):
        sources = [Path(path) for path in paths]
        run_operation("adicionar", import_files(engine, sources, destination),
                      f"Importando para {destination or 'Meus arquivos'}…")

    def do_add_file(destination=None) -> None:
        chosen = filedialog.askopenfilenames(title="Escolha arquivos para guardar no cofre")
        if chosen:
            add_files(chosen, folder[0] if destination is None else destination)

    def import_folder(destination=None):
        chosen = filedialog.askdirectory(title="Escolha uma pasta para importar", mustexist=True)
        if chosen:
            add_files([chosen], folder[0] if destination is None else destination)

    def do_new_folder() -> None:
        name = simpledialog.askstring(
            "📁  Nova pasta", "Nome da nova pasta:", parent=root)
        if not name or not name.strip():
            return
        rel = f"{folder[0]}/{name.strip()}" if folder[0] else name.strip()
        run_operation("nova_pasta", engine.mkdir(rel), "Criando pasta…")

    def show_shortcuts() -> None:
        messagebox.showinfo("Atalhos de teclado", vm.shortcut_help_text())

    def change_font(delta: int) -> None:
        font_index[0] = vm.next_font_index(font_index[0], delta)
        font_label.set(f"{vm.font_size(font_index[0])} pt")
        apply_appearance()
        set_status(f"Tamanho da letra: {vm.font_size(font_index[0])}.")

    def set_theme(name: str) -> None:
        theme_name[0] = name
        theme_var.set(name)
        apply_appearance()
        set_status(f"Tema {theme_name[0]} de alto contraste ativado.")

    def toggle_theme() -> None:
        set_theme("escuro" if theme_name[0] == "claro" else "claro")

    view = tk.Menu(settings, tearoff=False)
    settings.configure(menu=view)
    view.add_command(label="Lixeira", command=recycle.open)
    view.add_command(label="Configurações", command=lambda: recycle.open(True))
    view.add_separator()
    view.add_command(label="Aumentar letra", command=lambda: change_font(1))
    view.add_command(label="Diminuir letra", command=lambda: change_font(-1))
    view.add_command(label="Alternar tema claro e escuro", command=toggle_theme)
    view.add_separator()
    view.add_command(label="Atalhos de teclado", command=show_shortcuts, accelerator="F1")
    view.add_separator()
    view.add_command(label="Verificar atualizações",
                     command=lambda: start_update_check(manual=True))
    view.add_separator()
    view.add_command(label="Novidades desta versão", command=lambda: about.open("novidades"))
    view.add_command(label="Sobre o Cofre de Hades", command=about.open)


    thumb = tk.PhotoImage(width=8, height=8)
    thumb_hover = tk.PhotoImage(width=8, height=8)
    style.element_create("Hades.thumb", "image", thumb, ("active", thumb_hover),
                         border=2, sticky="nswe")

    def set_symbol(widget, name, color, size, label=None):
        image = symbol(name, color, size)
        if image:
            widget.symbol = image
            widget.configure(image=image, compound="none" if label is None else "left")
            if label is not None:
                widget.configure(text="  " + label)

    def paint_nav() -> None:
        p = palette()
        active = "" if search_var.get().strip() or current_page[0] else section.get()
        for key, name in zip(sections, ("folder", "pin", "laptopcomputer",
                                        "doc.text", "photo", "play.rectangle")):
            set_symbol(nav[key], name, p["accent"] if key == active else p["muted"],
                       vm.font_size(font_index[0]) + 5, sections[key])

    def apply_appearance() -> None:
        p = palette()
        dark = theme_name[0] == "escuro"
        bg, fg = p["page"], p["text"]
        tint, edge, hover = p["surface"], p["border"], p["hover"]
        accent, ink, soft = p["accent"], p["on_accent"], p["accent_soft"]
        muted, danger = p["muted"], p["danger"]
        theme_state.update(bg=bg, fg=fg, tint=tint, edge=edge, muted=muted,
                           soft=soft, size=vm.font_size(font_index[0]))
        theme = {"suave": muted, "erro": danger}
        size = vm.font_size(font_index[0])
        root.configure(background=bg)
        style.configure(".", background=bg, foreground=fg, font=font(),
                        bordercolor=edge, lightcolor=bg, darkcolor=bg,
                        troughcolor=tint, focuscolor=accent, selectbackground=soft,
                        selectforeground=fg)
        apply_buttons(skin, p, font)
        apply_tabs(style, p, font)

        # Molduras e textos de base.
        style.configure("Navbar.TFrame", background=bg)
        style.configure("Navbar.TLabel", background=bg)
        style.configure("Line.TFrame", background=edge)
        style.configure("Footer.TFrame", background=tint)
        style.configure("Panel.TFrame", background=tint)
        style.configure("Panel.TLabel", background=tint)
        style.configure("Page.TFrame", background=bg)
        style.configure("Muted.TLabel", foreground=muted)
        style.configure("Brand.TLabel", background=bg, font=font(True, 4))
        brand_logo.image = logo(28 + (size - 10) * 2, p)
        brand_logo.configure(image=brand_logo.image)
        style.configure("Caption.TLabel", background=tint, foreground=muted,
                        font=font(True, -2))
        style.configure("Title.TLabel", font=font(True, 9))
        style.configure("Subtitle.TLabel", foreground=muted, font=font(False, 1))
        style.configure("Section.TLabel", font=font(True, 3))
        style.configure("Empty.TLabel", font=font(True, 2), anchor="center", foreground=muted)
        style.configure("Ok.TLabel", background=tint, foreground=p["ok"], font=font(False, -2))
        style.configure("Kbd.TLabel", background=bg, foreground=muted, font=font(False, -1),
                        padding=(5, 0), relief="solid", borderwidth=1, bordercolor=edge)

        # Cartões (borda fina e cantos arredondados).
        skin.card("Card.TFrame", tint, edge, radius=12, padding=(18, 16))
        style.configure("CardCaption.TLabel", background=tint, foreground=muted,
                        font=font(True, -2))
        style.configure("CardTitle.TLabel", background=tint, font=font(True, 2))
        skin.card("Storage.TFrame", bg, edge, radius=10, padding=(14, 12))
        style.configure("StorageTitle.TLabel", background=bg, font=font(True))
        style.configure("StorageText.TLabel", background=bg, foreground=muted,
                        font=font(False, -1))
        skin.card("Hero.TFrame", tint, tint, radius=1, padding=(28, 22))
        style.configure("Hero.TLabel", background=tint, font=font(False, 1))
        style.configure("HeroMuted.TLabel", background=tint, foreground=muted)
        style.configure("HeroTitle.TLabel", background=tint, font=font(True, 10))
        style.configure("Badge.TLabel", background=soft, foreground=accent, font=font(True, -1))

        grid.appearance(font(), dark, accent, fg, bg, card=bg, line=edge, soft=soft,
                        muted=muted)
        info_text.configure(background=tint, foreground=fg, font=font(),
                            width=max(18, 310 // size), selectbackground=soft)
        info_text.tag_configure("name", font=font(True, 4), spacing3=8)
        info_text.tag_configure("key", font=font(True, -1), foreground=muted, spacing1=12)
        info_text.tag_configure("value", spacing1=2, spacing3=4)
        thumb.put(p["border_strong"], to=(0, 0, 8, 8))
        thumb_hover.put(muted, to=(0, 0, 8, 8))

        # Botões de ícone: "fantasma" arredondado, como em barras de sites.
        skin.button("Icon.TButton", bg, bg, fg, p["subtle"], p["subtle"], accent,
                    bg, muted, font(), padding=(8, 6))
        skin.button("On.Icon.TButton", soft, soft, accent, soft, accent, accent,
                    bg, muted, font(), padding=(8, 6))
        # Itens de navegação lateral: pílula ao passar e ao estar ativo.
        skin.button("Nav.TButton", tint, tint, fg, hover, hover, accent, tint, muted,
                    font(), padding=(8, 3))
        skin.button("Action.TButton", tint, tint, fg, hover, hover, accent, tint, muted,
                    font(), padding=(8, 3))
        skin.button("NavDanger.TButton", tint, tint, danger, p["danger_soft"],
                    p["danger_soft"], danger, tint, muted, font(), padding=(8, 3))
        skin.button("Active.TButton", soft, soft, accent, soft, soft, accent, soft,
                    muted, font(True), padding=(8, 3))
        for kind in ("Nav.TButton", "Action.TButton", "NavDanger.TButton", "Active.TButton"):
            style.configure(kind, anchor="w")

        for button, icon in ((folder_button, "folder"), (upload_button, "upload"),
                             (back_button, "back"), (info_button, "info")):
            name = {"folder": "folder.badge.plus", "upload": "arrow.up.doc",
                    "back": "chevron.left", "info": "sidebar.right"}[icon]
            color = ink if button is upload_button else (fg if icon == "folder" else accent)
            if icon == "back":
                color = fg
            normal = symbol(name, color, size + 7) or toolbar_icon(icon, color, size + 8)
            muted_icon = symbol(name, muted, size + 7) or toolbar_icon(icon, muted, size + 8)
            button.icons = (normal, muted_icon)
            label = {"folder": "  Nova pasta", "upload": "  Enviar arquivos"}.get(icon)
            button.configure(image=(normal, "disabled", muted_icon),
                             compound="left" if label else "none")
            if label:
                button.configure(text=label)
        for key, icon in (("abrir", "arrow.up.forward.square"), ("baixar", "arrow.down.circle"),
                          ("fixar", "pin"), ("liberar", "icloud"), ("apagar", "trash")):
            button = action_buttons[key]
            color = danger if key == "apagar" else muted
            set_symbol(button, icon, color, size + 5, button.cget("text").strip())
        set_symbol(sidebar_button, "sidebar.left", fg, size + 8)
        set_symbol(help_button, "questionmark.circle", fg, size + 8)
        set_symbol(magnifier, "magnifyingglass", muted, size + 4)
        set_symbol(clear_button, "xmark.circle.fill", muted, size + 5)
        paint_nav()
        set_symbol(settings_button, "gearshape", muted, size + 5, "Configurações")
        set_symbol(about_button, "info.circle", muted, size + 5, "Sobre")
        set_symbol(trash_button, "trash", muted, size + 5,
                   trash_button.cget("text").replace("🗑", "").strip())

        # Controle segmentado Grade | Lista.
        for key, name in (("grid", "square.grid.2x2"), ("list", "list.bullet")):
            set_symbol(modes[key], name, fg, size + 5)
        view_surface = skin.surface("View.TRadiobutton", (bg, p["border_strong"]), (
            ("selected", (soft, accent)), ("active", (p["subtle"], p["border_strong"]))))
        style.layout("View.TRadiobutton", [(view_surface, {"sticky": "nswe", "children": [
            ("Radiobutton.padding", {"sticky": "nswe", "children": [
                ("Radiobutton.label", {"sticky": "nswe"})]})]})])
        style.configure("View.TRadiobutton", padding=(10, 6), anchor="center")
        style.map("View.TRadiobutton", background=[("selected", soft), ("active", p["subtle"])])

        # Busca em formato de pílula, centralizada na barra superior.
        skin.card("Search.TFrame", p["subtle"], edge, radius=10, padding=(12, 2))
        style.configure("Search.TLabel", background=p["subtle"], foreground=muted)
        style.configure("Search.TEntry", fieldbackground=p["subtle"], borderwidth=0,
                        bordercolor=p["subtle"], lightcolor=p["subtle"], darkcolor=p["subtle"],
                        foreground=fg, insertcolor=fg, padding=4)
        style.map("Search.TEntry", bordercolor=[("focus", p["subtle"])])
        style.configure("Kbd.TLabel", background=p["subtle"])
        skin.button("Search.Icon.TButton", p["subtle"], p["subtle"], muted, hover, hover,
                    accent, p["subtle"], p["subtle"], font(), padding=4)

        for direction in ("Vertical", "Horizontal"):
            scrollbar = direction + ".TScrollbar"
            style.layout(scrollbar, [(scrollbar + ".trough", {"sticky": "nswe", "children": [
                ("Hades.thumb", {"sticky": "nswe", "expand": True})]})])
            style.configure(scrollbar, gripcount=0, width=8, arrowsize=8, borderwidth=0,
                            troughcolor=bg, background=edge, bordercolor=bg,
                            lightcolor=edge, darkcolor=edge)
            style.map(scrollbar, background=[("active", muted)])
        style.configure("Nav.TCheckbutton", background=tint, anchor="w", padding=(10, 3))
        style.map("Nav.TCheckbutton", background=[("active", bg)],
                  foreground=[("active", accent)])

        # Alerta de atualização: cartão laranja, como avisos em sites.
        notice = "#432a13" if dark else "#fff7ed"
        notice_text = "#ffdcac" if dark else "#7c2d12"
        orange = "#ffab45" if dark else "#c2410c"
        on_orange = "#321800" if dark else "#ffffff"
        skin.card("Update.TFrame", notice, "#9a3412" if dark else "#fdba74", radius=10,
                  padding=(14, 4))
        style.configure("Warning.TLabel", background=notice, foreground=orange, font=font(True, 8))
        set_symbol(warning, "exclamationmark.triangle.fill", orange, size + 12)
        style.configure("Update.TLabel", background=notice, foreground=notice_text, font=font(True))
        skin.button("Release.TButton", orange, orange, on_orange,
                    "#ffc478" if dark else "#9a3412", "#ffc478" if dark else "#9a3412",
                    notice_text, notice, notice_text, font(True))
        skin.button("Later.TButton", notice, notice, notice_text,
                    "#633b16" if dark else "#ffedd5", "#633b16" if dark else "#ffedd5",
                    notice_text, notice, notice_text, font(True))

        small = font(False, -1)
        footer_font.configure(family=family, size=size - 1)
        fit_status()
        style.configure("Footer.TLabel", background=tint, font=small, foreground=muted)
        style.layout("Footer.TMenubutton", [("Menubutton.focus", {"sticky": "nswe", "children": [
            ("Menubutton.padding", {"sticky": "nswe", "children": [
                ("Menubutton.indicator", {"side": "right"}),
                ("Menubutton.label", {"side": "left"})]})]})])
        style.layout("Footer.TButton", [("Button.focus", {"sticky": "nswe", "children": [
            ("Button.padding", {"sticky": "nswe", "children": [
                ("Button.label", {"sticky": "nswe"})]})]})])
        for kind in ("Footer.TButton", "Footer.TMenubutton"):
            style.configure(kind, font=small, foreground=muted, background=tint,
                            arrowcolor=muted, arrowsize=8, padding=(6, 4),
                            relief="flat", borderwidth=0)
            style.map(kind, background=[("active", hover), ("!active", tint)],
                      foreground=[("disabled", edge), ("active", accent)],
                      focuscolor=[("focus", accent)])
        set_symbol(refresh_button, "arrow.clockwise", muted, size + 2)

        search_entry.configure(font=font(False, 1))
        style.configure("TEntry", fieldbackground=bg, foreground=fg, insertcolor=fg,
                        padding=6, bordercolor=p["border_strong"], lightcolor=bg, darkcolor=bg)
        style.map("TEntry", bordercolor=[("focus", accent)], lightcolor=[("focus", accent)],
                  darkcolor=[("focus", accent)])
        style.configure("TCombobox", fieldbackground=bg, foreground=fg, arrowcolor=muted,
                        bordercolor=p["border_strong"], lightcolor=bg, darkcolor=bg, padding=5)
        style.configure("TCheckbutton", background=bg, foreground=fg, indicatorcolor=bg,
                        indicatorforeground=ink)
        style.map("TCheckbutton", indicatorcolor=[("selected", accent)],
                  background=[("active", bg)])
        style.configure("TMenubutton", padding=(8, 7), background=tint)
        style.map("TMenubutton", background=[("active", edge)])
        style.configure("Horizontal.TProgressbar", background=accent, troughcolor=p["subtle"],
                        bordercolor=p["subtle"], lightcolor=accent, darkcolor=accent)
        style.configure("Cache.Horizontal.TProgressbar", thickness=6, borderwidth=0)
        style.configure("TSeparator", background=edge)

        # Tabela no estilo de "data table" de sites.
        style.configure("Treeview", font=font(), rowheight=size * 2 + 16,
                        background=bg, foreground=fg, fieldbackground=bg, borderwidth=0)
        style.configure("Treeview.Heading", font=font(True, -1), padding=(10, 8),
                        background=tint, foreground=muted, relief="flat", borderwidth=0)
        style.map("Treeview.Heading", background=[("active", hover)])
        style.map("Treeview", background=[("selected", soft)], foreground=[("selected", fg)])
        tree.tag_configure("alternate", background=tint)
        tree.tag_configure("drop", background=accent, foreground=ink)
        tree.column("estado", width=max(158, size * 14))
        tree.column("tamanho", width=size * 9)
        root.minsize(940 + (size-10)*38, 640 + (size-10)*21)
        recycle.recolor()
        about.recolor()

    # Durante o arraste, mantenha a seleção no item de origem.
    drag = {}

    def clear_selection():
        tree.selection_remove(*tree.selection())
        tree.focus("")
        update_selection()

    def start_drag(event):
        drag.clear()
        if busy[0]:
            return
        if event.widget == grid.canvas:
            iid = grid.hit(event)
            if iid is None:
                clear_selection()
                return
            grid.select(iid)
        else:
            region = tree.identify_region(event.x, event.y)
            if region != "cell":
                if region == "nothing":
                    clear_selection()
                return
            iid = tree.identify_row(event.y)
        item = rows.get(iid)
        if item:
            drag.update(path=item["path"], x=event.x, y=event.y)

    def drop_target(event):
        widget = root.winfo_containing(event.x_root, event.y_root)
        iid = None
        if widget == action_buttons["voltar"] and folder[0]:
            target = folder[0].rpartition("/")[0]
        elif widget in (grid.canvas, tree):
            iid = item_at(widget, event.x_root - widget.winfo_rootx(),
                          event.y_root - widget.winfo_rooty())
            if not iid or not rows[iid]["is_dir"]:
                return None, None
            target = rows[iid]["path"]
        else:
            return None, None
        if not engine.can_move(drag["path"], target):
            return None, None
        return target, iid

    def highlight_drop(iid):
        previous = drag.get("highlight")
        if previous == iid:
            return
        if previous and tree.exists(previous):
            tree.item(previous, tags=drag["tags"])
        grid.redraw()
        drag["highlight"] = iid
        if iid:
            drag["tags"] = tree.item(iid, "tags")
            tree.item(iid, tags=("drop",))

    def drag_motion(event):
        if not drag:
            return
        if not drag.get("active") and max(abs(event.x - drag["x"]),
                                          abs(event.y - drag["y"])) < 5:
            return "break"
        drag["active"] = True
        target, iid = drop_target(event)
        highlight_drop(iid)
        event.widget.configure(cursor="hand2" if target is not None else "arrow")
        if target is None:
            set_status("Arraste até uma pasta ou pressione Esc para cancelar.")
        else:
            set_status(f"Solte para mover para {target or 'Meus arquivos'}.")
        return "break"

    def cancel_drag(event=None):
        if drag.get("active"):
            highlight_drop(None)
            tree.configure(cursor="")
            grid.canvas.configure(cursor="")
            set_status("Movimento cancelado.")
        drag.clear()

    def finish_drag(event):
        if not drag.get("active"):
            drag.clear()
            return
        source = drag["path"]
        target, _ = drop_target(event)
        cancel_drag()
        if target is not None and not busy[0]:
            name = source.rsplit("/", 1)[-1]
            run_operation("mover", engine.move_item(source, target),
                          f"Movendo {name}…")

    def item_at(widget, x, y):
        if widget == grid.canvas:
            return grid.hit(SimpleNamespace(x=x, y=y))
        if widget == tree and tree.identify_region(x, y) == "cell":
            return tree.identify_row(y)
        return None

    context = tk.Menu(root, tearoff=False)

    def show_context(event):
        if busy[0]:
            return "break"
        context_pos[0] = (event.x_root, event.y_root)
        iid = item_at(event.widget, event.x, event.y)
        context.delete(0, "end")
        if iid:
            tree.selection_set(iid)
            tree.focus(iid)
            focus_files()
            update_selection()
            entry = rows[iid]
            context.add_command(label="Abrir", command=do_open)
            if not entry["is_dir"]:
                context.add_command(label="Mostrar na pasta", command=do_reveal)
            context.add_separator()
            context.add_command(label="Copiar", command=do_copy, accelerator="Ctrl+C")
            context.add_command(label="Recortar", command=do_cut, accelerator="Ctrl+X")
            context.add_command(label="Duplicar", command=lambda: do_duplicate(entry["path"]))
            context.add_separator()
            context.add_command(label="Renomear…", command=do_rename, accelerator="F2")
            if entry["is_dir"]:
                context.add_command(label="Adicionar arquivos nesta pasta…",
                                    command=lambda: do_add_file(entry["path"]))
                context.add_command(label="Importar pasta aqui…",
                                    command=lambda: import_folder(entry["path"]))
                if clipboard["paths"]:
                    context.add_command(label="Colar nesta pasta",
                                        command=lambda: do_paste(destination=entry["path"]),
                                        accelerator="Ctrl+V")
            elif entry["state"] == "cloud":
                context.add_command(label="Baixar", command=do_download)
            if not entry["is_dir"] or entry.get("count"):
                context.add_command(label="Desafixar" if entry["state"] == "pinned" else "Fixar",
                                    command=do_pin)
                if entry["state"] in ("cached", "dir"):
                    context.add_command(label="Liberar espaço", command=do_release)
            context.add_separator()
            context.add_command(label="Propriedades",
                                command=lambda: show_item_info(entry["path"]))
            context.add_separator()
            context.add_command(label="Mover para a lixeira…", command=do_delete)
        else:
            context.add_command(label="Adicionar arquivos…", command=do_add_file)
            context.add_command(label="Importar pasta…", command=import_folder)
            context.add_command(label="Nova pasta…", command=do_new_folder)
            context.add_command(label="Atualizar", command=do_refresh)
            if clipboard["paths"]:
                context.add_separator()
                context.add_command(label="Colar", command=do_paste, accelerator="Ctrl+V")
        try:
            context.tk_popup(event.x_root, event.y_root)
        finally:
            context.grab_release()
        return "break"

    def external_target(event):
        widget = event.widget
        iid = item_at(widget, event.x_root - widget.winfo_rootx(),
                      event.y_root - widget.winfo_rooty())
        if iid and rows[iid]["is_dir"]:
            return rows[iid]["path"], iid
        return folder[0], None

    def external_position(event):
        if busy[0]:
            return REFUSE_DROP
        target, iid = external_target(event)
        highlight_drop(iid)
        set_status(f"Solte para copiar para {target or 'Meus arquivos'}.")
        return COPY

    def external_leave(event):
        highlight_drop(None)
        drag.clear()
        if not busy[0]:
            set_status("Pronto.")

    def external_drop(event):
        target, _ = external_target(event)
        external_leave(event)
        if busy[0]:
            return REFUSE_DROP
        paths = root.tk.splitlist(event.data)
        if not paths or not all(Path(path).is_absolute() for path in paths):
            set_status("Solte arquivos locais do computador.")
            return REFUSE_DROP
        add_files(paths, target)
        return COPY

    surfaces = (grid.canvas, tree, empty_label)
    for surface in surfaces:
        surface.bind("<Button-3>", show_context)
        if platform.system() == "Darwin":
            surface.bind("<Button-2>", show_context)
            surface.bind("<Control-Button-1>", show_context)
    try:
        from tkinterdnd2 import COPY, DND_FILES, REFUSE_DROP, TkinterDnD
        TkinterDnD.require(root)
        for surface in surfaces:
            surface.drop_target_register(DND_FILES)
            surface.dnd_bind("<<DropEnter>>", external_position)
            surface.dnd_bind("<<DropPosition>>", external_position)
            surface.dnd_bind("<<DropLeave>>", external_leave)
            surface.dnd_bind("<<Drop>>", external_drop)
    except (ImportError, RuntimeError, tk.TclError) as exc:
        log(f"Arraste externo indisponível. Use Adicionar arquivo. {exc}")

    def grid_cursor(event):
        if not drag:
            grid.canvas.configure(cursor="hand2" if grid.hit(event) else "")

    grid.canvas.bind("<Motion>", grid_cursor, add="+")
    grid.canvas.bind("<ButtonPress-1>", start_drag)
    grid.canvas.bind("<B1-Motion>", drag_motion)
    grid.canvas.bind("<ButtonRelease-1>", finish_drag)
    grid.canvas.bind("<Escape>", cancel_drag)
    grid.canvas.bind("<Return>", lambda _: do_open())
    grid.canvas.bind("<Double-Button-1>", lambda e: do_open() if grid.hit(e) else None)
    tree.bind("<ButtonPress-1>", start_drag)
    tree.bind("<B1-Motion>", drag_motion)
    tree.bind("<ButtonRelease-1>", finish_drag)
    tree.bind("<Escape>", cancel_drag)
    tree.bind("<<TreeviewSelect>>", update_selection)
    search_entry.bind("<Escape>", lambda _: search_var.set(""))
    search_entry.bind("<Return>", lambda _: focus_files())
    if platform.system() == "Darwin":
        root.bind("<Command-1>", lambda _: modes["grid"].invoke())
        root.bind("<Command-2>", lambda _: modes["list"].invoke())
        root.bind("<Command-i>", lambda _: toggle_details())
        root.bind("<Command-f>", lambda _: search_entry.focus_set())
        root.bind("<Command-r>", lambda _: do_refresh())
        root.bind("<Command-Up>", lambda _: do_back())
        root.bind("<Command-a>", select_all)
        root.bind("<Command-c>", do_copy)
        root.bind("<Command-x>", do_cut)
        root.bind("<Command-v>", do_paste)

    # ---------- teclado ----------
    tree.bind("<Double-Button-1>", lambda e: do_open() if tree.identify_row(e.y) else None)
    tree.bind("<Return>", lambda _e: do_open())
    for surface in (tree, grid.canvas):
        surface.bind("<F2>", do_rename)
    root.bind("<Control-f>", lambda _e: search_entry.focus_set())
    root.bind("<Control-a>", select_all)
    root.bind("<Control-c>", do_copy)
    root.bind("<Control-x>", do_cut)
    root.bind("<Control-v>", do_paste)
    root.bind("<F5>", lambda _e: do_refresh())
    root.bind("<Control-r>", lambda _e: do_refresh())
    root.bind("<Control-d>", lambda _e: do_download())
    root.bind("<Control-p>", lambda _e: do_pin())
    root.bind("<Control-e>", lambda _e: do_release())
    def backspace(event):
        if event.widget == search_entry or text_widget_focused(event):
            return
        if not busy[0]:
            do_back()
        return "break"

    root.bind("<BackSpace>", backspace)
    root.bind("<Delete>", do_delete)
    if platform.system() == "Darwin":
        root.bind("<Command-BackSpace>", do_delete)
        root.bind("<Command-Delete>", do_delete)
    root.bind("<Alt-Up>", lambda _e: do_back())
    root.bind("<F1>", lambda _e: show_shortcuts())
    root.bind("<Control-plus>", lambda _e: change_font(1))
    root.bind("<Control-equal>", lambda _e: change_font(1))
    root.bind("<Control-minus>", lambda _e: change_font(-1))
    search_var.trace_add("write", lambda *_a: refresh(announce=False))

    exit_pending = threading.Event()
    closing = False

    def sync_status(text):
        sync_label.set(text)
        if native:
            native.update(text)

    def show_window():
        if closing:
            return
        root.deiconify()
        if native:
            native.activate()
        root.lift()
        focus_files()

    def hide_window():
        if native:
            root.withdraw()
        else:
            root.iconify()

    def shutdown():
        nonlocal closing
        if closing:
            return
        closing = True
        if native:
            native.close()
        worker.close()
        root.destroy()

    def request_exit():
        if busy[0]:
            exit_pending.set()
            sync_status("Encerrando após a operação…")
            return
        shutdown()

    def request_logout():
        show_window()
        if busy[0]:
            set_status("Aguarde a operação terminar para sair da conta.")
            return
        set_busy(True, "Aguardando confirmação…")
        confirmed = messagebox.askyesno(
            "Sair do Telegram e encerrar?",
            "A sessão do Telegram neste computador será encerrada. "
            "Arquivos do cofre e cópias locais serão mantidos. "
            "Para entrar novamente, abra o Cofre e leia o QR Code pelo Telegram.",
            default="no", parent=root,
        )
        set_busy(False)
        if confirmed:
            run_operation("logout", sign_out(worker), "Saindo do Telegram…")

        else:
            set_status("Saída cancelada.")
            if exit_pending.is_set():
                shutdown()

    def periodic_sync():
        if closing:
            return
        if not drag and not busy[0] and not exit_pending.is_set() and root.grab_current() is None:
            run_operation("auto", synchronize(worker), "Sincronizando…")
        root.after(SYNC_INTERVAL_MS, periodic_sync)

    commands = [
        ("Abrir Cofre de Hades", show_window),
        ("Manter em segundo plano", hide_window),
        ("Sincronizar agora", do_refresh),
        ("", None),
        ("Encerrar o Cofre", request_exit),
        ("Sair do Telegram e encerrar…", request_logout),
    ]
    for label, command in commands[1:]:
        if command is None:
            session_menu.add_separator()
        else:
            session_menu.add_command(label=label, command=command)

    if mac:
        session_menu.add_separator()
        session_menu.add_checkbutton(label="Iniciar ao entrar no Mac", variable=login,
                                     command=toggle_login)
        try:
            native = setup_menu(commands)
        except Exception as exc:
            log(f"Menu do Mac indisponível. A janela será minimizada. {exc}")
        root.createcommand("::tk::mac::ReopenApplication", show_window)
        root.createcommand("tkAboutDialog", lambda: about.open())
        root.createcommand("::tk::mac::Quit", lambda: root.after_idle(request_exit))
        root.bind("<Command-w>", lambda _: hide_window())
        root.bind("<Command-q>", lambda _: root.after_idle(request_exit))

    root.protocol("WM_DELETE_WINDOW", hide_window)
    root.after(SYNC_INTERVAL_MS, periodic_sync)
    apply_appearance()
    refresh()
    set_status("Clique com o botão direito para ver opções.")
    focus_files()
    root.after(120, poll_done)
    # Verificação automática de atualização: em segundo plano, no
    # máximo 1×/dia, silenciosa se não houver rede ou versão nova.
    root.after(1500, lambda: start_update_check(manual=False))
    log("interface gráfica aberta")
    root.mainloop()
    return 0
