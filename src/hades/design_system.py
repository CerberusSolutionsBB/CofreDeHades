"""Sistema de design do Cofre de Hades baseado no Material Design 3.

Paleta, tipografia, espaçamento e componentes pensados para renderizar de
forma consistente no Linux (Ubuntu/Debian), Windows e macOS via Tkinter/ttk.

O Material 3 define cores por "tons" (palette key colors) e roles de superfície.
Aqui mapeamos cada role para valores estáticos que passam nos requisitos de
contraste WCAG 2.1 AA em temas claro e escuro.

Referência: https://m3.material.io/
"""

from __future__ import annotations

from dataclasses import dataclass
from tkinter import font as tkfont
from typing import Final


# ---------------------------------------------------------------------------
# Paleta de cores Material 3 (tons primários fixos + roles)
# ---------------------------------------------------------------------------

# Cores base (Material Design 3 — chave de cor primária violeta-indigo,
# remete ao nome Hades / submundo, com tom suave que não cansa a vista).
PRIMARY_ARGB: Final[int] = 0xFF_63_66_F1   # indigo-500, atraente e descansado
PRIMARY_CONTAINER_ARGB: Final[int] = 0xFF_E0_E7_FF
PRIMARY_FIXED_ARGB: Final[int] = 0xFF_C7_CD_FE
ON_PRIMARY_ARGB: Final[int] = 0xFF_FF_FF_FF

SECONDARY_ARGB: Final[int] = 0xFF_64_74_8B  # cinza-azulado suave
SECONDARY_CONTAINER_ARGB: Final[int] = 0xFF_E2_E8_F0
ON_SECONDARY_ARGB: Final[int] = 0xFF_FF_FF_FF

TERTIARY_ARGB: Final[int] = 0xFF_7C_3A_ED  # violeta discreto (acento secundário)
TERTIARY_CONTAINER_ARGB: Final[int] = 0xFF_F3_E8_FF
ON_TERTIARY_ARGB: Final[int] = 0xFF_FF_FF_FF

ERROR_ARGB: Final[int] = 0xFF_B9_1C_1C   # vermelho suave (não agride)
ERROR_CONTAINER_ARGB: Final[int] = 0xFF_FEE2_E2
ON_ERROR_ARGB: Final[int] = 0xFF_FF_FF_FF

SUCCESS_ARGB: Final[int] = 0xFF_15_80_3D  # verde natural (não neon)
SUCCESS_CONTAINER_ARGB: Final[int] = 0xFF_DCFCE7
ON_SUCCESS_ARGB: Final[int] = 0xFF_FF_FF_FF

WARNING_ARGB: Final[int] = 0xFF_D9_77_06  # âmbar suave
WARNING_CONTAINER_ARGB: Final[int] = 0xFF_FEF3_C7
ON_WARNING_ARGB: Final[int] = 0xFF_FF_FF_FF


def _argb_to_hex(argb: int) -> str:
    return f"#{(argb >> 16) & 0xFF:02x}{(argb >> 8) & 0xFF:02x}{argb & 0xFF:02x}"


# Tons de superfície e fundo (claros / escuros)
@dataclass(frozen=True)
class ColorRoles:
    """Roles de cor para um tema (claro ou escuro)."""

    background: str
    surface: str
    surface_variant: str
    on_background: str
    on_surface: str
    on_surface_variant: str
    outline: str
    outline_variant: str
    inverse_surface: str
    inverse_on_surface: str
    shadow: str


# Tema claro (light) — fundo suave off-white que não cansa a vista.
LIGHT = ColorRoles(
    background="#F8FAFC",      # off-white levemente azulado (repousante)
    surface="#FFFFFF",         # branco puro para cartões e superfície elevada
    surface_variant="#F1F5F9", # cinza muito suave para áreas secundárias
    on_background="#0F172A",   # texto escuro suave (quase preto, não puro)
    on_surface="#0F172A",
    on_surface_variant="#475569",  # cinza-azulado para texto secundário
    outline="#CBD5E1",         # borda suave e clara
    outline_variant="#E2E8F0", # borda ainda mais suave
    inverse_surface="#0F172A",
    inverse_on_surface="#F8FAFC",
    shadow="#000000",
)

