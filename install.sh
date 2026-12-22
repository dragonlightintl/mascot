#!/bin/sh
# mascot installer
# Usage: curl -fsSL https://raw.githubusercontent.com/dragonlightintl/mascot/main/install.sh | sh
set -e

REPO_RAW="https://raw.githubusercontent.com/dragonlightintl/mascot/main"
BIN_DIR="$HOME/.local/bin"
LIB_DIR="$HOME/.local/share/mascot"
CONFIG_DIR="${MASCOT_DIR:-$HOME/.config/mascot}"

DESIGNS="unicorn unicorn-profile dragon shamrock"

echo "Installing mascot..."
echo "  bin:     $BIN_DIR/mascot"
echo "  lib:     $LIB_DIR/render.py"
echo "  designs: $CONFIG_DIR/"
echo ""

mkdir -p "$BIN_DIR" "$LIB_DIR" "$CONFIG_DIR"

# Renderer
curl -fsSL "$REPO_RAW/render.py" -o "$LIB_DIR/render.py"
chmod +x "$LIB_DIR/render.py"
echo "  installed renderer"

# CLI
curl -fsSL "$REPO_RAW/mascot" -o "$BIN_DIR/mascot"
chmod +x "$BIN_DIR/mascot"
echo "  installed cli"

# Bundled designs (never overwrite existing user designs)
for name in $DESIGNS; do
  dest="$CONFIG_DIR/$name.txt"
  if [ ! -f "$dest" ]; then
    curl -fsSL "$REPO_RAW/designs/$name.txt" -o "$dest"
    echo "  installed design: $name"
  else
    echo "  skipped (exists): $name"
  fi
done

echo ""

# PATH check
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    echo "  ~/.local/bin is not in your PATH. Add it:"
    echo ""
    # Detect shell
    shell_rc="$HOME/.zshrc"
    case "$SHELL" in
      */bash) shell_rc="$HOME/.bashrc" ;;
      */fish) shell_rc="$HOME/.config/fish/config.fish" ;;
    esac
    echo "    echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> $shell_rc"
    echo "    source $shell_rc"
    echo ""
    ;;
esac

echo "Done. Try: mascot"
