# mascot

Terminal pixel art in Unicode half-blocks with 24-bit RGB color.

Design characters in a plain-text grid, render them as vivid pixel art in any true-color terminal. Each pair of pixel rows becomes one terminal row using `▀` / `▄` half-block characters — giving you a 24-bit RGB pixel per half-cell.

```
   ▀▄
    ▀▀▄▄
     ▀▀▀▀▀▀▀▀▀▄▄▄▄▄▄
    ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▄
   ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀
   ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀
    ▀▀        ▀▀ ▀▀
    ▀▀ ▄▄    ▄▀▀▄▀▀
    ▀▀ ▀▀    ▀▀ ▀▀
```
*(full color in a true-color terminal)*

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/dragonlightintl/mascot/main/install.sh | sh
```

Requires Python 3 and a true-color terminal (Hyper, iTerm2, Alacritty, Kitty, WezTerm, modern xterm).

## Usage

```sh
mascot                     # list available designs
mascot unicorn             # render a design
mascot render unicorn      # same thing
mascot unicorn --scale 2   # render at 2× width
mascot edit unicorn        # open design in $EDITOR
mascot new mydesign        # scaffold a blank 24×20 grid
mascot chafa photo.png     # convert an image (needs: brew install chafa)
```

## Design file format

Designs are plain-text `.txt` files in `~/.config/mascot/` (or `$MASCOT_DIR`).

```
# UNICORN — side profile, left-facing, with rainbow mane
# 24 wide × 20 tall pixel grid  (= 10 terminal rows)
PALETTE . 0,0,0,0        # transparent (alpha = 0)
PALETTE W 250,250,255    # white
PALETTE K 15,15,25       # near-black
PALETTE Y 255,215,0      # gold
PALETTE R 225,45,45      # red
PALETTE V 155,55,235     # violet

...Y....................
...YA...................
....YA..................
....WWWWWWWWWWWWWWWWW..
...
```

**Rules:**
- One character per pixel, left to right
- All rows must be the same width
- `PALETTE <key> r,g,b` — opaque color
- `PALETTE <key> r,g,b,0` — transparent (use `.` by convention)
- Comments (`#`) and blank lines are ignored
- 24×20 is the recommended size (renders as 24×10 terminal rows)

## Bundled designs

| Name | Description |
|---|---|
| `unicorn` | Front-facing unicorn head with rainbow horn |
| `unicorn-profile` | Side-profile unicorn with rainbow mane |
| `dragon` | Dragon |
| `shamrock` | Shamrock |

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `MASCOT_DIR` | `~/.config/mascot` | Where designs are stored |
| `MASCOT_RENDERER` | `~/.local/share/mascot/render.py` | Path to renderer (set by installer) |
| `EDITOR` | `nano` | Editor for `mascot edit` |

Override `MASCOT_DIR` to keep designs anywhere:

```sh
export MASCOT_DIR="$HOME/dotfiles/mascots"
```

## Writing your own design

```sh
mascot new mything        # scaffolds a blank 24×20 grid, opens in $EDITOR
mascot render mything     # preview it
```

The grid is 24 columns × 20 rows. Each pair of rows renders as one terminal row, so you get a 24×10 visible canvas. Add `PALETTE` entries for any single-character key, then fill the grid with those keys.

## License

[MIT](LICENSE) — Dragonlight International
