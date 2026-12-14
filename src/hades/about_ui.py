"""Página "Sobre", dentro da janela principal: descrição, autoria, novidades,
privacidade, tecnologias, informações do sistema e atalhos, em abas."""
from __future__ import annotations

import platform
import sys
import tkinter as tk
import webbrowser
from tkinter import ttk

from . import __version__, changelog as cl, config as cfgmod
from .filegrid import auto_scroll

TABS = (("geral", "Visão geral"), ("novidades", "Novidades"),
        ("privacidade", "Privacidade"), ("creditos", "Autoria e créditos"),
        ("sistema", "Sistema"), ("atalhos", "Atalhos"))


def system_info(engine=None) -> list[tuple[str, str]]:
    import tkinter
    rows = [
        ("Aplicativo", f"{cl.APP_NAME} v{__version__}"),
        ("Sistema", f"{platform.system()} {platform.release()} ({platform.machine()})"),
        ("Python", sys.version.split()[0]),
        ("Tk", str(tkinter.TkVersion)),
        ("Configuração", str(cfgmod.config_dir())),
        ("Dados locais", str(cfgmod.data_dir())),
    ]
    if engine is not None:
        try:
            info = engine.cache_info()
            rows.append(("Cache local", f"{cfgmod.format_size(info['usage'])} de "
                                        f"{cfgmod.format_size(info['limit'])}"))
        except Exception:
            pass
        rows.append(("Dispositivo", str(getattr(engine, "device_id", ""))[:8] or "—"))
    return rows


