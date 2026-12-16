<div align="center">

# 💬 btw-llm

*"Oh, by the way — quick question…"*

[![CI](https://github.com/Fabus1184/btw-llm/actions/workflows/ci.yml/badge.svg)](https://github.com/Fabus1184/btw-llm/actions/workflows/ci.yml)
[![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)
![GTK 4](https://img.shields.io/badge/GTK-4-4A86CF?logo=gtk&logoColor=white)
![Linux](https://img.shields.io/badge/platform-Linux-FCC624?logo=linux&logoColor=black)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

A hotkey popup for the Linux desktop: press a shortcut, type a question, get a
fast answer rendered as Markdown. Talks to Claude through your **Claude
subscription** (via Claude Code) and to any model on **OpenRouter**. Use either
or both.

![btw-llm open over a terminal on a Linux desktop](docs/desktop.png)

</div>

## ✨ Features

- ⚡ **Fast** — a Claude process warms up while you type; Haiku typically starts
  answering in about a second.
- 📝 **Markdown answers** with syntax-highlighted, copyable code blocks and tables.
- 🔀 **Model picker** with Claude Haiku / Sonnet / Opus plus a search over every
  OpenRouter model, ranked by weekly popularity, with price, context size and
  measured speed. Switching models mid-chat keeps the conversation.
- 🧠 **Reasoning levels** per model: Claude's low → max, and whatever each
  OpenRouter model supports (off / on / effort levels).
- 🛠️ **Tools** — web search, an exact calculator (qalc) and sandboxed Python,
  shown inline as the model uses them. Switch them in the 🧰 Tools menu.
- 📋 **Paste anything** — short plain text lands in the prompt; images, files,
  long text and formatted text (e.g. from an editor) become attachments.
- 🪶 **Nothing in the background** — it starts on the hotkey and exits when
  closed. Closing discards the conversation; only settings and caches stay on disk.

<p align="center"><img src="docs/picker.png" alt="Model picker" width="640"></p>

## 📦 Requirements

- Linux with any Wayland or X11 desktop
- Python 3.11+ with PyGObject, GTK 4, libadwaita and WebKitGTK 6.0 from your
  distribution (these can't come from pip)
- At least one model provider:
  - **Claude models**: [Claude Code](https://docs.anthropic.com/en/docs/claude-code)
    (the `claude` command), logged in with your Claude subscription
  - **OpenRouter models**: an [OpenRouter API key](https://openrouter.ai/keys)
    in the config or `OPENROUTER_API_KEY`

| Distro | Packages |
|---|---|
| Arch | `python-gobject gtk4 libadwaita webkitgtk-6.0 python-pipx` |
| Fedora | `python3-gobject gtk4 libadwaita webkitgtk6.0 pipx` |
| Debian / Ubuntu | `python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-webkit-6.0 pipx` |

| Distro | Optional, for the calculator and Python tools |
|---|---|
| Arch | `libqalculate bubblewrap` |
| Fedora | `qalculate bubblewrap` |
| Debian / Ubuntu | `qalc bubblewrap` |

## 🚀 Install

```sh
pipx install --system-site-packages git+https://github.com/Fabus1184/btw-llm
```

`--system-site-packages` lets the app use the GTK bindings from your distro;
everything else is installed into its own environment. This puts a `btw-llm`
command in `~/.local/bin`. Update with `pipx upgrade btw-llm`, remove with
`pipx uninstall btw-llm`.

<details>
<summary>Without pipx</summary>

```sh
python3 -m venv --system-site-packages ~/.local/share/btw-llm/venv
~/.local/share/btw-llm/venv/bin/pip install git+https://github.com/Fabus1184/btw-llm
```

The command is then `~/.local/share/btw-llm/venv/bin/btw-llm`.
</details>

## ⌨️ Set up the hotkey

btw-llm is meant to be launched from a keyboard shortcut: the first press opens
it, the next press closes it. Bind any key to the `btw-llm` command in your
desktop's settings. Super+B ("b" for btw) is free by default on most desktops.
Use the full path, since shortcut daemons often don't search `~/.local/bin`;
`which btw-llm` prints it.

| Desktop | Where |
|---|---|
| GNOME | Settings → Keyboard → View and Customize Shortcuts → Custom Shortcuts → **+** |
| KDE Plasma | System Settings → Keyboard → Shortcuts → Add New → Command or Script |
| Xfce | Settings → Keyboard → Application Shortcuts → Add |
| Cinnamon | System Settings → Keyboard → Shortcuts → Custom Shortcuts → Add custom shortcut |
| Sway / i3 | `bindsym $mod+b exec ~/.local/bin/btw-llm` |
| Hyprland | `bind = SUPER, B, exec, ~/.local/bin/btw-llm` |

On tiling window managers, make the popup float by matching its app ID
`io.github.Fabus1184.BtwLLM`, e.g. in Sway:
`for_window [app_id="io.github.Fabus1184.BtwLLM"] floating enable`.

## 🧰 Tools

Models can call tools on their own when a question needs them. Each call shows
up in the answer as a small block (🔍 search query and sources, 🧮 the
calculation, 🐍 the code and its output) that expands for details. Switch tools
on or off in the 🧰 Tools menu in the footer; the choice is remembered.

<p align="center">
  <img src="docs/tools.png" alt="An answer that used web search and the calculator" width="58%">
  <img src="docs/tools-menu.png" alt="The Tools menu" width="34%">
</p>

| Tool | What it does | Needs |
|---|---|---|
| 🔍 **Web** | Searches the web for current or niche facts | See below |
| 🧮 **Calc** | Exact math, unit and currency conversions via [qalc](https://qalculate.github.io/) | `qalc` |
| 🐍 **Python** | Runs Python for real computation | `bwrap` ([bubblewrap](https://github.com/containers/bubblewrap)) |

Python runs in a bubblewrap sandbox: no network, no access to your home or any
user files, a read-only system, a throwaway `/tmp`, a 20 s time limit and memory
caps. That matters because a model that just read a web page shouldn't be able
to touch your machine. Tools whose program isn't installed are hidden.

### 💸 What web search costs

| Model | Search through | Cost |
|---|---|---|
| Claude | Claude Code's built-in WebSearch | included in your subscription (counts toward its usage limits) |
| OpenRouter, default | OpenRouter's [server-side search](https://openrouter.ai/docs/features/web-search) (Parallel engine, fast mode) | **≈ $0.001 per search**, billed to your OpenRouter credits |
| OpenRouter + [Tavily](https://tavily.com) key | Tavily, from your machine | **free** up to 1,000 searches/month, no card needed |
| OpenRouter + [Exa](https://exa.ai) key | Exa, from your machine | **free** up to ~$10 of searches/month (~1,400), no card needed |

The 🧰 Tools menu in the footer shows the current price of web search, and every
search block in an answer shows how many searches ran and what they cost. In the
same menu you choose what OpenRouter models search with (OpenRouter and its
engine, Tavily or Exa) and paste a Tavily or Exa key. If you pick Tavily or Exa
without a key, OpenRouter models don't search at all rather than falling back
to paid search. Keys can also go in the config (`tavily_api_key`,
`exa_api_key`) or the environment (`TAVILY_API_KEY`, `EXA_API_KEY`). Engine prices for
`openrouter_web_search` are on [OpenRouter's page](https://openrouter.ai/docs/features/web-search).

OpenRouter models get tools only if they support tool calling. Claude gets the
local tools through a small built-in MCP server (`python -m btw_llm.mcp`).

## 🎯 Use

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

## ⚙️ Configure

Everything works without a config file. To change settings, copy
[`config.example.toml`](config.example.toml) to `~/.config/btw-llm/config.toml`
and edit it; it documents every option. If you put API keys in it, make it
private with `chmod 600 ~/.config/btw-llm/config.toml`. The OpenRouter key can also come from
the `OPENROUTER_API_KEY` environment variable.

Using only OpenRouter? Pick a model once in the picker (it's remembered), or set
a default like `model = "or:deepseek/deepseek-v4.1-flash"` in the config.

## 🔍 How it works

- **Claude** runs as `claude -p` in stream-json mode with all tools, MCP servers,
  user settings and session persistence disabled, so it is a plain chat on your
  subscription and conversations aren't saved locally. It counts toward your
  subscription's usage limits like any Claude Code use.
- **OpenRouter** is called directly over its streaming chat API. The model list
  is cached for 6 hours in `~/.cache/btw-llm/`. Speeds shown with `~` are
  OpenRouter's 30-minute stats; the others are measured from your own requests.
- When you switch between models mid-chat, a fresh Claude process gets the
  earlier turns replayed as text, so context carries over in both directions.
- Settings made in the app (last model, reasoning levels, tools, web search
  provider and any Tavily/Exa key you paste) and measured speeds are kept in
  `~/.local/state/btw-llm/state.json`. Like the config file, it stores keys in
  plain text, readable only by your user.

## 🩺 Troubleshooting

- **Window opens off-center**: Wayland doesn't let apps place their own
  windows, so the desktop decides. On GNOME,
  `gsettings set org.gnome.mutter center-new-windows true` fixes it.
- **Claude answers with a login error**: run `claude` once in a terminal and log in.
- **"WebKit's sandbox can't start"** (or a crash mentioning `bwrap: setting up
  uid map: Permission denied`): your system blocks unprivileged user namespaces,
  which the bubblewrap sandbox of WebKitGTK (the part that draws the UI) needs.
  Ubuntu 23.10 and newer do this by default via AppArmor. The Python tool uses
  the same sandbox and is hidden in that case. Options, from narrowest to
  broadest:
  1. **Allow it for this app only** with an AppArmor profile that grants
     `userns` to btw-llm, as Ubuntu's AppArmor maintainers recommend; see
     [Ubuntu's notes on the restriction](https://ubuntu.com/blog/ubuntu-23-10-restricted-unprivileged-user-namespaces).
     Don't add a generic profile for `/usr/bin/bwrap`: it lets any program
     bypass the restriction, and it can clash with Ubuntu's own profiles.
  2. **Turn WebKit's sandbox off for btw-llm only** with `webkit_sandbox = false`
     in the config. btw-llm's view only shows its own page and model output
     with HTML escaped (links open in your browser), so the exposure is small,
     but it is a real reduction in protection. The Python tool stays off.
  3. **Last resort:** `sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0`
     lifts the restriction for *every* program on the machine until reboot.
     It's how the CI machine runs, but it weakens your whole system, so
     prefer the options above.
- **Debugging the UI**: `BTW_DEBUG=1 btw-llm` enables the WebKit inspector
  (right-click → Inspect).

## 🛠️ Development

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/btw-llm          # run it
.venv/bin/pytest           # tests
.venv/bin/ruff check .     # lint
```

CI runs the tests and lint on every push, builds the package and starts the app
headless.

```
btw_llm/
  app.py         window, conversation flow, clipboard
  claude.py      claude CLI session
  openrouter.py  OpenRouter catalog, stats, streaming chat
  content.py     attachments and message formats
  render.py      Markdown → HTML
  config.py      config, state, paths
  tools.py       local tools (calculator, sandboxed Python)
  mcp.py         MCP server exposing them to Claude Code
  ui.html        the whole UI (HTML/CSS/JS)
tests/           pytest suite
```

## 📄 License

[GPL-3.0-or-later](LICENSE)