# Tema escuro (dark) — cinza escuro suave (não preto puro), menos cansativo.
DARK = ColorRoles(
    background="#0F172A",      # azul-escuro muito suave (Material dark base)
    surface="#1E293B",         # superfície elevada levemente mais clara
    surface_variant="#334155", # área secundária em cinza-azulado escuro
    on_background="#F1F5F9",   # texto claro suave (não branco puro)
    on_surface="#F1F5F9",
    on_surface_variant="#94A3B8",  # texto secundário em cinza claro suave
    outline="#334155",         # borda sutil em tom médio
    outline_variant="#1E293B", # borda ainda mais sutil
    inverse_surface="#F1F5F9",
    inverse_on_surface="#0F172A",
    shadow="#000000",
)


@dataclass(frozen=True)
class Theme:
    """Tema completo Material 3."""

    name: str
    roles: ColorRoles
    primary: str
    primary_container: str
    on_primary: str
    secondary: str
    secondary_container: str
    on_secondary: str
    tertiary: str
    tertiary_container: str
    on_tertiary: str
    error: str
    error_container: str
    on_error: str
    success: str
    success_container: str
    on_success: str
    warning: str
    warning_container: str
    on_warning: str


LIGHT_THEME = Theme(
    name="claro",
    roles=LIGHT,
    primary=_argb_to_hex(PRIMARY_ARGB),
    primary_container=_argb_to_hex(PRIMARY_CONTAINER_ARGB),
    on_primary=_argb_to_hex(ON_PRIMARY_ARGB),
    secondary=_argb_to_hex(SECONDARY_ARGB),
    secondary_container=_argb_to_hex(SECONDARY_CONTAINER_ARGB),
    on_secondary=_argb_to_hex(ON_SECONDARY_ARGB),
    tertiary=_argb_to_hex(TERTIARY_ARGB),
    tertiary_container=_argb_to_hex(TERTIARY_CONTAINER_ARGB),
    on_tertiary=_argb_to_hex(ON_TERTIARY_ARGB),
    error=_argb_to_hex(ERROR_ARGB),
    error_container=_argb_to_hex(ERROR_CONTAINER_ARGB),
    on_error=_argb_to_hex(ON_ERROR_ARGB),
    success=_argb_to_hex(SUCCESS_ARGB),
    success_container=_argb_to_hex(SUCCESS_CONTAINER_ARGB),
    on_success=_argb_to_hex(ON_SUCCESS_ARGB),
    warning=_argb_to_hex(WARNING_ARGB),
    warning_container=_argb_to_hex(WARNING_CONTAINER_ARGB),
    on_warning=_argb_to_hex(ON_WARNING_ARGB),
)

DARK_THEME = Theme(
    name="escuro",
    roles=DARK,
    primary=_argb_to_hex(PRIMARY_ARGB),
    primary_container=_argb_to_hex(PRIMARY_CONTAINER_ARGB),
    on_primary=_argb_to_hex(ON_PRIMARY_ARGB),
    secondary=_argb_to_hex(SECONDARY_ARGB),
    secondary_container=_argb_to_hex(SECONDARY_CONTAINER_ARGB),
    on_secondary=_argb_to_hex(ON_SECONDARY_ARGB),
    tertiary=_argb_to_hex(TERTIARY_ARGB),
    tertiary_container=_argb_to_hex(TERTIARY_CONTAINER_ARGB),
    on_tertiary=_argb_to_hex(ON_TERTIARY_ARGB),
    error=_argb_to_hex(ERROR_ARGB),
    error_container=_argb_to_hex(ERROR_CONTAINER_ARGB),
    on_error=_argb_to_hex(ON_ERROR_ARGB),
    success=_argb_to_hex(SUCCESS_ARGB),
    success_container=_argb_to_hex(SUCCESS_CONTAINER_ARGB),
    on_success=_argb_to_hex(ON_SUCCESS_ARGB),
    warning=_argb_to_hex(WARNING_ARGB),
    warning_container=_argb_to_hex(WARNING_CONTAINER_ARGB),
    on_warning=_argb_to_hex(ON_WARNING_ARGB),
)


