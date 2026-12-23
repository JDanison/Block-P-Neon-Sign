"""Turns one uploaded photo into a screen-sized picture and a thumbnail:

    python picture.py <upload> <picture.jpg> <thumbnail.jpg>

idle.py runs this as a separate program, so the sign's server never opens an uploaded picture itself. A
file made to crash or take over a picture reader only reaches this program, and the 100 MB or more that a
big photo needs is handed back when it ends. Prints nothing if it worked, or why the photo was too much."""
import sys

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

SCREEN, THUMB = (1280, 800), (480, 300)
MAX_PIXELS, MAX_DECODED = 110_000_000, 40_000_000     # the largest photo taken on, and the most ever held in memory
CROP_OK = 0.25                                        # fill the screen if that hides no more than this much


class TooBig(Exception):
    pass


def crops_well(w, h) -> bool:
    a, b = w / h, SCREEN[0] / SCREEN[1]
    return 1 - min(a, b) / max(a, b) <= CROP_OK


def fit(im):
    """Fill the screen when little is lost; otherwise show all of it over a dim, blurred copy of itself."""
    if crops_well(*im.size):
        return ImageOps.fit(im, SCREEN, Image.LANCZOS)
    small = ImageOps.fit(im, (160, 100), Image.BILINEAR).filter(ImageFilter.GaussianBlur(5))
    out = ImageEnhance.Brightness(small.resize(SCREEN, Image.BICUBIC)).enhance(0.35)
    front = ImageOps.contain(im, SCREEN, Image.LANCZOS)
    out.paste(front, ((SCREEN[0] - front.width) // 2, (SCREEN[1] - front.height) // 2))
    return out


def convert(source, picture, thumb):
    Image.init()                                                  # so every format named below is loaded
    with Image.open(source, formats=("JPEG", "PNG", "WEBP")) as im:
        if im.width * im.height > MAX_PIXELS:
            raise TooBig
        im.draft("RGB", (SCREEN[0] * 2, SCREEN[1] * 2))           # a big JPEG is read at a fraction of its size
        if im.width * im.height > MAX_DECODED:
            raise TooBig
        im.load()
        im = ImageOps.exif_transpose(im)
        see_through = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
        im = im.convert("RGBA" if see_through else "RGB")
    if see_through:
        im = Image.alpha_composite(Image.new("RGBA", im.size, "black"), im).convert("RGB")
    im.info = {}                                                  # no location, camera or anything else goes along
    im = fit(im)
    im.save(picture, "JPEG", quality=90)
    im.resize(THUMB, Image.LANCZOS).save(thumb, "JPEG", quality=82)


if __name__ == "__main__":
    try:
        convert(*sys.argv[1:4])
    except TooBig:
        print("That photo is too large for the sign. Try a smaller copy")
