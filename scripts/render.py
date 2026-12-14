"""Print each letter page and make it look like it came through a fax or a scanner.

    python scripts/render.py   -> data/pages/<doc_id>.p<n>.png  and data/pages/scan_levels.json

Three levels, 14 / 14 / 12 letters, assigned by a seeded shuffle: clean (a PDF printed to image), scan (slight skew, grey, soft) and
fax (200 dpi look, hard black and white, speckle, a received stamp and a fax header line across the top).
"""

import asyncio
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "letters_html"
OUT = ROOT / "data" / "pages"
W, H = 1224, 1584  # 8.5 x 11 in at 144 dpi


async def shoot(files):
    from playwright.async_api import async_playwright

    async with async_playwright() as pw:
        b = await pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        pg = await b.new_page(viewport={"width": 816, "height": 1056}, device_scale_factor=1.5)
        for f in files:
            await pg.goto(f.resolve().as_uri())
            await pg.screenshot(path=str(OUT / (f.stem + ".raw.png")))
        await b.close()


def font(size):
    for p in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def degrade(img, level, rnd, doc, page, date_text):
    img = img.convert("L")
    if level == "clean":
        return img
    angle = rnd.uniform(-1.2, 1.2) if level == "scan" else rnd.uniform(-2.0, 2.0)
    img = img.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=255)
    if level == "scan":
        img = img.filter(ImageFilter.GaussianBlur(0.6))
        return img.point(lambda v: int(v * 0.92 + 14))
    # fax: drop to ~100 dpi and back, threshold, speckle, header line and a stamp
    small = img.resize((W // 2, H // 2), Image.BILINEAR)
    img = small.resize((W, H), Image.NEAREST).point(lambda v: 0 if v < 150 else 255)
    dr = ImageDraw.Draw(img)
    for _ in range(1400):
        x, y = rnd.randrange(W), rnd.randrange(H)
        dr.point((x, y), fill=0)
    dr.text(
        (30, 8),
        f"{date_text} 09:{rnd.randint(10, 59)}  FROM:PAYER UM  TO:12125550188   P.{page:03d}",
        fill=0,
        font=font(17),
    )
    if page == 1 or rnd.random() < 0.5:
        stamp = Image.new("L", (300, 90), 255)
        sd = ImageDraw.Draw(stamp)
        sd.rectangle((2, 2, 297, 87), outline=0, width=4)
        sd.text((22, 12), "RECEIVED", fill=0, font=font(34))
        sd.text((60, 54), date_text, fill=0, font=font(22))
        stamp = stamp.rotate(rnd.uniform(-14, 14), expand=True, fillcolor=255)
        x, y = rnd.randint(640, 860), rnd.randint(120, 380)
        mask = stamp.point(lambda v: 255 if v < 128 else 0)
        img.paste(0, (x, y), mask)
    return img


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    files = sorted(SRC.glob("*.html"))
    asyncio.run(shoot(files))
    truth = {json.loads(x)["doc_id"]: json.loads(x) for x in open(ROOT / "data" / "truth.jsonl")}
    rnd = random.Random(7)
    docs = sorted(truth)
    rnd.shuffle(docs)
    levels = {doc: ("clean" if i < 14 else "scan" if i < 28 else "fax") for i, doc in enumerate(docs)}
    for f in files:
        doc, page = f.stem.split(".")[0], int(f.stem.split(".p")[1])
        raw = OUT / (f.stem + ".raw.png")
        img = Image.open(raw)
        d = truth[doc]["letter_date"]
        out = degrade(img, levels[doc], random.Random(f.stem), doc, page, d[5:7] + "/" + d[8:10] + "/" + d[2:4])
        out.save(OUT / (f.stem + ".png"))
        raw.unlink()
    json.dump(levels, open(OUT / "scan_levels.json", "w"), indent=1, sort_keys=True)
    from collections import Counter

    print(len(files), "pages;", Counter(levels.values()))
