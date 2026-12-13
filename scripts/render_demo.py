"""Render a synthetic CLI evidence report as a GIF (author tool; requires Pillow)."""

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def render(report, destination):
    if not report.get("synthetic_only") or not report.get("temporary_vault_removed"):
        raise ValueError("Only a completed synthetic demo can be rendered")
    steps = report["steps"]
    if len(steps) != 4 or steps[3]["result"]["records"]:
        raise ValueError("Unexpected demo evidence")
    recalled = steps[2]["result"]["records"][0]
    if recalled["id"] != steps[1]["result"]["id"]:
        raise ValueError("The saved and retrieved records differ")
    font_path = Path("C:/Windows/Fonts/consola.ttf")
    if not font_path.exists():
        raise ValueError("This author renderer uses the Windows Consolas font")
    normal = ImageFont.truetype(str(font_path), 21)
    small = ImageFont.truetype(str(font_path), 17)
    title_font = ImageFont.truetype(str(font_path), 28)
    rows = [
        ("1  Initialize a fresh encrypted vault", "CLI init completed with Windows DPAPI"),
        ("2  Save a synthetic project decision", f"Saved record {steps[1]['result']['id'][:12]}"),
        ("3  Recall in a new CLI process", recalled["content"]),
        ("4  Search another project scope", f"Returned {len(steps[3]['result']['records'])} records"),
    ]
    frames = []
    for visible in range(1, 6):
        frame = Image.new("RGB", (1080, 600), "#101827")
        draw = ImageDraw.Draw(frame)
        draw.rounded_rectangle((20, 20, 1060, 580), radius=18, fill="#182338")
        draw.text((46, 40), "Local Memory Bridge", font=title_font, fill="#f4f7ff")
        draw.text(
            (46, 82),
            f"Windows CLI / version {report['version']} / synthetic data",
            font=small,
            fill="#a4b6ce",
        )
        for index, (command, output) in enumerate(rows[: min(visible, 4)]):
            y = 135 + index * 85
            draw.text((46, y), command, font=normal, fill="#d4e5ff")
            draw.text((70, y + 32), output, font=small, fill="#73e0ba")
        if visible == 5:
            draw.text((46, 492), "PASS: temporary vault removed; demo complete", font=normal, fill="#73e0ba")
        draw.text(
            (46, 548),
            "Real CLI run rendered from demo-run.json / presentation timings",
            font=small,
            fill="#93a4bd",
        )
        frames.append(frame)
    frames[0].save(
        destination,
        save_all=True,
        append_images=frames[1:],
        duration=[1800, 2200, 2500, 2500, 3000],
        loop=0,
        optimize=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.destination.exists():
        parser.error("Choose a new destination")
    report = json.loads(args.evidence.read_text(encoding="utf-8"))
    render(report, args.destination)
    print("Rendered five frames from the real synthetic demo evidence")


if __name__ == "__main__":
    main()
