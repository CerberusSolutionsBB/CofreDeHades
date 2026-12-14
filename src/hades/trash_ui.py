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
    def __init__(self, root, engine, submit, busy,
                 update_check_cmd=None, update_auto_var=None, toggle_update_auto=None):
        self.root, self.engine, self.submit, self.busy = root, engine, submit, busy
        self.update_check_cmd = update_check_cmd
        self.update_auto_var = update_auto_var
        self.toggle_update_auto = toggle_update_auto
        self.window = None

    def open(self, settings=False):
        if self.window is not None and self.window.winfo_exists():
            self.book.select(2 if settings else 0)
            self.window.deiconify()
            self.window.lift()
            return
        w = self.window = tk.Toplevel(self.root)
        w.title("Lixeira · Cofre de Hades")
        w.transient(self.root)
        w.geometry("940x600")
        w.minsize(780, 480)
        w.configure(background=ttk.Style(w).lookup(".", "background"))
        w.bind("<Escape>", lambda _: w.destroy())
        top = ttk.Frame(w, padding=(26, 20, 26, 6))
        top.pack(fill="x")
        ttk.Label(top, text="Lixeira e configurações", style="Title.TLabel").pack(anchor="w")
        ttk.Label(top, text="Itens apagados ficam aqui até o prazo de retenção. "
                  "Restaure, exclua de vez ou ajuste as regras.",
                  style="Subtitle.TLabel").pack(anchor="w", pady=(2, 0))
        self.book = ttk.Notebook(w)
        self.book.pack(fill="both", expand=True, padx=20, pady=(8, 16))
        pages = []
        for title in ("Lixeira", "Histórico de exclusões", "Configurações"):
            frame = ttk.Frame(self.book, padding=(8, 16))
            self.book.add(frame, text=title)
            pages.append(frame)
        trash, history, config = pages
        self.summary = ttk.Label(trash)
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
        note = ttk.Label(history, text="Selecione um registro para consultar a verificação da exclusão.")
        note.pack(anchor="w", pady=(0, 8))
        ttk.Button(history, text="Ver relatório", command=self.show_report).pack(side="bottom", pady=8)
        self.history = self.table(history, ("Caminho original", "Tamanho", "Excluído em", "Mensagens verificadas"))
        self.history.bind("<Double-Button-1>", lambda _: self.show_report())
        self.days = tk.StringVar()
        self.auto = tk.BooleanVar()
        self.warn = tk.BooleanVar()
        self.confirm = tk.BooleanVar()
        ttk.Label(config, text="Retenção da lixeira", style="Section.TLabel").pack(anchor="w")
        ttk.Label(config, text="Vale para todos os dispositivos conectados ao cofre.",
                  style="Subtitle.TLabel").pack(anchor="w", pady=(0, 8))
        ttk.Checkbutton(config, text="Excluir automaticamente após o prazo",
                        variable=self.auto, command=self.toggle).pack(anchor="w", pady=6)
        line = ttk.Frame(config)
        line.pack(anchor="w", pady=8)
        ttk.Label(line, text="Manter por").pack(side="left")
        self.field = ttk.Combobox(line, values=(7, 15, 30, 60, 90), textvariable=self.days, width=8)
        self.field.pack(side="left", padx=8)
        ttk.Label(line, text="dias · escolha ou digite um prazo").pack(side="left")
        ttk.Checkbutton(config, text="Avisar nas últimas 24 horas antes da exclusão automática",
                        variable=self.warn).pack(anchor="w", pady=6)
        ttk.Checkbutton(config, text="Pedir confirmação ao esvaziar a lixeira",
                        variable=self.confirm).pack(anchor="w", pady=6)
        ttk.Label(config, text="Desative a exclusão automática para guardar por tempo indeterminado.\n"
                  "O prazo conta desde a data de entrada na lixeira.").pack(anchor="w", pady=10)
        ttk.Button(config, text="Salvar configurações", style="Accent.TButton",
                   command=self.save).pack(anchor="w", pady=8)
        if self.update_check_cmd is not None:
            ttk.Separator(config).pack(fill="x", pady=12)
            ttk.Label(config, text="Atualizações do aplicativo", style="Section.TLabel").pack(
                anchor="w", pady=(8, 0))
            ttk.Label(config, text="O Cofre consulta o GitHub e só avisa; instalar é sempre manual.",
                      style="Subtitle.TLabel").pack(anchor="w", pady=(0, 8))
            if self.update_auto_var is not None:
                ttk.Checkbutton(config, text="Verificar atualização ao abrir",
                                variable=self.update_auto_var,
                                command=self.toggle_update_auto).pack(anchor="w", pady=6)
            ttk.Button(config, text="Verificar atualizações agora",
                       command=self.update_check_cmd).pack(anchor="w", pady=8)
        self.load_policy()
        self.refresh()
        self.book.select(2 if settings else 0)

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
        dialog.transient(self.window)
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
