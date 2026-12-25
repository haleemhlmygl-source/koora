"""أغلفة أخبار مصممة تلقائيًا بهوية GoalZone (1200×630).

كل خبر له غلاف مرسوم عندنا بالكامل: لون التصنيف + العنوان + الهوية،
دون أي صور خارجية أو شعارات أندية، فلا مخاطر حقوق نشر.
تُحفظ في covers/<slug>.jpg وتُحذف أغلفة الأخبار الخارجة من القائمة.
الخطوط Noto Sans Arabic وDejaVu (رخص حرة) من النظام أو scripts/fonts.
"""
import hashlib
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COVERS = ROOT / "covers"
FONT_DIRS = [Path(__file__).resolve().parent / "fonts",
             Path("/usr/share/fonts/truetype/noto"),
             Path("/usr/share/fonts/truetype/dejavu")]
W, H = 1200, 630
CATS = {
    "egypt": ("مصر", (230, 57, 70)),
    "saudi": ("السعودية", (0, 196, 110)),
    "europe": ("أوروبا", (66, 135, 245)),
    "arab": ("عربي", (245, 158, 11)),
    "africa": ("أفريقيا", (20, 184, 166)),
}
DEFAULT = ("كرة القدم", (46, 230, 107))


def _slug(item):
    return re.sub(r"[^a-z0-9\-]", "-", str(item.get("id") or "").lower()).strip("-")


def _font(name, size):
    from PIL import ImageFont
    # بدائل عند غياب وزن معين على خادم GitHub Actions (ExtraBold مثلًا)
    fallbacks = {
        "NotoSansArabic-ExtraBold.ttf": ["NotoSansArabic-Bold.ttf",
                                         "NotoSansArabic-Regular.ttf"],
        "NotoSansArabic-Bold.ttf": ["NotoSansArabic-Regular.ttf"],
        "DejaVuSans-Bold.ttf": ["NotoSansArabic-Bold.ttf",
                                "NotoSansArabic-Regular.ttf"],
    }
    for candidate in [name] + fallbacks.get(name, []):
        for d in FONT_DIRS:
            if (d / candidate).is_file():
                return ImageFont.truetype(str(d / candidate), size)
    raise FileNotFoundError(name)


