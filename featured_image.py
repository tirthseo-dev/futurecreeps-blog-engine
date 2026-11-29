#!/usr/bin/env python3
"""
Featured-image generator for FutureCreeps blog posts.

Two styles (config.json -> publishing.image_style):
  "photo" (default, matches the live site): pulls a topic-relevant stock photo
          from Pexels and overlays a dark category chip + small wordmark.
          Needs a free PEXELS_API_KEY. Falls back to "card" if the key is
          missing or the fetch fails.
  "card":  an on-brand gradient title card (no external service, no key).

Output is always 1200x630 PNG.
"""
import io, os, pathlib, urllib.request, urllib.parse, urllib.error
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = pathlib.Path(__file__).resolve().parent
FONT_DIR = HERE / "assets" / "fonts"
_BOLD = [FONT_DIR / "DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
_REG = [FONT_DIR / "DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
W, H = 1200, 630


def _font(paths, size):
    for p in paths:
        try:
            return ImageFont.truetype(str(p), size)
        except Exception:
            continue
    return ImageFont.load_default()


def _hex(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


# ---------------------------------------------------------------- gradient

def _gradient(c1, c2):
    base = Image.new("RGB", (W, H), c1)
    top = Image.new("RGB", (W, H), c2)
    mask = Image.new("L", (W, H))
    md = mask.load()
    for y in range(H):
        for x in range(0, W, 2):
            v = int(255 * (x + y) / (W + H))
            md[x, y] = v
            if x + 1 < W:
                md[x + 1, y] = v
    base.paste(top, (0, 0), mask)
    return base


def _wrap(draw, text, font, max_w):
    words, lines, cur = text.split(), [], ""
    for wd in words:
        trial = (cur + " " + wd).strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


# --------------------------------------------------------- stock providers
# Multiple providers so you're never blocked by one. Priority:
#   explicit config.image_provider, else whichever key is set, else Openverse
#   (no key), else the gradient card.
import json as _json


_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36")


def _get_json(url, headers=None):
    h = {"User-Agent": _UA, "Accept": "application/json"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=40) as r:
        return _json.load(r)


def _download(url):
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return Image.open(io.BytesIO(r.read())).convert("RGB")


def _pexels(kw, key):
    q = urllib.parse.urlencode({"query": kw, "orientation": "landscape",
                                "per_page": 8, "size": "large"})
    d = _get_json(f"https://api.pexels.com/v1/search?{q}",
                  {"Authorization": key})
    ph = d.get("photos", [])
    if not ph:
        return None
    return _download(ph[0]["src"].get("large2x") or ph[0]["src"].get("large"))


def _pixabay(kw, key):
    q = urllib.parse.urlencode({"key": key, "q": kw, "image_type": "photo",
                                "orientation": "horizontal", "per_page": 10,
                                "safesearch": "true", "min_width": "1200"})
    d = _get_json(f"https://pixabay.com/api/?{q}")
    hits = d.get("hits", [])
    if not hits:
        return None
    return _download(hits[0].get("largeImageURL") or hits[0].get("webformatURL"))


def _unsplash(kw, key):
    q = urllib.parse.urlencode({"query": kw, "orientation": "landscape",
                                "per_page": 10})
    d = _get_json(f"https://api.unsplash.com/search/photos?{q}",
                  {"Authorization": f"Client-ID {key}"})
    res = d.get("results", [])
    if not res:
        return None
    return _download(res[0]["urls"].get("regular"))


def _openverse(kw, key=None):
    # category=photograph excludes paintings / digitized artwork
    q = urllib.parse.urlencode({"q": kw, "page_size": 12,
                                "aspect_ratio": "wide", "category": "photograph",
                                "license_type": "commercial"})
    headers = {}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    d = _get_json(f"https://api.openverse.org/v1/images/?{q}", headers)
    res = d.get("results", [])
    for item in res:
        u = item.get("url")
        if u:
            try:
                return _download(u)
            except Exception:
                continue
    return None


def _fetch_photo(kw, provider):
    """Return (PIL image, provider_name) or (None, None)."""
    env = os.environ.get
    options = [
        ("pexels", _pexels, env("PEXELS_API_KEY", "")),
        ("pixabay", _pixabay, env("PIXABAY_API_KEY", "")),
        ("unsplash", _unsplash, env("UNSPLASH_ACCESS_KEY", "")),
        ("openverse", _openverse, env("OPENVERSE_API_KEY", "") or "nokey"),
    ]
    # if a specific provider is named, try it first
    if provider and provider != "auto":
        options.sort(key=lambda o: 0 if o[0] == provider else 1)
    for name, fn, key in options:
        if not key:
            continue
        try:
            img = fn(kw, None if key == "nokey" else key)
            if img is not None:
                return img, name
        except Exception as e:
            print(f"    ({name} failed: {e})")
    return None, None


def _cover(img):
    """Crop/resize to exactly WxH (cover)."""
    iw, ih = img.size
    scale = max(W / iw, H / ih)
    img = img.resize((int(iw * scale) + 1, int(ih * scale) + 1), Image.LANCZOS)
    iw, ih = img.size
    left, top = (iw - W) // 2, (ih - H) // 2
    return img.crop((left, top, left + W, top + H))


# ------------------------------------------------------------- compositing

def _overlay(base, category, brand):
    """Dark category chip, top-left — matches the live site (photo + chip only)."""
    d = ImageDraw.Draw(base, "RGBA")
    ink = _hex(brand.get("ink", "#0E1220"))

    # very subtle top scrim so the chip stays legible on any photo
    top_scrim = Image.new("L", (W, H), 0)
    ts = top_scrim.load()
    for y in range(130):
        a = max(0, 90 - int(y * 0.7))
        for x in range(0, W, 3):
            ts[x, y] = a
    base.paste(Image.new("RGB", (W, H), (0, 0, 0)), (0, 0), top_scrim)

    # category chip (dark rounded pill, white uppercase)
    cat = (category or "Insights").upper()
    cf = _font(_BOLD, 20)
    pad = 40
    tw = d.textlength(cat, font=cf)
    cw, ch = tw + 36, 40
    d.rounded_rectangle([pad, pad, pad + cw, pad + ch], radius=9,
                        fill=(ink[0], ink[1], ink[2], 240))
    d.text((pad + 18, pad + 9), cat, font=cf, fill=(255, 255, 255, 255))

    # optional wordmark (off by default to match the live site)
    if brand.get("show_wordmark"):
        name = brand.get("name", "FutureCreeps")
        wf = _font(_BOLD, 24)
        d.text((pad, H - pad - 26), name, font=wf, fill=(255, 255, 255, 255),
               stroke_width=2, stroke_fill=(0, 0, 0, 130))
    return base


def _card(title, category, brand):
    """Gradient fallback card (title on brand gradient)."""
    c1 = _hex(brand.get("grad_from", "#3A5BFF"))
    c2 = _hex(brand.get("grad_to", "#7B5CFF"))
    img = _gradient(c1, c2)
    d = ImageDraw.Draw(img, "RGBA")
    d.ellipse([-180, -220, 320, 280], fill=(255, 255, 255, 22))
    d.ellipse([W - 360, H - 300, W + 160, H + 200], fill=(255, 255, 255, 18))
    pad = 72
    if category:
        eb = _font(_BOLD, 20)
        d.text((pad, 250), category.upper(), font=eb, fill=(255, 255, 255, 220))
    for size in (72, 64, 58, 52, 46):
        tf = _font(_BOLD, size)
        lines = _wrap(d, title, tf, W - 2 * pad)
        if len(lines) <= 4:
            break
    y = 300
    for ln in lines[:4]:
        d.text((pad, y), ln, font=tf, fill=(255, 255, 255, 255))
        y += size + 12
    return img


# -------------------------------------------------------------------- API

def make_image(out_path, title, category, keyword, brand=None, style="photo",
               provider="auto"):
    brand = brand or {}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    if style == "photo":
        photo, used = _fetch_photo(keyword or category or title, provider)
        if photo is not None:
            _overlay(_cover(photo), category, brand).save(out_path, "PNG")
            return out_path, used          # e.g. "pixabay" / "openverse"
        print("    (no photo provider available, using gradient card)")
    _card(title, category, brand).save(out_path, "PNG")
    return out_path, "card"


# backward-compatible name used by earlier tests
def make_card(title, eyebrow, out_path, brand=None):
    _card(title, eyebrow, brand or {}).save(out_path, "PNG")
    return out_path


if __name__ == "__main__":
    # demo the overlay on a synthetic "photo"
    demo = _gradient((40, 48, 70), (90, 100, 130))
    _overlay(demo, "AI & Automation", {"name": "FutureCreeps"}).save(
        HERE / "output" / "_demo_photo.png")
    _card("What Is Answer Engine Optimization (AEO)?", "AI SEO",
          {"grad_from": "#3A5BFF", "grad_to": "#7B5CFF"}).save(
        HERE / "output" / "_demo_card.png")
    print("demo images written to output/")