class AboutPage:
    def __init__(self, host, palette, font, engine=None, update_check=None,
                 show=None, back=None):
        self.host, self.palette, self.font = host, palette, font
        self.engine, self.update_check = engine, update_check
        self.show, self.back = show, back
        self.window = None
        self.pages = {}

    def visible(self):
        return self.window is not None and self.window.winfo_ismapped()

    def recolor(self):
        """Recria a página com as cores do tema atual, mantendo a aba aberta."""
        if self.window is None or not self.window.winfo_exists():
            return
        was_visible = self.visible()
        tab = TABS[self.book.index("current")][0]
        self.window.destroy()
        self.window = None
        if was_visible:
            self.open(tab)

    def open(self, tab="geral"):
        if self.window is None or not self.window.winfo_exists():
            self.build()
        self.select(tab)
        self.show(self.window, "about")

    def build(self):
        p, font = self.palette(), self.font
        w = self.window = ttk.Frame(self.host, style="Page.TFrame")

        hero = ttk.Frame(w, style="Hero.TFrame", padding=(28, 22))
        hero.pack(fill="x")
        from .webui import logo
        mark = logo(56, p)
        badge = ttk.Label(hero, image=mark, style="Hero.TLabel")
        badge.image = mark
        badge.pack(side="left", padx=(0, 18))
        text = ttk.Frame(hero, style="Hero.TFrame")
        text.pack(side="left", fill="x", expand=True)
        line = ttk.Frame(text, style="Hero.TFrame")
        line.pack(anchor="w")
        ttk.Label(line, text=cl.APP_NAME, style="HeroTitle.TLabel").pack(side="left")
        ttk.Label(line, text=f"  v{__version__}  ", style="Badge.TLabel").pack(
            side="left", padx=(12, 0), pady=(4, 0))
        ttk.Label(text, text=cl.TAGLINE, style="Hero.TLabel").pack(anchor="w", pady=(4, 0))
        ttk.Label(text, text=f"Criado por {cl.AUTHOR} · © {cl.YEAR}",
                  style="HeroMuted.TLabel").pack(anchor="w", pady=(2, 0))
        actions = ttk.Frame(hero, style="Hero.TFrame")
        actions.pack(side="right")
        ttk.Button(actions, text="Ver no GitHub ↗", command=lambda: webbrowser.open(
            cl.REPOSITORY_URL)).pack(fill="x")
        if self.update_check:
            ttk.Button(actions, text="Verificar atualizações", style="Accent.TButton",
                       command=self.update_check).pack(fill="x", pady=(8, 0))
        ttk.Frame(w, style="Line.TFrame", height=1).pack(fill="x")

        self.book = ttk.Notebook(w)
        self.book.pack(fill="both", expand=True, padx=20, pady=(12, 0))
        for key, title in TABS:
            frame = ttk.Frame(self.book, style="Page.TFrame")
            self.book.add(frame, text=title)
            self.pages[key] = frame
            body = self.text(frame)
            getattr(self, "page_" + key)(body, frame)
            body.configure(state="disabled")

        footer = ttk.Frame(w, style="Page.TFrame", padding=(24, 10))
        footer.pack(fill="x", side="bottom", before=self.book)
        ttk.Label(footer, text=f"{cl.APP_NAME} é um projeto de uso pessoal de {cl.AUTHOR}.",
                  style="Muted.TLabel").pack(side="left")
        if self.back:
            ttk.Button(footer, text="Voltar aos arquivos", command=self.back).pack(side="right")

    def select(self, tab):
        keys = [key for key, _ in TABS]
        self.book.select(keys.index(tab) if tab in keys else 0)

    # ---------- texto com "tipografia web" ----------
    def text(self, frame):
        p, font = self.palette(), self.font
        body = tk.Text(frame, wrap="word", relief="flat", highlightthickness=0,
                       background=p["page"], foreground=p["text"], padx=26, pady=18,
                       font=font(False, 1), cursor="arrow", spacing1=2, spacing3=2,
                       insertwidth=0, selectbackground=p["accent_soft"],
                       selectforeground=p["text"])
        auto_scroll(body)
        body.pack(fill="both", expand=True)
        body.tag_configure("h1", font=font(True, 8), spacing1=4, spacing3=10)
        body.tag_configure("h2", font=font(True, 4), spacing1=18, spacing3=6)
        body.tag_configure("h3", font=font(True, 2), spacing1=10, spacing3=2)
        body.tag_configure("muted", foreground=p["muted"])
        body.tag_configure("small", font=font(False, -1), foreground=p["muted"])
        body.tag_configure("bold", font=font(True, 1))
        body.tag_configure("badge", font=font(True, -1), foreground=p["accent"],
                           background=p["accent_soft"])
        body.tag_configure("bullet", lmargin1=8, lmargin2=26, spacing1=3)
        body.tag_configure("code", font=("Menlo", font()[1]), background=p["subtle"])
        body.tag_configure("link", foreground=p["accent"], underline=True)
        body.tag_bind("link", "<Enter>", lambda _: body.configure(cursor="hand2"))
        body.tag_bind("link", "<Leave>", lambda _: body.configure(cursor="arrow"))
        body.links = 0
        return body

    def link(self, body, label, url):
        body.links += 1
        tag = f"link{body.links}"
        body.insert("end", label, ("link", tag))
        body.tag_bind(tag, "<Button-1>", lambda _: webbrowser.open(url))

    def bullets(self, body, items):
        for item in items:
            body.insert("end", "•  " + item + "\n", "bullet")

    # ---------- páginas ----------
    def page_geral(self, body, _frame):
        body.insert("end", "O que é o Cofre de Hades\n", "h1")
        body.insert("end", cl.ABOUT + "\n")
        body.insert("end", "Recursos\n", "h2")
        for title, text in cl.FEATURES:
            body.insert("end", title + "\n", "h3")
            body.insert("end", text + "\n", "muted")
        body.insert("end", "De onde vem o nome\n", "h2")
        body.insert("end", cl.NAME_STORY + "\n", "muted")
        body.insert("end", "Aviso\n", "h2")
        body.insert("end", "O Telegram não foi feito para backup e não oferece garantia "
                    "desse uso. Mantenha cópias importantes em outro lugar também.\n", "muted")

    def page_novidades(self, body, _frame):
        body.insert("end", "Histórico de versões\n", "h1")
        body.insert("end", "Tudo o que mudou em cada versão, da mais nova para a mais antiga. ")
        self.link(body, "Releases no GitHub ↗", cl.RELEASES_URL)
        body.insert("end", "\n")
        for number, date, title, items in cl.VERSIONS:
            body.insert("end", "\n")
            body.insert("end", f" v{number} ", "badge")
            if number == __version__:
                body.insert("end", "  ")
                body.insert("end", " instalada ", "badge")
            body.insert("end", f"   {date}\n", "small")
            body.insert("end", title + "\n", "h3")
            self.bullets(body, items)

    def page_privacidade(self, body, _frame):
        body.insert("end", "Privacidade e segurança\n", "h1")
        body.insert("end", "O cofre foi desenhado para que só você leia seus arquivos.\n\n")
        self.bullets(body, cl.PRIVACY)
        body.insert("end", "Como a criptografia funciona\n", "h2")
        self.bullets(body, [
            "Sua senha passa pelo Argon2id e gera a chave que protege a chave-mestra do cofre.",
            "Arquivos são cifrados em blocos com AES-256-GCM; cada bloco é autenticado.",
            "Nomes, pastas e o índice também são cifrados antes de sair do computador.",
            "O kit de recuperação é uma segunda forma de abrir a chave-mestra. Guarde-o offline.",
        ])
        body.insert("end", "Boas práticas\n", "h2")
        self.bullets(body, [
            "Use uma conta do Telegram dedicada só ao cofre.",
            "Ative a verificação em duas etapas no Telegram.",
            "Nunca compartilhe o QR Code de login, as senhas ou o kit.",
        ])

    def page_creditos(self, body, _frame):
        body.insert("end", "Autoria\n", "h1")
        body.insert("end", "Criado por ", "muted")
        body.insert("end", cl.AUTHOR, "bold")
        body.insert("end", f", no tema da {cl.ORGANIZATION}. Projeto de uso pessoal.\n")
        body.insert("end", "Código-fonte: ", "muted")
        self.link(body, cl.REPOSITORY_URL.removeprefix("https://"), cl.REPOSITORY_URL)
        body.insert("end", "\nEncontrou um problema? ", "muted")
        self.link(body, "Abra uma issue no GitHub ↗", cl.ISSUES_URL)
        body.insert("end", "\n")
        body.insert("end", "Feito com\n", "h2")
        body.insert("end", "O Cofre de Hades se apoia em projetos de código aberto. "
                    "Obrigado a quem os mantém.\n\n", "muted")
        for name, role in cl.TECHNOLOGIES:
            body.insert("end", "•  ", "bullet")
            body.insert("end", name, ("bullet", "bold"))
            body.insert("end", f" — {role}\n", ("bullet", "muted"))
        body.insert("end", "\nTelegram é marca da Telegram FZ-LLC. O Cofre de Hades não é "
                    "afiliado nem endossado pelo Telegram.\n", "small")

    def page_sistema(self, body, frame):
        body.insert("end", "Informações do sistema\n", "h1")
        body.insert("end", "Útil para relatar um problema. Nenhum dado é enviado "
                    "automaticamente.\n\n", "muted")
        rows = system_info(self.engine)
        width = max(len(k) for k, _ in rows) + 3
        for key, value in rows:
            body.insert("end", key.ljust(width), "bold")
            body.insert("end", value + "\n", "code")
        bar = ttk.Frame(frame, style="Page.TFrame", padding=(26, 0, 26, 12))
        bar.pack(fill="x", side="bottom", before=body)
        status = ttk.Label(bar, style="Muted.TLabel")

        def copy():
            text = "\n".join(f"{k}: {v}" for k, v in rows)
            self.window.clipboard_clear()
            self.window.clipboard_append(text)
            status.configure(text="Copiado para a área de transferência.")

        ttk.Button(bar, text="Copiar informações", command=copy).pack(side="left")
        status.pack(side="left", padx=12)

    def page_atalhos(self, body, _frame):
        from .viewmodel import SHORTCUTS
        body.insert("end", "Atalhos de teclado\n", "h1")
        body.insert("end", "Tudo pode ser feito só com o teclado. No Mac, ⌘ funciona "
                    "no lugar de Ctrl.\n\n", "muted")
        width = max(len(k) for k, _a, _d in SHORTCUTS) + 3
        for keys, _action, description in SHORTCUTS:
            body.insert("end", f" {keys} ".ljust(width), "code")
            body.insert("end", "   " + description + "\n")


# Nome antigo, mantido para quem importava a janela.
AboutWindow = AboutPage
