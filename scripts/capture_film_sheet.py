#!/usr/bin/env python3
"""Capture an 8-panel HUD-free contact sheet covering the 2:30 (150s) Feature Film AND 360°/top-down views."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]

FILM_SHOTS = [
    ("0:05 · Ocean Horizon Opening", "p1_ocean", 5.0),
    ("0:34 · Bridge, Clay-Chibi Kids & Puppy", "p2_bridge", 34.0),
    ("1:02 · Broom Rider & Clear Balloons", "p3_broom", 62.0),
    ("1:36 · Autumn Waterfall & Bell", "p4_autumn", 96.0),
    ("1:58 · Magical Oak Underworld Hearth", "p5_hearth", 118.0),
    ("2:29 · Full Crown & 19 Lanterns Finale", "p6_finale", 149.0),
]

INSPECT_VIEWS = [
    ("360° Back / North Cliffside View", "p7_back_view", "back"),
    ("360° Top-Down Lush Canopy Aerial", "p8_topdown", "top"),
]


def capture(out_dir: Path, sheet_path: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    url = (ROOT / "Explore Ambrogio.html").resolve().as_uri() + "?render3d=1"
    errors: list[str] = []
    labels: list[tuple[str, str]] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=["--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 960, "height": 540})
        page.on("pageerror", lambda e: errors.append(f"PAGEERROR: {e}"))
        page.on("console", lambda m: errors.append(f"CONSOLE {m.type}: {m.text}") if m.type == "error" else None)
        page.goto(url)
        page.wait_for_function("!!window.villageMovie && !!window.villageSeasons", timeout=30000)
        page.wait_for_timeout(800)

        page.evaluate("window.villageMovie.start('full'); window.villageMovie.setHud && window.villageMovie.setHud(false);")
        full_dur = float(page.evaluate("window.villageMovie.getState().duration || 150"))
        # Warm up Oak Underworld hearth interior
        page.evaluate(
            "async (t) => { await window.villageMovie.seek(t); window.villageMovie.setHud && window.villageMovie.setHud(false); }",
            min(118.0, round(full_dur * 0.78, 2)),
        )

        for title, name, t_raw in FILM_SHOTS:
            t = min(full_dur - 0.5, t_raw)
            page.evaluate(
                "async (t) => { await window.villageMovie.seek(t); window.villageMovie.setHud && window.villageMovie.setHud(false); }",
                t,
            )
            page.wait_for_timeout(140)
            page.screenshot(path=str(out_dir / f"{name}.jpg"), type="jpeg", quality=86)
            labels.append((title, name))

        page.evaluate("window.villageMovie.stop();")
        page.wait_for_timeout(200)
        for title, name, mode in INSPECT_VIEWS:
            page.evaluate(
                """(mode) => {
                    for (const el of document.querySelectorAll('#hud, #controls, .hud, .sky-clock, #title, header, #welcome')) {
                        el.style.visibility = 'hidden';
                    }
                    if (window.villageInspectView) window.villageInspectView(mode);
                }""",
                mode,
            )
            has_helper = page.evaluate("Boolean(window.villageInspectView)")
            if not has_helper:
                page.mouse.move(480, 270)
                page.mouse.down()
                if mode == "back":
                    page.mouse.move(480 + 360, 270, steps=12)
                else:
                    page.mouse.move(480, 270 + 220, steps=12)
                page.mouse.up()
                page.mouse.wheel(0, 320)
            page.wait_for_timeout(320)
            page.screenshot(path=str(out_dir / f"{name}.jpg"), type="jpeg", quality=86)
            labels.append((title, name))

        browser.close()

    if errors:
        for err in errors:
            print(err, file=sys.stderr)
        raise RuntimeError(f"Film capture encountered {len(errors)} runtime/console error(s).")

    sheet = Image.new("RGB", (960 * 2, 540 * 4), (10, 10, 12))
    draw = ImageDraw.Draw(sheet)
    for i, (label, name) in enumerate(labels):
        im = Image.open(out_dir / f"{name}.jpg").resize((960, 540))
        ox, oy = (i % 2) * 960, (i // 2) * 540
        sheet.paste(im, (ox, oy))
        draw.rectangle([ox + 12, oy + 10, ox + 500, oy + 36], fill=(14, 14, 18))
        draw.text((ox + 20, oy + 16), label, fill=(255, 238, 196))

    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.resize((1280, 1440)).save(sheet_path, quality=86)
    size = sheet_path.stat().st_size
    if size < 30_000:
        raise RuntimeError(f"Captured contact sheet too small ({size} bytes): {sheet_path}")
    print(f"Captured 8-panel 2:30+360° contact sheet (dur={full_dur:.0f}s): {sheet_path} ({size:,} bytes, 0 errors)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture HUD-free 8-panel 2:30 Film + 360° contact sheet.")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--sheet", type=Path, required=True)
    args = parser.parse_args()
    capture(args.out_dir, args.sheet)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
