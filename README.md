# btw-llm

*"Oh, by the way — quick question…"*

A hotkey popup for the Linux desktop: press a shortcut, type a question, get a fast answer
rendered as Markdown. It uses your **Claude subscription** through the Claude Code
CLI, and optionally any model on **OpenRouter**.

![btw-llm open over a terminal on a Linux desktop](docs/desktop.png)

- **Fast**: a Claude process warms up while you type; Haiku typically starts
  answering in under a second.
- **Markdown answers** with syntax-highlighted, copyable code blocks and tables.
- **Model picker** with Claude Haiku / Sonnet / Opus plus a search over every
  OpenRouter model, ranked by weekly popularity, with price, context size and
  measured speed. Switching models mid-chat keeps the conversation.
- **Reasoning levels** per model: Claude's low → max, and whatever each
  OpenRouter model supports (off / on / effort levels).
- **Paste anything**: short plain text lands in the prompt; images, files, long
  text and formatted text (e.g. from an editor) become attachments.
- **Nothing in the background**: it starts on the hotkey and exits when closed.
  Closing discards the conversation; nothing is written to disk except settings.

![Model picker](docs/picker.png)

## Requirements

- Linux with a Wayland or X11 desktop. The installer sets up the shortcut on
  GNOME; elsewhere you bind it yourself (see below).
- Python 3.11+, PyGObject, GTK 4, libadwaita, WebKitGTK 6.0
- `python-markdown` and `python-pygments`
- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) (`claude`),
  logged in with your Claude subscription. Needed for the Claude models.
- Optional: an [OpenRouter API key](https://openrouter.ai/keys)

| Distro | Packages |
|---|---|
| Arch | `python-gobject gtk4 libadwaita webkitgtk-6.0 python-markdown python-pygments` |
| Fedora | `python3-gobject gtk4 libadwaita webkitgtk6.0 python3-markdown python3-pygments` |
| Debian / Ubuntu | `python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-webkit-6.0 python3-markdown python3-pygments` |

## Install

```sh
git clone https://github.com/Fabus1184/btw-llm
cd btw-llm
./install.sh                  # binds Super+B ("b" for btw)
./install.sh '<Control><Alt>space'   # or any other shortcut (GNOME accelerator syntax)
```

This links `~/.local/bin/btw-llm` to the checkout, adds a desktop entry, and
creates `~/.config/btw-llm/config.toml` from [`config.example.toml`](config.example.toml).
On GNOME it also adds the keyboard shortcut; run it again to change the
shortcut, or `./install.sh --uninstall` to remove everything but your config.

**Other desktops**: the app works the same, but bind the shortcut yourself to
`~/.local/bin/btw-llm`:

| Desktop | Shortcut |
|---|---|
| KDE Plasma | System Settings → Shortcuts → Add New → Command |
| Sway / i3 | `bindsym $mod+b exec ~/.local/bin/btw-llm` |
| Hyprland | `bind = SUPER, B, exec, ~/.local/bin/btw-llm` |

On tiling window managers, make the popup float, e.g. in Sway
`for_window [app_id="io.github.Fabus1184.BtwLLM"] floating enable`.

## Use

| Key | Action |
|---|---|
| Shortcut | open; press again to close |
| Enter / Shift+Enter | send / new line |
| Esc | close (ends the conversation) |
| Ctrl+N | new chat |
| Ctrl+Shift+C | copy the last answer as Markdown |
| Ctrl+V | paste text, images or files |

Click the model pill to switch models. Inside the picker, type to search
OpenRouter, use the arrow keys and Enter to pick, and set the reasoning level in
the bar at the bottom. Your last model and per-model reasoning levels are
remembered.

## Configure

Everything lives in `~/.config/btw-llm/config.toml`; see
[`config.example.toml`](config.example.toml) for all options. The OpenRouter key
can also come from `OPENROUTER_API_KEY`.

## How it works

- **Claude** runs as `claude -p` in stream-json mode with all tools, MCP servers,
  user settings and session persistence disabled, so it is a plain chat on your
  subscription and conversations aren't saved locally. It counts toward your
  subscription's usage limits like any Claude Code use.
- **OpenRouter** is called directly over its streaming chat API. The model list
  is cached for 6 hours in `~/.cache/btw-llm/`. Speeds shown with `~` are
  OpenRouter's 30-minute stats; the others are measured from your own requests.
- When you switch between models mid-chat, a fresh Claude process gets the
  earlier turns replayed as text, so context carries over in both directions.
- Settings like the last model, reasoning levels and measured speeds are kept in
  `~/.local/state/btw-llm/state.json`.

## Troubleshooting

- **Window opens off-center**: Wayland doesn't let apps place their own
  windows, so the desktop decides. On GNOME,
  `gsettings set org.gnome.mutter center-new-windows true` fixes it.
- **Claude answers with a login error**: run `claude` once in a terminal and log in.
- **Debugging the UI**: `BTW_DEBUG=1 btw-llm` enables the WebKit inspector
  (right-click → Inspect).

## Development

Run from the checkout with `./btw-llm` or `python3 -m btw_llm`. Lint with
`ruff check` (configured in `pyproject.toml`).

```
btw_llm/
  app.py         window, conversation flow, clipboard
  claude.py      claude CLI session
  openrouter.py  OpenRouter catalog, stats, streaming chat
  content.py     attachments and message formats
  render.py      Markdown → HTML
  config.py      config, state, paths
  ui.html        the whole UI (HTML/CSS/JS)
```

## License

[GPL-3.0-or-later](LICENSE)
