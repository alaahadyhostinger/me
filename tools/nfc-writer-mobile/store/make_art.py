"""Draws the app icon, adaptive icon layers, splash and Play Store graphics.

Run: python store/make_art.py   (needs Pillow; writes assets/ and store/)
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
BG = (11, 16, 22)
MINT = (92, 255, 200)
YELLOW = (255, 210, 63)
TEXT = (232, 238, 245)
DIM = (138, 153, 170)
FONT = "C:/Windows/Fonts/segoeuib.ttf"
FONT_REG = "C:/Windows/Fonts/segoeui.ttf"


def mark(size: int, scale: float = 1.0) -> Image.Image:
    """Transparent layer: a card with a glowing dot and three NFC waves, centred."""
    s = size * 4  # draw large, then shrink for smooth edges
    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    u = s * scale / 100  # 1 unit = 1% of the icon at scale 1
    cx, cy = s / 2, s / 2
    # card
    cw, ch = 46 * u, 62 * u
    left, top = cx - cw / 2 - 9 * u, cy - ch / 2
    d.rounded_rectangle([left, top, left + cw, top + ch], radius=7 * u, outline=MINT, width=int(4 * u))
    # hologram dot with glow
    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    dx, dy, r = left + cw / 2, top + ch * 0.42, 9 * u
    gd.ellipse([dx - r * 2.2, dy - r * 2.2, dx + r * 2.2, dy + r * 2.2], fill=MINT + (110,))
    glow = glow.filter(ImageFilter.GaussianBlur(6 * u))
    layer = Image.alpha_composite(layer, glow)
    d = ImageDraw.Draw(layer)
    d.ellipse([dx - r, dy - r, dx + r, dy + r], fill=MINT)
    d.rounded_rectangle([dx - 13 * u, top + ch * 0.68, dx + 13 * u, top + ch * 0.68 + 5 * u], radius=2.5 * u, fill=YELLOW)
    # NFC waves to the right of the card
    wx, wy = left + cw + 4 * u, cy
    for i, rad in enumerate((10, 18, 26)):
        rr = rad * u
        d.arc([wx - rr, wy - rr, wx + rr, wy + rr], start=-50, end=50, fill=MINT, width=int((4.5 - i * 0.6) * u))
    return layer.resize((size, size), Image.LANCZOS)


def solid(size, color=BG):
    return Image.new("RGBA", (size, size), color + (255,))


def main():
    assets = ROOT / "assets"
    store = ROOT / "store"
    assets.mkdir(exist_ok=True)

    icon = Image.alpha_composite(solid(1024), mark(1024))
    icon.convert("RGB").save(assets / "icon.png")
    # Adaptive icon: keep the art inside the central 66% safe zone
    mark(1024, scale=0.62).save(assets / "adaptive-icon.png")
    alpha = mark(1024, scale=0.62).getchannel("A")
    mono = Image.new("RGBA", alpha.size, (255, 255, 255, 0))
    mono.putalpha(alpha)
    mono.save(assets / "adaptive-icon-mono.png")
    mark(512, scale=0.9).save(assets / "splash-icon.png")

    # Play Store: 512x512 icon (32-bit PNG) and 1024x500 feature graphic
    Image.alpha_composite(solid(512), mark(512)).save(store / "play-icon-512.png")
    fg = Image.new("RGBA", (1024, 500), BG + (255,))
    fg.alpha_composite(mark(420, scale=1.0), (40, 40))
    d = ImageDraw.Draw(fg)
    d.text((480, 150), "AMS NFC Writer", font=ImageFont.truetype(FONT, 62), fill=TEXT)
    d.text((482, 240), "Write, check and lock", font=ImageFont.truetype(FONT_REG, 40), fill=MINT)
    d.text((482, 292), "NFC business-card tags", font=ImageFont.truetype(FONT_REG, 40), fill=MINT)
    d.text((482, 370), "me.alaahady.com", font=ImageFont.truetype(FONT_REG, 28), fill=DIM)
    fg.convert("RGB").save(store / "feature-graphic-1024x500.png")
    print("ok")


if __name__ == "__main__":
    main()
