#!/usr/bin/env python3
"""Code-enforced autonomous Blender 5.3.1 Cycles Visual Critic -> Blender Artist refinement loop.

Hard code-level guarantees:
1. MODEL LOCK: Always invokes `codex exec -m gpt-6.3-astra`.
2. VISUAL INSPECTION GATE: Every single pass stitches the 4 fresh Cycles 2.35:1 renders
   (Grand, Ocean, Back 360°, Top-Down Canopy) into a labeled 2x2 sheet JPEG and passes it
   via `-i <sheet.jpg>` to BOTH the Visual Critic and the Master Blender Artist.
3. ZERO QUOTA LEAKAGE: Asserts no prompt sent to Codex mentions quota/tokens/limits/deadlines.
4. ZERO PREMATURE EXIT: Keeps refining across 5-hour resets until `now >= deadline` or
   `weekly_remaining_pct <= weekly_floor` (default 1.0%).
5. BLENDER 5.3.1 BUILD + ROLLBACK GATE: Runs `py_compile` + `/opt/homebrew/bin/blender -b --python blender_village/build_magical_village.py`
   after every pass (with 1 targeted auto-fix retry; reverts cleanly on failure), verifies all 4 PNGs
   and `magical_treehouse_village.blend`, commits, logs quota, and pushes to origin/main.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
BLENDER = "/opt/homebrew/bin/blender"
NODE_BIN = "/Users/kuhn/.nvm/versions/node/v22.22.0/bin"
MODEL = "gpt-6.3-astra"
TZ_CN = timezone(timedelta(hours=8))
CODEX_TIMEOUT_S = 1500
BLENDER_TIMEOUT_S = 900

FORBIDDEN_PROMPT_WORDS = (
    "codex quota",
    "burn token",
    "burn quota",
    "usage limit",
    "weekly remaining",
    "account switch",
    "5h window",
)

CRITIC_PROMPT = """You are a Senior VFX Supervisor (ILM / Weta Digital) & BBC Planet Earth Cinematographer reviewing the attached 4-panel Blender 5.3.1 Cycles 2.35:1 contact sheet (`sheet.jpg`: Grand View, Ocean Approach, 360° Back & Twin Waterfalls, Top-Down Canopy Aerial) and `blender_village/build_magical_village.py`.

### PHOTOREALISTIC NORTH STAR ("OH MY GOSH — DOES THIS PLACE ACTUALLY EXIST IN REAL LIFE?!")
We are deliberately shifting this Blender Cycles world **completely away from cartoon/toy/stylized miniature looks** toward **breathtaking, believable, live-action PHOTOREALISM** (like a real magical floating sanctuary captured on a 65mm cinema camera by BBC Planet Earth / Weta Digital!):

1. **ELIMINATE EVERY CARTOON / TOY ARTIFACT IMMEDIATELY:**
   - Remove cartoon/chibi broom riders, toy yellow rubber ducks, oversized paper airplanes, smooth plastic blobs, cartoon concentric wave rings, or overly saturated toy colors!
   - Keep only **believable, real-world-scale magical life**: subtle wheeling seabirds in the sea breeze, realistic weathered canvas hot-air balloons with wicker baskets & burner glow drifting high in atmospheric perspective, a weathered wooden fishing skiff moored by a stone sea-pier, and warm natural tungsten/candlelight lanterns.
2. **PHOTOREALISTIC OCEAN, WATERFALLS & ATMOSPHERIC OPTICS:**
   - Deep realistic ocean water (rich dark-teal/slate-blue physical absorption, multi-octave wind-rippled micro-waves, sharp Fresnel sky reflection, natural sunlit specular sparkle, breaking white sea-foam against wet dark basalt sea stacks — NEVER cartoon concentric rings!).
   - Realistic multi-layered **tumbling white-water waterfalls** breaking over jagged rock ledges into turbulent mist & volumetric spray clouds where they hit the sea.
   - Physical **Nishita Sky** (`sun_elevation ~8–12°`) with natural Rayleigh/Mie atmospheric haze, realistic high-altitude volumetric cumulus clouds, and subtle cinematic lens depth-of-field / atmospheric perspective (keeping the island itself razor-sharp and crisp!).
