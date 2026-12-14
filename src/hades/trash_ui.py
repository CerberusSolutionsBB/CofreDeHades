"""Janela da lixeira, histórico e preferências de retenção."""
from datetime import datetime
import math
import time
import tkinter as tk
from tkinter import messagebox, ttk

from .config import format_size
from .filegrid import auto_scroll
from .trash import deadline, DAY


def stamp(timestamp):
    return datetime.fromtimestamp(timestamp).strftime("%d/%m/%Y %H:%M")


def expiration(item, policy):
    if item.get("pending"):
        return "Exclusão pendente"
    end = deadline(item, policy)
    if not end:
        return "Nunca"
    days = math.ceil((end - time.time()) / DAY)
    if days <= 0:
        return "Na próxima sincronização"
    return f"{stamp(end)} · {days} dia" + ("s" if days > 1 else "")


def report_text(report):
    if report.get("pending"):
        return (f"{report['path']} — Exclusão pendente. Nova tentativa na próxima "
                f"sincronização. {report.get('error', '')}")
    local = ("Caminhos ainda ocupados ou reutilizados: " + str(report["local_remaining"])
             if report["local_remaining"] else "Caminhos dos arquivos ausentes do cache.")
    return "\n".join([
        report["path"], f"Exclusão concluída em {stamp(report['finished_at'])}",
        f"Tamanho original: {format_size(report['size'])}",
        "Removido da lixeira e publicado para os outros dispositivos.",
        f"Dispositivo que executou a exclusão: {report['device'][:8]}",
        local, f"Mensagens de conteúdo com ausência verificada no Telegram: {report['verified']}",
        f"Conteúdos compartilhados preservados: {report['shared']}",
        "A verificação não inclui cópias externas, backups ou dispositivos offline.",
    ])


