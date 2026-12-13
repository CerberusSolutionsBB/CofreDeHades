"""Interface gráfica do Cofre de Hades (Tkinter, v0.3).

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
import shutil
import threading
from pathlib import Path

from . import viewmodel as vm
from .cli import log, open_engine, open_with_default_app, record_status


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

    def __init__(self, args, password: str):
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
                self.args, vault_password=self.password, interactive=False
            )
            self.engine, self.cfg, self.sync_dir, _ = \
                await self._context.__aenter__()

        try:
            self.loop.run_until_complete(enter())
        except BaseException as exc:  # noqa: BLE001 - mostrado na janela
            self.error = exc
            self._ready.set()
            return
        self._ready.set()
        self.loop.run_forever()

    def start(self, timeout: float = 180) -> bool:
        self._thread.start()
        return self._ready.wait(timeout) and self.error is None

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
            except Exception:
                pass
        self.loop.call_soon_threadsafe(self.loop.stop)


def run_gui(args) -> int:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, simpledialog, ttk
    except ImportError:
        print(tkinter_missing_message())
        return 2

    root = tk.Tk()
    root.title("Cofre de Hades")
    root.minsize(760, 520)
    root.geometry("920x620")

    font_index = [vm.DEFAULT_FONT_INDEX]
    theme_name = ["claro"]

    def font(bold: bool = False, bigger: int = 0):
        size = vm.font_size(font_index[0]) + bigger
        return ("TkDefaultFont", size, "bold" if bold else "normal")

    # ---------- senha do cofre ----------
    password_holder: dict[str, str | None] = {"value": None}
    dialog = tk.Toplevel(root)
    dialog.title("Abrir o Cofre de Hades")
    dialog.transient(root)
    dialog.grab_set()
    tk.Label(
        dialog,
        text="Digite a senha do cofre para abrir seus arquivos.",
        font=font(), wraplength=420, justify="left",
    ).pack(padx=20, pady=(20, 8), anchor="w")
    tk.Label(dialog, text="Senha do cofre:", font=font()).pack(
        padx=20, anchor="w")
    password_entry = tk.Entry(dialog, show="•", font=font(), width=36)
    password_entry.pack(padx=20, pady=(4, 16), ipady=6)
    buttons = tk.Frame(dialog)
    buttons.pack(padx=20, pady=(0, 20), anchor="e")

    def confirm_password() -> None:
        password_holder["value"] = password_entry.get()
        dialog.destroy()

    def cancel_password() -> None:
        password_holder["value"] = None
        dialog.destroy()

    tk.Button(buttons, text="Cancelar", font=font(), padx=16, pady=8,
              command=cancel_password).pack(side="left", padx=(0, 10))
    tk.Button(buttons, text="Abrir o cofre", font=font(bold=True),
              padx=16, pady=8, command=confirm_password).pack(side="left")
    dialog.bind("<Return>", lambda _e: confirm_password())
    dialog.bind("<Escape>", lambda _e: cancel_password())
    password_entry.focus_set()
    root.withdraw()
    root.wait_window(dialog)
    if not password_holder["value"]:
        root.destroy()
        return 0
    root.deiconify()

    status_var = tk.StringVar(value="Conectando e abrindo o cofre…")
    worker = EngineThread(args, password_holder["value"])
    if not worker.start():
        message = (
            str(worker.error) if worker.error
            else "Demorou demais para conectar. Tente de novo."
        )
        messagebox.showerror("Não consegui abrir o cofre", message)
        root.destroy()
        return 2
    engine = worker.engine
    done: queue.Queue = queue.Queue()
    folder = [""]
    rows: dict[str, dict] = {}
    busy = [False]

    # ---------- estrutura da janela (ordem lógica de tabulação) ----------
    header = tk.Frame(root)
    header.pack(fill="x", padx=16, pady=(14, 4))
    title_label = tk.Label(header, text="Cofre de Hades", font=font(True, 6))
    title_label.pack(side="left")
    breadcrumb_var = tk.StringVar(value=vm.breadcrumb(""))
    tk.Label(header, textvariable=breadcrumb_var, font=font()).pack(
        side="left", padx=(16, 0))

    search_frame = tk.Frame(root)
    search_frame.pack(fill="x", padx=16, pady=6)
    tk.Label(search_frame, text="Buscar nesta pasta:", font=font()).pack(
        side="left")
    search_var = tk.StringVar()
    search_entry = tk.Entry(search_frame, textvariable=search_var,
                            font=font())
    search_entry.pack(side="left", fill="x", expand=True, padx=10, ipady=6)
    clear_button = tk.Button(
        search_frame, text="Limpar busca", font=font(), padx=12, pady=6,
        command=lambda: search_var.set(""))
    clear_button.pack(side="left")
    search_info_var = tk.StringVar(value="")
    tk.Label(root, textvariable=search_info_var, font=font()).pack(
        anchor="w", padx=16)

    tree_frame = tk.Frame(root)
    tree_frame.pack(fill="both", expand=True, padx=16, pady=6)
    style = ttk.Style(root)
    tree = ttk.Treeview(
        tree_frame, columns=("estado", "tamanho"), show="tree headings",
        selectmode="browse")
    tree.heading("#0", text="Nome")
    tree.heading("estado", text="Onde está")
    tree.heading("tamanho", text="Tamanho")
    tree.column("#0", width=420, stretch=True)
    tree.column("estado", width=210, stretch=False)
    tree.column("tamanho", width=130, stretch=False)
    scrollbar = ttk.Scrollbar(tree_frame, orient="vertical",
                              command=tree.yview)
    tree.configure(yscrollcommand=scrollbar.set)
    tree.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    empty_var = tk.StringVar(value="")
    empty_label = tk.Label(root, textvariable=empty_var, font=font(),
                           justify="center")
    empty_label.pack(pady=4)

    actions = tk.Frame(root)
    actions.pack(fill="x", padx=16, pady=6)
    action_buttons: dict[str, tk.Button] = {}

    def add_button(key: str, text: str, command, primary: bool = False):
        button = tk.Button(
            actions, text=text, font=font(bold=primary),
            padx=14, pady=10, command=command)
        button.pack(side="left", padx=(0, 8), pady=4)
        action_buttons[key] = button
        return button

    # ---------- operações ----------
    def set_status(text: str) -> None:
        status_var.set(text)

    def set_busy(value: bool, text: str = "") -> None:
        busy[0] = value
        for button in action_buttons.values():
            button.configure(state="disabled" if value else "normal")
        if value:
            progress.start(12)
            set_status(text or "Trabalhando…")
        else:
            progress.stop()

    def selected() -> dict | None:
        selection = tree.selection()
        if not selection:
            set_status("Escolha um item da lista primeiro (setas ↑ ↓).")
            return None
        return rows.get(selection[0])

    def refresh(announce: bool = True) -> None:
        entries = engine.list_entries(folder[0])
        query = search_var.get()
        visible = vm.filter_entries(entries, query)
        tree.delete(*tree.get_children())
        rows.clear()
        for entry in visible:
            row = vm.entry_row(entry)
            iid = tree.insert(
                "", "end", text=row["name"],
                values=(row["state_label"], row["detail"]))
            rows[iid] = {**entry, **row}
        breadcrumb_var.set(vm.breadcrumb(folder[0]))
        search_info_var.set(
            vm.search_result_text(query, len(visible), folder[0]))
        empty_var.set(
            vm.empty_state_text(folder[0], query) if not visible else "")
        info = engine.cache_info()
        cache_var.set(vm.cache_text(info))
        cache_bar.configure(value=vm.cache_fraction(info) * 100)
        children = tree.get_children()
        if children:
            tree.selection_set(children[0])
            tree.focus(children[0])
        if announce:
            set_status(
                f"{len(visible)} item(ns) em "
                f"{'/' + folder[0] if folder[0] else 'raiz do cofre'}.")

    def run_operation(tag: str, coro, working: str) -> None:
        if busy[0]:
            set_status("Espere a operação atual terminar.")
            return
        set_busy(True, working)
        worker.submit(coro, done, tag)

    def poll_done() -> None:
        try:
            while True:
                tag, ok, result = done.get_nowait()
                set_busy(False)
                if not ok:
                    set_status(f"Não deu certo: {result}")
                    messagebox.showerror("Não deu certo", str(result))
                else:
                    messages = {
                        "atualizar": "Lista atualizada.",
                        "baixar": "Arquivo baixado para este computador.",
                        "abrir": "Arquivo aberto.",
                        "fixar": "Pronto: fixado neste computador.",
                        "desafixar": "Pronto: desafixado (continua no cofre).",
                        "liberar": "Espaço liberado. O arquivo continua "
                                   "guardado no cofre.",
                        "apagar": "Apagado do cofre.",
                        "adicionar": "Arquivo guardado no cofre.",
                        "nova_pasta": "Pasta criada.",
                    }
                    set_status(messages.get(tag, "Pronto."))
                    if tag == "abrir" and isinstance(result, Path):
                        open_with_default_app(result)
                refresh(announce=False)
        except queue.Empty:
            pass
        root.after(120, poll_done)

    def do_open() -> None:
        entry = selected()
        if entry is None:
            return
        if entry["is_dir"]:
            folder[0] = entry["path"]
            search_var.set("")
            refresh()
            tree.focus_set()
            return
        run_operation("abrir", engine.materialize(entry["path"]),
                      f"Baixando e abrindo “{entry['name']}”…")

    def do_download() -> None:
        entry = selected()
        if entry is None or entry["is_dir"]:
            if entry is not None:
                set_status("Pasta não baixa de uma vez; abra a pasta e "
                           "baixe os arquivos, ou use Fixar.")
            return
        run_operation("baixar", engine.materialize(entry["path"]),
                      f"Baixando “{entry['name']}”…")

    def do_pin() -> None:
        entry = selected()
        if entry is None:
            return
        pinned = entry["state"] == "pinned"
        title, text = vm.confirm_pin(entry["name"], pinned)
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
        entry = selected()
        if entry is None:
            return
        title, text = vm.confirm_release_space(entry["name"])
        if not messagebox.askyesno(title, text):
            return

        async def release():
            engine.evict(entry["path"])
        run_operation("liberar", release(), "Liberando espaço…")

    def do_delete() -> None:
        entry = selected()
        if entry is None:
            return
        title, text = vm.confirm_delete(entry["name"])
        if not messagebox.askyesno(title, text, icon="warning"):
            set_status("Nada foi apagado.")
            return
        run_operation("apagar", engine.delete_path(entry["path"]),
                      f"Apagando “{entry['name']}” do cofre…")

    def do_refresh() -> None:
        run_operation("atualizar", engine.sync_once(), "Atualizando…")

    def do_back() -> None:
        if folder[0]:
            folder[0] = folder[0].rsplit("/", 1)[0] \
                if "/" in folder[0] else ""
            search_var.set("")
            refresh()
            tree.focus_set()

    def do_add_file() -> None:
        chosen = filedialog.askopenfilename(
            title="Escolha um arquivo para guardar no cofre")
        if not chosen:
            return
        source = Path(chosen)
        rel = f"{folder[0]}/{source.name}" if folder[0] else source.name

        async def add() -> None:
            dest = engine.sync_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
            await engine.upload_local_path(rel)

        run_operation("adicionar", add(),
                      f"Guardando “{source.name}” no cofre…")

    def do_new_folder() -> None:
        name = simpledialog.askstring(
            "Nova pasta", "Nome da nova pasta:", parent=root)
        if not name or not name.strip():
            return
        rel = f"{folder[0]}/{name.strip()}" if folder[0] else name.strip()
        run_operation("nova_pasta", engine.mkdir(rel), "Criando pasta…")

    def show_shortcuts() -> None:
        messagebox.showinfo("Atalhos de teclado", vm.shortcut_help_text())

    def change_font(delta: int) -> None:
        font_index[0] = vm.next_font_index(font_index[0], delta)
        apply_appearance()
        set_status(f"Tamanho da letra: {vm.font_size(font_index[0])}.")

    def toggle_theme() -> None:
        theme_name[0] = "escuro" if theme_name[0] == "claro" else "claro"
        apply_appearance()
        set_status(f"Tema {theme_name[0]} de alto contraste ativado.")

    add_button("voltar", "← Voltar (Alt+↑)", do_back)
    add_button("abrir", "Abrir (Enter)", do_open, primary=True)
    add_button("baixar", "Baixar (Ctrl+D)", do_download)
    add_button("fixar", "Fixar / Desafixar (Ctrl+P)", do_pin)
    add_button("liberar", "Liberar espaço (Ctrl+E)", do_release)
    add_button("adicionar", "Adicionar arquivo…", do_add_file)
    add_button("nova_pasta", "Nova pasta", do_new_folder)
    add_button("atualizar", "Atualizar (F5)", do_refresh)
    add_button("apagar", "Apagar do cofre", do_delete)

    tools = tk.Frame(root)
    tools.pack(fill="x", padx=16, pady=(0, 4))
    tk.Button(tools, text="Letra maior (Ctrl++)", font=font(), padx=12,
              pady=8, command=lambda: change_font(1)).pack(
                  side="left", padx=(0, 8))
    tk.Button(tools, text="Letra menor (Ctrl+-)", font=font(), padx=12,
              pady=8, command=lambda: change_font(-1)).pack(
                  side="left", padx=(0, 8))
    tk.Button(tools, text="Tema claro/escuro", font=font(), padx=12,
              pady=8, command=toggle_theme).pack(side="left", padx=(0, 8))
    tk.Button(tools, text="Atalhos de teclado (F1)", font=font(), padx=12,
              pady=8, command=show_shortcuts).pack(side="left")

    cache_var = tk.StringVar(value="")
    tk.Label(root, textvariable=cache_var, font=font()).pack(
        anchor="w", padx=16, pady=(6, 2))
    cache_bar = ttk.Progressbar(root, maximum=100)
    cache_bar.pack(fill="x", padx=16, pady=(0, 6))

    progress = ttk.Progressbar(root, mode="indeterminate")
    progress.pack(fill="x", padx=16, pady=(0, 4))
    status_label = tk.Label(
        root, textvariable=status_var, font=font(bold=True),
        anchor="w", relief="sunken", padx=10, pady=8)
    status_label.pack(fill="x", padx=16, pady=(0, 14))

    def apply_appearance() -> None:
        theme = vm.THEMES[theme_name[0]]
        size = vm.font_size(font_index[0])
        style.configure(
            "Treeview", font=("TkDefaultFont", size),
            rowheight=max(30, size * 2 + 8),
            background=theme["fundo"], foreground=theme["texto"],
            fieldbackground=theme["fundo"])
        style.configure(
            "Treeview.Heading", font=("TkDefaultFont", size, "bold"),
            background=theme["fundo"], foreground=theme["texto"])
        style.map(
            "Treeview",
            background=[("selected", theme["selecao"])],
            foreground=[("selected", theme["selecao_texto"])])
        root.configure(background=theme["fundo"])
        for widget in root.winfo_children():
            _paint(widget, theme)

    def _paint(widget, theme) -> None:
        try:
            if isinstance(widget, (tk.Frame, tk.Label)):
                widget.configure(background=theme["fundo"],
                                 foreground=theme["texto"])
            elif isinstance(widget, tk.Button):
                widget.configure(
                    background=theme["fundo"], foreground=theme["texto"],
                    activebackground=theme["destaque"],
                    activeforeground=theme["destaque_texto"],
                    highlightthickness=2,
                    highlightcolor=theme["destaque"])
            elif isinstance(widget, tk.Entry):
                widget.configure(
                    background=theme["fundo"], foreground=theme["texto"],
                    insertbackground=theme["texto"],
                    highlightthickness=2,
                    highlightcolor=theme["destaque"])
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            _paint(child, theme)

    # ---------- teclado ----------
    tree.bind("<Double-Button-1>", lambda _e: do_open())
    tree.bind("<Return>", lambda _e: do_open())
    root.bind("<Control-f>", lambda _e: search_entry.focus_set())
    root.bind("<F5>", lambda _e: do_refresh())
    root.bind("<Control-r>", lambda _e: do_refresh())
    root.bind("<Control-d>", lambda _e: do_download())
    root.bind("<Control-p>", lambda _e: do_pin())
    root.bind("<Control-e>", lambda _e: do_release())
    root.bind("<Alt-Up>", lambda _e: do_back())
    root.bind("<F1>", lambda _e: show_shortcuts())
    root.bind("<Control-plus>", lambda _e: change_font(1))
    root.bind("<Control-equal>", lambda _e: change_font(1))
    root.bind("<Control-minus>", lambda _e: change_font(-1))
    search_var.trace_add("write", lambda *_a: refresh(announce=False))

    def on_close() -> None:
        try:
            record_status(engine, worker.cfg, worker.sync_dir, {})
        except Exception:
            pass
        worker.close()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    apply_appearance()
    refresh()
    set_status("Cofre aberto. Use as setas para escolher e Enter para abrir.")
    tree.focus_set()
    root.after(120, poll_done)
    log("interface gráfica aberta")
    root.mainloop()
    return 0