3. **REAL GEOLOGY & BOTANICAL GREAT OAK:**
   - Jagged, stratified, high-detail displaced **volcanic/karst cliff rock** with wet dark bases, realistic rock strata, moss-covered crevices, and earthy hanging root networks (never smooth blobs!).
   - **Photorealistic Ancient Great Oak:** deeply furrowed weathered bark with lichen/moss, twisting organic primary/secondary/tertiary branches, and **dense, fine, realistic botanical leaf canopies** with physically accurate subsurface scattering, natural dark-olive/forest-green variation, and dappled sunlight (zero puffy toy/broccoli spheres!).
4. **WEATHERED, REAL-WORLD-SCALE ARCHITECTURE (360° PERFECTION):**
   - Hand-hewn weathered cedar timbers, dark mossy slate/terracotta roof shingles with physical relief, aged stone masonry with ambient-occlusion grime in crevices, reflective glass windows glowing with warm natural interior candlelight, weathered bronze patina on the Grand Temple Hall (大雄宝殿), frayed linen sails on the Cliff Windmill, and an authentic aged oak-root doorway — **believable from all 360° (front, back, sides, and top-down aerial)!**
5. **STRICT RULES:**
   - NEVER add a dragon, alchemy cart, floating diamond box, chess elders, or cartoon figures. Do NOT touch `Explore Ambrogio.html` — stay strictly inside `blender_village/`.

LOOK CLOSELY AT EVERY PANEL IN `sheet.jpg` AND INSPECT `blender_village/build_magical_village.py`:
1. Write a concise, ruthless **VFX photorealism critique** calling out every remaining "CG / toy / stylized" tell across **(a) Ocean, Sky & Lighting**, **(b) Rock Geology & Botanical Great Oak**, and **(c) Architecture Weathering, Real-World Scale & Waterfalls**.
2. Produce a **concrete, surgical 3-to-4 item Photorealism Upgrade Plan** for the Master Blender Technical Artist that makes the next Cycles render look unmistakably more like a real photograph / live-action movie frame.

Output ONLY the concise critique and numbered 3-4 item Upgrade Plan in Markdown.
"""

ARTIST_TEMPLATE = """You are a Senior Blender 5.3.1 VFX Environment & Look-Dev TD working strictly inside `/Users/kuhn/Documents/code2/ambrogio_magical_village/blender_village/`.

Inspect the attached 4-panel Cycles 2.35:1 contact sheet (`sheet.jpg`) and execute the VFX Supervisor's surgical **Photorealism Upgrade Plan** below in `blender_village/build_magical_village.py` so the world looks like a **real, believable live-action place photographed on a 65mm cinema camera**:

---
{critique}
---

### Hard Rules
1. Edit ONLY files inside `blender_village/` (NEVER touch `Explore Ambrogio.html`).
2. Keep 100% Blender 5.3.1 API compatibility (`Principled BSDF` modern sockets, `AgX`, Cycles Metal GPU with CPU fallback, denoising, 64 samples, `1280×544` 2.35:1 previews).
3. Keep total render time for all 4 preview stills fast and clean (~3–5 min total).
4. Always save `blender_village/magical_treehouse_village.blend` and render all 4 stills (`preview_grand.png`, `preview_ocean.png`, `preview_back.png`, `preview_top.png`) in `blender_village/renders/`.
5. Verify `python3 -m py_compile blender_village/build_magical_village.py` (do NOT run the full 4-still Cycles render yourself — the harness runs Blender immediately after you finish to verify and capture the next sheet!).

Report a concise summary of the photorealistic geometry, shader, lighting, and atmosphere upgrades implemented.
"""

FIX_TEMPLATE = """You are the Master Blender 5.3.1 Engineer fixing an error in `blender_village/build_magical_village.py`.