class TrashWindow:
    """Páginas internas "Lixeira" e "Configurações" da janela principal.

    Nada abre em janela separada: as páginas são montadas uma vez dentro de
    `host` e exibidas por `show(frame)`, que esconde a lista de arquivos.
    """

    def __init__(self, root, engine, submit, busy,
                 update_check_cmd=None, update_auto_var=None, toggle_update_auto=None,
                 host=None, show=None, extras=None):
        self.root, self.engine, self.submit, self.busy = root, engine, submit, busy
        self.update_check_cmd = update_check_cmd
        self.update_auto_var = update_auto_var
        self.toggle_update_auto = toggle_update_auto
        self.host, self.show, self.extras = host, show, extras or {}
        self.window = None  # página da lixeira (mantém o nome por compatibilidade)
        self.settings_page = None

    def open(self, settings=False):
        if self.window is None or not self.window.winfo_exists():
            self.build()
        self.load_policy()
        self.refresh()
        self.show(self.settings_page if settings else self.window,
                  "settings" if settings else "trash")

    @staticmethod
    def heading(parent, title, subtitle):
        top = ttk.Frame(parent, padding=(28, 22, 28, 8))
        top.pack(fill="x")
        ttk.Label(top, text=title, style="Title.TLabel").pack(anchor="w")
        ttk.Label(top, text=subtitle, style="Subtitle.TLabel").pack(anchor="w", pady=(2, 0))
        return top

    def build(self):
        # ---------- página Lixeira ----------
        page = self.window = ttk.Frame(self.host)
        self.heading(page, "Lixeira", "Itens apagados ficam aqui até o prazo de retenção. "
                     "Restaure ou exclua de vez.")
        self.book = ttk.Notebook(page)
        self.book.pack(fill="both", expand=True, padx=24, pady=(8, 18))
        trash = ttk.Frame(self.book, padding=(8, 16))
        history = ttk.Frame(self.book, padding=(8, 16))
        self.book.add(trash, text="Itens na lixeira")
        self.book.add(history, text="Histórico de exclusões")
        self.summary = ttk.Label(trash, style="Muted.TLabel")
        self.summary.pack(anchor="w", pady=(0, 12))
        actions = ttk.Frame(trash)
        actions.pack(side="bottom", fill="x", pady=(12, 0))
        for title, callback, kind in [
            ("Restaurar", self.restore, "Accent.TButton"),
            ("Restaurar em…", self.choose_folder, "TButton"),
        ]:
            ttk.Button(actions, text=title, style=kind, command=callback).pack(
                side="left", padx=(0, 8))
        for title, callback in [("Esvaziar lixeira…", self.empty),
                                ("Excluir definitivamente…", self.purge)]:
            ttk.Button(actions, text=title, style="Danger.TButton", command=callback).pack(
                side="right", padx=(8, 0))
        self.items = self.table(trash, ("Caminho original", "Tamanho", "Movido em", "Exclusão definitiva"))
        self.items.bind("<Double-Button-1>", lambda e: self.restore() if self.items.identify_row(e.y) else None)
        note = ttk.Label(history, text="Selecione um registro para consultar a verificação da exclusão.",
                         style="Muted.TLabel")
        note.pack(anchor="w", pady=(0, 8))
        ttk.Button(history, text="Ver relatório", command=self.show_report).pack(
            side="bottom", anchor="w", pady=(12, 0))
        self.history = self.table(history, ("Caminho original", "Tamanho", "Excluído em", "Mensagens verificadas"))
        self.history.bind("<Double-Button-1>", lambda _: self.show_report())

        # ---------- página Configurações ----------
        outer = self.settings_page = ttk.Frame(self.host)
        self.heading(outer, "Configurações", "Preferências deste computador e regras "
                     "do cofre compartilhadas entre os dispositivos.")
        ttk.Frame(outer, style="Line.TFrame", height=1).pack(fill="x", padx=28, pady=(10, 0))
        self.canvas = canvas = tk.Canvas(outer, highlightthickness=0, borderwidth=0)
        auto_scroll(canvas)
        canvas.pack(fill="both", expand=True)
        body = ttk.Frame(canvas, padding=(28, 4, 28, 24))
        window = canvas.create_window(0, 0, window=body, anchor="nw")
        body.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))

        def wheel(event):
            if canvas.winfo_ismapped():
                canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")
        outer.bind("<Enter>", lambda _: outer.bind_all("<MouseWheel>", wheel))
        outer.bind("<Leave>", lambda _: outer.unbind_all("<MouseWheel>"))
        self.recolor()

        def section(title, description):
            row = ttk.Frame(body, padding=(0, 20))
            row.pack(fill="x")
            row.columnconfigure(1, weight=1)
            left = ttk.Frame(row, width=280)
            left.grid(row=0, column=0, sticky="nw", padx=(0, 32))
            ttk.Label(left, text=title, style="Section.TLabel").pack(anchor="w")
            ttk.Label(left, text=description, style="Muted.TLabel", wraplength=260,
                      justify="left").pack(anchor="w", pady=(4, 0))
            right = ttk.Frame(row)
            right.grid(row=0, column=1, sticky="nwe")
            ttk.Frame(body, style="Line.TFrame", height=1).pack(fill="x")
            return right

        extras = self.extras
        if "theme_var" in extras:
            look = section("Aparência", "Tema e tamanho da letra desta janela. "
                           "Os dois têm alto contraste.")
            ttk.Label(look, text="Tema", font=extras["font"](True)).pack(anchor="w")
            themes = ttk.Frame(look)
            themes.pack(anchor="w", pady=(6, 14))
            for value, label in (("claro", "Claro"), ("escuro", "Escuro")):
                ttk.Radiobutton(themes, text=label, value=value, variable=extras["theme_var"],
                                style="View.TRadiobutton", command=extras["set_theme"]).pack(
                    side="left", padx=(0, 6))
            ttk.Label(look, text="Tamanho da letra", font=extras["font"](True)).pack(anchor="w")
            sizes = ttk.Frame(look)
            sizes.pack(anchor="w", pady=(6, 0))
            ttk.Button(sizes, text="A−", command=lambda: extras["change_font"](-1)).pack(side="left")
            ttk.Label(sizes, textvariable=extras["font_label"], width=8,
                      anchor="center").pack(side="left", padx=6)
            ttk.Button(sizes, text="A+", command=lambda: extras["change_font"](1)).pack(side="left")

        self.days = tk.StringVar()
        self.auto = tk.BooleanVar()
        self.warn = tk.BooleanVar()
        self.confirm = tk.BooleanVar()
        config = section("Lixeira", "Por quanto tempo os itens apagados ficam guardados. "
                         "Vale para todos os dispositivos do cofre.")
        ttk.Checkbutton(config, text="Excluir automaticamente após o prazo",
                        variable=self.auto, command=self.toggle).pack(anchor="w", pady=(0, 6))
        line = ttk.Frame(config)
        line.pack(anchor="w", pady=8)
        ttk.Label(line, text="Manter por").pack(side="left")
        self.field = ttk.Combobox(line, values=(7, 15, 30, 60, 90), textvariable=self.days, width=8)
        self.field.pack(side="left", padx=8)
        ttk.Label(line, text="dias", style="Muted.TLabel").pack(side="left")
        ttk.Checkbutton(config, text="Avisar nas últimas 24 horas antes da exclusão automática",
                        variable=self.warn).pack(anchor="w", pady=6)
        ttk.Checkbutton(config, text="Pedir confirmação ao esvaziar a lixeira",
                        variable=self.confirm).pack(anchor="w", pady=6)
        ttk.Label(config, text="Desative a exclusão automática para guardar por tempo "
                  "indeterminado. O prazo conta desde a entrada na lixeira.",
                  style="Muted.TLabel", wraplength=520, justify="left").pack(anchor="w", pady=(6, 12))
        ttk.Button(config, text="Salvar regras da lixeira", style="Accent.TButton",
                   command=self.save).pack(anchor="w")

        if self.update_check_cmd is not None:
            updates = section("Atualizações", "O Cofre consulta o GitHub e só avisa; "
                              "baixar e instalar é sempre manual.")
            if self.update_auto_var is not None:
                ttk.Checkbutton(updates, text="Verificar atualização ao abrir (1 vez por dia)",
                                variable=self.update_auto_var,
                                command=self.toggle_update_auto).pack(anchor="w", pady=(0, 10))
            ttk.Button(updates, text="Verificar atualizações agora",
                       command=self.update_check_cmd).pack(anchor="w")

        if "ubuntu" in extras:
            extras["ubuntu"](section)

        if "login_var" in extras:
            start = section("Inicialização", "Abrir o Cofre em segundo plano quando você "
                            "entrar no Mac, mantendo a sincronização.")
            ttk.Checkbutton(start, text="Iniciar ao entrar no Mac", variable=extras["login_var"],
                            command=extras["toggle_login"]).pack(anchor="w")

        if "logout" in extras:
            session = section("Sessão", "Encerre o aplicativo ou desconecte este computador "
                              "do Telegram. Os arquivos do cofre são mantidos.")
            ttk.Button(session, text="Encerrar o Cofre", command=extras["quit"]).pack(
                anchor="w", pady=(0, 8))
            ttk.Button(session, text="Sair do Telegram e encerrar…", style="Danger.TButton",
                       command=extras["logout"]).pack(anchor="w")

    def recolor(self):
        if getattr(self, "canvas", None) is not None and self.canvas.winfo_exists():
            self.canvas.configure(background=ttk.Style(self.canvas).lookup(".", "background"))

    def table(self, parent, labels):
        tree = ttk.Treeview(parent, columns=labels, show="headings", selectmode="browse")
        for label, width in zip(labels, (290, 105, 155, 225)):
            tree.heading(label, text=label, anchor="w")
            tree.column(label, width=width, minwidth=80)
        auto_scroll(tree)
        auto_scroll(tree, "x")
        tree.pack(fill="both", expand=True)
        return tree

    def load_policy(self):
        policy = self.engine.policy
        self.days.set(str(policy["days"] or 30))
        self.auto.set(bool(policy["days"]))
        self.warn.set(policy["warn"])
        self.confirm.set(policy["confirm_empty"])
        self.toggle()

    def toggle(self):
        self.field.configure(state="normal" if self.auto.get() else "disabled")

    def save(self):
        if self.busy[0]:
            return
        try:
            days = int(self.days.get()) if self.auto.get() else 0
            if self.auto.get() and not 1 <= days <= 36500:
                raise ValueError
        except ValueError:
            messagebox.showwarning("Prazo inválido", "Digite de 1 a 36500 dias.", parent=self.window)
            return
        due = sum(1 for item in self.engine.state["trash"].values()
                  if days and item["deleted_at"] + days * DAY <= time.time())
        if due and not messagebox.askyesno("Reduzir o prazo?",
                f"{due} item(ns) poderão ser excluídos na próxima sincronização. Continuar?",
                default="no", parent=self.window):
            return
        self.submit("retention", self.engine.configure_trash(days, self.warn.get(), self.confirm.get()),
                    "Salvando prazo da lixeira…")

    def refresh(self):
        if not self.window or not self.window.winfo_exists():
            return
        state = self.engine.state
        policy = self.engine.policy
        total = sum(item["size"] for item in state["trash"].values())
        prazo = f"{policy['days']} dias" if policy["days"] else "sem prazo"
        self.summary.configure(text=f"{len(state['trash'])} item(ns)   ·   {format_size(total)} "
                               f"em arquivos   ·   Retenção: {prazo}")
        for table, key, field in [(self.items, "trash", "deleted_at"),
                                  (self.history, "history", "finished_at")]:
            selected = table.selection()
            table.delete(*table.get_children())
            for uid, item in sorted(state[key].items(), key=lambda pair: -pair[1][field]):
                last = expiration(item, policy) if key == "trash" else item["verified"]
                if key == "trash" and uid in state.get("purge_queue", {}):
                    last = "Exclusão pendente"
                name = item["path"] + ("/" if item.get("dirs") else "")
                table.insert("", "end", iid=uid, values=(name, format_size(item["size"]),
                                                         stamp(item[field]), last))
            if selected and table.exists(selected[0]):
                table.selection_set(selected[0])

    def selected(self, history=False):
        sel = (self.history if history else self.items).selection()
        if not sel:
            messagebox.showinfo("Seleção", "Selecione um item primeiro.", parent=self.window)
            return None
        return sel[0]

    def show_report(self):
        uid = self.selected(True)
        if uid:
            messagebox.showinfo("Verificação", report_text(self.engine.state["history"][uid]),
                                parent=self.window)

    def restore(self, destination=None, uid=None):
        if self.busy[0]:
            return
        uid = uid or self.selected()
        if uid:
            self.submit("restore", self.engine.restore_item(uid, destination), "Restaurando…")

    def choose_folder(self):
        uid = self.selected()
        if not uid or self.busy[0]:
            return
        dialog = tk.Toplevel(self.window)
        dialog.title("Restaurar em")
        dialog.transient(self.window.winfo_toplevel())
        choices = sorted(self.engine.directories())
        field = ttk.Combobox(dialog, state="readonly", width=48,
                             values=["/" + path for path in choices])
        field.pack(padx=18, pady=14)
        field.current(0)

        def accept():
            target = choices[field.current()]
            dialog.destroy()
            self.restore(target, uid)

        ttk.Button(dialog, text="Restaurar aqui", command=accept).pack(pady=(0, 14))
        dialog.grab_set()

    def purge(self):
        if self.busy[0]:
            return
        uid = self.selected()
        if uid:
            item = self.engine.state["trash"][uid]
            if messagebox.askyesno("Excluir definitivamente?",
                    f"“{item['path']}” não poderá ser restaurado. Remover o conteúdo exclusivo do Telegram?",
                    icon="warning", default="no", parent=self.window):
                self.submit("purge", self.engine.purge_items([uid]), "Verificando exclusão…")

    def empty(self):
        ids = list(self.engine.state["trash"])
        if not ids or self.busy[0]:
            return
        if self.engine.policy["confirm_empty"] and not messagebox.askyesno(
                "Esvaziar lixeira?", f"Excluir definitivamente {len(ids)} item(ns)? "
                "Esta ação não pode ser desfeita.", icon="warning", default="no", parent=self.window):
            return
        self.submit("purge", self.engine.purge_items(ids), "Esvaziando a lixeira…")
