#!/usr/bin/env bash
# Install quick-llm for the current user and bind it to a GNOME keyboard shortcut.
#
#   ./install.sh                     # shortcut <Control><Alt>space
#   ./install.sh '<Super>numbersign' # any GNOME accelerator
#   ./install.sh --uninstall         # remove launcher, desktop entry and shortcut
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
BIN="$HOME/.local/bin/quick-llm"
DESKTOP="$HOME/.local/share/applications/io.github.Fabus1184.QuickLLM.desktop"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/quick-llm"
SCHEMA=org.gnome.settings-daemon.plugins.media-keys
KPATH=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings
NAME="Quick LLM"

keybinding_paths() {
  gsettings get "$SCHEMA" custom-keybindings | grep -o "'[^']*'" | tr -d "'" || true
}

our_slot() {
  for p in $(keybinding_paths); do
    if [ "$(gsettings get "$SCHEMA.custom-keybinding:$p" name)" = "'$NAME'" ]; then
      echo "$p"
      return
    fi
  done
}

if [ "${1:-}" = "--uninstall" ]; then
  rm -f "$BIN" "$DESKTOP"
  slot="$(our_slot)"
  if [ -n "$slot" ]; then
    remaining=$(keybinding_paths | { grep -vxF "$slot" || true; } | sed "s/.*/'&'/" | paste -sd, -)
    gsettings set "$SCHEMA" custom-keybindings "[$remaining]"
    gsettings reset-recursively "$SCHEMA.custom-keybinding:$slot"
  fi
  echo "Uninstalled. Your config in $CONFIG_DIR was left in place."
  exit 0
fi

BINDING="${1:-<Control><Alt>space}"

# Dependencies come from the system package manager.
missing=()
python3 - 2>/dev/null <<'PY' || missing+=("GTK 4 / libadwaita / WebKitGTK 6.0 / PyGObject")
import gi
for ns, v in [("Gtk", "4.0"), ("Adw", "1"), ("WebKit", "6.0")]:
    gi.require_version(ns, v)
PY
python3 -c "import markdown, pygments" 2>/dev/null || missing+=("python-markdown / python-pygments")
command -v claude >/dev/null || missing+=("claude CLI (Claude Code), logged in with your subscription")
if [ ${#missing[@]} -gt 0 ]; then
  printf 'Warning: missing %s\n' "${missing[@]}" >&2
fi

mkdir -p "$(dirname "$BIN")" "$(dirname "$DESKTOP")" "$CONFIG_DIR"
ln -sf "$DIR/quick-llm" "$BIN"

cat > "$DESKTOP" <<DESK
[Desktop Entry]
Type=Application
Name=$NAME
Comment=Ask Claude or OpenRouter models a quick question
Exec=$BIN
Icon=dialog-question-symbolic
Terminal=false
NoDisplay=true
StartupNotify=false
DESK

[ -f "$CONFIG_DIR/config.toml" ] || cp "$DIR/config.example.toml" "$CONFIG_DIR/config.toml"

# Reuse our shortcut slot if present, else append a new one.
slot="$(our_slot)"
if [ -z "$slot" ]; then
  existing=$(gsettings get "$SCHEMA" custom-keybindings)
  i=0
  while echo "$existing" | grep -q "custom$i/"; do i=$((i + 1)); done
  slot="$KPATH/custom$i/"
  paths=$( (keybinding_paths; echo "$slot") | sed "s/.*/'&'/" | paste -sd, -)
  gsettings set "$SCHEMA" custom-keybindings "[$paths]"
fi
gsettings set "$SCHEMA.custom-keybinding:$slot" name "$NAME"
gsettings set "$SCHEMA.custom-keybinding:$slot" command "$BIN"
gsettings set "$SCHEMA.custom-keybinding:$slot" binding "$BINDING"

echo "Installed. Press $BINDING to open Quick LLM."
echo "Config: $CONFIG_DIR/config.toml"
