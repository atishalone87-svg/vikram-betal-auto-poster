"""
Generate high-contrast 1080x1920 thumbnails for Vikram Betal Shorts/Reels
with Story Name and Part-I / Part-II badges.
"""

import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent
EXPORT_DIR = BASE_DIR / "07_Export"
THUMB_DIR = EXPORT_DIR / "thumbnails"
THUMB_DIR.mkdir(parents=True, exist_ok=True)

ITEMS = [
    {
        "id": "01",
        "video": EXPORT_DIR / "00_Starting" / "starting.mp4",
        "seek": "20",
        "badge": "EPISODE 00",
        "title": "VIKRAM AUR BETAL",
        "subtitle": "PEEPAL KA SHRAAP",
        "out": THUMB_DIR / "thumb_01_starting.png",
    },
    {
        "id": "02",
        "video": EXPORT_DIR / "Story_01" / "part_01.mp4",
        "seek": "45",
        "badge": "PART - I",
        "title": "SHER AUR 4 DOST",
        "subtitle": "MAUT KA ZIMMEDAR?",
        "out": THUMB_DIR / "thumb_02_story01_part1.png",
    },
    {
        "id": "03",
        "video": EXPORT_DIR / "Story_01" / "part_02.mp4",
        "seek": "25",
        "badge": "PART - II",
        "title": "SHER AUR CHAAR DOST",
        "subtitle": "VIKRAM KA FAISLA",
        "out": THUMB_DIR / "thumb_03_story01_part2.png",
    },
    {
        "id": "04",
        "video": EXPORT_DIR / "Story_02" / "part_01.mp4",
        "seek": "45",
        "badge": "PART - I",
        "title": "3 SAPNO KA MATKA",
        "subtitle": "RAAT KO BALI!",
        "out": THUMB_DIR / "thumb_04_story02_part1.png",
    },
    {
        "id": "05",
        "video": EXPORT_DIR / "Story_02" / "part_02.mp4",
        "seek": "30",
        "badge": "PART - II",
        "title": "3 SAPNO KA MATKA",
        "subtitle": "NYAY YA LALACH?",
        "out": THUMB_DIR / "thumb_05_story02_part2.png",
    },
    {
        "id": "06",
        "video": EXPORT_DIR / "Story_03" / "part_01.mp4",
        "seek": "40",
        "badge": "PART - I",
        "title": "CHITA SE LAUTI JAAN",
        "subtitle": "3 PREMI, PATI KAUN?",
        "out": THUMB_DIR / "thumb_06_story03_part1.png",
    },
    {
        "id": "07",
        "video": EXPORT_DIR / "Story_03" / "part_02.mp4",
        "seek": "30",
        "badge": "PART - II",
        "title": "CHITA SE LAUTI JAAN",
        "subtitle": "VIKRAM KA NYAY",
        "out": THUMB_DIR / "thumb_07_story03_part2.png",
    },
    {
        "id": "08",
        "video": EXPORT_DIR / "Story_04" / "part_01.mp4",
        "seek": "35",
        "badge": "PART - I",
        "title": "RANI KA HAAR",
        "subtitle": "BEGUNAH KO SAZA",
        "out": THUMB_DIR / "thumb_08_story04_part1.png",
    },
    {
        "id": "09",
        "video": EXPORT_DIR / "Story_04" / "part_02.mp4",
        "seek": "25",
        "badge": "PART - II",
        "title": "RANI KA HAAR",
        "subtitle": "RAJA BADA PAAPI",
        "out": THUMB_DIR / "thumb_09_story04_part2.png",
    },
]


def load_font(size: int):
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/impact.ttf",
        "C:/Windows/Fonts/calibrib.ttf",
    ]
    for c in candidates:
        if Path(c).exists():
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def draw_centered_text(draw, text, y, font, fill, stroke_fill=(0, 0, 0), stroke_width=6):
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    w = bbox[2] - bbox[0]
    x = (1080 - w) // 2
    draw.text((x, y), text, font=font, fill=fill, stroke_fill=stroke_fill, stroke_width=stroke_width)


def build_thumb(item):
    raw_frame = THUMB_DIR / f"_raw_{item['id']}.png"
    subprocess.run(
        [
            "ffmpeg", "-y", "-ss", item["seek"], "-i", str(item["video"]),
            "-vframes", "1", "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
            str(raw_frame),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    img = Image.open(raw_frame).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)

    # Solid dark top and bottom bands so underlying frame text never bleeds through
    odraw.rectangle([(0, 0), (1080, 460)], fill=(12, 12, 20, 255))
    odraw.rectangle([(0, 1480), (1080, 1920)], fill=(12, 12, 20, 255))

    # Gold / Crimson Part Badge pill at top
    badge_font = load_font(54)
    title_font = load_font(76)
    sub_font = load_font(58)

    badge_text = item["badge"]
    bbox = odraw.textbbox((0, 0), badge_text, font=badge_font)
    bw = bbox[2] - bbox[0] + 80
    bh = bbox[3] - bbox[1] + 36
    bx = (1080 - bw) // 2
    by = 120
    odraw.rounded_rectangle(
        [(bx, by), (bx + bw, by + bh)],
        radius=24,
        fill=(215, 38, 56, 255),
        outline=(255, 210, 63, 255),
        width=5,
    )

    img = Image.alpha_composite(img, overlay).convert("RGB")
    draw = ImageDraw.Draw(img)

    draw_centered_text(draw, badge_text, by + 12, badge_font, fill=(255, 255, 255), stroke_width=3)
    draw_centered_text(draw, item["title"], 255, title_font, fill=(255, 215, 64), stroke_width=7)
    draw_centered_text(draw, item["subtitle"], 1565, sub_font, fill=(255, 255, 255), stroke_width=6)

    img.save(item["out"], format="PNG", optimize=True)
    raw_frame.unlink(missing_ok=True)
    print(f"Saved: {item['out'].name}")


if __name__ == "__main__":
    for it in ITEMS:
        build_thumb(it)
