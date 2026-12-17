"""Tema visual do Cofre de Hades baseado na regra 60-30-10.

A regra 60-30-10 cria hierarquia visual sem poluir a interface:

  60% — Cor Dominante (Base): fundos, áreas de respiro, cartões neutros.
  30% — Cor Secundária (Apoio): barras de navegação, menus laterais,
       cabeçalhos, rodapés, textos secundários.
  10% — Cor de Destaque (Foco): botões de ação principal (CTAs), links
       ativos, notificações, ícones de alerta.

Este módulo NÃO altera a lógica do gui.py. Ele apenas aplica um
ttk.Style sobre os widgets existentes, preservando todas as funções,
regras e ações da versão anterior.

Funciona em Linux (Ubuntu/Debian), Windows e macOS via Tkinter/ttk.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Final


# ---------------------------------------------------------------------------
# Paleta 60-30-10
# ---------------------------------------------------------------------------

# 60% — Cor Dominante (Base): fundo da aplicação, áreas de respiro.
BACKGROUND_BASE: Final[str] = "#FAFBFC"      # quase branco, levemente azulado
CARD_BASE: Final[str] = "#FFFFFF"            # branco puro para cartões
TEXT_BASE: Final[str] = "#1A1A1A"            # quase preto para leitura
TEXT_MUTED: Final[str] = "#5B6770"           # cinza azulado para secundário

# 30% — Cor Secundária (Apoio): barra lateral, cabeçalho, rodapé.
NAV_BG: Final[str] = "#E8EDF2"               # azul cinza claro para navegação
NAV_ACTIVE: Final[str] = "#D5DEE5"           # tom um pouco mais escuro ao selecionar
HEADER_BG: Final[str] = "#FFFFFF"            # cabeçalho branco com sombra sutil
FOOTER_BG: Final[str] = "#F2F4F7"            # rodapé neutro

# 10% — Cor de Destaque (Foco): CTAs, links ativos, alertas.
ACCENT: Final[str] = "#2563EB"               # azul elétrico para ação principal
ACCENT_HOVER: Final[str] = "#1D4ED8"         # azul mais escuro no hover
ACCENT_ACTIVE: Final[str] = "#1E40AF"        # azul ativo/clicado
ACCENT_TEXT: Final[str] = "#FFFFFF"          # texto sobre o destaque

# Estados semânticos (variações de brilho/saturação da base e secundária)
SUCCESS: Final[str] = "#15803D"              # verde (variação da base)
SUCCESS_BG: Final[str] = "#ECFDF5"
ERROR: Final[str] = "#DC2626"                # vermelho (variação da base)
ERROR_BG: Final[str] = "#FEF2F2"
WARNING: Final[str] = "#D97706"              # âmbar (variação da base)
WARNING_BG: Final[str] = "#FFFBEB"
INFO: Final[str] = "#2563EB"                 # azul (igual ao destaque)
INFO_BG: Final[str] = "#EFF6FF"

BORDER: Final[str] = "#D9DCDE"               # borda sutil
BORDER_FOCUS: Final[str] = "#2563EB"         # borda no foco (destaque)


def apply_theme(root: tk.Tk) -> ttk.Style:
    """Aplica o tema 60-30-10 aos widgets ttk da janela.

    Pode ser chamado a qualquer momento; não destrói widgets existentes.
    Retorna o ttk.Style configurado.
    """
    style = ttk.Style(root)

    # Usa 'clam' como base porque permite personalização de cores em
    # todas as plataformas (Linux, Windows, macOS).
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    # ---------- cores da janela ----------
    root.configure(background=BACKGROUND_BASE)

    # ---------- Frame ----------
    style.configure("TFrame", background=BACKGROUND_BASE)
    style.configure("Card.TFrame", background=CARD_BASE,
                    relief="solid", borderwidth=1, bordercolor=BORDER)
    style.configure("Nav.TFrame", background=NAV_BG)
    style.configure("Header.TFrame", background=HEADER_BG,
                    relief="solid", borderwidth=0, bordercolor=BORDER)
    style.configure("Footer.TFrame", background=FOOTER_BG,
                    relief="solid", borderwidth=0, bordercolor=BORDER)

    # ---------- Label ----------
    style.configure("TLabel", background=BACKGROUND_BASE, foreground=TEXT_BASE,
                    font=("Segoe UI", 10, "normal"))
    style.configure("Card.TLabel", background=CARD_BASE, foreground=TEXT_BASE)
    style.configure("Nav.TLabel", background=NAV_BG, foreground=TEXT_BASE)
    style.configure("Header.TLabel", background=HEADER_BG, foreground=TEXT_BASE,
                    font=("Segoe UI", 12, "bold"))
    style.configure("Muted.TLabel", background=BACKGROUND_BASE,
                    foreground=TEXT_MUTED, font=("Segoe UI", 9, "normal"))
    style.configure("Title.TLabel", background=BACKGROUND_BASE,
                    foreground=TEXT_BASE, font=("Segoe UI", 14, "bold"))

    # ---------- Botões ----------
    # Botão principal — 10% destaque (CTA)
    style.configure("Accent.TButton",
                    background=ACCENT, foreground=ACCENT_TEXT,
                    font=("Segoe UI", 10, "bold"),
                    borderwidth=0, focusthickness=0,
                    padding=(16, 8))
    style.map("Accent.TButton",
              background=[("active", ACCENT_HOVER),
                          ("pressed", ACCENT_ACTIVE),
                          ("disabled", BORDER)],
              foreground=[("disabled", TEXT_MUTED)])

    # Botão secundário — 30% apoio
    style.configure("Secondary.TButton",
                    background=NAV_BG, foreground=TEXT_BASE,
                    font=("Segoe UI", 10, "normal"),
                    borderwidth=1, focusthickness=0,
                    padding=(16, 8), relief="solid", bordercolor=BORDER)
    style.map("Secondary.TButton",
              background=[("active", NAV_ACTIVE),
                          ("pressed", BORDER),
                          ("disabled", BACKGROUND_BASE)],
              foreground=[("disabled", TEXT_MUTED)])

    # Botão perigo — destaque de erro (variação da base)
    style.configure("Danger.TButton",
                    background=ERROR, foreground=ACCENT_TEXT,
                    font=("Segoe UI", 10, "bold"),
                    borderwidth=0, focusthickness=0,
                    padding=(16, 8))
    style.map("Danger.TButton",
              background=[("active", "#B91C1C"),
                          ("pressed", "#991B1B"),
                          ("disabled", BORDER)],
              foreground=[("disabled", TEXT_MUTED)])

    # Botão ícone (sidebar)
    style.configure("Icon.TButton",
                    background=NAV_BG, foreground=TEXT_BASE,
                    font=("Segoe UI", 11, "normal"),
                    borderwidth=0, focusthickness=0,
                    padding=(12, 10), anchor="w")
    style.map("Icon.TButton",
              background=[("active", NAV_ACTIVE),
                          ("pressed", BORDER),
                          ("disabled", BACKGROUND_BASE)],
              foreground=[("disabled", TEXT_MUTED)])

    # ---------- Entrada de texto ----------
    style.configure("TEntry",
                    fieldbackground=CARD_BASE, foreground=TEXT_BASE,
                    insertcolor=ACCENT,
                    bordercolor=BORDER, lightcolor=CARD_BASE,
                    darkcolor=CARD_BASE, padding=(8, 6))
    style.map("TEntry",
              bordercolor=[("focus", BORDER_FOCUS),
                           ("disabled", BORDER)],
              foreground=[("disabled", TEXT_MUTED)])

    # ---------- Treeview / Lista ----------
    style.configure("Treeview",
                    background=CARD_BASE, foreground=TEXT_BASE,
                    fieldbackground=CARD_BASE,
                    bordercolor=BORDER, lightcolor=CARD_BASE,
                    darkcolor=CARD_BASE, rowheight=30,
                    font=("Segoe UI", 10, "normal"))
    style.configure("Treeview.Heading",
                    background=NAV_BG, foreground=TEXT_BASE,
                    font=("Segoe UI", 10, "bold"),
                    relief="flat", borderwidth=0)
    style.map("Treeview",
              background=[("selected", ACCENT)],
              foreground=[("selected", ACCENT_TEXT)])

    # ---------- Scrollbar ----------
    style.configure("Vertical.TScrollbar",
                    background=BORDER, troughcolor=BACKGROUND_BASE,
                    bordercolor=BACKGROUND_BASE, arrowcolor=TEXT_MUTED)
    style.map("Vertical.TScrollbar",
              background=[("active", TEXT_MUTED)])

    # ---------- Progressbar ----------
    style.configure("Horizontal.TProgressbar",
                    background=ACCENT, troughcolor=BORDER,
                    bordercolor=BACKGROUND_BASE, lightcolor=ACCENT,
                    darkcolor=ACCENT)

    # ---------- Checkbutton / Radio ----------
    style.configure("TCheckbutton",
                    background=BACKGROUND_BASE, foreground=TEXT_BASE,
                    font=("Segoe UI", 10, "normal"))
    style.map("TCheckbutton",
              background=[("disabled", BACKGROUND_BASE)],
              foreground=[("disabled", TEXT_MUTED)])

    return style


def accent_button(parent: tk.Widget, text: str, command,
                  **kwargs) -> tk.Button:
    """Cria um botão tk.Button com cor de destaque (10%),
    útil quando o ttk.Button não responde bem a cores em alguma plataforma."""
    btn = tk.Button(parent, text=text, command=command,
                    bg=ACCENT, fg=ACCENT_TEXT,
                    activebackground=ACCENT_HOVER,
                    activeforeground=ACCENT_TEXT,
                    bd=0, relief="flat",
                    font=("Segoe UI", 10, "bold"),
                    cursor="hand2", **kwargs)
    return btn


def secondary_button(parent: tk.Widget, text: str, command,
                     **kwargs) -> tk.Button:
    """Cria um botão secundário (30% apoio)."""
    btn = tk.Button(parent, text=text, command=command,
                    bg=NAV_BG, fg=TEXT_BASE,
                    activebackground=NAV_ACTIVE,
                    activeforeground=TEXT_BASE,
                    bd=1, relief="solid",
                    font=("Segoe UI", 10, "normal"),
                    cursor="hand2", **kwargs)
    return btn


def danger_button(parent: tk.Widget, text: str, command,
                  **kwargs) -> tk.Button:
    """Cria um botão de perigo (variação da base)."""
    btn = tk.Button(parent, text=text, command=command,
                    bg=ERROR, fg=ACCENT_TEXT,
                    activebackground="#B91C1C",
                    activeforeground=ACCENT_TEXT,
                    bd=0, relief="flat",
                    font=("Segoe UI", 10, "bold"),
                    cursor="hand2", **kwargs)
    return btn


def badge(parent: tk.Widget, text: str, kind: str = "info",
          **kwargs) -> tk.Label:
    """Cria uma etiqueta pequena com cor semântica."""
    colors = {
        "success": (SUCCESS_BG, SUCCESS),
        "error": (ERROR_BG, ERROR),
        "warning": (WARNING_BG, WARNING),
        "info": (INFO_BG, INFO),
    }
    bg, fg = colors.get(kind, (INFO_BG, INFO))
    lbl = tk.Label(parent, text=text, bg=bg, fg=fg,
                   font=("Segoe UI", 8, "bold"),
                   padx=6, pady=2, relief="flat", **kwargs)
    return lbl
