"""Sistema visual "web" do Cofre de Hades (v0.21.0).

Uma única fonte de cores, fontes e formas para todas as janelas, para que o
aplicativo lembre um painel web moderno: barra superior com marca e busca,
botões arredondados (primário preenchido, secundário com contorno), cartões
com borda fina, abas sublinhadas e rodapé com links.

As cores mantêm contraste AA/AAA nos pares de texto principais.
"""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageTk

PALETTES = {
    "claro": {
        "page": "#ffffff", "surface": "#f5f5f5", "subtle": "#eaeaea",
        "hover": "#dedede", "border": "#dedede", "border_strong": "#bcbcbc",
        "text": "#1f1f1f", "muted": "#626262",
        "accent": "#1f1f1f", "accent_hover": "#626262", "accent_soft": "#f5f5f5",
        "on_accent": "#ffffff", "danger": "#1f1f1f", "danger_soft": "#f5f5f5",
        "ok": "#1f1f1f", "ok_soft": "#f5f5f5", "brand": "#1f1f1f", "brand_2": "#626262",
    },
    "escuro": {
        "page": "#0a0a0a", "surface": "#141414", "subtle": "#1e1e1e",
        "hover": "#2a2a2a", "border": "#2a2a2a", "border_strong": "#4b4b4b",
        "text": "#eeeeee", "muted": "#aeaeae",
        "accent": "#eeeeee", "accent_hover": "#d2d2d2", "accent_soft": "#141414",
        "on_accent": "#0a0a0a", "danger": "#eeeeee", "danger_soft": "#141414",
        "ok": "#eeeeee", "ok_soft": "#141414", "brand": "#eeeeee", "brand_2": "#aeaeae",
    },
}

FONT_CANDIDATES = ("Inter", "Helvetica Neue", "Segoe UI", "Roboto", "Ubuntu",
                   "Cantarell", "Noto Sans", "DejaVu Sans")


def web_family(fallback: str) -> str:
    """Primeira fonte "de site" instalada; senão a fonte padrão do sistema."""
    try:
        from tkinter import font as tkfont
        families = set(tkfont.families())
    except Exception:
        return fallback
    for name in FONT_CANDIDATES:
        if name in families:
            return name
    return fallback


def _rounded(fill, border, radius=7, width=1, size=96, behind=None, scale=3):
    big = size * scale
    image = Image.new("RGBA", (big, big), behind or (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, big - 1, big - 1),
                           radius=radius * scale, fill=fill,
                           outline=border, width=width * scale if border else 0)
    return image.resize((size, size), Image.Resampling.LANCZOS)


class Skin:
    """Cria e recolore estilos ttk arredondados (botões, cartões, campos).

    Os elementos de imagem são criados uma vez; trocar de tema só repinta
    as imagens (PhotoImage.paste), que o Tk reaproveita sem recriar nada.
    """

    def __init__(self, style):
        self.style = style
        self.images: dict[str, ImageTk.PhotoImage] = {}
        self.created: set[str] = set()

    def _image(self, key, picture):
        if key in self.images:
            self.images[key].paste(picture)
        else:
            self.images[key] = ImageTk.PhotoImage(picture)
        return self.images[key]

    def surface(self, name, normal, states=(), radius=7, border=9):
        """Elemento arredondado com estados: normal=(fill, borda, largura)."""
        element = name + ".websurface"
        base = self._image(element, _rounded(normal[0], normal[1], radius,
                                             normal[2] if len(normal) > 2 else 1))
        specs = []
        for state, look in states:
            key = f"{element}:{state}"
            specs.append((state, self._image(key, _rounded(
                look[0], look[1], radius, look[2] if len(look) > 2 else 1))))
        if element not in self.created:
            # Imagem grande (poucos ladrilhos ao esticar), mas tamanho mínimo
            # pequeno, para não inflar botões e campos.
            self.style.element_create(element, "image", base, *specs, border=border,
                                      sticky="nswe", width=2 * border, height=2 * border)
            self.created.add(element)
        return element

    def button(self, name, fill, border, text, hover_fill, hover_border, focus,
               disabled_fill, disabled_text, font, padding=(14, 6), pressed=None):
        element = self.surface(name, (fill, border), (
            ("disabled", (disabled_fill, disabled_fill)),
            ("pressed", (pressed or hover_fill, focus, 2)),
            ("focus", (hover_fill if fill == hover_fill else fill, focus, 2)),
            ("active", (hover_fill, hover_border)),
        ))
        self.style.layout(name, [(element, {"sticky": "nswe", "children": [
            ("Button.padding", {"sticky": "nswe", "children": [
                ("Button.label", {"sticky": "nswe"})]})]})])
        self.style.configure(name, foreground=text, font=font, padding=padding,
                             anchor="center", width=0, relief="flat", borderwidth=0)
        self.style.map(name, foreground=[("disabled", disabled_text), ("active", text)],
                       background=[("active", hover_fill)])

    def card(self, name, fill, border, radius=10, padding=16, behind=None):
        element = self.surface(name, (fill, border), (), radius=radius,
                               border=max(radius + 2, 10))
        self.style.layout(name, [(element, {"sticky": "nswe", "children": [
            ("Frame.padding", {"sticky": "nswe"})]})])
        self.style.configure(name, background=fill, padding=padding)


