"""Regenerate the synthetic, HUD-only PNG fixtures with DejaVu Sans Bold."""

from pathlib import Path
import json
import sys

from PIL import Image, ImageDraw, ImageFont

TARGET = Path(__file__).with_name("fixtures")
WHITE = (236, 233, 220)
BG = (32, 39, 44)

CASES = [
    ("standard", (1920, 1080), "100%", "default bottom bar", 0, 1.0, (42, 86, 6, "3-2")),
    ("compact", (1280, 720), "100%", "compact HUD", -25, 0.90, (8, 57, 4, "2-4")),
    ("shifted", (2560, 1440), "125%", "bottom bar shifted", 100, 1.05, (105, 21, 9, "5-3")),
    ("large", (3840, 2160), "150%", "large HUD", 60, 1.16, (0, 100, 10, "6-1")),
    ("occluded", (1920, 1080), "100%", "hidden gold and ambiguous HP", 35, 1.0, (None, None, 7, "4-7")),
    ("lobby", (1920, 1080), "100%", "no in-match HUD", 0, 1.0, (None, None, None, None)),
]


def main(font_path: str) -> None:
    manifest = []
    for name, size, dpi, setting, shift, scale, values in CASES:
        gold, hp, level, stage = values
        frame = Image.new("RGB", (1920, 1080), (58, 77, 79))
        draw = ImageDraw.Draw(frame)
        def label(value, pos, height):
            font = ImageFont.truetype(font_path, round(height * scale))
            draw.text(pos, str(value), fill=WHITE, font=font, anchor="lm")

        if stage is not None:
            draw.rectangle((716, 0, 1210, 41), fill=BG)
            label(stage, (771 - round((scale - 1) * 120), 19), 23)
            draw.rectangle((240, 866, 1250, 915), fill=BG)
            label(f"Lvl. {level}", (275 + shift, 892), 23)
            label("8/20", (430 + shift, 892), 14)
            if gold is not None:
                label(gold, (976 + shift, 892), 23)
            for i, opponent in enumerate((96, 78, 61, 35, 24, 16, 5)):
                y = 169 + 80 * i
                draw.rectangle((1757, y - 23, 1878, y + 25), fill=BG)
                own = i == 3 or (name == "occluded" and i == 4)
                label(hp if own and hp is not None else opponent,
                      (1785 if own else 1830, y), 28 if own else 15)
        filename = name + ".png"
        frame.resize(size, Image.Resampling.LANCZOS).save(TARGET / filename, optimize=True)
        manifest.append({
            "image": filename, "resolution": list(size), "displayScaleProfile": dpi,
            "ui": setting, "expected": dict(zip(("gold", "hp", "level", "stage"), values)),
        })
    (TARGET / "hud.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