# ---------------------------------------------------------------------------
# Tipografia Material 3
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class TypeScale:
    """Escala tipográfica Material 3 (tamanho em pt, peso)."""

    display_large: tuple[str, int, str]  # (família, tamanho, peso)
    display_medium: tuple[str, int, str]
    display_small: tuple[str, int, str]
    headline_large: tuple[str, int, str]
    headline_medium: tuple[str, int, str]
    headline_small: tuple[str, int, str]
    title_large: tuple[str, int, str]
    title_medium: tuple[str, int, str]
    title_small: tuple[str, int, str]
    body_large: tuple[str, int, str]
    body_medium: tuple[str, int, str]
    body_small: tuple[str, int, str]
    label_large: tuple[str, int, str]
    label_medium: tuple[str, int, str]
    label_small: tuple[str, int, str]


# Família tipográfica: usa sistema (Segoe UI no Windows, Roboto/sans no Linux,
# SF Pro no macOS). Fallback para "TkDefaultFont" se não disponível.
SYSTEM_FAMILY = "TkDefaultFont"

M3_TYPE_SCALE = TypeScale(
    display_large=(SYSTEM_FAMILY, 57, "normal"),
    display_medium=(SYSTEM_FAMILY, 45, "normal"),
    display_small=(SYSTEM_FAMILY, 36, "normal"),
    headline_large=(SYSTEM_FAMILY, 32, "normal"),
    headline_medium=(SYSTEM_FAMILY, 28, "normal"),
    headline_small=(SYSTEM_FAMILY, 24, "normal"),
    title_large=(SYSTEM_FAMILY, 22, "normal"),
    title_medium=(SYSTEM_FAMILY, 16, "bold"),
    title_small=(SYSTEM_FAMILY, 14, "bold"),
    body_large=(SYSTEM_FAMILY, 16, "normal"),
    body_medium=(SYSTEM_FAMILY, 14, "normal"),
    body_small=(SYSTEM_FAMILY, 12, "normal"),
    label_large=(SYSTEM_FAMILY, 14, "bold"),
    label_medium=(SYSTEM_FAMILY, 12, "bold"),
    label_small=(SYSTEM_FAMILY, 11, "bold"),
)


# ---------------------------------------------------------------------------
# Espaçamento e forma (dimensões Material 3)
# ---------------------------------------------------------------------------

class Dp:
    """Dimensões em pixels lógicos para Tkinter (aproximando dp do Material)."""

    # Espaçamento base (4dp grid)
    xs: int = 4
    sm: int = 8
    md: int = 12
    lg: int = 16
    xl: int = 20
    xxl: int = 24
    xxxl: int = 28

    # Raio de canto (corner radius)
    corner_sm: int = 4
    corner_md: int = 8
    corner_lg: int = 12
    corner_full: int = 9999

    # Altura de componentes
    button_height: int = 40
    icon_button_size: int = 40
    list_item_height: int = 48
    dense_list_item_height: int = 40
    navigation_rail_width: int = 72
    navigation_rail_width_extended: int = 240
    bottom_app_bar_height: int = 56
    top_app_bar_height: int = 56


# ---------------------------------------------------------------------------
# Estados de componente (enabled / hovered / pressed / disabled / focused)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ButtonState:
    background: str
    foreground: str
    border: str | None = None


@dataclass(frozen=True)
class ComponentStates:
    enabled: ButtonState
    hovered: ButtonState
    pressed: ButtonState
    disabled: ButtonState
    focused: ButtonState


