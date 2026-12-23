"""The other built-in idle screens, picked in the app under Settings > Idle screen. (The first choice,
the formation with the band's name, is idle.mp4 and idle.png.) Uses only the fonts and photos in this
folder, so it runs on any computer. Usage: python builtin.py [out_dir]"""
import os, sys
from PIL import Image, ImageEnhance, ImageFont, ImageOps
from compose import W, H, WEB, cover, darken, load
from formation import SRC, neon, region
from fullscreen import CREAM, LOGO_GOLD, SCRIPTS, draw_text

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "blockp-app", "ui", "idle")


def corners(strength):
    return Image.radial_gradient("L").resize((W, H)).point(lambda v: min(255, int(v * strength)))


def neon_p():
    """Every marcher as a glowing gold light, in the sign's own shape."""
    return neon(W, H, 29)


def night_field():
    """The real photo in its own colours, with no words on it."""
    img = ImageEnhance.Brightness(region(SRC, W, H, w_src=1920)).enhance(0.8)
    return darken(img, corners(0.5))


def drum_1921():
    """The Big Bass Drum in 1921, in warm old-photo tones."""
    g = ImageOps.autocontrast(ImageOps.grayscale(load(f"{WEB}/drum1921.png")), cutoff=1)
    img = cover(ImageOps.colorize(g, black=(10, 7, 3), white=(232, 214, 178)), W, H)
    return darken(ImageEnhance.Brightness(img).enhance(0.8), corners(0.5))


def script_name():
    """The band's name in gold script on black."""
    img = Image.new("RGB", (W, H))
    path, _, _ = SCRIPTS["pinyon"]
    draw_text(img, (W / 2, 400), "All-American", ImageFont.truetype(path, 210), LOGO_GOLD, stroke=3, glow=10)
    draw_text(img, (W / 2, 535), "Marching Band", ImageFont.truetype(path, 92), CREAM, stroke=1)
    return img


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else OUT
    os.makedirs(out, exist_ok=True)
    for make in (neon_p, night_field, drum_1921, script_name):
        img = make()
        img.save(os.path.join(out, f"{make.__name__}.jpg"), quality=90, progressive=False)
        img.resize((480, 300), Image.LANCZOS).save(os.path.join(out, f"{make.__name__}.thumb.jpg"), quality=82)
        print("made", make.__name__)
