"""Etapas de acesso — padrão OpenCode desktop (monocromático).

Tela de primeiro acesso com:
- Paleta monocromática (sem cores vibrantes).
- Botões com bordas retas (raio 0), estilo terminal.
- Ícones monocromáticos (tinta base apenas).
- Tipografia técnica: sans-serif para UI, monoespaçada para dados.
- Layout simétrico, espaçamento de 8px.

Toda a lógica de fluxo de acesso permanece intacta — apenas a camada visual muda.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import Future
from queue import Queue
import re

from . import crypto, envelope


class AccessFlow:
    def __init__(self, edit_credentials=False):
        self.screens = Queue()
        self.edit_credentials = edit_credentials

    async def ask(self, step, **details):
        answer = Future()
        self.screens.put((step, details, answer))
        return await asyncio.wrap_future(answer)

    def display(self, step, **details):
        self.screens.put((step, details, None))

    async def credentials(self, cfg):
        error = ""
        while True:
            app_id, app_hash = await self.ask("credentials", error=error)
            if (re.fullmatch(r"[1-9][0-9]{0,9}", app_id.strip())
                    and int(app_id) < 2**31 and re.fullmatch(r"[a-fA-F0-9]{32}", app_hash.strip())):
                cfg.api_id = int(app_id)
                cfg.api_hash = app_hash.strip()
                return
            error = "Confira o ID numérico e os 32 caracteres do App api_hash."

    async def authorize(self, client):
        from telethon.errors import SessionPasswordNeededError, PasswordHashInvalidError

        while True:
            qr = await client.qr_login()
            self.display("qr", url=qr.url)
            try:
                await qr.wait()
                break
            except asyncio.TimeoutError:
                continue
            except SessionPasswordNeededError:
                error = ""
                while True:
                    password, = await self.ask("telegram", error=error)
                    try:
                        await client.sign_in(password=password)
                        break
                    except PasswordHashInvalidError:
                        error = "Senha do Telegram incorreta. Tente novamente."
                break
        self.display("waiting")

    async def confirm(self, client, name, username):
        if not await self.ask("account", account=f"{name}  {username}"):
            if not await client.log_out():
                raise RuntimeError("O Telegram não confirmou a saída. Tente novamente.")
            raise RetryAccount()

    async def change_account(self, client):
        await self.ask("mismatch")
        if not await client.log_out():
            raise RuntimeError("O Telegram não confirmou a saída. Tente novamente.")
        raise RetryAccount()

    async def create(self, gateway):
        error = ""
        while True:
            password, confirm = await self.ask("create", error=error)
            if len(password) < 10:
                error = "Use pelo menos 10 caracteres."
            elif password != confirm:
                error = "As senhas não coincidem. Digite novamente."
            else:
                break
        header, key, kit = crypto.create_vault(password)
        await self.ask("kit", kit=kit)
        msg = await gateway.publish_system_text(envelope.encode_vault_header(header))
        await gateway.pin_message(msg)
        return key

    async def unlock(self, header):
        step, error = "unlock", ""
        while True:
            result = await self.ask(step, error=error)
            if result is None:
                step = "recovery" if step == "unlock" else "unlock"
                error = ""
                continue
            try:
                if step == "recovery":
                    return crypto.unlock_with_recovery(header, result[0].strip())
                return crypto.unlock_with_password(header, result[0])
            except crypto.VaultUnlockError:
                error = ("Senha incorreta. Tente novamente." if step == "unlock"
                         else "Kit inválido. Confira o código e tente novamente.")


class RetryAccount(Exception):
    """O usuário pediu para escolher outra conta."""


def error_message(error):
    from telethon.errors import ApiIdInvalidError, FloodWaitError

    if isinstance(error, ApiIdInvalidError):
        return "O Telegram recusou as credenciais. Use Editar credenciais para conferir os dados."
    if isinstance(error, FloodWaitError):
        return f"O Telegram pediu que você aguarde {error.seconds} segundos antes de tentar novamente."
    if isinstance(error, (OSError, asyncio.TimeoutError)):
        return "Não foi possível conectar. Confira sua rede e tente novamente."
    if isinstance(error, RuntimeError):
        return str(error)
    return "Não foi possível concluir o acesso. Tente novamente."


def run_access(root, args, worker_type, font, version):
    """Exibe a janela de primeiro acesso com padrão OpenCode desktop.

    `font` é uma função (bold, bigger) -> (família, tamanho, peso) vinda do gui.py.
    Mantém a assinatura original para não quebrar a integração.
    """
    import tkinter as tk
    from tkinter import ttk, messagebox
    import webbrowser
    import qrcode
    from PIL import Image, ImageTk
    from queue import Empty

    from .opencode_theme import get_palette, accent_button, secondary_button, \
        ghost_button, status_badge, mono_font, ui_font

    window = tk.Toplevel(root)
    window.withdraw()
    window.title(f"Cofre de Hades — v{version}")
    window.resizable(False, False)

    p = get_palette("escuro")
    bg, fg = p["bg_base"], p["text_100"]
    field = p["bg_surface"]      # fundo do card
    entry_bg = p["bg_base"]      # fundo dos campos de entrada (contrastante)
    accent = p["accent"]
    edge = p["border"]
    secondary = p["bg_panel"]
    muted = p["text_72"]

    window.configure(background=bg)

    # Estilo ttk mínimo para a janela de acesso (sem tiles de imagem).
    style = ttk.Style(window)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure("Access.TFrame", background=bg)
    style.configure("Access.TLabel", background=bg, foreground=fg,
                    font=ui_font(13))
    style.configure("Access.Muted.TLabel", background=bg, foreground=muted,
                    font=ui_font(11))
    style.configure("Access.TEntry",
                    fieldbackground=field, foreground=fg,
                    insertcolor=accent,
                    bordercolor=edge, lightcolor=field,
                    darkcolor=field, padding=(10, 8),
                    font=mono_font(13))
    style.map("Access.TEntry",
              bordercolor=[("focus", p["border_focus"])],
              foreground=[("disabled", muted)])

    # ---------- layout ----------
    container = tk.Frame(window, background=bg)
    container.pack(fill="both", expand=True, padx=30, pady=26)

    # Marca (topo)
    brand = tk.Frame(container, background=bg)
    brand.pack(fill="x", pady=(0, 24))
    tk.Label(brand, text="H", font=ui_font(26, bold=True),
             background=bg, foreground=fg).pack(side="left")
    tk.Label(brand, text="Cofre de Hades", font=ui_font(17, bold=True),
             background=bg, foreground=fg).pack(side="left", padx=(10, 0))
    tk.Label(brand, text=f"v{version}", font=ui_font(11),
             background=bg, foreground=muted).pack(side="right")

    # Linha divisória sutil
    line = tk.Frame(container, background=edge, height=1)
    line.pack(fill="x", pady=(0, 26))

    # Card de conteúdo
    card = tk.Frame(container, background=field)
    card.pack(fill="both", expand=True)

    # Rodapé fixo
    footer = tk.Frame(window, background=bg)
    footer.pack(side="bottom", fill="x", padx=30, pady=(0, 18))
    tk.Label(footer, text="Criptografado de ponta a ponta · seus arquivos, só seus",
             font=ui_font(11), background=bg, foreground=muted).pack(side="left")

    worker = None
    cancelled = False

    # ---------- estado da tela atual ----------
    current = {"widgets": []}

    def clear_card():
        for w in current["widgets"]:
            w.destroy()
        current["widgets"] = []

    def add(widget):
        current["widgets"].append(widget)
        return widget

    def pack_w(widget, **opts):
        widget.pack(**opts)
        return widget

    def show(step, answer=None, **data):
        nonlocal cancelled
        window.unbind("<Return>")
        clear_card()

        labels = {
            "waiting": ("Um instante…", "Preparando seu acesso…"),
            "credentials": ("Configurar o Telegram",
                "1. Abra o site oficial abaixo e entre com o número da conta dedicada ao cofre. "
                "O código de acesso chega pelo Telegram.\n\n"
                "2. Em API development tools, crie um aplicativo. Use Cofre de Hades como nome, "
                "um nome curto sem espaços e Desktop como plataforma. Se já criou, abra os dados existentes.\n\n"
                "3. Copie App api_id e App api_hash para os campos abaixo. Você só precisa fazer isso uma vez neste computador.\n\n"
                "4. Clique em Continuar para conectar o celular pelo QR Code e configurar a senha do cofre."),
            "qr": ("Conectar Telegram",
                "No celular, use a conta dedicada. No Telegram, abra Configurações → Dispositivos → "
                "Conectar dispositivo e leia este código. Depois, confirme a conta e use a senha do cofre."),
            "telegram": ("Verificação em duas etapas", "Digite a senha da conta do Telegram."),
            "mismatch": ("Confira a conta do Telegram",
                "O grupo deste cofre não foi encontrado nesta conta. Confira sua conexão. "
                "Escolha Trocar conta para desconectar este acesso e ler um novo QR Code."),
            "account": ("Confirmar conta", "Esta é a conta dedicada ao seu cofre?"),
            "unlock": ("Bem-vindo de volta", "Desbloqueie o cofre para acessar seus arquivos."),
            "recovery": ("Recuperar acesso", "Use o kit que você guardou ao criar o cofre."),
            "create": ("Criar seu cofre", "Escolha uma senha de pelo menos 10 caracteres. "
                       "Você precisará dela para abrir o cofre em todos os dispositivos."),
            "import": ("Importar arquivos locais?",
                       f"Há {data.get('count', 0)} arquivo(s) na pasta local. Continuar inicia o envio ao cofre."),
            "kit": ("Guarde o kit de recuperação", "Anote este código e guarde fora do computador. "
                    "Ele permite abrir o cofre sem a senha. Você só verá o código uma vez."),
            "error": ("Não foi possível entrar", data.get("message", "")),
        }
        title, body = labels[step]

        # Título
        add(pack_w(tk.Label(card, text=title, font=ui_font(17, bold=True),
                            background=field, foreground=fg), anchor="w", pady=(0, 10)))
        # Corpo
        add(pack_w(tk.Label(card, text=body, font=ui_font(13),
                            background=field, foreground=muted,
                            wraplength=430, justify="left"), anchor="w", pady=(0, 22)))

        # --- etapas específicas ---
        entries = []

        if step == "credentials":
            tk.Label(container if False else card, text="Abrir my.telegram.org",
                     font=ui_font(13, bold=True), background=field, foreground=fg).pack(anchor="w", pady=(0, 8))
            tk.Button(card, text="Abrir my.telegram.org ↗",
                      command=lambda: webbrowser.open("https://my.telegram.org/apps"),
                      bg=bg, fg=fg, activebackground=secondary,
                      activeforeground=fg, bd=1, relief="solid",
                      font=ui_font(13), cursor="hand2").pack(anchor="w", pady=(0, 14))

        if step == "qr":
            qr = qrcode.QRCode(box_size=5, border=4)
            qr.add_data(data["url"])
            qr_img = qr.make_image().get_image().convert("RGB")
            qr_photo = ImageTk.PhotoImage(qr_img)
            qr_label = tk.Label(card, image=qr_photo, background=field)
            qr_label.image = qr_photo
            qr_label.pack(pady=(0, 10))
            add(qr_label)
            add(pack_w(tk.Label(card, text="O código se renova automaticamente. Não o compartilhe.",
                                font=ui_font(11), background=field, foreground=muted),
                       anchor="w"))

        if step == "account":
            tk.Label(card, text=data["account"], font=mono_font(13, bold=True),
                     background=field, foreground=fg, wraplength=410,
                     justify="left").pack(anchor="w")

        # --- campos de entrada ---
        fields_map = {
            "credentials": ["App api_id", "App api_hash"],
            "telegram": ["Senha do Telegram"],
            "unlock": ["Senha do cofre"],
            "recovery": ["Kit de recuperação"],
            "create": ["Nova senha do cofre", "Repita a senha"],
        }
        field_labels = fields_map.get(step, [])
        for label in field_labels:
            tk.Label(card, text=label, font=ui_font(13, bold=True),
                     background=field, foreground=fg).pack(anchor="w", pady=(0, 6))
            show = "" if label != "App api_hash" else "•"
            entry = tk.Entry(card, show=show, font=mono_font(13),
                             background=entry_bg, foreground=fg,
                             insertcolor=accent, relief="solid",
                             bd=1, highlightthickness=0)
            entry.configure(highlightbackground=edge, highlightcolor=p["border_focus"])
            entry.pack(fill="x", pady=(0, 12), ipady=2)
            entries.append(entry)

        if step == "kit":
            tk.Label(card, text=data["kit"], font=mono_font(13),
                     background=field, foreground=fg,
                     wraplength=400, justify="left").pack(pady=10)
            saved = tk.BooleanVar(window)
            cb = tk.Checkbutton(card, text="Guardei o kit em um local seguro",
                                variable=saved, background=field, foreground=fg,
                                activebackground=field, activeforeground=fg,
                                selectcolor=field, font=ui_font(13),
                                highlightthickness=0, bd=0)
            cb.pack(anchor="w", pady=(0, 10))
            current["widgets"].append(("saved_var", saved))

        # Feedback de erro
        feedback = tk.Label(card, text=data.get("error", ""),
                            font=ui_font(11), background=field,
                            foreground=p["error"], wraplength=405,
                            justify="left")
        feedback.pack(anchor="w", pady=(2, 16))
        current["widgets"].append(feedback)

        def reply(value):
            if answer is not None and not answer.done():
                answer.set_result(value)
                show("waiting")

        def submit():
            if step == "error":
                start()
                return
            if step == "kit":
                try:
                    saved_var = next(v for k, v in current["widgets"] if k == "saved_var")
                except StopIteration:
                    saved_var = None
                if saved_var is not None and not saved_var.get():
                    feedback.configure(text="Confirme que guardou o kit antes de continuar.")
                    return
            values = tuple(e.get() for e in entries)
            if any(not v for v in values):
                feedback.configure(text="Preencha todos os campos para continuar.")
                return
            reply(values or True)

        # --- botões de ação inferior ---
        btn_frame = tk.Frame(card, background=field)
        btn_frame.pack(fill="x", pady=(10, 0))

        def place_link(text, cmd):
            b = tk.Button(btn_frame, text=text, command=cmd,
                          bg=field, fg=accent,
                          activebackground=secondary,
                          activeforeground=fg,
                          bd=0, relief="flat",
                          font=ui_font(13), cursor="hand2")
            b.pack(side="left")
            return b

        def place_action(text, cmd, primary=False):
            if primary:
                b = accent_button(btn_frame, text, cmd, theme_name="escuro")
            else:
                b = secondary_button(btn_frame, text, cmd, theme_name="escuro")
            b.pack(side="right", padx=(8, 0))
            return b

        if step in ("unlock", "recovery", "account"):
            alt = {"unlock": "Usar kit de recuperação",
                   "recovery": "Usar senha",
                   "account": "Escolher outra conta"}[step]
            place_link(alt, lambda: reply(None))

        if step in ("credentials", "qr", "unlock", "recovery", "telegram"):
            place_link("Como entrar?", help_access)

        if step == "error":
            place_link("Editar credenciais", lambda: start(True))

        if answer is not None or step == "error":
            action = {"mismatch": "Trocar conta", "error": "Tentar novamente",
                      "account": "Confirmar conta", "unlock": "Desbloquear",
                      "kit": "Finalizar", "create": "Criar cofre"}.get(step, "Continuar")
            place_action(action, submit, primary=True)

        place_action("Cancelar", close)

        if step not in ("account", "mismatch", "import"):
            window.bind("<Return>", lambda _: submit())

        if entries:
            entries[0].focus_force()

        window.update_idletasks()
        x = max(0, (window.winfo_screenwidth() - window.winfo_reqwidth()) // 2)
        y = max(0, (window.winfo_screenheight() - window.winfo_reqheight()) // 2)
        window.geometry(f"+{x}+{y}")

    def help_access():
        messagebox.showinfo("Como entrar no Cofre de Hades",
            "Primeiro acesso\nCadastre um aplicativo Desktop em my.telegram.org e "
            "informe App api_id e App api_hash aqui. Esses dados são salvos neste computador.\n\n"
            "Depois de sair da conta\nAbra o Cofre. No Telegram do celular, vá em "
            "Configurações → Dispositivos → Conectar dispositivo e leia o QR Code. "
            "Se solicitado, digite a senha de duas etapas do Telegram.\n\n"
            "Uso diário\nCom o Telegram conectado, digite apenas a senha do cofre. "
            "Se a esqueceu, escolha Usar kit de recuperação. Nunca compartilhe o QR Code, "
            "as senhas ou o kit.", parent=window)

    def close():
        nonlocal cancelled
        if cancelled:
            return
        cancelled = True
        if worker:
            if not worker.ready():
                worker.cancel_access()
            return
        window.destroy()

    def start(edit=False):
        nonlocal worker
        show("waiting")
        worker = worker_type(args, None, access=AccessFlow(edit))
        worker.start()
        window.after(60, poll)

    def poll():
        nonlocal worker
        if worker.ready():
            if cancelled:
                if worker.engine:
                    worker.close()
                worker = None
                window.destroy()
            elif isinstance(worker.error, RetryAccount):
                start()
            elif worker.error:
                error = error_message(worker.error)
                worker = None
                show("error", message=error)
            else:
                window.destroy()
            return
        while not cancelled:
            try:
                step, details, answer = worker.access.screens.get_nowait()
            except Empty:
                break
            show(step, answer, **details)
        window.after(60, poll)

    window.protocol("WM_DELETE_WINDOW", close)
    window.bind("<Escape>", lambda _: close())
    start()
    window.deiconify()
    window.lift()
    window.grab_set()
    root.wait_window(window)
    return worker
