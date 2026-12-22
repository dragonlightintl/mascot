"""
Smoke tests — end-to-end, no mocks, real subprocess — AC-51 through AC-54.
Requires: mascot CLI on PATH and goblin.txt installed at MASCOT_DESIGNS_DIR.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

DESIGNS_DIR = Path(__file__).parent.parent / "designs"
MASCOT_BIN = Path(__file__).parent.parent / "mascot"


def _run(*args, env_extra=None):
    env = {**os.environ, "MASCOT_DESIGNS_DIR": str(DESIGNS_DIR)}
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        [str(MASCOT_BIN), *args],
        capture_output=True,
        text=True,
        env=env,
    )


class TestMascotRenderSmoke:
    def test_render_goblin_exits_zero(self):  # AC-51
        result = _run("render", "goblin")
        assert result.returncode == 0, result.stderr

    def test_render_goblin_produces_output(self):  # AC-52
        result = _run("render", "goblin")
        assert result.stdout.strip() != ""

    def test_render_goblin_output_has_13_lines(self):  # AC-53
        """goblin is 26 pixel rows → 13 terminal rows."""
        result = _run("render", "goblin")
        lines = [l for l in result.stdout.splitlines() if l.strip()]
        assert len(lines) == 13

    def test_render_unknown_design_exits_nonzero(self):  # AC-54
        result = _run("render", "does_not_exist_xyz")
        assert result.returncode != 0


class TestMascotListSmoke:
    def test_list_exits_zero(self):  # AC-55
        result = _run("list")
        assert result.returncode == 0, result.stderr

    def test_list_includes_goblin(self):  # AC-56
        result = _run("list")
        assert "goblin" in result.stdout
