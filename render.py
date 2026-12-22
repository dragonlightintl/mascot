#!/usr/bin/env python3
"""
Half-block pixel art renderer.
Each terminal cell shows TWO pixel rows via ▀ (upper) and ▄ (lower) with 24-bit RGB.

Usage:
    python3 render.py <name>                render a design by name
    python3 render.py <name> --scale 2      render at 2× size (both axes)
    python3 render.py <name> --size 48x20   render at exactly 48 cols × 20 terminal rows
    python3 render.py --list                list available designs

Resolution:
    Designs are stored at their native pixel resolution (cols × rows in the .txt grid).
    --scale N  : integer upscale, both axes (2 = double, 3 = triple, …)
    --size WxH : resample to W terminal columns × H terminal rows (nearest-neighbor)
                 W and H are terminal dimensions; pixel rows = H × 2.
    Any source resolution works. A 96×80 native grid is ~8 KB of text.

Design file format:
    # Lines starting with # are comments (first comment = description shown in list)
    PALETTE . 0,0,0,0          # transparent (alpha=0)
    PALETTE W 255,255,255      # white
    PALETTE R 220,50,50        # red
    # Pixel rows — one character per pixel, left to right, top to bottom:
    ..WWWWWW..
    .WWWWWWWW.

Design files are resolved from $MASCOT_DESIGNS_DIR, then the script's own directory.
"""

import sys
import os
import re
from pathlib import Path

RESET = "\x1b[0m"


def ansi_fg(r, g, b):
    return f"\x1b[38;2;{r};{g};{b}m"


def ansi_bg(r, g, b):
    return f"\x1b[48;2;{r};{g};{b}m"


def render_half_block(grid, palette):
    """Render a pixel grid using Unicode half-block chars (▀/▄) with 24-bit color."""
    rows = len(grid)
    cols = max(len(r) for r in grid) if grid else 0
    out = []

    if rows % 2 != 0:
        grid = grid + ["." * cols]
        rows += 1

    for term_row in range(rows // 2):
        top_row = grid[term_row * 2]
        bot_row = grid[term_row * 2 + 1]
        line = []
        for col in range(cols):
            tc = top_row[col] if col < len(top_row) else "."
            bc = bot_row[col] if col < len(bot_row) else "."
            tp = palette.get(tc)
            bp = palette.get(bc)
            top_alpha = tp[3] if tp else 0
            bot_alpha = bp[3] if bp else 0

            if top_alpha > 0 and bot_alpha > 0:
                line.append(ansi_bg(*bp[:3]) + ansi_fg(*tp[:3]) + "▀" + RESET)
            elif top_alpha > 0:
                line.append(ansi_fg(*tp[:3]) + "▀" + RESET)
            elif bot_alpha > 0:
                line.append(ansi_fg(*bp[:3]) + "▄" + RESET)
            else:
                line.append(" ")
        out.append("".join(line))
    return "\n".join(out)


def load_design(path):
    palette = {}
    grid = []
    with open(path) as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("#") or not line:
                continue
            if line.startswith("PALETTE"):
                parts = line.split()
                key = parts[1]
                rgba = parts[2].split(",")
                r, g, b = int(rgba[0]), int(rgba[1]), int(rgba[2])
                a = int(rgba[3]) if len(rgba) > 3 else 255
                palette[key] = (r, g, b, a)
            else:
                grid.append(line)
    return palette, grid


def scale_grid(grid, factor):
    """Integer upscale in both dimensions."""
    scaled = []
    for row in grid:
        scaled_row = "".join(c * factor for c in row)
        for _ in range(factor):
            scaled.append(scaled_row)
    return scaled


def resize_grid(grid, target_cols, target_pixel_rows):
    """Nearest-neighbor resample to target_cols × target_pixel_rows pixels."""
    src_rows = len(grid)
    src_cols = max(len(r) for r in grid) if grid else 0
    if src_rows == 0 or src_cols == 0:
        return grid
    new_grid = []
    for y in range(target_pixel_rows):
        src_y = int(y * src_rows / target_pixel_rows)
        src_row = grid[src_y]
        new_row = []
        for x in range(target_cols):
            src_x = int(x * src_cols / target_cols)
            new_row.append(src_row[src_x] if src_x < len(src_row) else ".")
        new_grid.append("".join(new_row))
    return new_grid


def get_designs_dir():
    env = os.environ.get("MASCOT_DESIGNS_DIR", "")
    if env:
        return Path(env)
    return Path(__file__).parent


def list_designs():
    designs_dir = get_designs_dir()
    designs = sorted(designs_dir.glob("*.txt"))
    if not designs:
        print(f"No designs found in {designs_dir}")
        return
    for d in designs:
        try:
            first_comment = next(
                (l.strip().lstrip("# ") for l in open(d) if l.startswith("#")), ""
            )
        except Exception:
            first_comment = ""
        print(f"  {d.stem:<20}  {first_comment}")


def main():
    args = sys.argv[1:]
    if not args or "--list" in args:
        list_designs()
        return

    # Named quality presets  (terminal cols × terminal rows)
    QUALITY_PRESETS = {
        "8bit":  (32, 16),
        "16bit": (64, 32),
        "32bit": (96, 48),
        "64bit": (128, 64),
    }

    scale = 1
    target_size = None  # (cols, pixel_rows)

    if "--scale" in args:
        idx = args.index("--scale")
        scale = int(args[idx + 1])
        args = [a for i, a in enumerate(args) if i != idx and i != idx + 1]

    if "--quality" in args:
        idx = args.index("--quality")
        preset = args[idx + 1].lower()
        if preset not in QUALITY_PRESETS:
            sys.exit(f"Unknown quality: {preset!r}. Options: {', '.join(QUALITY_PRESETS)}")
        w, h = QUALITY_PRESETS[preset]
        target_size = (w, h * 2)
        args = [a for i, a in enumerate(args) if i != idx and i != idx + 1]

    if "--size" in args:
        idx = args.index("--size")
        w, h = args[idx + 1].lower().split("x")
        target_size = (int(w), int(h) * 2)   # terminal rows → pixel rows
        args = [a for i, a in enumerate(args) if i != idx and i != idx + 1]

    design_arg = args[0]
    path = Path(design_arg)
    if not path.exists():
        path = get_designs_dir() / f"{design_arg}.txt"
    if not path.exists():
        sys.exit(f"Design not found: {design_arg}")

    palette, grid = load_design(path)
    if scale > 1:
        grid = scale_grid(grid, scale)
    if target_size:
        grid = resize_grid(grid, target_size[0], target_size[1])
    print(render_half_block(grid, palette))


if __name__ == "__main__":
    main()
