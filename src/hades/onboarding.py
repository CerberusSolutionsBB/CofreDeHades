"""Fluxo de acesso ao cofre."""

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
    import tkinter as tk
    from tkinter import ttk, messagebox
    import webbrowser
    import qrcode
    from PIL import Image, ImageDraw, ImageTk
    from .mac_visuals import dark_appearance
    from queue import Empty

    window = tk.Toplevel(root)
    window.withdraw()
    window.title(f"Cofre de Hades — v{version}")
    window.resizable(False, False)
    from .webui import PALETTES, logo
    dark = dark_appearance()
    p = PALETTES["escuro" if dark else "claro"]
    bg, fg = p["page"], p["text"]
    field = p["subtle"]
    accent = p["accent"]
    edge = p["border_strong"]
    secondary = p["subtle"]
    window.configure(background=bg)
    style = ttk.Style(root)
    previous_theme = style.theme_use()
    style.theme_create("access", parent="clam")
    style.theme_use("access")
    style.configure(".", background=bg, foreground=fg, font=font(False, 1))
    style.configure("TEntry", fieldbackground=field, foreground=fg, insertcolor=fg,
                    padding=(8, 5), bordercolor=edge, lightcolor=field, darkcolor=field)
    style.map("TEntry", bordercolor=[("focus", accent)], lightcolor=[("focus", accent)],
              darkcolor=[("focus", accent)])
    style.map("TCheckbutton", background=[("active", bg)], foreground=[("active", fg)])
    tiles = []

    def tile(fill, stroke):
        image = Image.new("RGB", (72, 72), bg)
        ImageDraw.Draw(image).rounded_rectangle((0, 0, 71, 71), radius=21,
                                                 fill=fill, outline=stroke, width=3)
        tiles.append(ImageTk.PhotoImage(image.resize((24, 24), Image.Resampling.LANCZOS)))
        return tiles[-1]

    def button_style(name, fill, hover, text, border):
        element = name + ".surface"
        style.element_create(element, "image", tile(fill, border),
                             ("pressed", tile(hover, accent)), ("active", tile(hover, border)),
                             border=8, sticky="nswe")
        style.layout(name, [(element, {"sticky": "nswe", "children": [
            ("Button.focus", {"sticky": "nswe", "children": [
                ("Button.padding", {"sticky": "nswe", "children": [
                    ("Button.label", {"sticky": "nswe"})]})]})]})])
        style.configure(name, foreground=text, focuscolor=text, anchor="center",
                        width=0, font=font(True, 1), padding=(9, 3))

    hover = p["hover"]
    button_style("TButton", bg, secondary, fg, edge)
    button_style("Eye.TButton", field, hover, accent, edge)
    button_style("Primary.TButton", p["accent"], p["accent_hover"], p["on_accent"], p["accent"])
    style.configure("Muted.TLabel", foreground=p["muted"])
    style.configure("Brand.TLabel", font=font(True, 4))
    style.configure("Line.TFrame", background=p["border"])
    mark = logo(34, p)
    button_style("Link.TButton", bg, field, accent, bg)
    style.configure("Link.TButton", padding=(1, 2))
    style.configure("Eye.TButton", padding=(5, 1))
    brand = ttk.Frame(window, padding=(30, 22, 30, 0))
    brand.pack(fill="x")
    ttk.Label(brand, image=mark).pack(side="left")
    ttk.Label(brand, text="Cofre de Hades", style="Brand.TLabel").pack(side="left", padx=(12, 0))
    ttk.Label(brand, text=f"v{version}", style="Muted.TLabel").pack(side="right")
    ttk.Frame(window, style="Line.TFrame", height=1).pack(fill="x", padx=30, pady=(18, 0))
    card = ttk.Frame(window, padding=(30, 22, 30, 26))
    card.pack(fill="both", expand=True)
    ttk.Label(window, text="Criptografado de ponta a ponta · seus arquivos, só seus",
              style="Muted.TLabel", padding=(30, 0, 30, 18)).pack(side="bottom", anchor="w")
    worker = None
    cancelled = False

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
        draw("waiting")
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
                draw("error", message=error)
            else:
                window.destroy()
            return
        while not cancelled:
            try:
                step, details, answer = worker.access.screens.get_nowait()
            except Empty:
                break
            draw(step, answer, **details)
        window.after(60, poll)

    def add_field(label):
        from .icons import toolbar_icon
        ttk.Label(card, text=label, font=font(True, 1)).pack(anchor="w")
        row = ttk.Frame(card)
        row.pack(fill="x", pady=(5, 12))
        private = label != "App api_id"
        entry = ttk.Entry(row, show="•" if private else "", font=font(False, 3))
        entry.pack(side="left", fill="both", expand=True, ipady=3)
        if private:
            icons = [toolbar_icon(icon, accent, 28) for icon in ("eye", "eye_off")]

            def toggle():
                visible = bool(entry.cget("show"))
                entry.configure(show="" if visible else "•")
                button.configure(image=icons[int(visible)], text="Ocultar" if visible else "Mostrar")
                entry.focus_set()

            button = ttk.Button(row, text="Mostrar", image=icons[0], compound="left",
                                style="Eye.TButton", width=8, command=toggle)
            button.pack(side="right", fill="y", padx=(8, 0))
        return entry

    def draw(step, answer=None, **data):
        for widget in card.winfo_children():
            widget.destroy()
        window.unbind("<Return>")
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
        ttk.Label(card, text=title, font=font(True, 10)).pack(anchor="w")
        ttk.Label(card, text=body, wraplength=430, width=52, font=font(False, 2),
                  foreground=p["muted"], justify="left").pack(anchor="w", pady=(8, 18))
        if step == "credentials":
            ttk.Button(card, text="Abrir my.telegram.org ↗",
                       command=lambda: webbrowser.open("https://my.telegram.org/apps")).pack(
                           anchor="w", pady=(0, 14))
        if step == "qr":
            qr = qrcode.QRCode(box_size=5, border=4)
            qr.add_data(data["url"])
            image = ImageTk.PhotoImage(qr.make_image().get_image().convert("RGB"))
            label = ttk.Label(card, image=image)
            label.image = image
            label.pack()
            ttk.Label(card, text="O código se renova automaticamente. Não o compartilhe.",
                      font=font()).pack(pady=(8, 0))
        if step == "account":
            ttk.Label(card, text=data["account"], font=font(True, 3), wraplength=410).pack(anchor="w")
        fields = {
            "credentials": ["App api_id", "App api_hash"], "telegram": ["Senha do Telegram"],
            "unlock": ["Senha do cofre"], "recovery": ["Kit de recuperação"],
            "create": ["Nova senha do cofre", "Repita a senha"],
        }
        entries = [add_field(label) for label in fields.get(step, [])]
        saved = tk.BooleanVar(window)
        if step == "kit":
            ttk.Label(card, text=data["kit"], wraplength=400, font=font(True, 4)).pack(pady=10)
            ttk.Checkbutton(card, text="Guardei o kit em um local seguro", variable=saved).pack(anchor="w")
        feedback = ttk.Label(card, text=data.get("error", ""), foreground=p["danger"],
                             wraplength=405, font=font(False, 1))
        feedback.pack(anchor="w", pady=(2, 10))

        def reply(value):
            if answer is not None and not answer.done():
                answer.set_result(value)
                draw("waiting")

        def submit():
            if step == "error":
                start()
                return
            if step == "kit" and not saved.get():
                feedback.configure(text="Confirme que guardou o kit antes de continuar.")
                return
            values = tuple(e.get() for e in entries)
            if any(not v for v in values):
                feedback.configure(text="Preencha todos os campos para continuar.")
                return
            reply(values or True)

        if step in ("unlock", "recovery", "account"):
            alt = {"unlock": "Usar kit de recuperação", "recovery": "Usar senha",
                   "account": "Escolher outra conta"}[step]
            ttk.Button(card, text=alt, style="Link.TButton", command=lambda: reply(None)).pack(anchor="w", pady=(0, 8))
        buttons = ttk.Frame(card)
        buttons.pack(fill="x")
        if step in ("credentials", "qr", "unlock", "recovery", "telegram"):
            ttk.Button(buttons, text="Como entrar?", style="Link.TButton", command=help_access).pack(side="left")
        if step == "error":
            ttk.Button(buttons, text="Editar credenciais", command=lambda: start(True)).pack(side="left")
        if answer is not None or step == "error":
            action = {"mismatch": "Trocar conta", "error": "Tentar novamente", "account": "Confirmar conta",
                      "unlock": "Desbloquear", "kit": "Finalizar", "create": "Criar cofre"}.get(step, "Continuar")
            ttk.Button(buttons, text=action, style="Primary.TButton", default="active", command=submit).pack(side="right")
            if step not in ("account", "mismatch", "import"):
                window.bind("<Return>", lambda _: submit())
        ttk.Button(buttons, text="Cancelar", command=close).pack(side="right", padx=8)
        window.update_idletasks()
        x = max(0, (window.winfo_screenwidth() - window.winfo_reqwidth()) // 2)
        y = max(0, (window.winfo_screenheight() - window.winfo_reqheight()) // 2)
        window.geometry(f"+{x}+{y}")
        if entries:
            entries[0].focus_force()

    window.protocol("WM_DELETE_WINDOW", close)
    window.bind("<Escape>", lambda _: close())
    start()
    window.deiconify()
    window.lift()
    window.attributes('-topmost', True)
    window.after(100, lambda: window.attributes('-topmost', False))
    window.focus_force()
    window.grab_set()
    root.wait_window(window)
    style.theme_use(previous_theme)
    return worker
