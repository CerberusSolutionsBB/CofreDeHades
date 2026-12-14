"""Imagens do sistema para a interface Tk. Sem abrir arquivos do cofre."""
import sys
from functools import lru_cache
from io import BytesIO

from PIL import Image, ImageOps, ImageTk


def dark_appearance():
    if sys.platform == "darwin":
        from AppKit import NSApplication
        appearance = NSApplication.sharedApplication().effectiveAppearance()
        return "Dark" in str(appearance.name())
    return False


@lru_cache(maxsize=128)
def _image(kind, name, size):
    if sys.platform != "darwin":
        return None
    from AppKit import NSImage, NSWorkspace
    if kind == "symbol":
        if not hasattr(NSImage, "imageWithSystemSymbolName_accessibilityDescription_"):
            return None
        source = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, None)
    elif kind == "folder":
        source = NSImage.imageNamed_("NSFolder")
    else:
        source = NSWorkspace.sharedWorkspace().iconForFileType_(name or "public.data")
    if source is None:
        return None
    # Renderizar uma cópia evita alterar imagens compartilhadas pelo AppKit.
    icon = source.copy()
    width, height = icon.size()
    if not width or not height:
        return None
    scale = size * 2 / max(width, height)
    icon.setSize_((width * scale, height * scale))
    data = icon.TIFFRepresentation()
    if not data:
        return None
    with Image.open(BytesIO(bytes(data))) as image:
        return ImageOps.contain(image.convert("RGBA"), (size, size), Image.Resampling.LANCZOS)


def symbol(name, color, size):
    image = _image("symbol", name, size)
    if image is None:
        return None
    tinted = Image.new("RGBA", image.size, color)
    tinted.putalpha(image.getchannel("A"))
    return ImageTk.PhotoImage(tinted)


def file_icon(extension, size, folder=False):
    image = _image("folder" if folder else "file", extension, size)
    return ImageTk.PhotoImage(image) if image is not None else None