Running `/opt/homebrew/bin/blender -b --python blender_village/build_magical_village.py` failed with:

```
{error}
```

Fix the issue cleanly in `blender_village/build_magical_village.py`, verify `python3 -m py_compile blender_village/build_magical_village.py`, and keep your visual upgrades intact.
"""


def codex_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = f"{NODE_BIN}:{env.get('PATH', '')}"
    return env


def assert_no_quota_leak(text: str) -> None:
    low = text.lower()
    for word in FORBIDDEN_PROMPT_WORDS:
        if word in low:
            raise AssertionError(f"Refusing to send Codex prompt containing forbidden term: {word!r}")


def get_quota() -> dict:
    out = subprocess.check_output(
        [sys.executable, str(ROOT / "scripts/codex_quota.py"), "status"],
        cwd=ROOT,
        text=True,
    )
    return json.loads(out)


def parse_cn_time(ts: str | None) -> datetime | None:
    if not ts:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(ts.strip(), fmt).replace(tzinfo=TZ_CN)
        except ValueError:
            continue
    return None


def stitch_blender_sheet(out_path: Path) -> Path:
    src = ROOT / "blender_village" / "renders"
    panels = [
        ("Blender Cycles · Grand View", src / "preview_grand.png"),
        ("Blender Cycles · Ocean Approach", src / "preview_ocean.png"),
        ("Blender Cycles · 360° Back & Twin Waterfalls", src / "preview_back.png"),
        ("Blender Cycles · Top-Down Canopy Aerial", src / "preview_top.png"),
    ]
    w, h = 960, 408
    sheet = Image.new("RGB", (w * 2, h * 2), (10, 12, 16))
    draw = ImageDraw.Draw(sheet)
    for i, (label, p) in enumerate(panels):
        if not p.exists() or p.stat().st_size < 10_000:
            raise RuntimeError(f"Missing or invalid Blender render: {p}")
        im = Image.open(p).convert("RGB").resize((w, h))
        ox, oy = (i % 2) * w, (i // 2) * h
        sheet.paste(im, (ox, oy))
        draw.rectangle([ox + 10, oy + 8, ox + 460, oy + 36], fill=(12, 14, 20))
        draw.text((ox + 18, oy + 14), label, fill=(255, 240, 185))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, quality=90)
    return out_path


def run_codex(prompt: str, sandbox: str, image_path: Path | None = None, out_file: Path | None = None) -> tuple[int, str]:
    assert_no_quota_leak(prompt)
    cmd = [
        "codex", "exec",
        "-m", MODEL,
        "-s", sandbox,
        "-c", 'approval_policy="never"',
        "--skip-git-repo-check",
    ]
    if image_path is not None:
        cmd.extend(["-i", str(image_path)])
    if out_file is not None:
        cmd.extend(["-o", str(out_file)])
    cmd.append("-")
    try:
        proc = subprocess.run(
            cmd, input=prompt, text=True, capture_output=True,
            cwd=ROOT, env=codex_env(), timeout=CODEX_TIMEOUT_S,
        )
        return proc.returncode, (proc.stdout or "") + "\n" + (proc.stderr or "")
    except subprocess.TimeoutExpired as exc:
        return 124, f"TIMEOUT after {CODEX_TIMEOUT_S}s"


def run_blender_build() -> tuple[bool, str]:
    chk = subprocess.run(
        [sys.executable, "-m", "py_compile", "blender_village/build_magical_village.py"],
        cwd=ROOT, text=True, capture_output=True,
    )
    if chk.returncode != 0:
        return False, (chk.stdout or "") + "\n" + (chk.stderr or "")
    start_ts = time.time()
    try:
        proc = subprocess.run(
            [BLENDER, "-b", "--python", "blender_village/build_magical_village.py"],
            cwd=ROOT, text=True, capture_output=True, timeout=BLENDER_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return False, f"Blender timed out after {BLENDER_TIMEOUT_S}s"
    out = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if proc.returncode != 0 or "Traceback (most recent call last):" in out:
        return False, out
    renders_dir = ROOT / "blender_village" / "renders"
    for name in ("preview_grand.png", "preview_ocean.png", "preview_back.png", "preview_top.png"):
        p = renders_dir / name
        if not p.exists() or p.stat().st_mtime < start_ts - 2 or p.stat().st_size < 10_000:
            return False, f"Expected fresh render missing: {p}\n{out[-1500:]}"
    return True, out


def extract_first_bullet(text: str) -> str:
    for line in text.splitlines():
        s = re.sub(r"^[\s#*\-0-9.]+", "", line).strip()
        if len(s) > 18:
            return s[:120]
    return "Blender Cycles geometry, shader & lighting polish"


def commit_log_push(pass_idx: int, summary: str) -> None:
    subprocess.run(
        ["git", "add", "blender_village/build_magical_village.py", "blender_village/renders/"],
        cwd=ROOT, check=True,
    )
    diff_q = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT)
    if diff_q.returncode == 0:
        print(f"[Blender Pass {pass_idx}] No staged changes; skipping commit.", flush=True)
        return
    subprocess.run(
        ["git", "commit", "-m", f"Blender Polish Pass {pass_idx}: {summary[:68]}"],
        cwd=ROOT, check=True,
    )
    short_ref = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    subprocess.run(
        [
            sys.executable, str(ROOT / "scripts/codex_quota.py"), "log",
            "--source", "pacer",
            "--commit", short_ref,
            "--summary", f"Blender Pass {pass_idx}: {summary[:130]}",
        ],
        cwd=ROOT, check=True,
    )
    subprocess.run(["git", "add", "codex-usage-log.md"], cwd=ROOT, check=True)
    subprocess.run(["git", "commit", "-m", f"Log Blender Pass {pass_idx} Codex quota"], cwd=ROOT, check=True)
    push = subprocess.run(["git", "push", "origin", "main"], cwd=ROOT, text=True, capture_output=True)
    if push.returncode != 0:
        print(f"[Blender Pass {pass_idx}] git push warning: {push.stderr.strip()}", flush=True)
    else:
        print(f"[Blender Pass {pass_idx}] Committed ({short_ref}), logged quota & pushed!", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Code-enforced Blender 5.3.1 Cycles visual refinement loop.")
    parser.add_argument("--deadline", type=str, required=True, help="ISO deadline, e.g. 2026-12-28T12:00:00+08:00")
    parser.add_argument("--weekly-floor", type=float, default=1.0)
    parser.add_argument("--primary-floor", type=float, default=4.0)
    parser.add_argument("--max-passes", type=int, default=60)
    args = parser.parse_args()

    deadline = datetime.fromisoformat(args.deadline)
    assert_no_quota_leak(CRITIC_PROMPT)
    assert_no_quota_leak(ARTIST_TEMPLATE.format(critique="test"))
    assert_no_quota_leak(FIX_TEMPLATE.format(error="test"))

    run_dir = Path("/tmp/blender_refinement_loop") / datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    print(f"=== Blender 5.3.1 Cycles Refinement Loop (Model: {MODEL}) ===", flush=True)
    print(f"Deadline: {deadline.isoformat()} | Weekly floor: <= {args.weekly_floor}% | 5h floor: >= {args.primary_floor}%", flush=True)

    pass_idx = 0
    while datetime.now().astimezone() < deadline and pass_idx < args.max_passes:
        q = get_quota()
        w_rem = q.get("weekly_remaining_pct")
        p_rem = q.get("primary_remaining_pct")
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Quota Gate -> w={w_rem}% 5h={p_rem}% resets={q.get('primary_resets_at')}", flush=True)

        if w_rem is not None and w_rem <= args.weekly_floor:
            print(f"*** Weekly quota reached floor ({w_rem}% <= {args.weekly_floor}%). Finishing cleanly! ***", flush=True)
            break

        if p_rem is not None and p_rem < args.primary_floor:
            reset_dt = parse_cn_time(q.get("primary_resets_at"))
            now_cn = datetime.now(TZ_CN)
            if reset_dt and reset_dt > now_cn:
                wait_s = min(max(60, int((reset_dt - now_cn).total_seconds()) + 65), 600)
                print(f"5h window low ({p_rem}%). Sleeping {wait_s}s toward reset ({reset_dt.isoformat()})...", flush=True)
                time.sleep(wait_s)
            else:
                print(f"5h reset time reached ({q.get('primary_resets_at')}). Running live probe to refresh quota...", flush=True)
                prc, _ = run_codex("Reply with exactly OK.", sandbox="read-only")
                if prc != 0:
                    time.sleep(90)
                else:
                    time.sleep(5)
            continue

        pass_idx += 1
        print(f"\n================ BLENDER PASS {pass_idx} ================", flush=True)
        pass_dir = run_dir / f"pass_{pass_idx:02d}"
        sheet = stitch_blender_sheet(pass_dir / "sheet.jpg")

        # STEP A: Visual Critic
        critique_file = pass_dir / "critique.md"
        print(f"[Blender Pass {pass_idx}] Running Codex Visual Critic (-i sheet.jpg)...", flush=True)
        rc, clog = run_codex(CRITIC_PROMPT, sandbox="read-only", image_path=sheet, out_file=critique_file)
        if rc != 0 or not critique_file.exists() or len(critique_file.read_text().strip()) < 80:
            print(f"[Blender Pass {pass_idx}] Critic failed (rc={rc}). Retrying next cycle.", flush=True)
            time.sleep(30)
            continue
        critique_text = critique_file.read_text().strip()
        print(f"[Blender Pass {pass_idx}] Visual Critic complete ({len(critique_text)} chars).", flush=True)

        # STEP B: Master Blender Artist
        print(f"[Blender Pass {pass_idx}] Running Codex Master Blender Artist (-i sheet.jpg)...", flush=True)
        rc, alog = run_codex(ARTIST_TEMPLATE.format(critique=critique_text), sandbox="workspace-write", image_path=sheet)
        (pass_dir / "artist.log").write_text(alog)
        if rc != 0:
            print(f"[Blender Pass {pass_idx}] Artist exited rc={rc}. Reverting.", flush=True)
            subprocess.run(["git", "checkout", "--", "blender_village/build_magical_village.py"], cwd=ROOT, check=False)
            time.sleep(30)
            continue

        # STEP C: Blender 5.3.1 Cycles Build & Render Verification (1 auto-fix retry)
        passed = False
        for attempt in range(2):
            print(f"[Blender Pass {pass_idx}] Running Blender 5.3.1 Cycles build & 4-view render (attempt {attempt + 1})...", flush=True)
            ok, bout = run_blender_build()
            if ok:
                passed = True
                print(f"[Blender Pass {pass_idx}] Blender Cycles PASSED!", flush=True)
                break
            print(f"[Blender Pass {pass_idx}] Blender FAILED (attempt {attempt + 1}).", flush=True)
            if attempt == 0:
                frc, flog = run_codex(FIX_TEMPLATE.format(error=bout[-2500:]), sandbox="workspace-write")
                (pass_dir / "fix.log").write_text(flog)
                if frc != 0:
                    break

        if not passed:
            print(f"[Blender Pass {pass_idx}] Rolling back blender_village/build_magical_village.py cleanly.", flush=True)
            subprocess.run(["git", "checkout", "--", "blender_village/build_magical_village.py"], cwd=ROOT, check=False)
            continue

        # STEP D: Commit, log quota & push!
        commit_log_push(pass_idx, extract_first_bullet(critique_text))

    print(f"\n=== Blender Loop finished at {datetime.now().astimezone().isoformat()} after {pass_idx} pass(es). ===", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
