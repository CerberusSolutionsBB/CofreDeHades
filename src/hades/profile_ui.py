"""Avatar do cabeçalho e edição do perfil local."""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from . import crypto
from .profile import Profile, avatar, load_profile, prepare_photo, save_profile


def profile_button(header, engine, font):
    account = engine.account_id
    key = engine.master_key
    profile = Profile(engine.account_name)
    failed = False

    def render(widget, photo, size):
        widget.image = ImageTk.PhotoImage(avatar(photo, size))
        widget.configure(image=widget.image)

    def edit():
        nonlocal profile
        if failed or account is None:
            messagebox.showerror("Meu perfil", "Não foi possível abrir o perfil desta conta.",
                                 parent=header)
            return
        window = tk.Toplevel(header)
        window.withdraw()
        window.title("Meu perfil")
        window.transient(header.winfo_toplevel())
        window.resizable(False, False)
        window.configure(background=ttk.Style(window).lookup(".", "background"))
        body = ttk.Frame(window, padding=28)
        body.pack(fill="both", expand=True)
        ttk.Label(body, text="Meu perfil", style="Title.TLabel").pack(anchor="w")
        ttk.Label(body, text="Como você aparece neste computador.",
                  style="Subtitle.TLabel").pack(anchor="w")
        preview = ttk.Label(body)
        preview.pack(pady=(16, 10))
        photo = profile.photo

        def change(data):
            nonlocal photo
            photo = data
            render(preview, photo, 88)
            remove.state(["!disabled" if photo else "disabled"])

        def choose():
            path = filedialog.askopenfilename(parent=window, title="Escolher foto",
                filetypes=[("Imagens", "*.png *.jpg *.jpeg *.webp")])
            if path:
                try:
                    change(prepare_photo(path))
                except (OSError, ValueError, Image.DecompressionBombError):
                    messagebox.showerror("Foto inválida",
                        "Escolha uma imagem PNG, JPEG ou WebP de até 40 megapixels.", parent=window)

        controls = ttk.Frame(body)
        controls.pack()
        ttk.Button(controls, text="Escolher foto", command=choose).pack(side="left", padx=4)
        remove = ttk.Button(controls, text="Remover foto", command=lambda: change(b""))
        remove.pack(side="left", padx=4)
        change(photo)
        ttk.Label(body, text="Nome de exibição", font=font(True)).pack(anchor="w", pady=(22, 6))
        name = ttk.Entry(body, width=38, font=font(False, 2))
        name.pack(fill="x", ipady=4)
        name.insert(0, profile.name)
        ttk.Label(body, text="O nome e a foto ficam apenas neste computador.",
                  style="Muted.TLabel").pack(anchor="w", pady=(6, 16))
        plan = ttk.Frame(body, style="Card.TFrame")
        plan.pack(fill="x", pady=(0, 18))
        ttk.Label(plan, text="PLANO", style="CardCaption.TLabel").pack(anchor="w")
        line = ttk.Frame(plan, style="Card.TFrame", padding=0)
        line.pack(fill="x")
        ttk.Label(line, text="Cofre de Hades Gratuito", style="CardTitle.TLabel").pack(side="left")
        ttk.Label(line, text=" Ativo ", style="Badge.TLabel").pack(side="right")

        def save(event=None):
            nonlocal profile
            value = name.get().strip()
            if not value:
                messagebox.showwarning("Meu perfil", "Informe um nome de exibição.", parent=window)
                name.focus_set()
                return
            updated = Profile(value, photo)
            try:
                save_profile(account, key, updated)
            except OSError:
                messagebox.showerror("Meu perfil", "Não foi possível salvar neste computador.",
                                     parent=window)
                return
            profile = updated
            refresh()
            window.destroy()

        actions = ttk.Frame(body)
        actions.pack(fill="x", pady=(6, 0))
        ttk.Button(actions, text="Salvar alterações", style="Accent.TButton",
                   command=save).pack(side="right")
        ttk.Button(actions, text="Cancelar", command=window.destroy).pack(side="right", padx=8)
        window.bind("<Return>", save)
        window.bind("<Escape>", lambda _: window.destroy())
        window.update_idletasks()
        x = header.winfo_rootx() + header.winfo_width() - window.winfo_reqwidth() - 16
        y = header.winfo_rooty() + header.winfo_height()
        window.geometry(f"+{max(0, x)}+{max(0, min(y, window.winfo_screenheight()-window.winfo_reqheight()-60))}")
        window.deiconify()
        window.grab_set()
        name.focus_set()

    button = ttk.Button(header, text="Meu perfil", style="Icon.TButton", command=edit)

    def refresh():
        render(button, profile.photo, 36)
        button.configure(text=f"{profile.name} · Meu perfil e plano")

    try:
        if account is not None:
            profile = load_profile(account, key, engine.account_name)
        refresh()
    except (OSError, ValueError, KeyError, crypto.VaultError):
        failed = True
        profile = Profile(engine.account_name)
        refresh()
    return button
