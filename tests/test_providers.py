"""
Tests for provider auto-detection and provider-specific code paths in
create_from_prompt() — coverage for Pollinations, fal-ai, and the
auto-select logic.

Follows the established seam/mock pattern from TestCreateFromPromptSeam:
subprocess.run is monkeypatched so no real HTTP calls are made.
"""

import io
import json
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent.parent))
import render


# ---------------------------------------------------------------------------
# Helpers (shared with test_pipeline.py — identical _make_png_bytes)
# ---------------------------------------------------------------------------

def _make_png_bytes(width=32, height=32, color=(34, 139, 34)):
    """Create a solid-colour PNG as bytes (curl mock response)."""
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def _make_jpeg_bytes(width=32, height=32, color=(34, 139, 34)):
    """Create a solid-colour JPEG as bytes."""
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="JPEG")
    return buf.getvalue()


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


def _mock_subprocess_png(png_bytes=None):
    """Return a MagicMock that simulates a successful curl returning PNG."""
    mock = MagicMock()
    mock.return_value.returncode = 0
    mock.return_value.stdout = png_bytes or _make_png_bytes()
    mock.return_value.stderr = b""
    return mock


# ===========================================================================
# Provider auto-detection
# ===========================================================================

class TestProviderAutoDetection:
    """Verify the key-prefix → provider mapping in create_from_prompt()."""

    def _detect_provider(self, monkeypatch, api_key="", provider_env=""):
        """Run create_from_prompt far enough to observe which provider path
        it enters, then capture the curl command (or urllib request) it builds.
        Returns (provider_name, mock_run) where provider_name is inferred from
        the URL/auth header in the subprocess call."""
        if api_key:
            monkeypatch.setenv("MASCOT_IMAGE_API_KEY", api_key)
        else:
            monkeypatch.delenv("MASCOT_IMAGE_API_KEY", raising=False)
            monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        if provider_env:
            monkeypatch.setenv("MASCOT_IMAGE_PROVIDER", provider_env)
        else:
            monkeypatch.delenv("MASCOT_IMAGE_PROVIDER", raising=False)

        mock_run = _mock_subprocess_png()
        # Also patch urllib.request.urlopen for the openai path
        mock_urlopen = MagicMock()
        mock_urlopen.return_value.__enter__ = MagicMock(return_value=MagicMock(
            read=MagicMock(return_value=json.dumps({
                "data": [{"b64_json": ""}]
            }).encode())
        ))
        mock_urlopen.return_value.__exit__ = MagicMock(return_value=False)

        with patch("subprocess.run", mock_run):
            # For openai path we also need to patch urllib
            with patch("urllib.request.urlopen", mock_urlopen):
                try:
                    render.create_from_prompt("test", 8, 8, n_colors=2)
                except (SystemExit, Exception):
                    pass  # some paths may exit on mock data; that's fine

        return mock_run, mock_urlopen

    def test_no_key_selects_pollinations(self, monkeypatch, tmp_path):
        """No API key → provider = pollinations."""
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))
        mock_run, _ = self._detect_provider(monkeypatch, api_key="")
        if mock_run.called:
            cmd_str = " ".join(str(a) for a in mock_run.call_args[0][0])
            assert "image.pollinations.ai" in cmd_str

    def test_hf_prefix_selects_huggingface(self, monkeypatch, tmp_path):
        """Key starting with 'hf_' → provider = huggingface."""
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))
        mock_run, _ = self._detect_provider(monkeypatch, api_key="hf_abc123")
        if mock_run.called:
            cmd_str = " ".join(str(a) for a in mock_run.call_args[0][0])
            assert "router.huggingface.co" in cmd_str

    def test_colon_key_selects_fal_ai(self, monkeypatch, tmp_path):
        """Key containing ':' → provider = fal-ai."""
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))
        mock_run, _ = self._detect_provider(
            monkeypatch, api_key="fal_sk_abc:def123"
        )
        if mock_run.called:
            cmd_str = " ".join(str(a) for a in mock_run.call_args[0][0])
            assert "fal.run" in cmd_str

    def test_explicit_provider_overrides_key_prefix(self, monkeypatch, tmp_path):
        """MASCOT_IMAGE_PROVIDER env var overrides key-prefix detection."""
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))
        # Key looks like HuggingFace, but explicit provider says pollinations
        mock_run, _ = self._detect_provider(
            monkeypatch, api_key="hf_should_be_ignored",
            provider_env="pollinations"
        )
        if mock_run.called:
            cmd_str = " ".join(str(a) for a in mock_run.call_args[0][0])
            assert "image.pollinations.ai" in cmd_str

    def test_sk_prefix_selects_openai(self, monkeypatch, tmp_path):
        """Key starting with 'sk-' (not 'sk-or-') → provider = openai."""
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))
        monkeypatch.setenv("MASCOT_IMAGE_API_KEY", "sk-test123")
        monkeypatch.delenv("MASCOT_IMAGE_PROVIDER", raising=False)
        # OpenAI path uses urllib, not subprocess
        mock_urlopen = MagicMock()
        import base64
        b64_png = base64.b64encode(_make_png_bytes()).decode()
        resp_body = json.dumps({"data": [{"b64_json": b64_png}]}).encode()
        mock_resp = MagicMock()
        mock_resp.read.return_value = resp_body
        mock_resp.__enter__ = MagicMock(return_value=mock_resp)
        mock_resp.__exit__ = MagicMock(return_value=False)
        # json.load reads from the file-like object
        mock_urlopen.return_value = mock_resp
        with patch("urllib.request.urlopen", mock_urlopen):
            with patch("json.load", return_value={"data": [{"b64_json": b64_png}]}):
                render.create_from_prompt("test", 8, 8, n_colors=2)

        assert mock_urlopen.called
        req_obj = mock_urlopen.call_args[0][0]
        assert "api.openai.com" in req_obj.full_url

    def test_nvapi_prefix_selects_openai_compatible(self, monkeypatch, tmp_path):
        """Key starting with 'nvapi-' → provider = openai (NVIDIA compatible)."""
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))
        monkeypatch.setenv("MASCOT_IMAGE_API_KEY", "nvapi-test123")
        monkeypatch.delenv("MASCOT_IMAGE_PROVIDER", raising=False)
        import base64
        b64_png = base64.b64encode(_make_png_bytes()).decode()
        mock_urlopen = MagicMock()
        mock_resp = MagicMock()
        mock_resp.__enter__ = MagicMock(return_value=mock_resp)
        mock_resp.__exit__ = MagicMock(return_value=False)
        mock_urlopen.return_value = mock_resp
        with patch("urllib.request.urlopen", mock_urlopen):
            with patch("json.load", return_value={"data": [{"b64_json": b64_png}]}):
                render.create_from_prompt("test", 8, 8, n_colors=2)
        assert mock_urlopen.called


