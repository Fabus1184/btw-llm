#!/usr/bin/env bash
# Install btw-llm for the current user. On GNOME it also adds a keyboard shortcut;
# on other desktops it prints the command to bind yourself.
#
#   ./install.sh                       # shortcut Super+B
#   ./install.sh '<Control><Alt>space' # any GNOME accelerator
#   ./install.sh --uninstall           # remove launcher, desktop entry and shortcut
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
BIN="$HOME/.local/bin/btw-llm"
DESKTOP="$HOME/.local/share/applications/io.github.Fabus1184.BtwLLM.desktop"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/btw-llm"
SCHEMA=org.gnome.settings-daemon.plugins.media-keys
KPATH=/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings
NAME="btw-llm"

keybinding_paths() {
  gsettings get "$SCHEMA" custom-keybindings | grep -o "'[^']*'" | tr -d "'" || true
}

# Only touch GNOME's shortcut settings when GNOME is what's running.
is_gnome() {
  case ":${XDG_CURRENT_DESKTOP:-}:" in *:GNOME:*) ;; *) return 1 ;; esac
  gsettings list-schemas 2>/dev/null | grep -qxF "$SCHEMA"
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
  slot=""
  if is_gnome; then slot="$(our_slot)"; fi
  if [ -n "$slot" ]; then
    remaining=$(keybinding_paths | { grep -vxF "$slot" || true; } | sed "s/.*/'&'/" | paste -sd, -)
    gsettings set "$SCHEMA" custom-keybindings "[$remaining]"
    gsettings reset-recursively "$SCHEMA.custom-keybinding:$slot"
  fi
  echo "Uninstalled. Your config in $CONFIG_DIR was left in place."
  exit 0
fi

BINDING="${1:-<Super>b}"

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
ln -sf "$DIR/btw-llm" "$BIN"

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

if ! is_gnome; then
  echo "Installed $BIN."
  echo "Not running GNOME, so no shortcut was added. Bind a key to run: $BIN"
  echo "  Sway / i3: bindsym \$mod+b exec $BIN"
  echo "  Hyprland:  bind = SUPER, B, exec, $BIN"
  echo "  KDE:       System Settings → Shortcuts → Add Command"
  echo "On tiling window managers, make the app ID io.github.Fabus1184.BtwLLM float."
  echo "Config: $CONFIG_DIR/config.toml"
  exit 0
fi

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

echo "Installed. Press $BINDING to open btw-llm."
echo "Config: $CONFIG_DIR/config.toml"
