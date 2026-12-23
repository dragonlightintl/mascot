<p align="center">
  <img src="assets/mascot.png" width="200" alt="mascot">
</p>

<h1 align="center">mascot</h1>

<p align="center">
  Terminal pixel art in Unicode half-blocks with 24-bit RGB color.<br>
  Design characters in a plain-text grid, render them in any true-color terminal.<br>
  Generate new designs from text prompts via AI, or hand-craft them in your editor.
</p>

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/dragonlightintl/mascot/main/install.sh | sh
```

Requires Python 3 and a true-color terminal (Kitty, Ghostty, iTerm2, Alacritty, WezTerm, modern xterm).

For `mascot preview`: a [Kitty graphics protocol](https://sw.kovidgoyal.net/kitty/graphics-protocol/) compatible terminal (Kitty, Ghostty). In tmux, enable passthrough first:

```sh
# ~/.tmux.conf
set -g allow-passthrough on
```

## Commands

```sh
mascot                                        # list available designs
mascot <name>                                 # render a design (half-block text)
mascot render <name>                          # same thing
mascot render <name> --scale 2                # render at 2× size (both axes)
mascot render <name> --size 48x20             # render at 48 cols × 20 terminal rows
mascot render <name> --quality 16bit          # render at named quality preset

mascot preview <name>                         # Kitty inline image (auto-clears previous)
mascot preview <name> --position top-right    # position: top-right, center, left
mascot clear                                  # clear any stuck Kitty inline image

mascot create "a fire dragon" --out dragon
                                              # AI text prompt → pixel art design
mascot from-image photo.png --quality 16bit --colors 8 --out name
                                              # photo → pixel art design
mascot sprite "a mushroom"                    # 16×16 native pixel art via CheezOne model

mascot edit <name>                            # open design file in $EDITOR
mascot new <name>                             # scaffold a blank 24×20 grid
```

### Quality presets

| Preset | Grid size | Terminal rows |
|--------|-----------|---------------|
| `8bit` | 32×16 | 8 |
| `16bit` | 64×32 | 16 |
| `32bit` | 96×48 | 24 |
| `64bit` | 128×64 | 32 |

### Preview positioning

`mascot preview` displays the design as a Kitty inline image. Use `--position` to control placement:

```sh
mascot preview goblin                         # default: at cursor
mascot preview goblin --position top-right    # float in top-right quadrant
mascot preview goblin --position center       # float at top-center
mascot preview goblin --position left         # at cursor (same as default)
```

## AI image generation

`mascot create` generates a reference image from a text prompt, then converts it to a pixel art design file.

```sh
mascot create "a fire-breathing dragon" --out dragon
```

Options:
- `--quality <preset>` — grid resolution (see presets above; default: 48×40)
- `--colors <N>` — palette size (default: 32)
- `--out <name>` — save to `~/.config/mascot/<name>.txt` and render immediately
- `--dither` — Floyd-Steinberg error diffusion (better for photographs)
- `--outline` — add outline injection (darkest-colour border between regions)

### Tips for best results

- **More colors = more detail.** Use `--colors 24` or `--colors 32` for subjects with gradients or many hues.
- **Higher quality = sharper features.** Use `--quality 64bit` for showcase pieces. The default (`32bit`) is a good balance.
- **Describe color, not style.** The prompt already adds pixel art style directives. Focus your description on the subject and its colors: "a panther chameleon with rainbow iridescent scales shifting from blue to green to orange" beats "a pixel art chameleon."
- **Strong silhouettes win.** Subjects with distinctive shapes (horns, tails, wings, crests) survive quantization better than blobby shapes.

### Provider ladder

Providers are auto-detected from your API key prefix, or set explicitly with `MASCOT_IMAGE_PROVIDER`.

| Priority | Key prefix | Provider | Notes |
|----------|-----------|----------|-------|
| Default (no key) | — | Pollinations.ai | FLUX model, completely free, no signup |
| `hf_...` | `hf_` | HuggingFace | Router API, requires HF PRO for FLUX |
| `fal_...:...` | contains `:` | fal-ai | Direct fal.run, LoRA support, pay-per-use |
| `nvapi-...` | `nvapi-` | NVIDIA NIM | OpenAI-compatible schema |
| `sk-or-...` | `sk-or-` | OpenRouter | OpenAI-compatible schema |
| `sk-...` | `sk-` | OpenAI | dall-e-3 |

Set your key once:

```sh
# In ~/.config/mascot/.env (auto-sourced by mascot)
MASCOT_IMAGE_API_KEY=hf_your_key_here
```

Or export it directly:

```sh
export MASCOT_IMAGE_API_KEY="hf_your_key_here"
```

## Environment variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `MASCOT_DIR` | `~/.config/mascot` | Design storage directory |
| `MASCOT_RENDERER` | `~/.local/share/mascot/render.py` | Path to renderer |
| `MASCOT_IMAGE_API_KEY` | *(none)* | API key for image generation (falls back to `OPENAI_API_KEY`) |
| `MASCOT_IMAGE_PROVIDER` | *(auto-detect)* | Force provider: `openai`, `huggingface`, `fal-ai`, `pollinations` |
| `MASCOT_IMAGE_MODEL` | *(provider default)* | Override model name |
| `MASCOT_IMAGE_SEED` | `42` | Seed for Pollinations (deterministic output) |
| `MASCOT_IMAGE_API_BASE` | `https://api.openai.com/v1` | Override API base URL (OpenAI-compatible providers) |
| `EDITOR` | `nano` | Editor for `mascot edit` |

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
- `PALETTE <key> r,g,b` — opaque color (alpha defaults to 255)
- `PALETTE <key> r,g,b,0` — transparent (use `.` by convention)
- Comments (`#`) and blank lines are ignored
- First comment line is shown as the description in `mascot list`

## Bundled designs

| Name | Description |
|------|-------------|
| `chameleon` | Panther chameleon — rainbow iridescent scales, spiral tail |
| `clover` | Four-leaf clover — heart-shaped leaves, green stem |
| `clover-v2` | Four-leaf clover v2 — redesigned from photo reference |
| `clover-photo` | Four-leaf clover — generated from image (64×64) |
| `clover-photo-sm` | Four-leaf clover — generated from image (32×32) |
| `dragon` | Dragon head profile facing right, spiky crest |
| `goblin` | AFK Goblin v17 — olive-green goblin with leather hat |
| `shamrock` | Shamrock — three-leaf clover with stem |
| `shamrock-v2` | Shamrock — trifoliate clover, heart-shaped leaves |
| `unicorn` | Unicorn — front-facing head with rainbow horn |
| `unicorn-profile` | Unicorn — side profile, rainbow mane and horn |

## Writing your own design

```sh
mascot new mything        # scaffolds a blank 24×20 grid, opens in $EDITOR
mascot render mything     # preview it
mascot edit mything       # edit it again
```

The grid is 24 columns × 20 rows. Each pair of rows renders as one terminal row, so you get a 24×10 visible canvas. Add `PALETTE` entries for any single-character key, then fill the grid.

## Acknowledgements

This project was designed and built entirely inside [Agent AFK](https://github.com/griffinwork40/agent-afk) — an agentic coding assistant that runs in your terminal. Every design, pipeline tweak, and test was authored in a live AFK session. Thanks to Griffin for building it. 🐉

## License

[MIT](LICENSE) — Dragonlight International