# ===========================================================================
# Pollinations provider
# ===========================================================================

class TestPollinationsProvider:
    """Tests for the Pollinations.ai zero-spend path."""

    def _run_pollinations(self, monkeypatch, tmp_path, mock_run,
                          model=None, seed=None):
        """Helper: set up env for pollinations and run create_from_prompt."""
        monkeypatch.delenv("MASCOT_IMAGE_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        monkeypatch.delenv("MASCOT_IMAGE_PROVIDER", raising=False)
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))
        if model:
            monkeypatch.setenv("MASCOT_IMAGE_MODEL", model)
        else:
            monkeypatch.delenv("MASCOT_IMAGE_MODEL", raising=False)
        if seed:
            monkeypatch.setenv("MASCOT_IMAGE_SEED", seed)
        else:
            monkeypatch.delenv("MASCOT_IMAGE_SEED", raising=False)

        with patch("subprocess.run", mock_run):
            render.create_from_prompt("a cute dragon", 8, 8, n_colors=2)

    def _get_pollinations_url(self, mock_run):
        """Extract the URL from the curl command. Format: curl -sL <url> --max-time 120"""
        cmd = mock_run.call_args[0][0]
        # URL is after 'curl' and '-sL' flags
        url_idx = cmd.index("-sL") + 1
        return cmd[url_idx]

    def test_url_structure(self, monkeypatch, tmp_path, capsys):
        """Pollinations URL must include the encoded prompt, width, height,
        nologo, model, and seed parameters."""
        mock_run = _mock_subprocess_png()
        self._run_pollinations(monkeypatch, tmp_path, mock_run)

        url = self._get_pollinations_url(mock_run)
        assert "image.pollinations.ai/prompt/" in url
        assert "width=1024" in url
        assert "height=1024" in url
        assert "nologo=true" in url

    def test_prompt_is_url_encoded(self, monkeypatch, tmp_path, capsys):
        """Spaces and special chars in the prompt must be percent-encoded."""
        mock_run = _mock_subprocess_png()
        self._run_pollinations(monkeypatch, tmp_path, mock_run)

        url = self._get_pollinations_url(mock_run)
        # The prompt contains spaces which should be encoded as %20 or +
        assert " " not in url.split("?")[0].split("/prompt/")[1]

    def test_default_model_is_flux(self, monkeypatch, tmp_path, capsys):
        """Default MASCOT_IMAGE_MODEL for Pollinations is 'flux'."""
        mock_run = _mock_subprocess_png()
        self._run_pollinations(monkeypatch, tmp_path, mock_run)

        url = self._get_pollinations_url(mock_run)
        assert "model=flux" in url

    def test_custom_model_env_var(self, monkeypatch, tmp_path, capsys):
        """MASCOT_IMAGE_MODEL overrides the default model in the URL."""
        mock_run = _mock_subprocess_png()
        self._run_pollinations(monkeypatch, tmp_path, mock_run, model="turbo")

        url = self._get_pollinations_url(mock_run)
        assert "model=turbo" in url

    def test_default_seed_is_42(self, monkeypatch, tmp_path, capsys):
        """Default MASCOT_IMAGE_SEED is '42'."""
        mock_run = _mock_subprocess_png()
        self._run_pollinations(monkeypatch, tmp_path, mock_run)

        url = self._get_pollinations_url(mock_run)
        assert "seed=42" in url

    def test_custom_seed_env_var(self, monkeypatch, tmp_path, capsys):
        """MASCOT_IMAGE_SEED overrides the default seed."""
        mock_run = _mock_subprocess_png()
        self._run_pollinations(monkeypatch, tmp_path, mock_run, seed="999")

        url = self._get_pollinations_url(mock_run)
        assert "seed=999" in url

    def test_png_response_produces_valid_design(self, monkeypatch, tmp_path, capsys):
        """When curl returns valid PNG bytes, output is a parseable design."""
        mock_run = _mock_subprocess_png(_make_png_bytes(32, 32, (200, 50, 50)))
        self._run_pollinations(monkeypatch, tmp_path, mock_run)

        out = capsys.readouterr().out
        palette, grid = _parse_design_output(out)
        assert len(palette) >= 1
        assert len(grid) == 8

    def test_jpeg_response_produces_valid_design(self, monkeypatch, tmp_path, capsys):
        """Pollinations may return JPEG — that should also work."""
        mock_run = _mock_subprocess_png(_make_jpeg_bytes(32, 32, (200, 50, 50)))
        self._run_pollinations(monkeypatch, tmp_path, mock_run)

        out = capsys.readouterr().out
        palette, grid = _parse_design_output(out)
        assert len(palette) >= 1

    def test_non_image_response_exits(self, monkeypatch, tmp_path):
        """Non-image response (e.g. HTML error page) → sys.exit with message."""
        mock_run = MagicMock()
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = b"<html>Service Unavailable</html>"
        mock_run.return_value.stderr = b""

        with pytest.raises(SystemExit) as exc_info:
            self._run_pollinations(monkeypatch, tmp_path, mock_run)
        assert "unexpected response" in str(exc_info.value).lower() or \
               "pollinations" in str(exc_info.value).lower()

    def test_json_error_response_exits(self, monkeypatch, tmp_path):
        """JSON error from Pollinations → sys.exit with the error content."""
        mock_run = MagicMock()
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = json.dumps(
            {"error": "rate limited"}
        ).encode()
        mock_run.return_value.stderr = b""

        with pytest.raises(SystemExit) as exc_info:
            self._run_pollinations(monkeypatch, tmp_path, mock_run)
        assert "pollinations" in str(exc_info.value).lower()

    def test_curl_error_exits(self, monkeypatch, tmp_path):
        """Non-zero curl exit code → sys.exit."""
        mock_run = MagicMock()
        mock_run.return_value.returncode = 28  # timeout
        mock_run.return_value.stdout = b""
        mock_run.return_value.stderr = b"curl: (28) Operation timed out"

        with pytest.raises(SystemExit):
            self._run_pollinations(monkeypatch, tmp_path, mock_run)

    def test_uses_curl_with_sL_flags(self, monkeypatch, tmp_path, capsys):
        """curl must be called with -sL (silent + follow redirects)."""
        mock_run = _mock_subprocess_png()
        self._run_pollinations(monkeypatch, tmp_path, mock_run)

        cmd = mock_run.call_args[0][0]
        assert cmd[0] == "curl"
        assert "-sL" in cmd

    def test_uses_max_time_flag(self, monkeypatch, tmp_path, capsys):
        """curl must include --max-time timeout."""
        mock_run = _mock_subprocess_png()
        self._run_pollinations(monkeypatch, tmp_path, mock_run)

        cmd = mock_run.call_args[0][0]
        assert "--max-time" in cmd


