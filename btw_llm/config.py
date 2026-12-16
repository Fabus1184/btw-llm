"""Paths, user configuration and persisted UI state."""

import json
import os
import sys
import tomllib
from pathlib import Path

from gi.repository import GLib

from .openrouter import DEFAULT_SEARCH_PARAMS

APP_ID = "io.github.Fabus1184.BtwLLM"
CONFIG_PATH = Path(GLib.get_user_config_dir()) / "btw-llm" / "config.toml"
CACHE_DIR = Path(GLib.get_user_cache_dir()) / "btw-llm"
STATE_PATH = Path(GLib.get_user_state_dir()) / "btw-llm" / "state.json"

DEFAULT_CONFIG = {
    "model": "haiku",
    "models": ["haiku", "sonnet", "opus"],
    "effort": "",
    "system_prompt": (
        "You are a quick-answer assistant in a desktop popup. "
        "Give the answer first, concisely, without greetings or restating the question. "
        "Write complete sentences. Use Markdown when it helps and tag fenced code blocks "
        "with a language. Go into depth only when the question needs it."
    ),
    "width": 780,
    "height": 600,
    "claude_path": "claude",
    "extra_args": [],
    "openrouter_api_key": "",
    # Merged into every OpenRouter request body, e.g. {reasoning = {effort = "low"}}
    "openrouter_extra": {},
    # Web search for OpenRouter models: "auto" uses your Tavily or Exa key if set
    # (free monthly quotas), else OpenRouter's paid server-side search.
    "web_search": "auto",
    "tavily_api_key": "",
    "exa_api_key": "",
    # Parameters for OpenRouter's search, see openrouter.ai/docs/features/web-search
    "openrouter_web_search": DEFAULT_SEARCH_PARAMS,
    # Pasted plain text up to this size goes into the prompt; anything bigger,
    # or text copied with formatting (editors, browsers), becomes an attachment.
    "paste_inline_max_chars": 1500,
    "paste_inline_max_lines": 25,
    # WebKit sandboxes the page that draws the UI with bubblewrap. Only if your system
    # blocks that (see README, Troubleshooting) and you accept the trade-off, set this to
    # false to run btw-llm's web view without the sandbox. It only ever shows its own
    # page and escaped model output, never web pages.
    "webkit_sandbox": True,
}

KNOWN_MODELS = {
    "haiku": ("Claude Haiku", "Fastest, great for quick questions"),
    "sonnet": ("Claude Sonnet", "Balanced speed and smarts"),
    "opus": ("Claude Opus", "Most capable, a bit slower"),
    "fable": ("Claude Fable", "Newest frontier model"),
}


def normalize_model(m):
    """Config entries are an alias string or a {id, name, desc} table."""
    if isinstance(m, str):
        m = {"id": m}
    name, desc = KNOWN_MODELS.get(m["id"], (m["id"], ""))
    return {"id": m["id"], "name": m.get("name", name), "desc": m.get("desc", desc)}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "rb") as f:
                cfg.update(tomllib.load(f))
        except (OSError, tomllib.TOMLDecodeError) as e:  # keep running on defaults
            print(f"btw-llm: ignoring broken config {CONFIG_PATH}: {e}", file=sys.stderr)
    cfg["models"] = [normalize_model(m) for m in cfg["models"]]
    ids = [m["id"] for m in cfg["models"]]
    if not cfg["model"].startswith("or:") and cfg["model"] not in ids:
        cfg["models"].insert(0, normalize_model(cfg["model"]))
    if not cfg["models"]:
        cfg["models"] = [normalize_model("haiku")]
    for key in ("openrouter_api_key", "tavily_api_key", "exa_api_key"):
        cfg[key] = cfg[key] or os.environ.get(key.upper(), "")
    return cfg


def model_ref(model):
    """Selected models are "claude:<alias>" or "or:<openrouter id>"."""
    return model if model.startswith(("claude:", "or:")) else f"claude:{model}"


def load_state():
    try:
        return json.loads(STATE_PATH.read_text())
    except (OSError, ValueError):
        return {}


def save_state(state):
    """Write the state file readable only by the user; it may hold API keys."""
    try:
        STATE_PATH.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = STATE_PATH.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(state, indent=1))
        os.chmod(tmp, 0o600)
        os.replace(tmp, STATE_PATH)
    except OSError:
        pass
