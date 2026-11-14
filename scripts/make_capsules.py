"""Steam capsule images from real in-game screenshots (no generated art)."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(r"C:\Users\ninja\Desktop\Thermobox")
SRC = ROOT / "docs" / "night_1114" / "L8_orbit.png"
OUT = ROOT / "docs" / "store" / "capsules"
OUT.mkdir(parents=True, exist_ok=True)

SIZES = {
    "header_capsule_920x430.png": (920, 430),
    "small_capsule_462x174.png": (462, 174),
    "main_capsule_1232x706.png": (1232, 706),
    "vertical_capsule_748x896.png": (748, 896),
    "library_capsule_600x900.png": (600, 900),
}


def font(px: int):
    for name in ("seguisb.ttf", "segoeuib.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(str(Path(r"C:\Windows\Fonts") / name), px)
        except OSError:
            continue
    return ImageFont.load_default()


def cover(img: Image.Image, w: int, h: int) -> Image.Image:
    # Crop away the HUD strip at the top and the feed on the right of the 1360x800 shot.
    src = img.crop((0, 60, 1000, 800))
    sw, sh = src.size
    scale = max(w / sw, h / sh)
    src = src.resize((int(sw * scale) + 1, int(sh * scale) + 1), Image.LANCZOS)
    x = (src.width - w) // 2
    y = (src.height - h) // 2
    return src.crop((x, y, x + w, y + h))


def main() -> None:
    shot = Image.open(SRC).convert("RGB")
    for name, (w, h) in SIZES.items():
        im = cover(shot, w, h)
        # Darken the lower band so the title stays legible.
        grad = Image.new("L", (w, h), 0)
        gd = ImageDraw.Draw(grad)
        for yy in range(h):
            t = max(0.0, (yy - h * 0.45) / (h * 0.55))
            gd.line([(0, yy), (w, yy)], fill=int(200 * t))
        dark = Image.new("RGB", (w, h), (6, 8, 14))
        im = Image.composite(dark, im, grad)
        d = ImageDraw.Draw(im)
        title_px = max(22, int(min(w, h * 1.6) * 0.11))
        f = font(title_px)
        sub = font(max(12, title_px // 3))
        title = "THERMOBOX"
        tb = d.textbbox((0, 0), title, font=f)
        tx = (w - (tb[2] - tb[0])) // 2
        ty = int(h * 0.80) - (tb[3] - tb[1])
        shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).text((tx + 3, ty + 3), title, font=f, fill=(0, 0, 0, 200))
        im = Image.alpha_composite(im.convert("RGBA"), shadow.filter(ImageFilter.GaussianBlur(4))).convert("RGB")
        d = ImageDraw.Draw(im)
        d.text((tx, ty), title, font=f, fill=(242, 238, 228))
        if h >= 300:
            tag = "a world derived from physics"
            sb = d.textbbox((0, 0), tag, font=sub)
            d.text(((w - (sb[2] - sb[0])) // 2, ty + (tb[3] - tb[1]) + int(title_px * 0.35)), tag, font=sub,
                   fill=(200, 196, 186))
        im.save(OUT / name)
        print(name, im.size)


if __name__ == "__main__":
    main()