def _wrap(dr, text, f, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if dr.textlength(t, font=f, direction="rtl", language="ar") <= maxw:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _ball(img, cx, cy, r, alpha):
    from PIL import Image, ImageDraw
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)
    dr.ellipse([cx - r, cy - r, cx + r, cy + r],
               fill=(255, 255, 255, alpha), outline=(255, 255, 255, alpha + 40), width=3)
    pts = [(cx + r * 0.34 * math.cos(-math.pi / 2 + i * 2 * math.pi / 5),
            cy + r * 0.34 * math.sin(-math.pi / 2 + i * 2 * math.pi / 5)) for i in range(5)]
    dr.polygon(pts, fill=(10, 17, 32, alpha + 70))
    for i in range(5):
        a = -math.pi / 2 + i * 2 * math.pi / 5
        dr.line([cx + r * 0.34 * math.cos(a), cy + r * 0.34 * math.sin(a),
                 cx + r * 0.98 * math.cos(a), cy + r * 0.98 * math.sin(a)],
                fill=(10, 17, 32, alpha + 50), width=4)
        px, py = cx + r * 0.82 * math.cos(a + 0.63), cy + r * 0.82 * math.sin(a + 0.63)
        dr.polygon([(px + r * 0.20 * math.cos(a + j * 2 * math.pi / 5),
                     py + r * 0.20 * math.sin(a + j * 2 * math.pi / 5)) for j in range(5)],
                   fill=(10, 17, 32, alpha + 40))
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def render_cover(title, category):
    from PIL import Image, ImageDraw, ImageFilter
    label, acc = CATS.get(category, DEFAULT)
    base = Image.new("RGB", (W, H), (8, 13, 26))
    dr = ImageDraw.Draw(base)
    for y in range(H):
        t = y / H
        dr.line([(0, y), (W, y)], fill=(int(8 + (acc[0] * 0.16 - 8) * t),
                                         int(13 + (acc[1] * 0.16 - 13) * t),
                                         int(26 + (acc[2] * 0.16 - 26) * t)))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([W - 520, -340, W + 220, 400], fill=acc + (120,))
    gd.ellipse([-380, H - 260, 240, H + 320], fill=acc + (70,))
    img = Image.alpha_composite(base.convert("RGBA"),
                                glow.filter(ImageFilter.GaussianBlur(120))).convert("RGB")
    dr = ImageDraw.Draw(img, "RGBA")
    for i in range(6):
        x = -120 + i * 46
        dr.polygon([(x, H), (x + 22, H), (x + 190, H - 190), (x + 168, H - 190)],
                   fill=acc + (36 if i % 2 else 18,))
    dr.ellipse([-300, 90, 300, 690], outline=(255, 255, 255, 30), width=3)
    dr.line([(0, 390), (330, 390)], fill=(255, 255, 255, 20), width=3)
    img = _ball(img, 120, 470, 150, 26)
    dr = ImageDraw.Draw(img, "RGBA")
    dr.rectangle([0, 0, W, 10], fill=acc)
    cf = _font("NotoSansArabic-Bold.ttf", 34)
    tw = dr.textlength(label, font=cf, direction="rtl", language="ar")
    x1, x0 = W - 60, W - 60 - tw - 60
    dr.rounded_rectangle([x0, 46, x1, 118], radius=36, fill=acc)
    dr.text(((x0 + x1) / 2, 82), label, font=cf, fill=(255, 255, 255),
            anchor="mm", direction="rtl", language="ar")
    dr.ellipse([60, 66, 92, 98], fill=acc)
    dr.text((106, 82), "GoalZone", font=_font("DejaVuSans-Bold.ttf", 38),
            fill=(255, 255, 255), anchor="lm")
    bw = dr.textlength("GoalZone", font=_font("DejaVuSans-Bold.ttf", 38))
    dr.text((106 + bw + 16, 84), "نبض الملاعب", font=_font("NotoSansArabic-Bold.ttf", 32),
            fill=(205, 219, 240), anchor="lm", direction="rtl", language="ar")
    size = 66
    while size > 38:
        tf = _font("NotoSansArabic-ExtraBold.ttf", size)
        lines = _wrap(dr, title, tf, W - 240)
        if len(lines) <= 3:
            break
        size -= 6
    lh = int(size * 1.55)
    y = (H - lh * len(lines)) // 2 + 36
    for ln in lines:
        dr.text((W - 68, y + 3), ln, font=tf, fill=(0, 0, 0, 140),
                anchor="rm", direction="rtl", language="ar")
        dr.text((W - 70, y), ln, font=tf, fill=(255, 255, 255),
                anchor="rm", direction="rtl", language="ar")
        y += lh
    dr.rounded_rectangle([W - 270, y + 8, W - 70, y + 19], radius=6, fill=acc)
    dr.text((W - 70, H - 50), "nabdkoora.pages.dev",
            font=_font("DejaVuSans-Bold.ttf", 26), fill=(175, 193, 220), anchor="rm")
    dr.text((70, H - 50), "أخبار ونتائج كرة القدم أولًا بأول",
            font=_font("NotoSansArabic-Bold.ttf", 28), fill=(175, 193, 220),
            anchor="lm", direction="rtl", language="ar")
    return img


def ensure_covers(items):
    """يولّد غلاف كل خبر حالي ويحذف أغلفة الخارجين. يرجع عدد المولّدة/المحذوفة.
    فشل التوليد (غياب Pillow مثلًا) لا يوقف الأخبار: يرجع (0,0) بهدوء."""
    try:
        import PIL  # noqa: F401
    except Exception:
        return 0, 0
    COVERS.mkdir(parents=True, exist_ok=True)
    manifest_path = COVERS / ".manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifest = {}
    wanted, made = {}, 0
    for item in items:
        slug = _slug(item)
        if not slug or not item.get("title"):
            continue
        digest = hashlib.sha1(
            f"{item.get('category')}|{item.get('title')}".encode("utf-8")).hexdigest()
        wanted[slug] = digest
        item["cover"] = f"covers/{slug}.jpg"
        path = COVERS / f"{slug}.jpg"
        if manifest.get(slug) != digest or not path.is_file():
            try:
                render_cover(item["title"], item.get("category")).save(
                    path, "JPEG", quality=82, optimize=True)
                made += 1
            except Exception:
                item.pop("cover", None)
    removed = 0
    for path in COVERS.glob("*.jpg"):
        if path.stem not in wanted:
            path.unlink()
            removed += 1
    if wanted != manifest:
        manifest_path.write_text(json.dumps(wanted, ensure_ascii=False, sort_keys=True),
                                 encoding="utf-8")
    return made, removed
