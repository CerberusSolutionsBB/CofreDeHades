"""Tema visual do Cofre de Hades baseado na estética OpenCode desktop.

Estética monocromática inspirada em terminais (Terminal Mono):
- Paleta monocromática (sem cores vibrantes), variações de opacidade de uma
  única cor base ("Tinta").
- Modo claro: tinta base #1F1F1F (100%), #626262 (70%), #D2D2D2 (20%).
- Modo escuro: tinta base #EEEEEE (100%), #AEAEAE (72%), #4B4B4B (28%).
- Estética "flat" e limpa: sem degradês, sem sombras projetadas, sem brilhos,
  sem múltiplas cores na marca.
- Estilo terminal (TUI): blocos bem delimitados, tipografia técnica,
  organização estruturada, fonte monoespaçada para dados.

Funciona em Linux, Windows e macOS via Tkinter/ttk.

Toda a lógica do gui.py permanece intacta — apenas a camada visual muda.
Versão 1.0.0.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk


# ---------------------------------------------------------------------------
# Paleta monocromática OpenCode — Modo Claro
# ---------------------------------------------------------------------------

LIGHT = {
    # 60% — Fundo base
    "bg_base": "#ffffff",
    "bg_surface": "#f5f5f5",
    "bg_panel": "#eaeaea",
    # 30% — Texto e bordas (tinta base)
    "text_100": "#1f1f1f",   # 100% — texto principal / contornos
    "text_72": "#626262",
    "text_28": "#d2d2d2",
    "text_70": "#626262",    # 70% — texto secundário
    "text_20": "#d2d2d2",    # 20% — preenchimento interno / suave
    "border": "#d2d2d2",
    "border_focus": "#626262",
    # 10% — Destaque (tinta base monocromática)
    "accent": "#1f1f1f",
    "accent_hover": "#626262",
    "accent_active": "#000000",
    # Estados semânticos (monocromáticos)
    "success": "#1f1f1f",
    "error": "#1f1f1f",
    "warning": "#1f1f1f",
    # Raio de canto (quase quadrado, estilo terminal)
    "corner": 0,
}

# ---------------------------------------------------------------------------
# Paleta monocromática OpenCode — Modo Escuro
# ---------------------------------------------------------------------------

DARK = {
    # 60% — Fundo base (preto puro)
    "bg_base": "#000000",
    "bg_surface": "#0a0a0a",
    "bg_panel": "#141414",
    # 30% — Texto e bordas (tinta base)
    "text_100": "#eeeeee",   # 100% — texto principal
    "text_70": "#aeaeae",
    "text_20": "#333333",
    "text_72": "#aeaeae",    # 72% — texto secundário
    "text_28": "#4b4b4b",    # 28% — texto suave / placeholder
    "border": "#333333",
    "border_focus": "#626262",
    # 10% — Destaque (tinta base monocromática)
    "accent": "#eeeeee",
    "accent_hover": "#d2d2d2",
    "accent_active": "#ffffff",
    # Estados semânticos (monocromáticos)
    "success": "#eeeeee",
    "error": "#eeeeee",
    "warning": "#eeeeee",
    # Raio de canto (quase quadrado, estilo terminal)
    "corner": 0,
}

THEMES = {"claro": LIGHT, "escuro": DARK}


def get_palette(name: str = "escuro") -> dict:
    """Retorna o dicionário de cores do tema solicitado."""
    return THEMES.get(name, DARK)


# ---------------------------------------------------------------------------
# Tipografia técnica (estilo terminal)
# ---------------------------------------------------------------------------

# Famílias monoespaçadas por plataforma (fallback em cascata)
MONO_FAMILY = ("Menlo", "Monaco", "Consolas", "Courier New", "monospace")
UI_FAMILY = ("Segoe UI", "Helvetica Neue", "Roboto", "Ubuntu", "sans-serif")

# Tamanhos de letra (estilo terminal, 9pt base, negrito para destaque)
FONT_SIZE_SMALL = 9
FONT_SIZE_NORMAL = 9
FONT_SIZE_MEDIUM = 9
FONT_SIZE_LARGE = 9
FONT_SIZE_TITLE = 9


def mono_font(size: int = FONT_SIZE_NORMAL, bold: bool = False) -> tuple:
    """Retorna tupla de fonte monoespaçada (estilo terminal)."""
    weight = "bold" if bold else "normal"
    return (MONO_FAMILY, size, weight)


def ui_font(size: int = FONT_SIZE_NORMAL, bold: bool = False) -> tuple:
    """Retorna tupla de fonte da interface (sans-serif)."""
    weight = "bold" if bold else "normal"
    return (UI_FAMILY, size, weight)


def apply_opencode_theme(root: tk.Tk, theme_name: str = "escuro") -> ttk.Style:
    """Aplica o tema OpenCode desktop aos widgets ttk da janela.

    Paleta monocromática, flat design, sem sombras ou degradês.
    Botões com formato simples (bordas retas, estilo terminal).
    Tipografia técnica com fonte monoespaçada para dados.
    Não destrói widgets existentes. Retorna o ttk.Style configurado.
    """
    p = get_palette(theme_name)
    style = ttk.Style(root)

    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    root.configure(background=p["bg_base"])

    # ---------- Frames ----------
    style.configure("TFrame", background=p["bg_base"])
    style.configure("Panel.TFrame", background=p["bg_surface"],
                    relief="flat", borderwidth=0)
    style.configure("Sidebar.TFrame", background=p["bg_panel"],
                    relief="flat", borderwidth=0)
    style.configure("Card.TFrame", background=p["bg_surface"],
                    relief="flat", borderwidth=0)

    # ---------- Labels ----------
    style.configure("TLabel", background=p["bg_base"], foreground=p["text_100"],
                    font=ui_font(FONT_SIZE_NORMAL))
    style.configure("Panel.TLabel", background=p["bg_surface"],
                    foreground=p["text_100"], font=ui_font(FONT_SIZE_NORMAL))
    style.configure("Sidebar.TLabel", background=p["bg_panel"],
                    foreground=p["text_100"], font=ui_font(FONT_SIZE_NORMAL))
    style.configure("Muted.TLabel", background=p["bg_base"],
                    foreground=p["text_20"], font=ui_font(FONT_SIZE_SMALL))
    style.configure("Secondary.TLabel", background=p["bg_base"],
                    foreground=p["text_70"], font=ui_font(FONT_SIZE_NORMAL))
    style.configure("Title.TLabel", background=p["bg_base"],
                    foreground=p["text_100"], font=ui_font(FONT_SIZE_TITLE, bold=True))
    style.configure("Data.TLabel", background=p["bg_base"],
                    foreground=p["text_100"], font=mono_font(FONT_SIZE_NORMAL))
    style.configure("DataMuted.TLabel", background=p["bg_base"],
                    foreground=p["text_70"], font=mono_font(FONT_SIZE_SMALL))

    # ---------- Botões ----------
    # Botão primário — tinta base monocromática, formato simples (borda reta)
    style.configure("Accent.TButton",
                    background=p["accent"], foreground=p["bg_base"],
                    font=ui_font(FONT_SIZE_NORMAL, bold=True),
                    borderwidth=0, focusthickness=0,
                    padding=(14, 8), relief="flat")
    style.map("Accent.TButton",
              background=[("active", p["accent_hover"]),
                          ("pressed", p["accent_active"]),
                          ("disabled", p["border"])],
              foreground=[("disabled", p["text_20"])])

    # Botão secundário — superfície sutil
    style.configure("Secondary.TButton",
                    background=p["bg_panel"], foreground=p["text_100"],
                    font=ui_font(FONT_SIZE_NORMAL),
                    borderwidth=1, focusthickness=0,
                    padding=(14, 8), relief="flat", bordercolor=p["border"])
    style.map("Secondary.TButton",
              background=[("active", p["bg_surface"]),
                          ("pressed", p["border_focus"]),
                          ("disabled", p["bg_base"])],
              foreground=[("disabled", p["text_20"])])

    # Botão perigo — monocromático (tinta base)
    style.configure("Danger.TButton",
                    background=p["text_100"], foreground=p["bg_base"],
                    font=ui_font(FONT_SIZE_NORMAL, bold=True),
                    borderwidth=0, focusthickness=0,
                    padding=(14, 8), relief="flat")
    style.map("Danger.TButton",
              background=[("active", p["accent_hover"]),
                          ("pressed", p["accent_active"]),
                          ("disabled", p["border"])],
              foreground=[("disabled", p["text_20"])])

    # Botão ícone (sidebar / toolbar) — formato quadrado simples
    style.configure("Icon.TButton",
                    background=p["bg_panel"], foreground=p["text_72"],
                    font=ui_font(FONT_SIZE_NORMAL),
                    borderwidth=0, focusthickness=0,
                    padding=(10, 8), anchor="w", relief="flat")
    style.map("Icon.TButton",
              background=[("active", p["bg_surface"]),
                          ("pressed", p["border_focus"]),
                          ("disabled", p["bg_base"])],
              foreground=[("disabled", p["text_28"])])

    # Botão fantasma — sem fundo, apenas texto
    style.configure("Ghost.TButton",
                    background=p["bg_base"], foreground=p["accent"],
                    font=ui_font(FONT_SIZE_NORMAL),
                    borderwidth=0, focusthickness=0,
                    padding=(8, 6), relief="flat")
    style.map("Ghost.TButton",
              background=[("active", p["bg_surface"]),
                          ("pressed", p["border_focus"]),
                          ("disabled", p["bg_base"])],
              foreground=[("disabled", p["text_28"])])

    # ---------- Entrada de texto ----------
    style.configure("TEntry",
                    fieldbackground=p["bg_surface"], foreground=p["text_100"],
                    insertcolor=p["accent"],
                    bordercolor=p["border"], lightcolor=p["bg_surface"],
                    darkcolor=p["bg_surface"], padding=(8, 6),
                    font=mono_font(FONT_SIZE_NORMAL))
    style.map("TEntry",
              bordercolor=[("focus", p["border_focus"]),
                           ("disabled", p["border"])],
              foreground=[("disabled", p["text_28"])])

    # ---------- Treeview / Lista ----------
    style.configure("Treeview",
                    background=p["bg_surface"], foreground=p["text_100"],
                    fieldbackground=p["bg_surface"],
                    bordercolor=p["border"], lightcolor=p["bg_surface"],
                    darkcolor=p["bg_surface"], rowheight=30,
                    font=mono_font(FONT_SIZE_NORMAL))
    style.configure("Treeview.Heading",
                    background=p["bg_panel"], foreground=p["text_72"],
                    font=ui_font(FONT_SIZE_SMALL, bold=True),
                    relief="flat", borderwidth=0)
    style.map("Treeview",
              background=[("selected", p["accent_active"])],
              foreground=[("selected", p["bg_base"])])

    # ---------- Scrollbar ----------
    style.configure("Vertical.TScrollbar",
                    background=p["border"], troughcolor=p["bg_base"],
                    bordercolor=p["bg_base"], arrowcolor=p["text_28"])
    style.map("Vertical.TScrollbar",
              background=[("active", p["text_28"])])

    # ---------- Progressbar ----------
    style.configure("Horizontal.TProgressbar",
                    background=p["accent"], troughcolor=p["border"],
                    bordercolor=p["bg_base"], lightcolor=p["accent"],
                    darkcolor=p["accent"])

    # ---------- Checkbutton ----------
    style.configure("TCheckbutton",
                    background=p["bg_base"], foreground=p["text_100"],
                    font=ui_font(FONT_SIZE_NORMAL))
    style.map("TCheckbutton",
              background=[("disabled", p["bg_base"])],
              foreground=[("disabled", p["text_28"])])

    return style


# ---------------------------------------------------------------------------
# Helpers de botão tk.Button (quando ttk não responde bem)
# ---------------------------------------------------------------------------

def accent_button(parent: tk.Widget, text: str, command,
                  theme_name: str = "escuro", **kwargs) -> tk.Button:
    """Botão primário monocromático (tinta base sobre fundo escuro)."""
    p = get_palette(theme_name)
    btn = tk.Button(parent, text=text, command=command,
                    bg=p["accent"], fg=p["bg_base"],
                    activebackground=p["accent_hover"],
                    activeforeground=p["bg_base"],
                    bd=0, relief="flat",
                    font=ui_font(FONT_SIZE_NORMAL, bold=True),
                    cursor="hand2", **kwargs)
    return btn


def secondary_button(parent: tk.Widget, text: str, command,
                     theme_name: str = "escuro", **kwargs) -> tk.Button:
    """Botão secundário (superfície sutil monocromática)."""
    p = get_palette(theme_name)
    btn = tk.Button(parent, text=text, command=command,
                    bg=p["bg_panel"], fg=p["text_100"],
                    activebackground=p["bg_surface"],
                    activeforeground=p["text_100"],
                    bd=0, relief="flat",
                    font=ui_font(FONT_SIZE_NORMAL),
                    cursor="hand2", **kwargs)
    # Borda sutil para contraste contra fundo preto
    btn.configure(highlightbackground=p["border"], highlightthickness=0,
                  highlightcolor=p["border_focus"])
    return btn


def danger_button(parent: tk.Widget, text: str, command,
                  theme_name: str = "escuro", **kwargs) -> tk.Button:
    """Botão de ação destrutiva (monocromático, tinta base)."""
    p = get_palette(theme_name)
    btn = tk.Button(parent, text=text, command=command,
                    bg=p["text_100"], fg=p["bg_base"],
                    activebackground=p["accent_hover"],
                    activeforeground=p["bg_base"],
                    bd=0, relief="flat",
                    font=ui_font(FONT_SIZE_NORMAL, bold=True),
                    cursor="hand2", **kwargs)
    return btn


def ghost_button(parent: tk.Widget, text: str, command,
                 theme_name: str = "escuro", **kwargs) -> tk.Button:
    """Botão fantasma (sem fundo, apenas texto monocromático)."""
    p = get_palette(theme_name)
    btn = tk.Button(parent, text=text, command=command,
                    bg=p["bg_base"], fg=p["accent"],
                    activebackground=p["bg_surface"],
                    activeforeground=p["accent_active"],
                    bd=0, relief="flat",
                    font=ui_font(FONT_SIZE_NORMAL),
                    cursor="hand2", **kwargs)
    return btn


def status_badge(parent: tk.Widget, text: str, kind: str = "info",
                 theme_name: str = "escuro", **kwargs) -> tk.Label:
    """Etiqueta pequena monocromática (fonte técnica)."""
    p = get_palette(theme_name)
    lbl = tk.Label(parent, text=text, bg=p["bg_surface"], fg=p["accent"],
                   font=mono_font(FONT_SIZE_SMALL, bold=True),
                   padx=8, pady=3, relief="flat", **kwargs)
    return lbl
