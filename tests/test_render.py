"""
Tests for render_half_block() and design_to_png() — AC-27 through AC-34.
"""

import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent.parent))
import render

RESET = "\x1b[0m"


class TestRenderHalfBlock:
    def test_returns_string(self, goblin_palette, goblin_grid):  # AC-27
        result = render.render_half_block(goblin_grid, goblin_palette)
        assert isinstance(result, str)

    def test_non_empty_for_non_empty_input(self, goblin_palette, goblin_grid):  # AC-28
        result = render.render_half_block(goblin_grid, goblin_palette)
        assert len(result.strip()) > 0

    def test_contains_ansi_escape_codes(self, goblin_palette, goblin_grid):  # AC-29
        """Coloured output must contain ESC[ sequences."""
        result = render.render_half_block(goblin_grid, goblin_palette)
        assert "\x1b[" in result

    def test_row_count_is_half_pixel_rows(self, goblin_palette, goblin_grid):  # AC-30
        """26 pixel rows → 13 terminal rows."""
        result = render.render_half_block(goblin_grid, goblin_palette)
        lines = result.split("\n")
        assert len(lines) == len(goblin_grid) // 2

    def test_all_transparent_produces_spaces(self, minimal_design_file):  # AC-31
        """A design with only '.' renders as spaces (no ANSI codes needed)."""
        palette = {".": (0, 0, 0, 0)}
        grid = ["....", "...."]
        result = render.render_half_block(grid, palette)
        assert "\x1b[" not in result
        assert result.strip() == ""

    def test_odd_row_count_padded(self):  # AC-32
        """A grid with an odd number of pixel rows is padded to even."""
        palette = {"A": (255, 0, 0, 255), ".": (0, 0, 0, 0)}
        grid = ["AAAA"]  # 1 row (odd) → padded to 2
        result = render.render_half_block(grid, palette)
        assert isinstance(result, str)
        assert len(result.split("\n")) == 1  # 1 terminal row from 2 pixel rows

    def test_top_only_pixel_uses_upper_half_block(self):  # AC-33
        """Foreground top + transparent bottom → ▀ character."""
        palette = {"A": (255, 0, 0, 255), ".": (0, 0, 0, 0)}
        grid = ["A", "."]
        result = render.render_half_block(grid, palette)
        assert "▀" in result

    def test_bottom_only_pixel_uses_lower_half_block(self):  # AC-34
        """Transparent top + foreground bottom → ▄ character."""
        palette = {"A": (255, 0, 0, 255), ".": (0, 0, 0, 0)}
        grid = [".", "A"]
        result = render.render_half_block(grid, palette)
        assert "▄" in result


class TestDesignToPng:
    def test_returns_pil_image(self, goblin_design_path):  # AC-35
        img = render.design_to_png(goblin_design_path)
        assert isinstance(img, Image.Image)

    def test_output_dimensions_match_scale(self, goblin_design_path):  # AC-36
        """goblin is 27 cols × 26 pixel rows; scale=10 → 270×260 pixels.
        design_to_png renders at pixel resolution (1 pixel row = 1 output row)."""
        img = render.design_to_png(goblin_design_path, scale=10)
        assert img.width == 27 * 10
        assert img.height == 26 * 10

    def test_transparent_flag_produces_rgba(self, goblin_design_path):  # AC-37
        img = render.design_to_png(goblin_design_path, transparent=True)
        assert img.mode == "RGBA"

    def test_opaque_flag_produces_rgb_or_rgba(self, goblin_design_path):  # AC-38
        """transparent=False still returns a valid image."""
        img = render.design_to_png(goblin_design_path, transparent=False)
        assert img.mode in ("RGB", "RGBA")

    def test_minimal_design_renders(self, minimal_design_file):  # AC-39
        img = render.design_to_png(minimal_design_file, scale=1)
        assert img.width == 4   # "AABB" = 4 cols
        assert img.height == 4  # 4 pixel rows at pixel resolution (not halved)