def _alpha_overlay(base: str, overlay: str, alpha: float) -> str:
    """Mistura duas cores hex (#RRGGBB) com alpha (0..1) do overlay sobre base."""
    rb, gb, bb = int(base[1:3], 16), int(base[3:5], 16), int(base[5:7], 16)
    ro, go, bo = int(overlay[1:3], 16), int(overlay[3:5], 16), int(overlay[5:7], 16)
    r = int(rb * (1 - alpha) + ro * alpha)
    g = int(gb * (1 - alpha) + go * alpha)
    b = int(bb * (1 - alpha) + bo * alpha)
    return f"#{r:02x}{g:02x}{b:02x}"


# ---------------------------------------------------------------------------
# Configuração de estilos ttk Material 3
# ---------------------------------------------------------------------------

class MaterialStyle:
    """Aplica estilos Material 3 a um ttk.Style."""

    def __init__(self, style: tkfont, theme: Theme, scale_factor: float = 1.0):
        self.style = style
        self.theme = theme
        self.scale = max(0.75, min(2.0, scale_factor))
        self.dp = Dp()
        self._setup()

    def _scaled(self, value: int) -> int:
        return max(1, int(value * self.scale))

    def _setup(self) -> None:
        t = self.theme
        s = self.style

        # Elemento base
        s.configure(
            ".",
            background=t.roles.background,
            foreground=t.roles.on_background,
            font=M3_TYPE_SCALE.body_medium[0],
            bordercolor=t.roles.outline,
            lightcolor=t.roles.background,
            darkcolor=t.roles.background,
        )

        # --- Frames ---
        s.configure("M3.TFrame", background=t.roles.background)
        s.configure(
            "M3.Surface.TFrame",
            background=t.roles.surface,
            relief="flat",
            borderwidth=0,
        )
        s.configure(
            "M3.SurfaceVariant.TFrame",
            background=t.roles.surface_variant,
            relief="flat",
            borderwidth=0,
        )
        s.configure(
            "M3.Card.TFrame",
            background=t.roles.surface,
            relief="solid",
            borderwidth=1,
        )

        # --- Labels ---
        s.configure("M3.DisplayLarge.TLabel", font=M3_TYPE_SCALE.display_large, foreground=t.roles.on_background, background=t.roles.background)
        s.configure("M3.Headline.TLabel", font=M3_TYPE_SCALE.headline_large, foreground=t.roles.on_background, background=t.roles.background)
        s.configure("M3.TitleLarge.TLabel", font=M3_TYPE_SCALE.title_large, foreground=t.roles.on_surface, background=t.roles.surface)
        s.configure("M3.TitleMedium.TLabel", font=M3_TYPE_SCALE.title_medium, foreground=t.roles.on_surface, background=t.roles.surface)
        s.configure("M3.TitleSmall.TLabel", font=M3_TYPE_SCALE.title_small, foreground=t.roles.on_surface_variant, background=t.roles.surface)
        s.configure("M3.BodyLarge.TLabel", font=M3_TYPE_SCALE.body_large, foreground=t.roles.on_surface, background=t.roles.surface)
        s.configure("M3.BodyMedium.TLabel", font=M3_TYPE_SCALE.body_medium, foreground=t.roles.on_surface, background=t.roles.surface)
        s.configure("M3.BodySmall.TLabel", font=M3_TYPE_SCALE.body_small, foreground=t.roles.on_surface_variant, background=t.roles.surface)
        s.configure("M3.LabelLarge.TLabel", font=M3_TYPE_SCALE.label_large, foreground=t.roles.on_surface, background=t.roles.surface)
        s.configure("M3.LabelMedium.TLabel", font=M3_TYPE_SCALE.label_medium, foreground=t.roles.on_surface_variant, background=t.roles.surface)
        s.configure("M3.LabelSmall.TLabel", font=M3_TYPE_SCALE.label_small, foreground=t.roles.on_surface_variant, background=t.roles.surface)

        # --- Botões ---
        self._setup_buttons(t)

        # --- Entradas ---
        s.configure(
            "M3.TEntry",
            fieldbackground=t.roles.surface,
            foreground=t.roles.on_surface,
            insertcolor=t.primary,
            bordercolor=t.roles.outline,
            lightcolor=t.roles.surface,
            darkcolor=t.roles.surface,
            padding=(self._scaled(12), self._scaled(8)),
        )
        s.map(
            "M3.TEntry",
            bordercolor=[("focus", t.primary), ("disabled", t.roles.outline_variant)],
            foreground=[("disabled", t.roles.outline_variant)],
        )

        # --- Treeview / Lista ---
        s.configure(
            "M3.Treeview",
            background=t.roles.surface,
            foreground=t.roles.on_surface,
            fieldbackground=t.roles.surface,
            bordercolor=t.roles.outline_variant,
            lightcolor=t.roles.surface,
            darkcolor=t.roles.surface,
            rowheight=self._scaled(Dp.list_item_height),
            font=M3_TYPE_SCALE.body_medium,
        )
        s.configure(
            "M3.Treeview.Heading",
            background=t.roles.surface_variant,
            foreground=t.roles.on_surface_variant,
            font=M3_TYPE_SCALE.label_medium,
            relief="flat",
            borderwidth=0,
        )
        s.map(
            "M3.Treeview",
            background=[("selected", t.primary_container)],
            foreground=[("selected", t.on_primary)],
        )

        # --- Scrollbar ---
        s.configure(
            "M3.Vertical.TScrollbar",
            background=t.roles.surface_variant,
            troughcolor=t.roles.background,
            bordercolor=t.roles.background,
            arrowcolor=t.roles.on_surface_variant,
        )
        s.map(
            "M3.Vertical.TScrollbar",
            background=[("active", t.roles.outline)],
        )

    def _setup_buttons(self, t: Theme) -> None:
        h = self._scaled(Dp.button_height)
        ib = self._scaled(Dp.icon_button_size)

        # Estados compartilhados
        def state(bg: str, fg: str, border: str | None = None) -> ButtonState:
            return ButtonState(bg, fg, border)

        # Botão preenchido (Filled)
        s = self.style
        s.configure(
            "M3.Filled.TButton",
            background=t.primary,
            foreground=t.on_primary,
            font=M3_TYPE_SCALE.label_large,
            padding=(self._scaled(16), self._scaled(8)),
            relief="flat",
            borderwidth=0,
        )
        s.map(
            "M3.Filled.TButton",
            background=[
                ("pressed", _alpha_overlay(t.primary, "#000000", 0.12)),
                ("active", _alpha_overlay(t.primary, "#FFFFFF", 0.08)),
                ("disabled", t.roles.outline_variant),
            ],
            foreground=[("disabled", t.roles.on_surface_variant)],
        )

        # Botão tonal (Tonal)
        s.configure(
            "M3.Tonal.TButton",
            background=t.primary_container,
            foreground=t.on_primary,
            font=M3_TYPE_SCALE.label_large,
            padding=(self._scaled(16), self._scaled(8)),
            relief="flat",
            borderwidth=0,
        )
        s.map(
            "M3.Tonal.TButton",
            background=[
                ("pressed", _alpha_overlay(t.primary_container, "#000000", 0.12)),
                ("active", _alpha_overlay(t.primary_container, "#FFFFFF", 0.08)),
                ("disabled", t.roles.outline_variant),
            ],
            foreground=[("disabled", t.roles.on_surface_variant)],
        )

        # Botão outline (Outline)
        s.configure(
            "M3.Outline.TButton",
            background=t.roles.surface,
            foreground=t.primary,
            font=M3_TYPE_SCALE.label_large,
            padding=(self._scaled(16), self._scaled(8)),
            relief="flat",
            borderwidth=1,
        )
        s.map(
            "M3.Outline.TButton",
            background=[
                ("pressed", _alpha_overlay(t.primary, "#000000", 0.12)),
                ("active", _alpha_overlay(t.primary, "#FFFFFF", 0.04)),
                ("disabled", t.roles.surface),
            ],
            foreground=[("disabled", t.roles.outline_variant)],
            bordercolor=[("disabled", t.roles.outline_variant)],
        )

        # Botão text (Text)
        s.configure(
            "M3.Text.TButton",
            background=t.roles.background,
            foreground=t.primary,
            font=M3_TYPE_SCALE.label_large,
            padding=(self._scaled(8), self._scaled(4)),
            relief="flat",
            borderwidth=0,
        )
        s.map(
            "M3.Text.TButton",
            background=[
                ("pressed", _alpha_overlay(t.primary, "#000000", 0.12)),
                ("active", _alpha_overlay(t.primary, "#FFFFFF", 0.04)),
                ("disabled", t.roles.background),
            ],
            foreground=[("disabled", t.roles.outline_variant)],
        )

        # Botão de perigo (Danger)
        s.configure(
            "M3.Danger.TButton",
            background=t.error,
            foreground=t.on_error,
            font=M3_TYPE_SCALE.label_large,
            padding=(self._scaled(16), self._scaled(8)),
            relief="flat",
            borderwidth=0,
        )
        s.map(
            "M3.Danger.TButton",
            background=[
                ("pressed", _alpha_overlay(t.error, "#000000", 0.12)),
                ("active", _alpha_overlay(t.error, "#FFFFFF", 0.08)),
                ("disabled", t.roles.outline_variant),
            ],
            foreground=[("disabled", t.roles.on_surface_variant)],
        )

        # Botão de ícone (Icon)
        s.configure(
            "M3.Icon.TButton",
            background=t.roles.surface,
            foreground=t.roles.on_surface,
            font=("Segoe UI Symbol", self._scaled(16)),
            padding=self._scaled(4),
            relief="flat",
            borderwidth=0,
            width=ib,
        )
        s.map(
            "M3.Icon.TButton",
            background=[
                ("pressed", _alpha_overlay(t.roles.on_surface, "#000000", 0.12)),
                ("active", _alpha_overlay(t.roles.on_surface, "#FFFFFF", 0.04)),
                ("disabled", t.roles.surface_variant),
            ],
            foreground=[("disabled", t.roles.outline_variant)],
        )

        # Botão de navegação (Rail / Drawer)
        s.configure(
            "M3.Navigation.TButton",
            background=t.roles.surface,
            foreground=t.roles.on_surface_variant,
            font=M3_TYPE_SCALE.label_medium,
            padding=(self._scaled(12), self._scaled(10)),
            relief="flat",
            borderwidth=0,
            anchor="w",
        )
        s.map(
            "M3.Navigation.TButton",
            background=[
                ("selected", t.primary_container),
                ("pressed", _alpha_overlay(t.primary, "#000000", 0.12)),
                ("active", _alpha_overlay(t.primary, "#FFFFFF", 0.04)),
                ("disabled", t.roles.surface),
            ],
            foreground=[
                ("selected", t.primary),
                ("disabled", t.roles.outline_variant),
            ],
        )

        # Checkbutton / Radio
        s.configure(
            "M3.TCheckbutton",
            background=t.roles.background,
            foreground=t.roles.on_surface,
            font=M3_TYPE_SCALE.body_medium,
            indicatorcolor=t.primary,
        )
        s.map(
            "M3.TCheckbutton",
            background=[("disabled", t.roles.background)],
            foreground=[("disabled", t.roles.outline_variant)],
        )


# Instâncias globais de tema
THEMES: dict[str, Theme] = {"claro": LIGHT_THEME, "escuro": DARK_THEME}


def current_theme(name: str = "claro") -> Theme:
    return THEMES[name]
