"""
Integration tests for image_to_design() and create_from_prompt() — AC-40 through AC-50.
image_to_design() prints to stdout; captured via capsys.
create_from_prompt() seam: subprocess.run (the curl call) is mocked.
"""

import io
import sys
import json
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent.parent))
import render


def _parse_design_output(text):
    """Split captured stdout into palette dict and grid rows."""
    palette = {}
    grid = []
    for line in text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        if line.startswith("PALETTE"):
            parts = line.split()
            key = parts[1]
            vals = [int(v) for v in parts[2].split(",")]
            palette[key] = tuple(vals)
        else:
            grid.append(line)
    return palette, grid


def _make_png_bytes(width=32, height=32, color=(34, 139, 34)):
    """Create a solid-colour PNG as bytes (curl mock response)."""
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


class TestImageToDesign:
    def test_produces_palette_and_grid(self, capsys, solid_png):  # AC-40
        render.image_to_design(str(solid_png), 8, 8, n_colors=4)
        out = capsys.readouterr().out
        palette, grid = _parse_design_output(out)
        assert len(palette) >= 1
        assert len(grid) >= 1

    def test_grid_width_matches_target_cols(self, capsys, solid_png):  # AC-41
        render.image_to_design(str(solid_png), 12, 8, n_colors=4)
        out = capsys.readouterr().out
        _, grid = _parse_design_output(out)
        fg_rows = [r for r in grid if set(r) != {"."} ]
        assert all(len(r) == 12 for r in grid)

    def test_grid_height_matches_target_pixel_rows(self, capsys, solid_png):  # AC-42
        render.image_to_design(str(solid_png), 8, 10, n_colors=4)
        out = capsys.readouterr().out
        _, grid = _parse_design_output(out)
        assert len(grid) == 10

    def test_palette_letters_are_valid_chars(self, capsys, solid_png):  # AC-43
        render.image_to_design(str(solid_png), 8, 8, n_colors=4)
        out = capsys.readouterr().out
        palette, _ = _parse_design_output(out)
        # All keys should be single printable chars from the alphabet
        for key in palette:
            assert len(key) == 1

    def test_outline_adds_dark_border(self, capsys, two_color_png):  # AC-44
        """With outline=True, border pixels between regions become darkest colour."""
        render.image_to_design(str(two_color_png), 10, 10, n_colors=2, outline=True)
        out_with = capsys.readouterr().out
        render.image_to_design(str(two_color_png), 10, 10, n_colors=2, outline=False)
        out_without = capsys.readouterr().out
        # The outlined grid should differ from the non-outlined grid
        _, grid_with = _parse_design_output(out_with)
        _, grid_without = _parse_design_output(out_without)
        assert grid_with != grid_without

    def test_dither_flag_accepted(self, capsys, solid_png):  # AC-45
        """--dither flag should not raise; output is still a valid design."""
        render.image_to_design(str(solid_png), 8, 8, n_colors=4, dither=True)
        out = capsys.readouterr().out
        _, grid = _parse_design_output(out)
        assert len(grid) == 8


class TestCreateFromPromptSeam:
    def test_curl_seam_called_with_hf_url(self, capsys, monkeypatch, tmp_path):  # AC-46
        """create_from_prompt must call subprocess.run targeting router.huggingface.co."""
        monkeypatch.setenv("MASCOT_IMAGE_API_KEY", "hf_test_key")
        monkeypatch.setenv("MASCOT_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell")
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))

        mock_run = MagicMock()
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = _make_png_bytes()
        mock_run.return_value.stderr = b""

        with patch("subprocess.run", mock_run):
            render.create_from_prompt("test subject", 16, 8, n_colors=4)

        assert mock_run.called
        cmd = mock_run.call_args[0][0]
        cmd_str = " ".join(cmd)
        assert "router.huggingface.co" in cmd_str

    def test_curl_seam_url_contains_model_path(self, capsys, monkeypatch, tmp_path):  # AC-47
        """URL must include the model identifier from MASCOT_IMAGE_MODEL."""
        monkeypatch.setenv("MASCOT_IMAGE_API_KEY", "hf_test_key")
        monkeypatch.setenv("MASCOT_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell")
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))

        mock_run = MagicMock()
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = _make_png_bytes()
        mock_run.return_value.stderr = b""

        with patch("subprocess.run", mock_run):
            render.create_from_prompt("test subject", 16, 8, n_colors=4)

        cmd_str = " ".join(mock_run.call_args[0][0])
        assert "FLUX.1-schnell" in cmd_str or "flux" in cmd_str.lower()

    def test_lora_model_prepends_trigger_word(self, monkeypatch, tmp_path):  # AC-48
        """UmeAiRT LoRA model must have 'umempart' in the curl request body."""
        monkeypatch.setenv("MASCOT_IMAGE_API_KEY", "hf_test_key")
        monkeypatch.setenv("MASCOT_IMAGE_MODEL",
                           "UmeAiRT/FLUX.1-dev-LoRA-Modern_Pixel_art")
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))

        mock_run = MagicMock()
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = _make_png_bytes()
        mock_run.return_value.stderr = b""

        with patch("subprocess.run", mock_run):
            render.create_from_prompt("mushroom", 16, 8, n_colors=4)

        # Find the -d argument (request body)
        cmd = mock_run.call_args[0][0]
        body_idx = cmd.index("-d") + 1
        body = json.loads(cmd[body_idx])
        # LoRA models use "prompt" key (provider-native); base models use "inputs"
        prompt_text = body.get("prompt", body.get("inputs", ""))
        assert "umempart" in prompt_text.lower()

    def test_output_is_valid_design_on_png_response(self, capsys, monkeypatch, tmp_path):  # AC-49
        """When curl returns raw PNG bytes, output must be a parseable design file."""
        monkeypatch.setenv("MASCOT_IMAGE_API_KEY", "hf_test_key")
        monkeypatch.setenv("MASCOT_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell")
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))

        mock_run = MagicMock()
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = _make_png_bytes(32, 32, (200, 50, 50))
        mock_run.return_value.stderr = b""

        with patch("subprocess.run", mock_run):
            render.create_from_prompt("test subject", 16, 8, n_colors=4)

        out = capsys.readouterr().out
        palette, grid = _parse_design_output(out)
        assert len(palette) >= 1
        assert len(grid) == 8  # target_pixel_rows

    def test_curl_error_exits(self, monkeypatch, tmp_path):  # AC-50
        """Non-zero curl exit code must call sys.exit with an informative message."""
        monkeypatch.setenv("MASCOT_IMAGE_API_KEY", "hf_test_key")
        monkeypatch.setenv("MASCOT_IMAGE_MODEL", "black-forest-labs/FLUX.1-schnell")

        mock_run = MagicMock()
        mock_run.return_value.returncode = 6  # curl: could not resolve host
        mock_run.return_value.stderr = b"curl: (6) Could not resolve host"
        mock_run.return_value.stdout = b""

        with patch("subprocess.run", mock_run):
            with pytest.raises(SystemExit):
                render.create_from_prompt("test subject", 16, 8)
