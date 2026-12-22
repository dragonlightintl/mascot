"""
Tests for load_design() — AC-01 through AC-10.

STRUCTURAL FLAGS (python-coding.md violations in render.py):
  - render.py is 699 lines (limit: 300). Suggested split:
      loader.py     — load_design, parse_palette_line
      renderer.py   — render_half_block, design_to_png, display_kitty
      pipeline.py   — image_to_design, add_outline_to_grid, create_from_prompt
      cli.py        — main, list_designs, get_designs_dir
  - image_to_design() ~115 lines (limit: 40). Extract: _build_bg_mask,
      _derive_palette, _build_grid, _apply_outline
  - create_from_prompt() ~180 lines (limit: 40). Extract: _build_prompt,
      _hf_generate, _openai_generate
"""

import sys
from pathlib import Path

import pytest
from hypothesis import given, settings, HealthCheck
import hypothesis.strategies as st

sys.path.insert(0, str(Path(__file__).parent.parent))
import render


class TestPaletteLineParsing:
    def test_rgb_defaults_alpha_to_255(self, tmp_path):  # AC-01
        f = tmp_path / "d.txt"
        f.write_text("PALETTE A 255,0,128\nAA\n")
        palette, _ = render.load_design(f)
        assert palette["A"] == (255, 0, 128, 255)

    def test_explicit_alpha_preserved(self, tmp_path):  # AC-02
        f = tmp_path / "d.txt"
        f.write_text("PALETTE . 0,0,0,0\n..\n")
        palette, _ = render.load_design(f)
        assert palette["."] == (0, 0, 0, 0)

    def test_multiple_entries_all_collected(self, tmp_path):  # AC-03
        f = tmp_path / "d.txt"
        f.write_text("PALETTE A 1,2,3\nPALETTE B 4,5,6\nAB\n")
        palette, _ = render.load_design(f)
        assert len(palette) == 2
        assert palette["B"] == (4, 5, 6, 255)


class TestGridParsing:
    def test_comment_lines_excluded_from_grid(self, tmp_path):  # AC-04
        f = tmp_path / "d.txt"
        f.write_text("# header comment\nPALETTE A 1,2,3\nAA\n")
        _, grid = render.load_design(f)
        assert grid == ["AA"]

    def test_blank_lines_excluded_from_grid(self, tmp_path):  # AC-05
        f = tmp_path / "d.txt"
        f.write_text("PALETTE A 1,2,3\n\nAA\n\nBB\n")
        _, grid = render.load_design(f)
        assert grid == ["AA", "BB"]

    def test_grid_rows_in_order(self, tmp_path):  # AC-06
        f = tmp_path / "d.txt"
        f.write_text("PALETTE A 1,2,3\nPALETTE B 4,5,6\nAB\nBA\nAA\n")
        _, grid = render.load_design(f)
        assert grid == ["AB", "BA", "AA"]


class TestGoblinCanonicalFixture:
    def test_goblin_loads_without_error(self, goblin_design_path):  # AC-07
        palette, grid = render.load_design(goblin_design_path)
        assert palette
        assert grid

    def test_goblin_has_ten_palette_entries(self, goblin_design_path):  # AC-08
        palette, _ = render.load_design(goblin_design_path)
        assert len(palette) == 10

    def test_goblin_has_26_pixel_rows(self, goblin_design_path):  # AC-09
        _, grid = render.load_design(goblin_design_path)
        assert len(grid) == 26

    def test_goblin_grid_is_27_cols_wide(self, goblin_design_path):  # AC-10
        _, grid = render.load_design(goblin_design_path)
        assert all(len(row) == 27 for row in grid)

    def test_goblin_transparent_has_zero_alpha(self, goblin_design_path):  # AC-11
        palette, _ = render.load_design(goblin_design_path)
        assert palette["."][3] == 0

    def test_goblin_solid_colours_have_full_alpha(self, goblin_design_path):  # AC-12
        palette, _ = render.load_design(goblin_design_path)
        solid = {k: v for k, v in palette.items() if k != "."}
        assert all(v[3] == 255 for v in solid.values())


@given(st.text())
@settings(max_examples=200,
          suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_load_design_never_raises_unhandled(tmp_path, content):  # AC-13
    """Parser must not raise anything outside ValueError/IndexError/KeyError."""
    f = tmp_path / "arbitrary.txt"
    f.write_text(content)
    try:
        render.load_design(f)
    except (ValueError, IndexError, KeyError):
        pass  # malformed input → expected structured errors only