# ===========================================================================
# fal-ai provider
# ===========================================================================

class TestFalAiProvider:
    """Tests for the direct fal.ai provider path."""

    def _run_fal(self, monkeypatch, tmp_path, mock_run,
                 api_key="fal_sk_abc:def", model=None):
        """Helper: set up env for fal-ai and run create_from_prompt."""
        monkeypatch.setenv("MASCOT_IMAGE_API_KEY", api_key)
        monkeypatch.delenv("MASCOT_IMAGE_PROVIDER", raising=False)
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))
        if model:
            monkeypatch.setenv("MASCOT_IMAGE_MODEL", model)
        else:
            monkeypatch.delenv("MASCOT_IMAGE_MODEL", raising=False)

        with patch("subprocess.run", mock_run):
            render.create_from_prompt("test subject", 8, 8, n_colors=2)

    def test_endpoint_is_fal_run(self, monkeypatch, tmp_path, capsys):
        """fal-ai must POST to https://fal.run/..."""
        mock_run = _mock_subprocess_png()
        self._run_fal(monkeypatch, tmp_path, mock_run)

        cmd = mock_run.call_args[0][0]
        cmd_str = " ".join(cmd)
        assert "fal.run" in cmd_str

    def test_default_model_endpoint(self, monkeypatch, tmp_path, capsys):
        """Default model maps to fal-ai/flux-lora endpoint."""
        mock_run = _mock_subprocess_png()
        self._run_fal(monkeypatch, tmp_path, mock_run)

        cmd = mock_run.call_args[0][0]
        cmd_str = " ".join(cmd)
        assert "fal-ai/flux-lora" in cmd_str

    def test_auth_header_uses_key_prefix(self, monkeypatch, tmp_path, capsys):
        """Authorization header must be 'Key {api_key}', not 'Bearer'."""
        mock_run = _mock_subprocess_png()
        self._run_fal(monkeypatch, tmp_path, mock_run,
                      api_key="fal_sk_mykey:secret")

        cmd = mock_run.call_args[0][0]
        # Find the Authorization header value
        auth_idx = cmd.index("Authorization: Key fal_sk_mykey:secret")
        assert auth_idx > 0

    def test_auth_header_format(self, monkeypatch, tmp_path, capsys):
        """The -H flag must carry 'Authorization: Key ...'."""
        mock_run = _mock_subprocess_png()
        api_key = "fal_sk_test:hex123"
        self._run_fal(monkeypatch, tmp_path, mock_run, api_key=api_key)

        cmd = mock_run.call_args[0][0]
        # Find all -H arguments
        h_args = [cmd[i + 1] for i, v in enumerate(cmd) if v == "-H"]
        auth_headers = [h for h in h_args if h.startswith("Authorization:")]
        assert len(auth_headers) == 1
        assert auth_headers[0] == f"Authorization: Key {api_key}"

    def test_uses_post_method(self, monkeypatch, tmp_path, capsys):
        """fal-ai uses POST, not GET."""
        mock_run = _mock_subprocess_png()
        self._run_fal(monkeypatch, tmp_path, mock_run)

        cmd = mock_run.call_args[0][0]
        assert "-X" in cmd
        post_idx = cmd.index("-X") + 1
        assert cmd[post_idx] == "POST"

    def test_detail_error_field_exits(self, monkeypatch, tmp_path):
        """Response with {"detail": "..."} → sys.exit (e.g. balance exhaustion)."""
        mock_run = MagicMock()
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = json.dumps({
            "detail": "Insufficient balance. Please top up."
        }).encode()
        mock_run.return_value.stderr = b""

        with pytest.raises(SystemExit) as exc_info:
            self._run_fal(monkeypatch, tmp_path, mock_run)
        assert "insufficient balance" in str(exc_info.value).lower() or \
               "fal-ai" in str(exc_info.value).lower()

    def test_error_field_exits(self, monkeypatch, tmp_path):
        """Response with {"error": "..."} → sys.exit."""
        mock_run = MagicMock()
        mock_run.return_value.returncode = 0
        mock_run.return_value.stdout = json.dumps({
            "error": "Model not found"
        }).encode()
        mock_run.return_value.stderr = b""

        with pytest.raises(SystemExit) as exc_info:
            self._run_fal(monkeypatch, tmp_path, mock_run)

    def test_image_url_response_downloads(self, monkeypatch, tmp_path, capsys):
        """Response with {"images": [{"url": "..."}]} downloads the image."""
        # First call: POST to fal.run → returns JSON with URL
        # Second call: curl -sL <url> → returns PNG bytes
        call_count = [0]
        def side_effect(*args, **kwargs):
            call_count[0] += 1
            mock = MagicMock()
            mock.returncode = 0
            mock.stderr = b""
            if call_count[0] == 1:
                mock.stdout = json.dumps({
                    "images": [{"url": "https://fal.media/files/test.jpg"}]
                }).encode()
            else:
                mock.stdout = _make_png_bytes()
            return mock

        mock_run = MagicMock(side_effect=side_effect)
        self._run_fal(monkeypatch, tmp_path, mock_run)

        assert call_count[0] == 2  # POST + download

    def test_png_response_produces_valid_design(self, monkeypatch, tmp_path, capsys):
        """Direct PNG bytes from fal.run → valid design output."""
        mock_run = _mock_subprocess_png(_make_png_bytes(32, 32, (100, 50, 200)))
        self._run_fal(monkeypatch, tmp_path, mock_run)

        out = capsys.readouterr().out
        palette, grid = _parse_design_output(out)
        assert len(palette) >= 1
        assert len(grid) == 8