def apply_buttons(skin, p, font):
    """Botões padrão: primário, secundário, perigo, fantasma e link."""
    skin.button("TButton", p["page"], p["border_strong"], p["text"],
                p["subtle"], p["border_strong"], p["accent"], p["subtle"],
                p["muted"], font(True))
    skin.button("Accent.TButton", p["accent"], p["accent"], p["on_accent"],
                p["accent_hover"], p["accent_hover"], p["text"], p["hover"],
                p["muted"], font(True))
    skin.button("Danger.TButton", p["page"], p["border_strong"], p["danger"],
                p["danger_soft"], p["danger"], p["danger"], p["subtle"],
                p["muted"], font(True))
    skin.button("Ghost.TButton", p["page"], p["page"], p["text"],
                p["subtle"], p["subtle"], p["accent"], p["page"],
                p["muted"], font(), padding=(8, 5))
    skin.button("Link.TButton", p["page"], p["page"], p["accent"],
                p["accent_soft"], p["accent_soft"], p["accent"], p["page"],
                p["muted"], font(True), padding=(6, 3))


def apply_tabs(style, p, font):
    """Abas no estilo web: texto simples, aba ativa sublinhada."""
    style.configure("TNotebook", background=p["page"], borderwidth=0, tabmargins=(0, 0, 0, 0))
    style.layout("TNotebook.Tab", [("Notebook.tab", {"sticky": "nswe", "children": [
        ("Notebook.padding", {"side": "top", "sticky": "nswe", "children": [
            ("Notebook.label", {"side": "top", "sticky": ""})]})]})])
    style.configure("TNotebook.Tab", background=p["page"], foreground=p["muted"],
                    font=font(True), padding=(14, 9), borderwidth=0,
                    lightcolor=p["page"], bordercolor=p["page"], focuscolor=p["accent"])
    style.map("TNotebook.Tab",
              background=[("selected", p["accent_soft"]), ("active", p["subtle"])],
              foreground=[("selected", p["accent"]), ("active", p["text"])],
              lightcolor=[("selected", p["accent"])],
              bordercolor=[("selected", p["accent"])])


def logo_image(size, p):
    """Marca: quadrado arredondado em degradê com um H branco."""
    scale = 4
    big = size * scale
    image = Image.new("RGBA", (big, big))
    top = tuple(int(p["brand"][i:i + 2], 16) for i in (1, 3, 5))
    bottom = tuple(int(p["brand_2"][i:i + 2], 16) for i in (1, 3, 5))
    gradient = Image.new("RGBA", (big, big))
    pixels = gradient.load()
    for y in range(big):
        for x in range(big):
            t = (x + y) / (2 * big)
            pixels[x, y] = tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)) + (255,)
    mask = Image.new("L", (big, big))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big - 1, big - 1), radius=big // 4, fill=255)
    image.paste(gradient, (0, 0), mask)
    draw = ImageDraw.Draw(image)
    w = big // 9
    left, right = big * 0.3, big * 0.7
    draw.rectangle((left, big * 0.27, left + w, big * 0.73), fill="white")
    draw.rectangle((right - w, big * 0.27, right, big * 0.73), fill="white")
    draw.rectangle((left, big * 0.46, right, big * 0.46 + w), fill="white")
    return image.resize((size, size), Image.Resampling.LANCZOS)


def logo(size, p):
    return ImageTk.PhotoImage(logo_image(size, p))
