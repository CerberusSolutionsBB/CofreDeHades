"""Ícones da barra de ferramentas, desenhados em resolução maior para suavizar as bordas."""
from PIL import Image, ImageDraw, ImageTk


def toolbar_icon(name, color, size):
    image = Image.new("RGBA", (96, 96))
    draw = ImageDraw.Draw(image)

    def line(*points):
        draw.line(points, fill=color, width=7, joint="curve")
        for x, y in (points[0], points[-1]):
            draw.ellipse((x-3, y-3, x+3, y+3), fill=color)

    if name == "folder":
        line((9, 69), (9, 23), (13, 18), (38, 18), (49, 29),
             (82, 29), (87, 34), (87, 74), (82, 79), (14, 79), (9, 74), (9, 69))
        line((36, 54), (60, 54))
        line((48, 42), (48, 66))
    elif name == "upload":
        line((48, 59), (48, 12))
        line((27, 33), (48, 12), (69, 33))
        line((13, 57), (13, 75), (18, 80), (78, 80), (83, 75), (83, 57))
    elif name == "back":
        line((78, 48), (16, 48))
        line((43, 21), (16, 48), (43, 75))
    elif name in ("eye", "eye_off"):
        line((8, 48), (18, 35), (31, 26), (48, 23), (65, 26), (78, 35),
             (88, 48), (78, 61), (65, 70), (48, 73), (31, 70), (18, 61), (8, 48))
        draw.ellipse((35, 35, 61, 61), outline=color, width=7)
        if name == "eye_off":
            draw.line((15, 15, 81, 81), fill=(0, 0, 0, 0), width=16)
            line((15, 15), (81, 81))
    elif name == "info":
        draw.ellipse((8, 8, 88, 88), outline=color, width=7)
        draw.ellipse((43, 26, 53, 36), fill=color)
        line((43, 46), (48, 46), (48, 67), (54, 67))
    else:
        raise ValueError(name)
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))
