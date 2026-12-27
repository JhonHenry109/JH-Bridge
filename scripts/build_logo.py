"""Gera logo.png e logo.ico a partir do mesmo conceito do logo.svg (ponte mínima)."""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "app" / "resources"
FOREST = (37, 72, 59, 255)
IVORY = (247, 246, 240, 255)
GOLD = (194, 139, 44, 255)


def _draw_mark(draw: ImageDraw.ImageDraw, box: tuple[float, float, float, float], color, dot_color, width: int):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    deck_y = y0 + h * 0.70
    lx, rx = x0 + w * 0.17, x0 + w * 0.83
    r = width / 2
    # tabuleiro
    draw.line([(x0 + w * 0.04, deck_y), (x1 - w * 0.04, deck_y)], fill=color, width=width)
    # arco (parábola) aproximado com segmentos
    peak_y = y0 + h * 0.04
    cx = x0 + w * 0.5
    half = w * 0.33
    pts = []
    steps = 60
    for i in range(steps + 1):
        t = -1 + 2 * i / steps
        x = cx + half * t
        y = peak_y + (deck_y - peak_y) * (t * t)
        pts.append((x, y))
    draw.line(pts, fill=color, width=width, joint="curve")
    for px in (lx, rx):
        draw.line([(px, deck_y), (px, y0 + h * 0.97)], fill=color, width=width)
    # pontos arredondados nas pontas
    for p in [pts[0], pts[-1], (x0 + w * 0.04, deck_y), (x1 - w * 0.04, deck_y)]:
        draw.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=color)
    # ponto de conexão âmbar
    dr = w * 0.072
    dy = peak_y + (deck_y - peak_y) * 0.32
    draw.ellipse([cx - dr, dy - dr, cx + dr, dy + dr], fill=dot_color)


def make_logo_png(size: int = 512) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    _draw_mark(d, (size * 0.08, size * 0.20, size * 0.92, size * 0.80), FOREST, GOLD, max(6, int(size * 0.055)))
    return img


def make_icon(size: int = 1024) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    radius = int(size * 0.20)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=FOREST)
    _draw_mark(d, (size * 0.14, size * 0.25, size * 0.86, size * 0.78), IVORY, (226, 176, 86, 255),
               max(8, int(size * 0.062)))
    return img


if __name__ == "__main__":
    RES.mkdir(parents=True, exist_ok=True)
    logo = make_logo_png(512)
    logo_resized = logo.resize((256, 256), Image.LANCZOS)
    logo_resized.save(RES / "logo.png")
    icon = make_icon(1024)
    icon.save(RES / "icon_256.png")
    icon.save(RES / "logo.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("Recursos visuais gerados em", RES)
