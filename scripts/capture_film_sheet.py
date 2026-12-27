#!/usr/bin/env python3
"""Capture an 8-panel HUD-free contact sheet covering the 2-min film AND 360°/top-down/villager angles."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]

# 5 key film moments (auto-scaled to full film duration) + 3 explicit 360° inspection angles
FILM_SHOTS = [
    ("Film 0:04 · Ocean Approach Opening", "panel1_ocean_open", "full", 0.035),
    ("Film 0:22 · Island Wonders & Villagers", "panel2_spring_villagers", "full", 0.18),
    ("Film 0:46 · Treehouses, Broom Rider & Sky", "panel3_summer_broom", "full", 0.38),
    ("Film 1:18 · Autumn Waterline & Beacon", "panel4_autumn_river", "full", 0.65),
    ("Film 1:42 · Oak Underworld / Lantern Finale", "panel5_winter_hearth", "full", 0.85),
]

# Explicit 360° world-craft inspection views (back/north, top-down canopy, close-up villagers)
# Captured via orbit camera helper when available, falling back to film timestamps
INSPECT_VIEWS = [
    ("360° Back/North Side View", "panel6_back_view", "back"),
    ("360° Top-Down Canopy Aerial", "panel7_topdown_canopy", "top"),
    ("30s Short · Crystal-Clear Grand View", "panel8_short_grand", "short"),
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
        full_dur = float(page.evaluate("window.villageMovie.getState().duration || 120"))
        # Warm up Oak Underworld hearth interior
        page.evaluate(
            "async (t) => { await window.villageMovie.seek(t); window.villageMovie.setHud && window.villageMovie.setHud(false); }",
            round(full_dur * 0.80, 2),
        )

        # Capture 5 Film panels
        for title, name, _cut, frac in FILM_SHOTS:
            t = round(full_dur * frac, 2)
            page.evaluate(
                "async (t) => { await window.villageMovie.seek(t); window.villageMovie.setHud && window.villageMovie.setHud(false); }",
                t,
            )
            page.wait_for_timeout(150)
            page.screenshot(path=str(out_dir / f"{name}.jpg"), type="jpeg", quality=86)
            labels.append((f"{title} ({t:.1f}s/{int(full_dur)}s)", name))

        # Capture 360° Back/North & Top-Down Canopy panels (using film stop + orbit view or film fallback)
        page.evaluate("window.villageMovie.stop();")
        page.wait_for_timeout(200)
        for title, name, mode in INSPECT_VIEWS:
            if mode == "short":
                page.evaluate("window.villageMovie.start('short'); window.villageMovie.setHud && window.villageMovie.setHud(false);")
                page.evaluate("async () => { await window.villageMovie.seek(18.0); window.villageMovie.setHud && window.villageMovie.setHud(false); }")
                page.wait_for_timeout(150)
            else:
                # Hide HUD overlays and drag orbit camera to inspect back & top-down canopy
                page.evaluate(
                    """(mode) => {
                        for (const el of document.querySelectorAll('#hud, #controls, .hud, .sky-clock, #title, header')) {
                            el.dataset._oldVis = el.style.visibility;
                            el.style.visibility = 'hidden';
                        }
                        if (window.villageInspectView) {
                            window.villageInspectView(mode);
                        }
                    }""",
                    mode,
                )
                # If no explicit helper, smoothly drag canvas to rotate to back (180 deg) or top-down
                has_helper = page.evaluate("Boolean(window.villageInspectView)")
                if not has_helper:
                    page.mouse.move(480, 270)
                    page.mouse.down()
                    if mode == "back":
                        page.mouse.move(480 + 360, 270, steps=12)
                    else:  # top-down aerial
                        page.mouse.move(480, 270 + 220, steps=12)
                    page.mouse.up()
                    page.mouse.wheel(0, 320)
                page.wait_for_timeout(350)
            page.screenshot(path=str(out_dir / f"{name}.jpg"), type="jpeg", quality=86)
            labels.append((title, name))

        page.evaluate("window.villageMovie.stop();")
        page.wait_for_timeout(150)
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
        draw.rectangle([ox + 12, oy + 10, ox + 520, oy + 36], fill=(14, 14, 18))
        draw.text((ox + 20, oy + 16), label, fill=(255, 238, 196))

    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.resize((1280, 1440)).save(sheet_path, quality=86)
    size = sheet_path.stat().st_size
    if size < 30_000:
        raise RuntimeError(f"Captured contact sheet too small ({size} bytes): {sheet_path}")
    print(f"Captured 8-panel 360°+Film contact sheet (full={full_dur:.0f}s + 30s): {sheet_path} ({size:,} bytes, 0 errors)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Capture HUD-free 8-panel 360° + Film contact sheet.")
    parser.add_argument("--out-dir", type=Path, required=True, help="Directory for individual frame JPEGs.")
    parser.add_argument("--sheet", type=Path, required=True, help="Output path for the 2x4 contact sheet JPEG.")
    args = parser.parse_args()
    capture(args.out_dir, args.sheet)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
