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


def create_from_prompt(description, target_cols, target_pixel_rows, n_colors=8, bg_threshold=220, dither=False, outline=True):
    """Generate a pixel-art-optimized reference image, then convert to design.

    Provider auto-detected from key prefix or set explicitly:
      MASCOT_IMAGE_API_KEY   API key (falls back to OPENAI_API_KEY)
      MASCOT_IMAGE_API_BASE  Override base URL
      MASCOT_IMAGE_MODEL     Override model
      MASCOT_IMAGE_PROVIDER  Force provider: openai | huggingface | fal-ai | pollinations

    Zero-spend default (no key required):
      (no key)   → Pollinations.ai  FLUX, completely free, no signup

    Auto-detection from key prefix:
      fal_...:.. → fal-ai     direct fal.run (LoRA support, pay-per-use)
      hf_...     → HuggingFace router (requires HF PRO for FLUX)
      nvapi-...  → NVIDIA NIM (OpenAI-compatible)
      sk-...     → OpenAI    dall-e-3
      sk-or-...  → OpenRouter

    HuggingFace uses a different API (raw binary response, inputs field).
    All others use the OpenAI /v1/images/generations schema.
    """
    import urllib.request
    import urllib.error
    import json
    import tempfile
    import base64
    import os as _os

    api_key = (_os.environ.get("MASCOT_IMAGE_API_KEY")
               or _os.environ.get("OPENAI_API_KEY", ""))

    # Detect provider from key prefix unless overridden.
    # No key → pollinations (zero-spend, no signup required).
    explicit_provider = _os.environ.get("MASCOT_IMAGE_PROVIDER", "").lower()
    if explicit_provider:
        provider = explicit_provider
    elif not api_key:
        provider = "pollinations"  # zero-spend default
    elif api_key.startswith("hf_"):
        provider = "huggingface"
    elif api_key.startswith("nvapi-"):
        provider = "openai"   # NVIDIA uses OpenAI-compatible schema
    elif api_key.startswith("sk-or-"):
        provider = "openai"   # OpenRouter uses OpenAI-compatible schema
    elif ":" in api_key:
        provider = "fal-ai"   # fal.ai key format: contains colon (uuid:hex or fal_sk_...:hex)
    else:
        provider = "openai"

    # Pixel-art-optimized prompt — composition first, then style
    # 'single … left side profile' prevents symmetric/multi-subject compositions
    # 'isolated on plain white background' ensures clean bg removal
    full_prompt = (
        f"single {description}, left side profile view, "
        "isolated on plain white background, one subject only, "
        "no background detail, strong clear silhouette, "
        "flat colors, solid color fills, bold black outlines, "
        "simple pixel art sprite style, no gradients, no shadows, "
        "no texture, 2D, vibrant colors"
    )

    print(f"Generating reference: {description!r} [{provider}] …", file=sys.stderr)

    if provider == "pollinations":   # zero-spend: no key required
        import subprocess as _sp
        import urllib.parse as _up

        poll_model = _os.environ.get("MASCOT_IMAGE_MODEL", "flux")
        poll_seed  = _os.environ.get("MASCOT_IMAGE_SEED",  "42")
        encoded    = _up.quote(full_prompt)
        req_url    = (
            f"https://image.pollinations.ai/prompt/{encoded}"
            f"?width=1024&height=1024&nologo=true"
            f"&model={poll_model}&seed={poll_seed}"
        )
        # Log a truncated URL (prompt can be long)
        print(f"  \u2192 {req_url[:72]}\u2026", file=sys.stderr)
        result = _sp.run(
            ["curl", "-sL", req_url, "--max-time", "120"],
            capture_output=True,
        )
        if result.returncode != 0:
            sys.exit(f"curl error: {result.stderr.decode()}")
        img_bytes = result.stdout
        # Validate it's an image (Pollinations returns JPEG or PNG)
        if img_bytes[:4] not in (b'\x89PNG', b'GIF8', b'RIFF') and img_bytes[:3] != b'\xff\xd8\xff':
            try:
                err = json.loads(img_bytes)
                sys.exit(f"Pollinations error: {err}")
            except Exception:
                sys.exit(
                    f"Pollinations: unexpected response "
                    f"({len(img_bytes)} bytes): {img_bytes[:80]!r}"
                )

    elif provider == "huggingface":
        import subprocess as _sp
        import base64 as _b64

        model = _os.environ.get("MASCOT_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell")
        hf_provider = _os.environ.get("MASCOT_IMAGE_HF_PROVIDER", "fal-ai")

        # Hardcoded URL table for known models.
        # get_provider_helper.prepare_request() calls HfApi().model_info() which
        # hits the Python 3.14 TLS EOF bug — bypass it entirely for known models.
        # URL structure: https://router.huggingface.co/{provider}/models/{model_id}
        # Base models: route via /models/{hf_model_id} — HF inference format {"inputs": "..."}
        # LoRA adapters: route via /{provider_id} directly — provider-native format
        #   {"prompt": "...", "loras": [{"path": "...", "scale": 1.0}]}
        #   The /models/ path returns "Model not supported by provider" for adapters.
        _KNOWN = {
            "black-forest-labs/FLUX.1-schnell": {"trigger": ""},
            "black-forest-labs/FLUX.1-dev":     {"trigger": ""},
            "UmeAiRT/FLUX.1-dev-LoRA-Modern_Pixel_art": {
                "trigger":     "umempart",
                "provider_id": "fal-ai/flux-lora",   # inferenceProviderMapping.providerId
                "lora_path":   "UmeAiRT/FLUX.1-dev-LoRA-Modern_Pixel_art",
            },
            "CheezOne/pixel-art-sprite-generator-16x16": {
                "trigger": "",
                "provider_override": "hf-inference",
            },
        }

        known = _KNOWN.get(model)
        if known:
            p = known.get("provider_override", hf_provider)
            trigger = known["trigger"]
            prompt_sent = f"{trigger}, {full_prompt}" if trigger else full_prompt
            if "provider_id" in known:
                # LoRA adapter: use provider endpoint + native body format
                req_url = f"https://router.huggingface.co/{p}/{known['provider_id']}"
                body: dict = {"prompt": prompt_sent}
                if "lora_path" in known:
                    body["loras"] = [{"path": known["lora_path"], "scale": 1.0}]
                req_body = json.dumps(body)
            else:
                # Base model: standard HF inference API format
                req_url = f"https://router.huggingface.co/{p}/models/{model}"
                req_body = json.dumps({"inputs": prompt_sent})
        else:
            # Unknown model: fall back to get_provider_helper (may hit TLS bug)
            try:
                from huggingface_hub.inference._providers import get_provider_helper
            except ImportError:
                sys.exit("huggingface_hub required: pip install huggingface_hub")
            helper = get_provider_helper(hf_provider, task="text-to-image", model=model)
            req_params = helper.prepare_request(
                inputs=full_prompt, parameters={},
                headers={"Authorization": f"Bearer {api_key}"},
                model=model, api_key=api_key,
            )
            req_url = req_params.url
            req_body = json.dumps(req_params.json)
            prompt_sent = full_prompt

        def _curl_post(url, auth_header, body_json):
            result = _sp.run(
                ["curl", "-s", "-X", "POST", url,
                 "-H", f"Authorization: {auth_header}",
                 "-H", "Content-Type: application/json",
                 "-d", body_json,
                 "--max-time", "120"],
                capture_output=True,
            )
            if result.returncode != 0:
                sys.exit(f"curl error (exit {result.returncode}): {result.stderr.decode()}")
            return result.stdout

        print(f"  → {req_url}", file=sys.stderr)
        raw = _curl_post(req_url, f"Bearer {api_key}", req_body)

        # Response is either raw binary or JSON with a URL/b64 field
        if raw[:4] in (b'\x89PNG', b'GIF8', b'RIFF') or raw[:3] == b'\xff\xd8\xff':
            img_bytes = raw
        else:
            try:
                resp_json = json.loads(raw)
            except Exception:
                sys.exit(f"HuggingFace: unexpected response (not image, not JSON): {raw[:120]!r}")
            # fal-ai: {"images": [{"url": "...", ...}]}
            if "images" in resp_json and resp_json["images"]:
                img_url = resp_json["images"][0].get("url") or resp_json["images"][0].get("b64_json")
                if img_url and img_url.startswith("http"):
                    dl = _sp.run(["curl", "-sL", img_url, "--max-time", "60"], capture_output=True)
                    img_bytes = dl.stdout
                elif img_url:
                    img_bytes = _b64.b64decode(img_url)
                else:
                    sys.exit(f"HuggingFace: no url or b64_json in images[0]: {resp_json['images'][0]}")
            # OpenAI-style: {"data": [{"url": "...", "b64_json": "..."}]}
            elif "data" in resp_json and resp_json["data"]:
                item = resp_json["data"][0]
                if "b64_json" in item:
                    img_bytes = _b64.b64decode(item["b64_json"])
                elif "url" in item:
                    dl = _sp.run(["curl", "-sL", item["url"], "--max-time", "60"], capture_output=True)
                    img_bytes = dl.stdout
                else:
                    sys.exit(f"HuggingFace: no url or b64_json in data[0]: {item}")
            elif "error" in resp_json:
                sys.exit(f"HuggingFace API error ({hf_provider}): {resp_json['error']}")
            else:
                sys.exit(f"HuggingFace: unrecognised response keys: {list(resp_json.keys())}")

    elif provider == "fal-ai":   # Direct fal.ai API (not via HF router)
        import subprocess as _sp
        import base64 as _b64

        model = _os.environ.get("MASCOT_IMAGE_MODEL", "UmeAiRT/FLUX.1-dev-LoRA-Modern_Pixel_art")

        _FAL_ENDPOINTS = {
            "UmeAiRT/FLUX.1-dev-LoRA-Modern_Pixel_art": {
                "endpoint": "fal-ai/flux-lora",
                "trigger":   "umempart",
                "lora_path": "UmeAiRT/FLUX.1-dev-LoRA-Modern_Pixel_art",
            },
            "black-forest-labs/FLUX.1-dev": {
                "endpoint": "fal-ai/flux/dev",
                "trigger":   "",
            },
            "black-forest-labs/FLUX.1-schnell": {
                "endpoint": "fal-ai/flux/schnell",
                "trigger":   "",
            },
        }
        ep           = _FAL_ENDPOINTS.get(model, {"endpoint": "fal-ai/flux/schnell", "trigger": ""})
        trigger      = ep.get("trigger", "")
        prompt_sent  = f"{trigger}, {full_prompt}" if trigger else full_prompt
        req_url      = f"https://fal.run/{ep['endpoint']}"
        body_dict    = {"prompt": prompt_sent}
        if "lora_path" in ep:
            body_dict["loras"] = [{"path": ep["lora_path"], "scale": 1.0}]
        req_body = json.dumps(body_dict)

        def _fal_post(url, body_json):
            result = _sp.run(
                ["curl", "-s", "-X", "POST", url,
                 "-H", f"Authorization: Key {api_key}",
                 "-H", "Content-Type: application/json",
                 "-d", body_json,
                 "--max-time", "120"],
                capture_output=True,
            )
            if result.returncode != 0:
                sys.exit(f"curl error (exit {result.returncode}): {result.stderr.decode()}")
            return result.stdout

        print(f"  → {req_url}", file=sys.stderr)
        raw = _fal_post(req_url, req_body)

        if raw[:4] in (b'\x89PNG', b'GIF8', b'RIFF') or raw[:3] == b'\xff\xd8\xff':
            img_bytes = raw
        else:
            try:
                resp_json = json.loads(raw)
            except Exception:
                sys.exit(f"fal-ai: unexpected response: {raw[:200]!r}")
            if "images" in resp_json and resp_json["images"]:
                img_url = resp_json["images"][0].get("url", "")
                if img_url.startswith("http"):
                    dl = _sp.run(["curl", "-sL", img_url, "--max-time", "60"], capture_output=True)
                    img_bytes = dl.stdout
                else:
                    sys.exit(f"fal-ai: no image URL in response: {resp_json['images'][0]}")
            elif "error" in resp_json:
                sys.exit(f"fal-ai error: {resp_json['error']}")
            elif "detail" in resp_json:
                sys.exit(f"fal-ai: {resp_json['detail']}")
            else:
                sys.exit(f"fal-ai: unrecognised response keys: {list(resp_json.keys())}")

    else:   # OpenAI-compatible: OpenAI, OpenRouter, NVIDIA, Together, etc.
        api_base = (_os.environ.get("MASCOT_IMAGE_API_BASE", "https://api.openai.com/v1")
                    .rstrip("/"))
        model = _os.environ.get("MASCOT_IMAGE_MODEL", "dall-e-3")
        endpoint = f"{api_base}/images/generations"
        payload = json.dumps({
            "model": model,
            "prompt": full_prompt,
            "n": 1,
            "size": "1024x1024",
            "response_format": "b64_json",
        }).encode()
        req = urllib.request.Request(
            endpoint,
            data=payload,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                result = json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            sys.exit(f"Image API error {e.code} from {api_base}: {body}")
        except urllib.error.URLError as e:
            sys.exit(f"Connection error ({api_base}): {e.reason}")

        item = result["data"][0]
        if "b64_json" in item:
            img_bytes = base64.b64decode(item["b64_json"])
        elif "url" in item:
            with urllib.request.urlopen(item["url"], timeout=30) as r:
                img_bytes = r.read()
        else:
            sys.exit(f"Unrecognised image response format: {list(item.keys())}")

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp.write(img_bytes)
        tmp_path = tmp.name

    print(f"Converting to {target_cols}×{target_pixel_rows} pixel grid …", file=sys.stderr)
    image_to_design(tmp_path, target_cols, target_pixel_rows, n_colors, bg_threshold, dither, name=description, outline=outline)
    _os.unlink(tmp_path)


def add_outline_to_grid(grid_rows, palette_map, bg_char='.'):
    """Post-quantization outline injection.

    For each foreground pixel bordering a differently-coloured foreground
    pixel, replace it with the darkest colour in the current palette.
    Approximates the hand-drawn near-black outline that makes the AFK goblin
    readable at small sizes. No extra palette entry is added — the existing
    darkest colour is promoted to the outline role. Skip with --no-outline.
    """
    if not grid_rows or not palette_map:
        return grid_rows

    def luminance(r, g, b):
        return 0.299 * r + 0.587 * g + 0.114 * b

    outline_letter = min(palette_map, key=lambda l: luminance(*palette_map[l][:3]))
    rows = len(grid_rows)
    cols = max(len(r) for r in grid_rows) if grid_rows else 0
    grid = [[c for c in row] + [bg_char] * (cols - len(row)) for row in grid_rows]
    new_grid = [row[:] for row in grid]

    for y in range(rows):
        for x in range(cols):
            c = grid[y][x]
            if c == bg_char:
                continue
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = y + dy, x + dx
                if 0 <= ny < rows and 0 <= nx < cols:
                    nc = grid[ny][nx]
                    if nc != bg_char and nc != c:
                        new_grid[y][x] = outline_letter
                        break

    return [''.join(row) for row in new_grid]


def image_to_design(image_path, target_cols, target_pixel_rows, n_colors=8, bg_threshold=200, dither=False, name=None, outline=True):
    """Convert any image to mascot design format via PIL color quantization.

    Steps:
      1. Resize to target_cols × target_pixel_rows
           Downscale → MedianFilter pre-smooth + LANCZOS (edge-preserving)
           Upscale   → NEAREST (preserves pixel-art hard edges; e.g. CheezOne 16×16)
      2. Near-white / low-alpha pixels → transparent '.'
      3. Quantize remaining pixels into n_colors palette entries (median-cut)
      4a. (default)  Nearest-neighbor per pixel to closest palette entry
      4b. (--dither) Floyd-Steinberg error diffusion across the grid
      5. (default)  Outline injection: border pixels → darkest palette colour
           Skip with --no-outline
      6. Print design file to stdout
    """
    try:
        from PIL import Image, ImageFilter
        import math
    except ImportError:
        sys.exit("Pillow required for --from-image: pip install pillow")

    img = Image.open(image_path).convert("RGBA")
    downscaling = (target_cols < img.width or target_pixel_rows < img.height)
    if downscaling:
        # MedianFilter groups similar-colour regions so the quantizer sees
        # clean flat fills rather than gradient noise.
        img = img.convert("RGB").filter(ImageFilter.MedianFilter(size=3)).convert("RGBA")
        img = img.resize((target_cols, target_pixel_rows), Image.LANCZOS)
    else:
        # Upscaling pixel-art (e.g. CheezOne 16×16): NEAREST preserves hard edges.
        img = img.resize((target_cols, target_pixel_rows), Image.NEAREST)
    raw = img.tobytes()
    rgba = [(raw[i], raw[i+1], raw[i+2], raw[i+3]) for i in range(0, len(raw), 4)]

    def is_bg(r, g, b, a):
        return a < 64 or (r > bg_threshold and g > bg_threshold and b > bg_threshold)

    bg_mask = [is_bg(*p) for p in rgba]
    fg_pixels = [(r, g, b) for (r, g, b, a), bg in zip(rgba, bg_mask) if not bg]

    if not fg_pixels:
        sys.exit("No foreground pixels found — try lowering --bg-threshold (default 200)")

    # Derive palette from foreground pixels only (keeps bg white from dominating)
    side = max(1, math.ceil(math.sqrt(len(fg_pixels))))
    padded = fg_pixels + [fg_pixels[-1]] * (side * side - len(fg_pixels))
    fg_img = Image.new("RGB", (side, side))
    fg_img.putdata(padded)
    q_palette = fg_img.quantize(colors=n_colors, dither=Image.Dither.NONE)
    pal_flat = q_palette.getpalette() or []
    # Clamp to actual palette size — Pillow may return fewer entries than
    # n_colors when the image has fewer distinct colours (e.g. solid fill).
    n_colors = max(1, min(n_colors, len(pal_flat) // 3))
    palette_colors = [(pal_flat[i * 3], pal_flat[i * 3 + 1], pal_flat[i * 3 + 2])
                      for i in range(n_colors)]

    # Assign letters (skip I and O — too similar to 1 and 0)
    # 48-char alphabet: uppercase + lowercase, skipping I/O/i/o (too similar to 1/0)
    _alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjklmnpqrstuvwxyz"
    if n_colors > len(_alphabet):
        print(f"Warning: --colors {n_colors} exceeds max {len(_alphabet)}; clamping", file=sys.stderr)
        n_colors = len(_alphabet)
    letters = list(_alphabet[:n_colors])
    palette_map = dict(zip(letters, palette_colors))

    # Build grid
    grid_rows = []
    if dither:
        # Floyd-Steinberg: apply derived palette to the full spatial image with
        # error diffusion — adjacent pixels compensate for quantization error,
        # simulating gradients even with a small palette.
        full_rgb = img.convert("RGB")
        q_full = full_rgb.quantize(palette=q_palette, dither=Image.Dither.FLOYDSTEINBERG)
        q_data = list(q_full.tobytes())   # palette indices, one byte per pixel (P mode)
        for y in range(target_pixel_rows):
            row = []
            for x in range(target_cols):
                idx = y * target_cols + x
                if bg_mask[idx]:
                    row.append(".")
                else:
                    palette_idx = q_data[idx] % n_colors  # clamp; PIL pads to 256
                    row.append(letters[palette_idx])
            grid_rows.append("".join(row))
    else:
        # Nearest-neighbor: each pixel independently to its closest palette entry
        def nearest(r, g, b):
            return min(palette_map, key=lambda l: (
                (r - palette_map[l][0]) ** 2 +
                (g - palette_map[l][1]) ** 2 +
                (b - palette_map[l][2]) ** 2
            ))
        for y in range(target_pixel_rows):
            row = []
            for x in range(target_cols):
                idx = y * target_cols + x
                if bg_mask[idx]:
                    row.append(".")
                else:
                    r, g, b, _ = rgba[idx]
                    row.append(nearest(r, g, b))
            grid_rows.append("".join(row))

    if outline:
        grid_rows = add_outline_to_grid(grid_rows, palette_map)

    label = name if name else Path(image_path).stem
    print(f"# {label} — generated from image at {target_cols}x{target_pixel_rows} pixels (={target_pixel_rows // 2} terminal rows)")
    if not name:
        print(f"# Source: {image_path}")
    print("PALETTE . 0,0,0,0")
    for letter, (r, g, b) in palette_map.items():
        print(f"PALETTE {letter} {r},{g},{b}")
    print()
    for row in grid_rows:
        print(row)


def design_to_png(design_path, scale=10, transparent=False):
    """Convert a .txt design file to a PIL RGBA Image.

    transparent=False  checkerboard bg (good for file export / preview PNGs)
    transparent=True   fully transparent bg (good for Kitty inline display;
                       the terminal background shows through naturally)
    """
    from PIL import Image
    palette = {}
    rows = []
    with open(design_path) as f:
        for line in f:
            line = line.rstrip('\n')
            if line.startswith('PALETTE'):
                parts = line.split(None, 2)
                if len(parts) < 3:
                    continue
                letter = parts[1]
                nums = [int(x) for x in parts[2].split(',')]
                palette[letter] = tuple(nums) if len(nums) == 4 else tuple(nums) + (255,)
            elif line and not line.startswith('#'):
                rows.append(line)
    if not rows:
        return None
    width = max(len(r) for r in rows)
    height = len(rows)
    img = Image.new('RGBA', (width * scale, height * scale), (0, 0, 0, 0))
    if not transparent:
        # Checkerboard background to show transparency
        for py in range(height * scale):
            for px in range(width * scale):
                light = ((px // scale + py // scale) % 2 == 0)
                img.putpixel((px, py), (220, 220, 220, 255) if light else (180, 180, 180, 255))
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            color = palette.get(ch)
            if color is None:
                continue
            r, g, b, a = color
            if a == 0:
                continue
            for dy in range(scale):
                for dx in range(scale):
                    img.putpixel((x * scale + dx, y * scale + dy), (r, g, b, 255))
    return img


def clear_kitty_images():
    """Send Kitty protocol 'delete all images' (a=d) to clear any stuck preview.
    Wraps in Tmux DCS passthrough when $TMUX is set.
    """
    if os.environ.get("TMUX"):
        # DCS passthrough: every ESC in the inner payload must be doubled.
        # Inner: \x1b_Ga=d\x1b\  → doubled ESCs → \x1b\x1b_Ga=d\x1b\x1b\
        sys.stdout.buffer.write(b'\x1bPtmux;\x1b\x1b_Ga=d\x1b\x1b\\\x1b\\')
    else:
        sys.stdout.buffer.write(b'\x1b_Ga=d\x1b\\')
    sys.stdout.buffer.flush()


def display_kitty(img_or_path, position=None):
    """Display an image inline using the Kitty graphics protocol.

    Handles tmux DCS passthrough automatically ($TMUX detection).
    Writes to stdout — works when mascot is run directly in a real terminal.
    Does NOT work from AFK's bash tool (subprocess has no controlling TTY).

    img_or_path: PIL Image, or path string/Path to a PNG file.
    position:    None / 'left'      render at current cursor (default)
                 'right'/'top-right' float in top-right quadrant (row 1, right half)
                 'center'           float at top-center
    """
    import base64 as _b64
    import io as _io

    import shutil as _sh
    clear_kitty_images()   # clear any previously-stuck image before rendering

    # Cursor positioning: save cursor, jump to target, restore after render.
    _restore_cursor = False
    if position and position not in ('left', 'cursor'):
        cols, _ = _sh.get_terminal_size((80, 24))
        if position in ('right', 'top-right'):
            col = max(1, cols // 2 + 1)
        elif position == 'center':
            col = max(1, cols // 4)
        else:
            col = 1
        sys.stdout.write(f'\x1b7\x1b[1;{col}H')   # DEC save + move to row 1
        sys.stdout.flush()
        _restore_cursor = True

    if hasattr(img_or_path, 'save'):
        buf = _io.BytesIO()
        img_or_path.save(buf, format='PNG')
        raw = buf.getvalue()
    else:
        raw = open(img_or_path, 'rb').read()

    b64 = _b64.b64encode(raw).decode()
    in_tmux = bool(os.environ.get('TMUX'))

    def make_seq(params, data=''):
        seq = '\x1b_G' + params + (';' + data if data else '') + '\x1b\\'
        if in_tmux:
            inner = seq.replace('\x1b', '\x1b\x1b')
            seq = '\x1bPtmux;' + inner + '\x1b\\'
        return seq.encode()

    chunks = [b64[i:i + 4096] for i in range(0, len(b64), 4096)]
    for i, chunk in enumerate(chunks):
        more = 1 if i < len(chunks) - 1 else 0
        params = ('a=T,f=100,q=2,m=' + str(more)) if i == 0 else ('q=2,m=' + str(more))
        sys.stdout.buffer.write(make_seq(params, chunk))
        sys.stdout.buffer.flush()
    if _restore_cursor:
        sys.stdout.write('\x1b8')   # DEC restore cursor
        sys.stdout.flush()
    else:
        # Advance cursor past image (Kitty protocol doesn't move cursor)
        img_rows = 1
        try:
            import struct as _st, fcntl as _fc, termios as _tm
            ws = _st.unpack('HHHH', _fc.ioctl(
                sys.stdout.fileno(), _tm.TIOCGWINSZ, b'\x00' * 8))
            if ws[3] > 0 and ws[0] > 0:
                cell_h = ws[3] / ws[0]
                if hasattr(img_or_path, 'size'):
                    img_h = img_or_path.size[1]
                else:
                    from PIL import Image as _PILImg
                    with _PILImg.open(img_or_path) as _ti:
                        img_h = _ti.size[1]
                img_rows = int(img_h / cell_h) + 1
        except Exception:
            pass
        sys.stdout.write('\n' * img_rows)
        sys.stdout.flush()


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

    # Named quality presets (terminal cols × terminal rows)
    QUALITY_PRESETS = {
        "8bit":  (32, 16),
        "16bit": (64, 32),
        "32bit": (96, 48),
        "64bit": (128, 64),
    }

    def pop_flag(flag):
        if flag in args:
            i = args.index(flag)
            val = args[i + 1]
            args[:] = [a for j, a in enumerate(args) if j != i and j != i + 1]
            return val
        return None

    scale = int(pop_flag("--scale") or 1)
    n_colors = int(pop_flag("--colors") or 8)
    bg_threshold = int(pop_flag("--bg-threshold") or 200)
    dither = "--dither" in args
    if dither:
        args.remove("--dither")
    no_outline = "--no-outline" in args
    if no_outline:
        args.remove("--no-outline")
    target_size = None

    quality = pop_flag("--quality")
    if quality:
        if quality.lower() not in QUALITY_PRESETS:
            sys.exit(f"Unknown quality: {quality!r}. Options: {', '.join(QUALITY_PRESETS)}")
        w, h = QUALITY_PRESETS[quality.lower()]
        target_size = (w, h * 2)

    size = pop_flag("--size")
    if size:
        w, h = size.lower().split("x")
        target_size = (int(w), int(h) * 2)

    if args and args[0] == "--clear-kitty":
        clear_kitty_images()
        return

    # Mode: text prompt → AI reference image → design
    description = pop_flag("--create")
    if description:
        if not target_size:
            target_size = (48, 40)
        create_from_prompt(description, target_size[0], target_size[1], n_colors, bg_threshold, dither, outline=not no_outline)
        return

    # Mode: image → design
    image_path = pop_flag("--from-image")
    if image_path:
        if not target_size:
            target_size = (48, 40)   # default: 48 cols × 20 terminal rows
        image_to_design(image_path, target_size[0], target_size[1], n_colors, bg_threshold, dither, outline=not no_outline)
        return

    # Mode: export design to PNG file (used by mascot preview via chafa)
    export_png_path = pop_flag("--export-png")
    if export_png_path:
        design_arg = args[0] if args else sys.exit("Usage: render.py <name> --export-png <path>")
        path = Path(design_arg)
        if not path.exists():
            path = get_designs_dir() / f"{design_arg}.txt"
        if not path.exists():
            sys.exit(f"Design not found: {design_arg}")
        img = design_to_png(path, scale=12, transparent=False)
        if img is None:
            sys.exit("No pixel grid found in design file")
        img.save(export_png_path, format="PNG")
        return

    position = pop_flag("--position")
    preview = "--preview" in args
    if preview:
        args.remove("--preview")

    # Mode: render design (or preview it as a Kitty inline image)
    design_arg = args[0]
    path = Path(design_arg)
    if not path.exists():
        path = get_designs_dir() / f"{design_arg}.txt"
    if not path.exists():
        sys.exit(f"Design not found: {design_arg}")

    if preview:
        img = design_to_png(path, scale=10, transparent=True)
        if img is None:
            sys.exit("No pixel grid found in design file")
        display_kitty(img, position=position)
        return

    palette, grid = load_design(path)
    if scale > 1:
        grid = scale_grid(grid, scale)
    if target_size:
        grid = resize_grid(grid, target_size[0], target_size[1])
    print(render_half_block(grid, palette))


if __name__ == "__main__":
    main()
