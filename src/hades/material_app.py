"""Aplicação e componentes Material Design 3 para Tkinter.

Fornece uma camada de estilo multiplataforma (Linux, Windows, macOS) baseada
no Material Design 3 (https://m3.material.io/), sobre ttk/Tkinter.

Uso básico:

    root = tk.Tk()
    app = MaterialApp(root, theme="claro")
    app.set_content(minha_tela)
    root.mainloop()

Componentes disponíveis:
- M3Button: botões preenchido, tonal, outline, text, perigo e ícone
- M3Card: card com elevação visual (sombra simulada por borda)
- M3ListItem: item de lista com ícone, texto principal e secundário
- M3NavigationRail: barra de navegação lateral (ícones, rótulos opcionais)
- M3TopAppBar: barra superior com título e ações
- M3BottomAppBar: barra inferior com ações
- M3Dialog: caixa de diálogo Material
- M3Snackbar: notificação temporária inferior
- M3TextField: campo de texto com rótulo flutuante
- M3Switch: interruptor Material
- M3Checkbox: caixa de seleção Material

Referência: https://m3.material.io/
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from .design_system import (
    Dp,
    M3_TYPE_SCALE,
    ComponentStates,
    LIGHT_THEME,
    MaterialStyle,
    Theme,
    _alpha_overlay,
    current_theme,
)


class MaterialApp:
    """Envolve uma janela Tk com estilo Material Design 3.

    Gerencia o ttk.Style, troca de temas (claro/escuro), fator de escala
    (DPI) e fornece métodos utilitários para criar componentes Material.
    """

    def __init__(self, master: tk.Tk | tk.Toplevel, theme: str = "claro",
                 scale_factor: float = 1.0):
        self.master = master
        self.theme_name = theme
        self.theme: Theme = current_theme(theme)
        self.style = ttk.Style(master)
        self.material = MaterialStyle(self.style, self.theme, scale_factor)
        self.scale_factor = scale_factor
        self._content: tk.Widget | None = None

        # Aplica o tema ao sistema
        self._apply_theme(theme)
        self._configure_root()

    def _apply_theme(self, name: str) -> None:
        self.theme = current_theme(name)
        self.theme_name = name
        self.material = MaterialStyle(self.style, self.theme, self.scale_factor)
        self.master.configure(background=self.theme.roles.background)

    def set_theme(self, name: str) -> None:
        """Altera o tema em tempo real (claro/escuro)."""
        if name not in ("claro", "escuro"):
            raise ValueError(f"Tema desconhecido: {name}")
        self._apply_theme(name)
        if self._content is not None:
            self._refresh_widgets(self._content)

    def toggle_theme(self) -> None:
        self.set_theme("escuro" if self.theme_name == "claro" else "claro")

    def _configure_root(self) -> None:
        self.master.option_add("*Font", M3_TYPE_SCALE.body_medium[0])
        self.master.configure(background=self.theme.roles.background)

    def _refresh_widgets(self, widget: tk.Widget) -> None:
        """Propagate theme change to children (best effort for ttk)."""
        try:
            widget.tk_setPalette(
                background=self.theme.roles.background,
                foreground=self.theme.roles.on_background,
                activeBackground=self.theme.primary_container,
                activeForeground=self.theme.on_primary,
                selectColor=self.theme.primary,
            )
        except tk.TclError:
            pass
        for child in widget.winfo_children():
            self._refresh_widgets(child)

    def set_content(self, widget: tk.Widget) -> None:
        """Define o conteúdo principal da janela."""
        if self._content is not None:
            self._content.pack_forget()
        self._content = widget
        widget.configure(background=self.theme.roles.background)
        widget.pack(fill="both", expand=True)

    # ---------- factories de componentes ----------

    def button(self, parent: tk.Widget, text: str, command: Callable[[], None] | None = None,
               variant: str = "filled", **kwargs) -> "M3Button":
        """Cria um botão Material.

        Variantes: filled, tonal, outline, text, danger, icon.
        """
        return M3Button(parent, app=self, text=text, command=command,
                        variant=variant, **kwargs)

    def card(self, parent: tk.Widget, **kwargs) -> "M3Card":
        return M3Card(parent, app=self, **kwargs)

    def list_item(self, parent: tk.Widget, **kwargs) -> "M3ListItem":
        return M3ListItem(parent, app=self, **kwargs)

    def navigation_rail(self, parent: tk.Widget, **kwargs) -> "M3NavigationRail":
        return M3NavigationRail(parent, app=self, **kwargs)

    def top_app_bar(self, parent: tk.Widget, title: str = "", **kwargs) -> "M3TopAppBar":
        return M3TopAppBar(parent, app=self, title=title, **kwargs)

    def bottom_app_bar(self, parent: tk.Widget, **kwargs) -> "M3BottomAppBar":
        return M3BottomAppBar(parent, app=self, **kwargs)

    def text_field(self, parent: tk.Widget, label: str = "", **kwargs) -> "M3TextField":
        return M3TextField(parent, app=self, label=label, **kwargs)

    def switch(self, parent: tk.Widget, variable: tk.BooleanVar,
               command: Callable[[], None] | None = None, **kwargs) -> "M3Switch":
        return M3Switch(parent, app=self, variable=variable, command=command, **kwargs)

    def checkbox(self, parent: tk.Widget, variable: tk.BooleanVar,
                 text: str = "", command: Callable[[], None] | None = None,
                 **kwargs) -> "M3Checkbox":
        return M3Checkbox(parent, app=self, variable=variable, text=text,
                          command=command, **kwargs)

    def dialog(self, title: str = "", message: str = "", parent: tk.Widget | None = None) -> "M3Dialog":
        return M3Dialog(self.master if parent is None else parent, app=self,
                        title=title, message=message)

    def snackbar(self, message: str, duration_ms: int = 3000,
                 action_text: str | None = None,
                 action_command: Callable[[], None] | None = None) -> "M3Snackbar":
        return M3Snackbar(self.master, app=self, message=message,
                          duration_ms=duration_ms, action_text=action_text,
                          action_command=action_command)


# ---------------------------------------------------------------------------
# Componentes base
# ---------------------------------------------------------------------------

class M3Widget:
    """Base para componentes Material com acesso ao app/tema."""

    def __init__(self, master: tk.Widget, app: MaterialApp, **kwargs):
        self.app = app
        self.theme = app.theme
        self.material = app.material
        self.master = master
        super().__init__() if hasattr(super(), "__init__") else None


class M3Button(ttk.Button, M3Widget):
    """Botão Material Design 3.

    Variantes:
    - filled: preenchido com cor primária (ação principal)
    - tonal: preenchido com container primário (ação média)
    - outline: fundo transparente com borda (ação secundária)
    - text: apenas texto (ação discreta)
    - danger: preenchido com cor de erro (ação destrutiva)
    - icon: apenas ícone (sem texto)
    """

    STYLE_MAP = {
        "filled": "M3.Filled.TButton",
        "tonal": "M3.Tonal.TButton",
        "outline": "M3.Outline.TButton",
        "text": "M3.Text.TButton",
        "danger": "M3.Danger.TButton",
        "icon": "M3.Icon.TButton",
    }

    def __init__(self, master: tk.Widget, app: MaterialApp, text: str = "",
                 command: Callable[[], None] | None = None,
                 variant: str = "filled", **kwargs):
        M3Widget.__init__(self, master, app, **kwargs)
        style_name = self.STYLE_MAP.get(variant, "M3.Filled.TButton")
        ttk.Button.__init__(self, master, style=style_name, text=text,
                            command=command, **kwargs)
        self.configure(cursor="hand2")
        self._bind_hover()

    def _bind_hover(self) -> None:
        self.bind("<Enter>", lambda _e: self.state(["!disabled", "active"]))
        self.bind("<Leave>", lambda _e: self.state(["!disabled", "!active"]))


class M3Card(tk.Frame, M3Widget):
    """Card Material: superfície elevada com borda sutil e cantos arredondados.

    Tkinter não renderiza sombras reais; a elevação é simulada com borda
    em outline_variant e fundo de superfície.
    """

    def __init__(self, master: tk.Widget, app: MaterialApp, elevation: int = 1,
                 padding: int = 16, **kwargs):
        M3Widget.__init__(self, master, app, **kwargs)
        tk.Frame.__init__(
            self, master,
            background=self.theme.roles.surface,
            highlightbackground=self.theme.roles.outline_variant,
            highlightthickness=1 if elevation > 0 else 0,
            highlightcolor=self.theme.roles.outline_variant,
            bd=0,
            relief="flat",
            **kwargs,
        )
        self._inner = tk.Frame(self, background=self.theme.roles.surface)
        self._inner.pack(fill="both", expand=True, padx=padding, pady=padding)

    @property
    def content(self) -> tk.Frame:
        return self._inner


class M3ListItem(tk.Frame, M3Widget):
    """Item de lista Material: ícone à esquerda, texto principal e secundário."""

    def __init__(self, master: tk.Widget, app: MaterialApp, leading: str | None = None,
                 title: str = "", subtitle: str | None = None,
                 trailing: str | None = None, selected: bool = False,
                 on_click: Callable[[], None] | None = None, dense: bool = False,
                 **kwargs):
        M3Widget.__init__(self, master, app, **kwargs)
        height = self.material._scaled(
            Dp.dense_list_item_height if dense else Dp.list_item_height
        )
        tk.Frame.__init__(
            self, master,
            background=self.theme.roles.surface,
            height=height,
            cursor="hand2" if on_click else "",
            **kwargs,
        )
        self.pack_propagate(False)

        container = tk.Frame(self, background=self.theme.roles.surface)
        container.pack(fill="both", expand=True, padx=self.material._scaled(16))

        if leading:
            tk.Label(container, text=leading, font=M3_TYPE_SCALE.body_large,
                     background=self.theme.roles.surface,
                     foreground=self.theme.primary).pack(side="left", padx=(0, 12))

        text_frame = tk.Frame(container, background=self.theme.roles.surface)
        text_frame.pack(side="left", fill="x", expand=True)

        tk.Label(text_frame, text=title, font=M3_TYPE_SCALE.title_medium,
                 background=self.theme.roles.surface,
                 foreground=self.theme.roles.on_surface,
                 anchor="w").pack(anchor="w")
        if subtitle:
            tk.Label(text_frame, text=subtitle, font=M3_TYPE_SCALE.body_small,
                     background=self.theme.roles.surface,
                     foreground=self.theme.roles.on_surface_variant,
                     anchor="w").pack(anchor="w")

        if trailing:
            tk.Label(container, text=trailing, font=M3_TYPE_SCALE.body_medium,
                     background=self.theme.roles.surface,
                     foreground=self.theme.roles.on_surface_variant,
                     anchor="e").pack(side="right")

        if selected:
            self.configure(background=self.theme.primary_container)
            for child in container.winfo_children():
                child.configure(background=self.theme.primary_container)
            for child in text_frame.winfo_children():
                child.configure(background=self.theme.primary_container)

        if on_click:
            def _click(_e):
                on_click()
            self.bind("<Button-1>", _click)
            container.bind("<Button-1>", _click)
            text_frame.bind("<Button-1>", _click)


class M3NavigationRail(tk.Frame, M3Widget):
    """Barra de navegação lateral Material (ícones, rótulos opcionais estendidos)."""

    def __init__(self, master: tk.Widget, app: MaterialApp,
                 destinations: list[dict] | None = None,
                 selected_index: int = 0,
                 on_select: Callable[[int], None] | None = None,
                 extended: bool = False, **kwargs):
        """
        destinations: lista de dicts com keys: label, icon (str/símbolo),
                      opcionalmente selected_icon.
        """
        M3Widget.__init__(self, master, app, **kwargs)
        width = (Dp.navigation_rail_width_extended if extended
                 else Dp.navigation_rail_width)
        tk.Frame.__init__(
            self, master,
            background=self.theme.roles.surface,
            width=self.material._scaled(width),
            **kwargs,
        )
        self.pack_propagate(False)

        self.destinations = destinations or []
        self.selected_index = selected_index
        self.on_select = on_select
        self.extended = extended
        self.buttons: list[ttk.Button] = []

        self._build()

    def _build(self) -> None:
        for i, dest in enumerate(self.destinations):
            label = dest.get("label", "")
            icon = dest.get("icon", "●")
            btn = ttk.Button(
                self,
                text=(f"{icon}  {label}" if self.extended and label else icon),
                style="M3.Navigation.TButton",
                command=lambda idx=i: self._select(idx),
            )
            btn.pack(fill="x", pady=self.material._scaled(2),
                     padx=self.material._scaled(8))
            self.buttons.append(btn)
        self._select(self.selected_index)

    def _select(self, index: int) -> None:
        self.selected_index = index
        for i, btn in enumerate(self.buttons):
            if i == index:
                btn.state(["selected"])
            else:
                btn.state(["!selected"])
        if self.on_select:
            self.on_select(index)


class M3TopAppBar(tk.Frame, M3Widget):
    """Barra superior Material com título e ações à direita."""

    def __init__(self, master: tk.Widget, app: MaterialApp, title: str = "",
                 leading: str | None = None, **kwargs):
        M3Widget.__init__(self, master, app, **kwargs)
        height = self.material._scaled(Dp.top_app_bar_height)
        tk.Frame.__init__(
            self, master,
            background=self.theme.primary,
            height=height,
            **kwargs,
        )
        self.pack_propagate(False)

        if leading:
            tk.Label(self, text=leading, font=M3_TYPE_SCALE.title_large,
                     background=self.theme.primary,
                     foreground=self.theme.on_primary,
                     anchor="w").pack(side="left", padx=self.material._scaled(16))

        tk.Label(self, text=title, font=M3_TYPE_SCALE.title_medium,
                 background=self.theme.primary,
                 foreground=self.theme.on_primary,
                 anchor="w").pack(side="left", padx=self.material._scaled(16),
                                  fill="x", expand=True)

        self.actions = tk.Frame(self, background=self.theme.primary)
        self.actions.pack(side="right", padx=self.material._scaled(8))

    def add_action(self, text: str, command: Callable[[], None],
                   icon: str | None = None) -> tk.Button:
        btn = tk.Button(
            self.actions,
            text=f"{icon}  {text}" if icon else text,
            font=M3_TYPE_SCALE.label_medium,
            background=self.theme.primary,
            foreground=self.theme.on_primary,
            activebackground=_alpha_overlay(self.theme.primary, "#FFFFFF", 0.1),
            activeforeground=self.theme.on_primary,
            bd=0,
            relief="flat",
            cursor="hand2",
            command=command,
        )
        btn.pack(side="right", padx=self.material._scaled(8))
        return btn


class M3BottomAppBar(tk.Frame, M3Widget):
    """Barra inferior Material com ações."""

    def __init__(self, master: tk.Widget, app: MaterialApp, **kwargs):
        M3Widget.__init__(self, master, app, **kwargs)
        height = self.material._scaled(Dp.bottom_app_bar_height)
        tk.Frame.__init__(
            self, master,
            background=self.theme.roles.surface,
            height=height,
            highlightbackground=self.theme.roles.outline_variant,
            highlightthickness=1,
            **kwargs,
        )
        self.pack_propagate(False)
        self.actions = tk.Frame(self, background=self.theme.roles.surface)
        self.actions.pack(side="right", padx=self.material._scaled(12),
                          pady=self.material._scaled(8))

    def add_action(self, text: str, command: Callable[[], None],
                   icon: str | None = None) -> tk.Button:
        btn = tk.Button(
            self.actions,
            text=f"{icon}  {text}" if icon else text,
            font=M3_TYPE_SCALE.label_medium,
            background=self.theme.roles.surface,
            foreground=self.theme.primary,
            activebackground=_alpha_overlay(self.theme.primary, "#000000", 0.08),
            activeforeground=self.theme.primary,
            bd=0,
            relief="flat",
            cursor="hand2",
            command=command,
        )
        btn.pack(side="left", padx=self.material._scaled(8))
        return btn


class M3TextField(tk.Frame, M3Widget):
    """Campo de texto com rótulo flutuante (simplificado)."""

    def __init__(self, master: tk.Widget, app: MaterialApp, label: str = "",
                 variable: tk.StringVar | None = None,
                 show: str | None = None, **kwargs):
        M3Widget.__init__(self, master, app, **kwargs)
        tk.Frame.__init__(self, master, background=self.theme.roles.background, **kwargs)

        self.label_text = label
        self.var = variable or tk.StringVar()
        self.show = show

        self.label = tk.Label(
            self, text=label, font=M3_TYPE_SCALE.label_small,
            background=self.theme.roles.background,
            foreground=self.theme.roles.on_surface_variant,
            anchor="w",
        )
        self.label.pack(fill="x", padx=self.material._scaled(4),
                        pady=(0, self.material._scaled(2)))

        self.entry = tk.Entry(
            self, textvariable=self.var, show=show,
            font=M3_TYPE_SCALE.body_medium,
            background=self.theme.roles.surface,
            foreground=self.theme.roles.on_surface,
            insertbackground=self.theme.primary,
            relief="solid",
            bd=1,
            highlightthickness=0,
        )
        self.entry.pack(fill="x", padx=self.material._scaled(4),
                        pady=(0, self.material._scaled(8)))
        self.entry.configure(
            highlightbackground=self.theme.roles.outline,
            highlightcolor=self.theme.primary,
        )
        self.entry.bind("<FocusIn>", self._focus_in)
        self.entry.bind("<FocusOut>", self._focus_out)

    def _focus_in(self, _e) -> None:
        self.entry.configure(highlightbackground=self.theme.primary,
                             highlightthickness=2)

    def _focus_out(self, _e) -> None:
        self.entry.configure(highlightbackground=self.theme.roles.outline,
                             highlightthickness=1)

    @property
    def value(self) -> str:
        return self.var.get()

    @value.setter
    def value(self, text: str) -> None:
        self.var.set(text)


class M3Switch(tk.Frame, M3Widget):
    """Interruptor Material simples (bola sobre trilho)."""

    def __init__(self, master: tk.Widget, app: MaterialApp,
                 variable: tk.BooleanVar,
                 command: Callable[[], None] | None = None, **kwargs):
        M3Widget.__init__(self, master, app, **kwargs)
        tk.Frame.__init__(self, master,
                          background=self.theme.roles.background, **kwargs)

        self.var = variable
        self.command = command
        self.size = self.material._scaled(44)
        self.track_height = self.material._scaled(14)
        self.thumb_radius = self.material._scaled(10)

        self.canvas = tk.Canvas(
            self, width=self.size, height=self.track_height,
            background=self.theme.roles.background,
            highlightthickness=0, bd=0,
        )
        self.canvas.pack()

        self.track = self.canvas.create_rectangle(
            0, (self.track_height - self.thumb_radius * 2) // 2,
            self.size, (self.track_height + self.thumb_radius * 2) // 2,
            fill=self.theme.roles.outline_variant, outline="",
        )
        self.thumb = self.canvas.create_oval(
            4, 4, 4 + self.thumb_radius * 2, 4 + self.thumb_radius * 2,
            fill=self.theme.roles.outline, outline="",
        )

        self.canvas.bind("<Button-1>", self._toggle)
        self.var.trace_add("write", lambda *_: self._draw())

        self._draw()

    def _draw(self) -> None:
        on = bool(self.var.get())
        track_color = self.theme.primary if on else self.theme.roles.outline_variant
        thumb_color = self.theme.on_primary if on else self.theme.roles.surface
        self.canvas.itemconfig(self.track, fill=track_color)
        x = self.size - self.thumb_radius * 2 - 4 if on else 4
        self.canvas.coords(
            self.thumb, x, 4, x + self.thumb_radius * 2,
            4 + self.thumb_radius * 2,
        )
        self.canvas.itemconfig(self.thumb, fill=thumb_color)

    def _toggle(self, _e) -> None:
        self.var.set(not self.var.get())
        if self.command:
            self.command()


class M3Checkbox(tk.Frame, M3Widget):
    """Caixa de seleção Material estilizada."""

    def __init__(self, master: tk.Widget, app: MaterialApp,
                 variable: tk.BooleanVar, text: str = "",
                 command: Callable[[], None] | None = None, **kwargs):
        M3Widget.__init__(self, master, app, **kwargs)
        tk.Frame.__init__(self, master,
                          background=self.theme.roles.background, **kwargs)

        self.var = variable
        self.command = command

        size = self.material._scaled(20)
        self.canvas = tk.Canvas(
            self, width=size, height=size,
            background=self.theme.roles.background,
            highlightthickness=0, bd=0,
        )
        self.canvas.pack(side="left", padx=(0, self.material._scaled(8)))

        self.box = self.canvas.create_rectangle(
            0, 0, size, size,
            fill=self.theme.roles.surface,
            outline=self.theme.roles.outline,
            width=1,
        )
        self.check = self.canvas.create_text(
            size // 2, size // 2, text="✓", fill=self.theme.on_primary,
            font=("Segoe UI Symbol", self.material._scaled(14), "bold"),
            state="hidden",
        )

        self.lbl = tk.Label(
            self, text=text, font=M3_TYPE_SCALE.body_medium,
            background=self.theme.roles.background,
            foreground=self.theme.roles.on_surface,
            anchor="w",
        )
        self.lbl.pack(side="left", fill="x", expand=True)

        for widget in (self.canvas, self.lbl):
            widget.bind("<Button-1>", self._toggle)

        self.var.trace_add("write", lambda *_: self._draw())
        self._draw()

    def _draw(self) -> None:
        if bool(self.var.get()):
            self.canvas.itemconfig(self.box, fill=self.theme.primary,
                                   outline=self.theme.primary)
            self.canvas.itemconfig(self.check, state="normal")
        else:
            self.canvas.itemconfig(self.box, fill=self.theme.roles.surface,
                                   outline=self.theme.roles.outline)
            self.canvas.itemconfig(self.check, state="hidden")

    def _toggle(self, _e) -> None:
        self.var.set(not self.var.get())
        if self.command:
            self.command()


# ---------------------------------------------------------------------------
# Dialog e Snackbar
# ---------------------------------------------------------------------------

class M3Dialog(tk.Toplevel, M3Widget):
    """Caixa de diálogo Material."""

    def __init__(self, master: tk.Widget, app: MaterialApp, title: str = "",
                 message: str = "", **kwargs):
        M3Widget.__init__(self, master, app, **kwargs)
        tk.Toplevel.__init__(self, master, **kwargs)
        self.title(title or "Cofre de Hades")
        self.configure(background=self.theme.roles.background)
        self.transient(master)
        self.grab_set()

        container = tk.Frame(self, background=self.theme.roles.surface)
        container.pack(fill="both", expand=True, padx=24, pady=24)

        if title:
            tk.Label(container, text=title, font=M3_TYPE_SCALE.title_medium,
                     background=self.theme.roles.surface,
                     foreground=self.theme.roles.on_surface).pack(anchor="w")
        if message:
            tk.Label(container, text=message, font=M3_TYPE_SCALE.body_medium,
                     background=self.theme.roles.surface,
                     foreground=self.theme.roles.on_surface_variant,
                     wraplength=400, justify="left").pack(anchor="w",
                                                          pady=(8, 24))

        btn_frame = tk.Frame(container, background=self.theme.roles.surface)
        btn_frame.pack(anchor="e")
        tk.Button(btn_frame, text="Cancelar", command=self.destroy,
                  font=M3_TYPE_SCALE.label_medium,
                  background=self.theme.roles.background,
                  foreground=self.theme.roles.on_surface_variant,
                  bd=0, relief="flat", cursor="hand2").pack(side="right", padx=(8, 0))
        tk.Button(btn_frame, text="Confirmar", command=self.destroy,
                  font=M3_TYPE_SCALE.label_medium,
                  background=self.theme.primary,
                  foreground=self.theme.on_primary,
                  bd=0, relief="flat", cursor="hand2").pack(side="right")

        self.wait_visibility()
        self.grab_set()


class M3Snackbar(tk.Toplevel, M3Widget):
    """Notificação temporária na parte inferior da tela."""

    def __init__(self, master: tk.Widget, app: MaterialApp, message: str,
                 duration_ms: int = 3000,
                 action_text: str | None = None,
                 action_command: Callable[[], None] | None = None, **kwargs):
        M3Widget.__init__(self, master, app, **kwargs)
        tk.Toplevel.__init__(self, master, **kwargs)
        self.overrideredirect(True)
        self.configure(background=self.theme.roles.inverse_surface)
        self.attributes("-topmost", True)

        container = tk.Frame(self, background=self.theme.roles.inverse_surface)
        container.pack(fill="x", padx=16, pady=12)

        tk.Label(container, text=message, font=M3_TYPE_SCALE.body_medium,
                 background=self.theme.roles.inverse_surface,
                 foreground=self.theme.roles.inverse_on_surface,
                 anchor="w").pack(side="left", fill="x", expand=True)

        if action_text and action_command:
            tk.Button(container, text=action_text, command=action_command,
                      font=M3_TYPE_SCALE.label_medium,
                      background=self.theme.roles.inverse_surface,
                      foreground=self.theme.primary,
                      bd=0, relief="flat", cursor="hand2").pack(side="right")

        # Posiciona na parte inferior central da janela master
        self.master.update_idletasks()
        mx = self.master.winfo_rootx()
        my = self.master.winfo_rooty()
        mw = self.master.winfo_width()
        mh = self.master.winfo_height()
        w = 400
        h = 60
        x = mx + (mw - w) // 2
        y = my + mh - h - 40
        self.geometry(f"{w}x{h}+{x}+{y}")

        self.after(duration_ms, self.destroy)
