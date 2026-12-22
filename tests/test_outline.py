"""
Tests for add_outline_to_grid() — AC-14 through AC-23.

BUG DOCUMENTED HERE (caught in AC-21):
  add_outline_to_grid() calls luminance(*palette_map[l]) expecting a 3-tuple
  (r,g,b). load_design() returns 4-tuples (r,g,b,a). Calling with a
  load_design palette raises TypeError: luminance() takes 3 positional
  arguments but 4 were given.
  Fix: slice to [:3] inside add_outline_to_grid's luminance lambda.
"""

import sys
from pathlib import Path

import pytest
from hypothesis import given, settings
import hypothesis.strategies as st

sys.path.insert(0, str(Path(__file__).parent.parent))
import render


# --- helpers ------------------------------------------------------------------

def _palette_3(entries):
    """Build a 3-tuple palette as image_to_design produces."""
    return {k: v for k, v in entries.items()}


def _palette_4(entries):
    """Build a 4-tuple palette as load_design produces."""
    return {k: (*v, 255) for k, v in entries.items()}


# --- unit tests ---------------------------------------------------------------

class TestEdgeCases:
    def test_empty_grid_returns_empty(self):  # AC-14
        result = render.add_outline_to_grid([], {"A": (255, 0, 0)})
        assert result == []

    def test_single_row_single_colour_unchanged(self):  # AC-15
        """No borders exist in a uniform grid — nothing should be recoloured."""
        grid = ["AAAA"]
        palette = {"A": (255, 0, 0), ".": (0, 0, 0)}
        result = render.add_outline_to_grid(grid, palette)
        assert result == ["AAAA"]

    def test_all_transparent_unchanged(self):  # AC-16
        grid = ["...."]
        palette = {"A": (255, 0, 0), ".": (0, 0, 0)}
        result = render.add_outline_to_grid(grid, palette)
        assert result == ["...."]

    def test_bg_char_pixels_never_replaced(self):  # AC-17
        """Background '.' pixels on the border of a foreground region stay '.'."""
        grid = [".A.", ".A."]
        palette = {"A": (255, 0, 0), "B": (0, 0, 0)}
        result = render.add_outline_to_grid(grid, palette)
        for row in result:
            for i, c in enumerate(row):
                if grid[0][i] == ".":
                    assert c == ".", "bg pixel must not be replaced"


class TestOutlineApplication:
    def test_two_colour_border_uses_darkest(self):  # AC-18
        """Pixels adjacent to a differently-coloured pixel become the darkest colour."""
        # A is bright red (high luminance), B is near-black (low luminance)
        palette = {"A": (220, 50, 50), "B": (10, 10, 10)}
        grid = ["AAA", "ABB", "AAA"]
        result = render.add_outline_to_grid(grid, palette)
        # The A pixel at (1,0) is adjacent to B — should become B (darkest)
        assert result[1][0] == "B"

    def test_darkest_colour_determined_by_luminance(self):  # AC-19
        """Outline letter is the minimum luminance entry in the palette."""
        # Green > dark_green by luminance
        palette = {"G": (0, 200, 0), "D": (0, 50, 0)}
        grid = ["GG", "DD"]
        result = render.add_outline_to_grid(grid, palette)
        # Row boundary: G pixels in row 0 adjacent to D in row 1 → become D
        assert result[0][0] == "D"
        assert result[0][1] == "D"

    def test_four_connectivity_only(self):  # AC-20
        """Only up/down/left/right neighbours trigger outline — not diagonal."""
        palette = {"A": (200, 0, 0), "B": (10, 10, 10)}
        # A at (0,0), B only at (1,1) — diagonal, no 4-connected neighbours differ
        grid = ["A.", ".B"]
        result = render.add_outline_to_grid(grid, palette)
        assert result[0][0] == "A"  # unchanged — no 4-connected B neighbour

    def test_output_dimensions_match_input(self):  # AC-21
        palette = {"A": (200, 0, 0), "B": (10, 10, 10)}
        grid = ["AABB", "AABB", "BBAA"]
        result = render.add_outline_to_grid(grid, palette)
        assert len(result) == len(grid)
        assert all(len(result[i]) == len(grid[i]) for i in range(len(grid)))

    def test_accepts_four_tuple_palette_from_load_design(self):  # AC-22
        """
        REGRESSION: add_outline_to_grid must accept 4-tuple (r,g,b,a) palettes
        as returned by load_design(), not just 3-tuple (r,g,b) palettes.
        Bug: luminance(*palette_map[l]) passes 4 args to a 3-arg function.
        """
        palette_4 = {"A": (220, 50, 50, 255), "B": (10, 10, 10, 255)}
        grid = ["AAB", "AAB"]
        # Must not raise TypeError
        result = render.add_outline_to_grid(grid, palette_4)
        assert len(result) == 2

    def test_goblin_outline_with_load_design_palette(self, goblin_palette, goblin_grid):  # AC-23
        """
        REGRESSION: calling add_outline_to_grid on a goblin design loaded via
        load_design() must not raise. Exercises 4-tuple palette path.
        """
        result = render.add_outline_to_grid(goblin_grid, goblin_palette)
        assert len(result) == len(goblin_grid)


# --- property-based tests -----------------------------------------------------

@given(
    st.lists(
        st.text(alphabet="AB.", min_size=1, max_size=10),
        min_size=1, max_size=10,
    )
)
@settings(max_examples=200)
def test_outline_output_same_dimensions(grid):  # AC-24
    """Output has same row count; all rows normalised to max input row length.
    add_outline_to_grid pads shorter rows to max width before processing."""
    palette = {"A": (200, 50, 50), "B": (10, 10, 10)}
    result = render.add_outline_to_grid(grid, palette)
    assert len(result) == len(grid)
    max_len = max(len(r) for r in grid)
    assert all(len(r) == max_len for r in result)


@given(
    st.lists(
        st.text(alphabet="AB.", min_size=1, max_size=8),
        min_size=1, max_size=8,
    )
)
@settings(max_examples=200)
def test_outline_chars_subset_of_palette_plus_bg(grid):  # AC-25
    """Every character in output is either in the palette or is bg_char '.'."""
    palette = {"A": (200, 50, 50), "B": (10, 10, 10)}
    result = render.add_outline_to_grid(grid, palette)
    allowed = set(palette.keys()) | {"."}
    for row in result:
        for c in row:
            assert c in allowed, f"unexpected char {c!r} in output"


def test_outline_uniform_grid_unchanged():  # AC-26
    """A grid with one foreground colour has no colour boundaries —
    no pixel is adjacent to a differently-coloured foreground pixel,
    so the output is identical to the input."""
    palette = {"A": (200, 50, 50), "B": (10, 10, 10)}
    grid = ["AAAA", "AAAA", "AAAA"]
    result = render.add_outline_to_grid(grid, palette)
    assert result == ["AAAA", "AAAA", "AAAA"]
