"""
Pytest configuration and shared fixtures for the mascot test suite.

Fixtures:
  goblin_design_path  — canonical designs/goblin.txt (read-only, real file)
  goblin_palette      — palette dict parsed from goblin.txt via load_design
  goblin_grid         — pixel grid list from goblin.txt via load_design
  minimal_design_file — a tmp_path design file with 2 colours + 4 pixel rows
  solid_png           — a tmp_path 20×20 solid-green PNG for image_to_design tests
"""

import sys
from pathlib import Path

import pytest
from PIL import Image

# Ensure render.py is importable from the repo root (flat layout, no package)
sys.path.insert(0, str(Path(__file__).parent.parent))

import render  # noqa: E402  — must follow sys.path insertion


DESIGNS_DIR = Path(__file__).parent.parent / "designs"
GOBLIN_PATH = DESIGNS_DIR / "goblin.txt"


# ---------------------------------------------------------------------------
# Design-file fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def goblin_design_path() -> Path:
    """Absolute path to the canonical goblin design file."""
    assert GOBLIN_PATH.exists(), f"goblin.txt missing at {GOBLIN_PATH}"
    return GOBLIN_PATH


@pytest.fixture(scope="session")
def goblin_palette_and_grid(goblin_design_path):
    """Parsed (palette, grid) from goblin.txt — session-scoped for speed."""
    palette, grid = render.load_design(goblin_design_path)
    return palette, grid


@pytest.fixture(scope="session")
def goblin_palette(goblin_palette_and_grid):
    return goblin_palette_and_grid[0]


@pytest.fixture(scope="session")
def goblin_grid(goblin_palette_and_grid):
    return goblin_palette_and_grid[1]


@pytest.fixture()
def minimal_design_file(tmp_path) -> Path:
    """A minimal two-colour, four-row design file written to tmp_path."""
    content = (
        "# test design\n"
        "PALETTE . 0,0,0,0\n"
        "PALETTE A 255,0,0\n"
        "PALETTE B 0,0,255\n"
        "\n"
        "AABB\n"
        "AABB\n"
        "BBAA\n"
        "BBAA\n"
    )
    p = tmp_path / "minimal.txt"
    p.write_text(content)
    return p


@pytest.fixture()
def solid_png(tmp_path) -> Path:
    """A 20×20 solid green PNG with no near-white pixels."""
    img = Image.new("RGBA", (20, 20), (34, 139, 34, 255))
    p = tmp_path / "solid_green.png"
    img.save(p)
    return p


@pytest.fixture()
def two_color_png(tmp_path) -> Path:
    """A 10×10 PNG: left half red, right half blue — forces two palette entries."""
    img = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    for y in range(10):
        for x in range(10):
            img.putpixel((x, y), (220, 30, 30, 255) if x < 5 else (30, 30, 220, 255))
    p = tmp_path / "two_color.png"
    img.save(p)
    return p
