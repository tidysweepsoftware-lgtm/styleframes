"""Draws the StyleFrames icon (design D: a film strip turning into pictures) at every size the app and the
Microsoft Store need. Drawn 8x larger and scaled down, so the edges are smooth. Run: python make_icons.py"""
import os
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
BG, FILM, ARROW, PIC1, PIC2 = "#14102A", "#4B3A9E", "#FFC857", "#7C5CFF", "#F4F1FF"


def draw_icon(size, plate=True, simple=None):
    """The icon on its dark rounded square (plate) or without it (for tiles that have their own colour)."""
    simple = size <= 40 if simple is None else simple
    S = size * 8
    k = S / 130.0
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = lambda *v: [round(x * k) for x in v]
    if plate:
        d.rounded_rectangle(r(0, 0, 130, 130), radius=round(28 * k), fill=BG)
    if simple:
        # Fewer, bigger shapes: the film, the arrow, two pictures.
        d.rounded_rectangle(r(12, 32, 52, 98), radius=round(6 * k), fill=FILM)
        for y in (40, 58, 76):
            d.rectangle(r(18, y, 25, y + 9), fill=BG); d.rectangle(r(39, y, 46, y + 9), fill=BG)
        d.line(r(56, 65, 68, 65), fill=ARROW, width=round(8 * k))
        d.polygon(r(64, 54, 76, 65, 64, 76), fill=ARROW)
        d.rounded_rectangle(r(80, 26, 120, 60), radius=round(5 * k), fill=PIC1)
        d.rounded_rectangle(r(80, 68, 120, 102), radius=round(5 * k), fill=PIC2)
        d.polygon(r(82, 99, 95, 84, 104, 93, 110, 87, 118, 99), fill=PIC1)
    else:
        d.rounded_rectangle(r(16, 36, 50, 94), radius=round(4 * k), fill=FILM)
        for y in (40, 52, 64, 76):
            d.rounded_rectangle(r(20, y, 25, y + 6), radius=round(1 * k), fill=BG)
            d.rounded_rectangle(r(41, y, 46, y + 6), radius=round(1 * k), fill=BG)
        d.line(r(54, 65, 66, 65), fill=ARROW, width=round(5 * k))
        d.ellipse(r(51.5, 62.5, 56.5, 67.5), fill=ARROW)
        d.line(r(62, 58, 70, 65), fill=ARROW, width=round(5 * k)); d.line(r(70, 65, 62, 72), fill=ARROW, width=round(5 * k))
        for cx, cy in ((62, 58), (70, 65), (62, 72)):
            d.ellipse(r(cx - 2.5, cy - 2.5, cx + 2.5, cy + 2.5), fill=ARROW)
        d.rounded_rectangle(r(76, 30, 114, 60), radius=round(4 * k), fill=PIC1)
        d.rounded_rectangle(r(76, 66, 114, 96), radius=round(4 * k), fill=PIC2)
        d.polygon(r(78, 56, 90, 44, 98, 52, 104, 46, 112, 56), fill=PIC2)
        d.polygon(r(78, 92, 90, 80, 98, 88, 104, 82, 112, 92), fill=PIC1)
    return im.resize((size, size), Image.LANCZOS)


def on_canvas(w, h, icon_px, bg=None):
    """The icon centred on a w x h canvas (transparent, or filled with the tile colour)."""
    c = Image.new("RGBA", (w, h), bg or (0, 0, 0, 0))
    ic = draw_icon(icon_px)
    c.alpha_composite(ic, ((w - icon_px) // 2, (h - icon_px) // 2))
    return c


def main():
    art = os.path.join(HERE, "art"); assets = os.path.join(HERE, "msix", "Assets"); store = os.path.join(HERE, "store-listing")
    for p in (art, assets, store):
        os.makedirs(p, exist_ok=True)
    big = draw_icon(1024, simple=False)
    big.save(os.path.join(art, "icon-1024.png"))
    # The exe and window icon: each size drawn on its own, small ones in the simple version.
    sizes = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
    imgs = [draw_icon(s) for s in sizes]
    imgs[-1].save(os.path.join(art, "icon.ico"), sizes=[(s, s) for s in sizes], append_images=imgs[:-1])
    draw_icon(64).save(os.path.join(art, "icon-64.png"))
    # Microsoft Store package logos (the same names as TidyCuts).
    draw_icon(44).save(os.path.join(assets, "Square44x44Logo.png"))
    draw_icon(50).save(os.path.join(assets, "StoreLogo.png"))
    on_canvas(71, 71, 56).save(os.path.join(assets, "Square71x71Logo.png"))
    on_canvas(150, 150, 110).save(os.path.join(assets, "Square150x150Logo.png"))
    on_canvas(310, 310, 220).save(os.path.join(assets, "Square310x310Logo.png"))
    on_canvas(310, 150, 110).save(os.path.join(assets, "Wide310x150Logo.png"))
    # Taskbar and Start list sizes, without the tile plate behind them.
    for s in (16, 24, 32, 48, 256):
        draw_icon(s).save(os.path.join(assets, f"Square44x44Logo.targetsize-{s}.png"))
        draw_icon(s).save(os.path.join(assets, f"Square44x44Logo.targetsize-{s}_altform-unplated.png"))
    # For the Store listing page in Partner Center (box art and logo).
    draw_icon(300, simple=False).save(os.path.join(store, "StoreLogo-300x300.png"))
    on_canvas(1080, 1080, 1080).save(os.path.join(store, "BoxArt-1080x1080.png"))
    on_canvas(2160, 2160, 2160).save(os.path.join(store, "BoxArt-2160x2160.png"))
    print("icons written")


if __name__ == "__main__":
    main()