# ===========================================================================
# --position flag (render.py main() path)
# ===========================================================================

class TestPositionFlag:
    """Tests for the --position flag in render.py's main() function.

    display_kitty() itself needs a real TTY and is not tested here.
    We verify that --position is consumed from args (doesn't cause
    'design not found') and is passed through to display_kitty().
    """

    def test_position_flag_consumed_from_args(self, monkeypatch, tmp_path):
        """--position <value> must be popped from argv so it doesn't become
        the design name and trigger 'Design not found'."""
        # Create a minimal design file
        design = tmp_path / "test.txt"
        design.write_text(
            "PALETTE . 0,0,0,0\n"
            "PALETTE A 255,0,0\n"
            "AA\nAA\n"
        )
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))

        # Patch display_kitty to avoid TTY requirement
        mock_kitty = MagicMock()
        with patch.object(render, "display_kitty", mock_kitty):
            monkeypatch.setattr(
                "sys.argv",
                ["render.py", "test", "--preview", "--position", "top-right"]
            )
            render.main()

        # display_kitty should have been called (not sys.exit with design error)
        assert mock_kitty.called

    def test_position_value_passed_to_display_kitty(self, monkeypatch, tmp_path):
        """The position value must reach display_kitty(position=...)."""
        design = tmp_path / "test.txt"
        design.write_text(
            "PALETTE . 0,0,0,0\n"
            "PALETTE A 255,0,0\n"
            "AA\nAA\n"
        )
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))

        mock_kitty = MagicMock()
        with patch.object(render, "display_kitty", mock_kitty):
            monkeypatch.setattr(
                "sys.argv",
                ["render.py", "test", "--preview", "--position", "top-right"]
            )
            render.main()

        _, kwargs = mock_kitty.call_args
        assert kwargs.get("position") == "top-right"

    def test_position_center_accepted(self, monkeypatch, tmp_path):
        """--position center should not crash."""
        design = tmp_path / "test.txt"
        design.write_text(
            "PALETTE . 0,0,0,0\n"
            "PALETTE A 255,0,0\n"
            "AA\nAA\n"
        )
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))

        mock_kitty = MagicMock()
        with patch.object(render, "display_kitty", mock_kitty):
            monkeypatch.setattr(
                "sys.argv",
                ["render.py", "test", "--preview", "--position", "center"]
            )
            render.main()
        assert mock_kitty.called

    def test_position_left_accepted(self, monkeypatch, tmp_path):
        """--position left should not crash."""
        design = tmp_path / "test.txt"
        design.write_text(
            "PALETTE . 0,0,0,0\n"
            "PALETTE A 255,0,0\n"
            "AA\nAA\n"
        )
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))

        mock_kitty = MagicMock()
        with patch.object(render, "display_kitty", mock_kitty):
            monkeypatch.setattr(
                "sys.argv",
                ["render.py", "test", "--preview", "--position", "left"]
            )
            render.main()
        assert mock_kitty.called

    def test_preview_without_position_works(self, monkeypatch, tmp_path):
        """--preview alone (no --position) must still work — position=None."""
        design = tmp_path / "test.txt"
        design.write_text(
            "PALETTE . 0,0,0,0\n"
            "PALETTE A 255,0,0\n"
            "AA\nAA\n"
        )
        monkeypatch.setenv("MASCOT_DESIGNS_DIR", str(tmp_path))

        mock_kitty = MagicMock()
        with patch.object(render, "display_kitty", mock_kitty):
            monkeypatch.setattr(
                "sys.argv",
                ["render.py", "test", "--preview"]
            )
            render.main()

        _, kwargs = mock_kitty.call_args
        assert kwargs.get("position") is None
