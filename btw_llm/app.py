"""The window and conversation logic.

The UI is a single HTML page in a WebKit view. The page talks to Python with
`postMessage` (see on_js_message); Python drives the page by calling its JS
functions (see call).
"""

import json
import os
import shutil
import sys
import uuid
from pathlib import Path

from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk, WebKit

from . import claude, content, openrouter
from .config import APP_ID, CACHE_DIR, load_config, load_state, model_ref, save_state
from .render import pygments_css, render_markdown

UI_PAGE = Path(__file__).resolve().parent / "ui.html"
DEBUG = bool(os.environ.get("BTW_DEBUG"))


def _now():
    return GLib.get_monotonic_time() / 1e6


class BtwLLM(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.cfg = load_config()
        self.state = load_state()
        self.claude_ids = [m["id"] for m in self.cfg["models"]]
        # Claude needs the Claude Code CLI; OpenRouter-only setups work without it.
        self.has_claude = shutil.which(self.cfg["claude_path"]) is not None
        self.model = model_ref(self.state.get("model") or self.cfg["model"])
        if self.model.startswith("claude:") and self.model[7:] not in self.claude_ids:
            self.model = model_ref(self.cfg["model"])
        # A claude process is kept warm even while an OpenRouter model is selected.
        self.claude_model = self.model[7:] if self.model.startswith("claude:") else self.claude_ids[0]
        self.win = None
        self.webview = None
        self.shown = False
        self.session = None  # claude.ClaudeSession
        self.stream = None  # openrouter.ChatStream of the running turn
        self.catalog = None  # openrouter.Catalog
        self.history = []  # finished turns [{"role", "content"}], shared by all models
        self.attachments = []
        self.page_ready = False
        self.pending_js = []
        self.reset_turn()

    def reset_turn(self):
        self.busy = False
        self.answer_id = None
        self.answer_md = ""
        self.render_source = 0
        self.turn_content = ""
        self.turn_model = None
        self.thinking = False
        self.t_send = self.t_first = 0

    # ---- lifecycle

    def do_startup(self):
        Adw.Application.do_startup(self)
        self.build_window()
        self.new_session()
        self.catalog = openrouter.Catalog(CACHE_DIR, self.cfg["openrouter_api_key"], self.push_catalog)
        self.push_catalog()

    def do_activate(self):
        # The first launch opens the window; launching again while focused closes it.
        if self.shown and self.win.is_active():
            self.close()
        else:
            self.shown = True
            self.win.present()
            self.webview.grab_focus()
            self.js("focusInput()")

    def close(self):
        """Closing ends the conversation and the app; nothing stays in the background."""
        self.win.set_visible(False)
        self.stop_stream()
        if self.session:
            self.session.close()
        self.quit()

    # ---- window and page

    def build_window(self):
        self.win = Adw.ApplicationWindow(application=self, title="btw-llm")
        self.win.set_default_size(self.cfg["width"], self.cfg["height"])
        self.win.connect("close-request", lambda w: (self.close(), True)[1])
        self.win.add_css_class("btw-llm")

        css = Gtk.CssProvider()
        css.load_from_string("window.btw-llm { border-radius: 16px; }")
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        ucm = WebKit.UserContentManager()
        ucm.register_script_message_handler("ql", None)
        ucm.connect("script-message-received::ql", self.on_js_message)

        self.webview = WebKit.WebView(user_content_manager=ucm)
        self.webview.set_background_color(Gdk.RGBA(0, 0, 0, 0))
        settings = self.webview.get_settings()
        settings.set_enable_developer_extras(DEBUG)
        settings.set_enable_back_forward_navigation_gestures(False)
        self.webview.connect("decide-policy", self.on_decide_policy)
        self.webview.connect("context-menu", lambda *a: not DEBUG)
        self.webview.connect("load-changed", self.on_load_changed)
        page = UI_PAGE.read_text().replace("/*PYGMENTS*/", pygments_css())
        self.webview.load_html(page, "btw-llm://app/")
        self.win.set_content(self.webview)

        Adw.StyleManager.get_default().connect("notify::dark", lambda *a: self.push_theme())

    def on_load_changed(self, view, event):
        if event == WebKit.LoadEvent.FINISHED:
            self.page_ready = True
            self.push_theme()
            self.push_status()
            for script in self.pending_js:
                self.js(script)
            self.pending_js.clear()
            self.js("focusInput()")

    def on_decide_policy(self, view, decision, kind):
        if kind in (WebKit.PolicyDecisionType.NAVIGATION_ACTION,
                    WebKit.PolicyDecisionType.NEW_WINDOW_ACTION):
            uri = decision.get_navigation_action().get_request().get_uri()
            if uri.startswith("btw-llm://app/") or uri == "about:blank":
                return False
            decision.ignore()
            self.open_uri(uri)
            return True
        return False

    def open_uri(self, uri):
        if uri.startswith(("http://", "https://", "mailto:")):
            Gtk.UriLauncher.new(uri).launch(self.win, None, None)

    def js(self, script):
        if not self.page_ready:
            self.pending_js.append(script)
            return
        self.webview.evaluate_javascript(script, -1, None, None, None, None, None)

    def call(self, fn, *args):
        """Call a JS function on the page with JSON-encoded arguments."""
        self.js(f"{fn}({', '.join(json.dumps(a) for a in args)})")

    def push_theme(self):
        self.call("setTheme", Adw.StyleManager.get_default().get_dark())

    def push_status(self):
        self.call("setStatus", self.model, self.busy, {
            "claude": self.cfg["models"],
            "claudeEfforts": claude.EFFORTS,
            "hasClaude": self.has_claude,
            "hasKey": bool(self.cfg["openrouter_api_key"]),
            "recent": self.state.get("recent_or", []),
            "speed": self.state.get("speed", {}),
            "effort": self.state.get("effort", {}),
        })

    def push_catalog(self):
        if self.catalog:
            self.call("setCatalog", self.catalog.models)
            self.call("setStats", self.catalog.known_stats())

    def on_js_message(self, ucm, value):
        try:
            msg = json.loads(value.to_string())
        except (json.JSONDecodeError, TypeError):
            return
        kind = msg.get("type")
        if kind == "send":
            self.send(msg.get("text", ""))
        elif kind == "stop":
            self.stop()
        elif kind == "new":
            self.new_chat()
        elif kind == "hide":
            self.close()
        elif kind == "copy":
            Gdk.Display.get_default().get_clipboard().set(msg.get("text", ""))
        elif kind == "open":
            self.open_uri(msg.get("url", ""))
        elif kind == "paste":
            self.paste()
        elif kind == "remove-att":
            self.attachments = [a for a in self.attachments if a["id"] != msg.get("id")]
        elif kind == "set-model":
            self.set_model(msg.get("model", ""))
        elif kind == "set-effort":
            self.set_effort(msg.get("model", ""), msg.get("effort", ""))
        elif kind == "stats" and self.catalog:
            self.catalog.fetch_stats(msg.get("ids", [])[:40], lambda st: self.call("setStats", st))

    # ---- clipboard and attachments

    def paste(self):
        cb = Gdk.Display.get_default().get_clipboard()
        formats = cb.get_formats()
        mimes = set(formats.get_mime_types() or [])
        gtypes = formats.get_gtypes() or []
        # Image data wins (browsers also offer a URL); then copied files (file manager).
        if (any(g.is_a(Gdk.Texture.__gtype__) for g in gtypes)
                or any(m.startswith("image/") for m in mimes)):
            cb.read_texture_async(None, self.on_paste_image)
        elif formats.contain_gtype(Gdk.FileList.__gtype__) or "text/uri-list" in mimes:
            cb.read_value_async(Gdk.FileList.__gtype__, GLib.PRIORITY_DEFAULT, None,
                                self.on_paste_files)
        else:
            cb.read_text_async(None, self.on_paste_text, content.is_plain_text(mimes))

    def on_paste_text(self, cb, res, plain):
        try:
            text = cb.read_text_finish(res)
        except GLib.Error:
            return
        if not text:
            return
        short = (len(text) <= self.cfg["paste_inline_max_chars"]
                 and text.count("\n") < self.cfg["paste_inline_max_lines"])
        if plain and short:
            self.call("insertText", text)
        else:
            self.add_attachment(content.text_attachment(text, "pasted text"))

    def on_paste_image(self, cb, res):
        try:
            texture = cb.read_texture_finish(res)
        except GLib.Error as e:
            return self.call("flashError", f"Couldn't read the image: {e.message}")
        loader = GdkPixbuf.PixbufLoader.new_with_type("png")
        loader.write(texture.save_to_png_bytes().get_data())
        loader.close()
        self.add_attachment(content.image_attachment(loader.get_pixbuf(), "pasted image"))

    def on_paste_files(self, cb, res):
        try:
            files = cb.read_value_finish(res).get_files()
        except (GLib.Error, AttributeError):
            return
        for f in files:
            path = Path(f.get_path() or "")
            if not path.is_file():
                continue
            try:
                if path.suffix.lower() in content.IMAGE_EXTS:
                    pb = GdkPixbuf.Pixbuf.new_from_file(str(path))
                    pb = pb.apply_embedded_orientation() or pb
                    self.add_attachment(content.image_attachment(pb, path.name))
                elif path.stat().st_size <= content.MAX_TEXT_FILE_BYTES:
                    self.add_attachment(content.text_attachment(path.read_text(encoding="utf-8"),
                                                                path.name))
                else:
                    self.call("flashError", f"{path.name} is too large to attach.")
            except (UnicodeDecodeError, GLib.Error, OSError):
                self.call("flashError", f"Can't attach {path.name}: only images and text files work.")

    def add_attachment(self, att):
        att["id"] = uuid.uuid4().hex[:8]
        self.attachments.append(att)
        self.call("addAttachment", content.summary(att))

    # ---- models and reasoning levels

    def effort_for(self, ref):
        default = self.cfg["effort"] if ref.startswith("claude:") else ""
        return self.state.get("effort", {}).get(ref, default)

    def claude_effort(self):
        return self.effort_for("claude:" + self.claude_model)

    def set_model(self, ref):
        provider, _, mid = ref.partition(":")
        if ref == self.model:
            return
        if provider == "claude":
            if mid not in self.claude_ids:
                return
        elif provider == "or":
            if self.catalog and self.catalog.by_id and mid not in self.catalog.by_id:
                return
        else:
            return
        self.model = ref
        self.state["model"] = ref
        if provider == "or":
            recent = [r for r in self.state.get("recent_or", []) if r != mid]
            self.state["recent_or"] = [mid, *recent][:8]
        else:
            self.claude_model = mid
            # Switch in place so the conversation keeps its context; a different
            # reasoning level needs a fresh process (see send_claude).
            if self.session and self.session.alive and self.session.effort == self.claude_effort():
                try:
                    self.session.set_model(mid)
                except GLib.Error:
                    self.new_session()
            elif not self.busy:
                self.new_session()
        save_state(self.state)
        self.push_status()

    def set_effort(self, ref, level):
        efforts = self.state.setdefault("effort", {})
        if level:
            efforts[ref] = level
        else:
            efforts.pop(ref, None)
        save_state(self.state)
        # The CLI takes the effort at launch, so restart the warm process now;
        # it gets the conversation so far replayed with the next question.
        if (ref == "claude:" + self.claude_model and self.session and not self.busy
                and self.session.effort != self.claude_effort()):
            self.new_session()
        self.push_status()

    # ---- conversation

    def new_session(self):
        if self.session:
            self.session.close()
            self.session = None
        if not self.has_claude:
            return
        try:
            self.session = claude.ClaudeSession(self.cfg, self.claude_model, self.claude_effort(),
                                                self.on_claude_event, self.on_claude_exit)
        except GLib.Error as e:
            self.session = None
            self.call("showError", f"Could not start `{self.cfg['claude_path']}`: {e.message}")

    def new_chat(self):
        self.stop_stream()
        self.history = []
        self.attachments = []
        self.reset_turn()
        self.call("clearChat")
        self.new_session()
        self.push_status()

    def stop_stream(self):
        if self.stream:
            self.stream.stop()
            self.stream = None

    def stop(self):
        if not self.busy:
            return
        if self.turn_model.startswith("or:"):
            self.stop_stream()
            self.finish_turn(interrupted=True)
        elif self.session and self.session.alive:
            self.session.interrupt()

    def send(self, text):
        text = text.strip()
        atts = self.attachments
        if self.busy or not (text or atts):
            return
        if any(a["kind"] == "image" for a in atts) and self.model.startswith("or:") and self.catalog:
            info = self.catalog.by_id.get(self.model[3:])
            if info and not info["img"]:
                # Keep the prompt and attachments so another model can be picked.
                name = info["name"].split(": ", 1)[-1]
                return self.call("flashError", f"{name} can't read images — pick a model with image input.")
        self.attachments = []
        self.busy = True
        self.answer_id = uuid.uuid4().hex[:8]
        self.answer_md = ""
        self.thinking = False
        self.turn_content = content.user_content(text, atts)
        self.turn_model = self.model
        self.t_send, self.t_first = _now(), 0
        self.call("addTurn", self.answer_id, text, [content.summary(a) for a in atts])
        self.push_status()
        if self.model.startswith("or:"):
            self.send_openrouter(self.turn_content)
        else:
            self.send_claude(self.turn_content)

    def send_claude(self, message):
        s = self.session
        # A fresh process if it died, runs at another reasoning level, or missed
        # turns that other models answered after it had started talking.
        if (not s or not s.alive or s.effort != self.claude_effort()
                or 0 < s.synced < len(self.history)):
            self.new_session()
            s = self.session
            if not s:
                return self.finish_turn(error=(
                    "Claude models need Claude Code (the `claude` command), logged in with your "
                    "Claude subscription. Install it, or pick an OpenRouter model."
                    if not self.has_claude else "claude is not available"))
        try:
            if s.model != self.claude_model:
                s.set_model(self.claude_model)
            if s.synced < len(self.history):
                replay = content.transcript(self.history)
                if isinstance(message, str):
                    message = replay + message
                else:
                    message = [{"type": "text", "text": replay}, *message]
            s.send(message)
        except GLib.Error as e:
            self.finish_turn(error=f"Failed to talk to claude: {e.message}")

    def send_openrouter(self, message):
        key = self.cfg["openrouter_api_key"]
        if not key:
            return self.finish_turn(error=(
                "No OpenRouter key. Set openrouter_api_key in ~/.config/btw-llm/config.toml "
                "(or OPENROUTER_API_KEY)."))
        mid = self.model[3:]
        info = self.catalog.by_id.get(mid) if self.catalog else None
        messages = [
            {"role": "system", "content": self.cfg["system_prompt"]},
            *({"role": m["role"], "content": content.to_openai(m["content"])} for m in self.history),
            {"role": "user", "content": content.to_openai(message)},
        ]
        extra = {**self.cfg["openrouter_extra"],
                 **openrouter.reasoning_params(info, self.effort_for(self.model))}
        stream = None

        def done(err, usage):
            if stream is self.stream:  # ignore streams that were stopped or replaced
                self.stream = None
                self.finish_turn(error=err, usage=usage)

        stream = self.stream = openrouter.ChatStream(
            key, mid, messages, self.on_delta, self.on_reasoning, done, extra)

    def on_claude_event(self, ev):
        kind = ev.get("type")
        if kind == "stream_event":
            e = ev.get("event", {})
            if e.get("type") == "content_block_delta":
                delta = e.get("delta", {})
                if delta.get("type") == "text_delta":
                    self.on_delta(delta.get("text", ""))
                elif delta.get("type") == "thinking_delta":
                    self.on_reasoning()
            elif e.get("type") == "content_block_start" and self.answer_md:
                if e.get("content_block", {}).get("type") == "text":
                    self.answer_md += "\n\n"
        elif kind == "assistant" and self.busy and not self.answer_md:
            # Non-streamed text, e.g. CLI-side errors like auth problems.
            parts = ev.get("message", {}).get("content", [])
            text = "".join(p.get("text", "") for p in parts if p.get("type") == "text")
            if text:
                self.answer_md = text
                self.queue_render()
        elif kind == "result" and self.busy and self.turn_model.startswith("claude:"):
            err = None
            if ev.get("is_error"):
                err = ev.get("result") or ", ".join(ev.get("errors") or []) or ev.get("subtype")
                if err == self.answer_md:
                    err = None
            self.finish_turn(error=err, interrupted=ev.get("subtype") == "error_during_execution",
                             usage=ev.get("usage"))
            if self.session:
                self.session.synced = len(self.history)

    def on_claude_exit(self, session, stderr):
        if session is not self.session:
            return
        if self.busy and self.turn_model.startswith("claude:"):
            self.finish_turn(error=f"claude exited unexpectedly.\n\n{stderr}".strip())
        self.session = None
        # Respawn quietly so the next question is fast.
        GLib.timeout_add(500, lambda: (self.session is None and self.new_session(), False)[1])

    def on_reasoning(self):
        if self.busy and not self.thinking and not self.answer_md:
            self.thinking = True
            self.call("setThinking", self.answer_id)

    def on_delta(self, text):
        if not self.busy:
            return
        if not self.t_first:
            self.t_first = _now()
        self.answer_md += text
        self.queue_render()

    def queue_render(self):
        # Re-render at most ~30 times a second while streaming.
        if not self.render_source:
            self.render_source = GLib.timeout_add(33, self.flush_render)

    def flush_render(self, done=False):
        if self.render_source:
            if done:
                GLib.source_remove(self.render_source)
            self.render_source = 0
        if self.answer_id:
            self.call("setAnswer", self.answer_id, render_markdown(self.answer_md), self.answer_md, done)
        return False

    def finish_turn(self, error=None, interrupted=False, usage=None):
        if not self.busy:
            return
        self.flush_render(done=True)
        if error and not interrupted:
            self.call("showError", str(error), self.answer_id)
        if self.answer_md:
            self.history += [{"role": "user", "content": self.turn_content},
                             {"role": "assistant", "content": self.answer_md}]
        meta = self.record_speed(usage) if not (error or interrupted) else {}
        if usage and usage.get("cost") is not None and self.turn_model.startswith("or:"):
            meta["cost"] = usage["cost"]
        if meta:
            self.call("setMeta", self.answer_id, meta)
        self.busy = False
        self.push_status()

    def record_speed(self, usage):
        """Measure time to first token and tokens/s; keep a running average per model."""
        if not self.t_first:
            return {}
        usage = usage or {}
        ttft = self.t_first - self.t_send
        tokens = usage.get("completion_tokens") or usage.get("output_tokens") or len(self.answer_md) / 4
        generating = _now() - self.t_first
        tps = tokens / generating if generating > 0.25 and tokens > 20 else None

        def blend(old, new):
            return round(new if old is None else old * 0.6 + new * 0.4, 2)

        speeds = self.state.setdefault("speed", {})
        old = speeds.get(self.turn_model, {})
        speeds[self.turn_model] = {
            "ttft": blend(old.get("ttft"), ttft),
            "tps": blend(old.get("tps"), tps) if tps else old.get("tps"),
        }
        save_state(self.state)
        return {"ttft": round(ttft, 2), "tps": round(tps) if tps else None}


def main():
    return BtwLLM().run(sys.argv[:1])
