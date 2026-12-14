"""Grade virtualizada. O Treeview mantém a seleção nas duas visualizações."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk
from tkinter.font import Font

from PIL import Image, ImageOps, ImageTk

from .viewmodel import file_group
from .mac_visuals import file_icon


def auto_scroll(widget, axis="y", command=None):
    """Reserva espaço para rolagem só quando a área visível é insuficiente."""
    vertical = axis == "y"
    bar = ttk.Scrollbar(widget.master, orient="vertical" if vertical else "horizontal",
                        command=command or getattr(widget, axis + "view"))

    def update(first, last):
        if float(first) <= 0 and float(last) >= 1:
            bar.pack_forget()
        elif not bar.winfo_manager() and widget.winfo_manager() == "pack":
            bar.pack(side="right" if vertical else "bottom", fill=axis, before=widget)
        bar.set(first, last)

    widget.configure(**{axis + "scrollcommand": update})


class FileGrid(ttk.Frame):
    def __init__(self, master, tree, rows, directory):
        super().__init__(master)
        self.tree, self.rows, self.directory = tree, rows, directory
        self.ids = []
        self.locations = False
        self.images = {}
        self.icons = {}
        self.pending = None
        self.cols = 1
        self.step = self.height = 190
        self.canvas = c = tk.Canvas(self, highlightthickness=0, takefocus=True)
        auto_scroll(c, command=self.scroll)
        c.pack(fill="both", expand=True)
        c.bind("<Configure>", self.layout)
        c.bind("<Map>", self.redraw)
        c.bind("<MouseWheel>", lambda e: self.scroll("scroll", -max(-5, min(5, e.delta)), "units"))
        for key, delta in [("Left", -1), ("Right", 1), ("Up", -1), ("Down", 1)]:
            c.bind("<" + key + ">", lambda e, d=delta, k=key:
                   self.move(d * (self.cols if k in ("Up", "Down") else 1)))
        for button, direction in [(4, -1), (5, 1)]:
            c.bind(f"<Button-{button}>", lambda e, d=direction: self.scroll("scroll", d, "units"))

    def appearance(self, font, dark, accent, fg, bg, card=None, line=None, soft=None,
                   muted=None):
        self.font = Font(font=font)
        self.size = font[1]
        self.dark, self.accent, self.fg = dark, accent, fg
        # Cartões no estilo web: fundo, borda fina e destaque na seleção.
        self.card = card or bg
        self.line = line or ("#334155" if dark else "#e2e8f0")
        self.soft = soft or ("#253e59" if dark else "#e2efff")
        self.muted = muted or ("#bdc9da" if dark else "#52647b")
        self.canvas.configure(bg=bg)
        self.layout()

    def reload(self, locations):
        self.locations = locations
        self.ids = list(self.rows)
        self.images.clear()
        self.layout()
        self.reveal()

    def layout(self, *_):
        width = max(1, self.canvas.winfo_width())
        self.cols = max(1, width // (172 + (self.size - 10) * 6))
        self.step = width / self.cols
        self.height = 172 + (self.size - 10) * 5
        self.total = self.height * ((len(self.ids) + self.cols - 1) // self.cols)
        self.canvas.configure(scrollregion=(0, 0, width, self.total), yscrollincrement=24)
        self.redraw()

    def scroll(self, *args):
        self.canvas.yview(*args)
        self.redraw()

    def redraw(self, *_):
        if self.pending is None:
            self.pending = self.after_idle(self.draw)

    def hit(self, event):
        x, y = event.x, self.canvas.canvasy(event.y)
        index = int(y // self.height) * self.cols + int(x // self.step)
        if (0 <= index < len(self.ids) and 8 <= x % self.step < self.step - 8
                and 8 <= y % self.height < self.height - 8):
            return self.ids[index]

    def select(self, iid):
        self.canvas.focus_set()
        if iid:
            self.tree.selection_set(iid)
            self.tree.focus(iid)

    def move(self, delta):
        if self.ids:
            index = self.ids.index(self.tree.focus()) if self.tree.focus() in self.ids else 0
            self.select(self.ids[max(0, min(len(self.ids)-1, index + delta))])
            self.reveal()
        return "break"

    def reveal(self):
        current = self.tree.focus()
        if current not in self.ids or not self.total:
            return
        top = self.ids.index(current) // self.cols * self.height
        y = self.canvas.canvasy(0)
        h = self.canvas.winfo_height()
        if h <= 1 or top < y:
            self.scroll("moveto", top / self.total)
        elif top + self.height > y + h:
            self.scroll("moveto", (top + self.height - h + 23) / self.total)

    def thumbnail(self, entry):
        path = entry["path"]
        if path not in self.images:
            photo = None
            try:
                with Image.open(self.directory / path) as im:
                    if im.width * im.height < 32_000_000:
                        im.thumbnail((128, 82))
                        photo = ImageTk.PhotoImage(ImageOps.exif_transpose(im))
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                pass
            self.images[path] = photo
        return self.images[path]

    def icon(self, x, y, entry, previous):
        c = self.canvas
        folder = entry["is_dir"]
        extension = "" if folder else Path(entry["name"]).suffix[1:].lower()[:24]
        key = (folder, extension)
        if key not in self.icons:
            self.icons[key] = previous[key] if key in previous else file_icon(extension, 80, folder)
        if folder and self.icons[key]:
            c.create_image(x, y, image=self.icons[key])
            return
        if folder:
            c.create_polygon(x-38,y-29,x-10,y-29,x-2,y-22,x+38,y-22,
                             x+38,y+25,x-38,y+25,fill="#e7a32a")
            c.create_rectangle(x-36,y-18,x+36,y+21,fill="#fff6d5",outline="")
            c.create_rectangle(x-38,y-14,x+38,y+28,fill="#ffe39a",outline="#efb73c")
            return
        group = file_group(entry["name"])
        if group == "images" and entry["state"] != "cloud":
            photo = self.thumbnail(entry)
            if photo:
                c.create_image(x,y,image=photo)
                return
        if self.icons[key]:
            c.create_image(x, y, image=self.icons[key])
            return
        ext = Path(entry["name"]).suffix[1:].upper()[:5] or "ARQ"
        color = {"images": "#098980", "media": "#7755b8", "docs": "#386bc1"}.get(group, "#56687e")
        if ext == "PDF":
            color = "#ce4545"
        elif ext in ("XLS", "XLSX", "CSV", "ODS"):
            color = "#248357"
        c.create_polygon(x-26,y-34,x+12,y-34,x+26,y-20,x+26,y+34,x-26,y+34,
                         fill="white",outline="#c6cdd9")
        c.create_polygon(x+12,y-34,x+12,y-20,x+26,y-20,fill="#dce3ed")
        for dy in (-11,-5,1):
            c.create_line(x-16,y+dy,x+15,y+dy,fill="#ccd6e1",width=2)
        c.create_rectangle(x-33,y+8,x+18,y+27,fill=color,outline="")
        c.create_text(x-7,y+18,text=ext,font=("Helvetica",10,"bold"),fill="white")

    def fit(self, text):
        n = len(text)
        while n > 2 and self.font.measure(text) > self.step - 35:
            n -= 1
            text = text[:(n+1)//2] + "…" + text[-(n//2):]
        return text

    def draw(self):
        self.pending = None
        c = self.canvas
        if not c.winfo_ismapped():
            return
        c.delete("all")
        top = max(0, int(c.canvasy(0) // self.height))
        end = top + c.winfo_height() // self.height + 2
        visible = self.ids[top*self.cols:end*self.cols]
        paths = {self.rows[i]["path"] for i in visible}
        self.images = {k:v for k,v in self.images.items() if k in paths}
        previous, self.icons = self.icons, {}
        for i, iid in enumerate(visible, top*self.cols):
            item = self.rows[iid]
            x = (i % self.cols + .5) * self.step
            y = i // self.cols * self.height
            selected = iid in self.tree.selection() or self.tree.tag_has("drop", iid)
            l, r = x-self.step/2+8, x+self.step/2-8
            t, b = y+8, y+self.height-8
            c.create_polygon(l+12,t,r-12,t,r,t,r,t+12,r,b-12,r,b,r-12,b,
                             l+12,b,l,b,l,b-12,l,t+12,l,t,smooth=True,
                             fill=self.soft if selected else self.card,
                             outline=self.accent if selected else self.line,
                             width=2 if selected else 1)
            self.icon(x, y+60, item, previous)
            c.create_text(x,y+114,text=self.fit(item["name"].rstrip("/")),
                          fill=self.fg,font=self.font)
            sub = item["state_label"].split(" ", 1)[-1]
            if self.locations:
                sub = item["path"].rpartition("/")[0] or "Meus arquivos"
            c.create_text(x,y+136+(self.size-10)*2,text=self.fit(sub),
                          fill=self.muted,font=self.font)
