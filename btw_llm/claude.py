"""Claude backend: a `claude -p` process in stream-json mode, using the Claude subscription."""

import contextlib
import json
import sys
import uuid
from pathlib import Path

from gi.repository import Gio, GLib

from . import tools
from .config import CACHE_DIR

EFFORTS = ["low", "medium", "high", "xhigh", "max"]


class ClaudeSession:
    """One `claude -p` process = one conversation.

    Events arrive on the GTK main loop via on_event(dict); on_exit(session, stderr)
    fires if the process dies on its own.
    """

    def __init__(self, cfg, model, effort, tool_ids, on_event, on_exit):
        self.model = model
        self.effort = effort
        self.tool_ids = list(tool_ids)
        self.synced = 0  # number of history messages this process already knows
        self.on_event = on_event
        self.on_exit = on_exit
        self.cancel = Gio.Cancellable()
        self.alive = True
        self.stderr_lines = []

        argv = [
            cfg["claude_path"], "-p",
            "--model", model,
            *tool_args(self.tool_ids),
            "--strict-mcp-config",
            "--setting-sources", "",
            "--no-session-persistence",
            "--disable-slash-commands",
            "--system-prompt", cfg["system_prompt"] + (tools.TOOLS_PROMPT if self.tool_ids else ""),
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            "--include-partial-messages",
            "--verbose",
        ]
        if effort:
            argv += ["--effort", effort]
        argv += list(cfg.get("extra_args", []))

        # Run outside any project so no CLAUDE.md or project settings get picked up.
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        launcher = Gio.SubprocessLauncher.new(
            Gio.SubprocessFlags.STDIN_PIPE
            | Gio.SubprocessFlags.STDOUT_PIPE
            | Gio.SubprocessFlags.STDERR_PIPE
        )
        launcher.set_cwd(str(CACHE_DIR))
        self.proc = launcher.spawnv(argv)
        self.stdin = self.proc.get_stdin_pipe()
        self.stdout = Gio.DataInputStream.new(self.proc.get_stdout_pipe())
        self.stderr = Gio.DataInputStream.new(self.proc.get_stderr_pipe())
        self._read(self.stdout, self._on_line)
        self._read(self.stderr, self._on_err)
        self.proc.wait_async(self.cancel, self._on_wait)

    def _read(self, stream, callback):
        stream.read_line_async(GLib.PRIORITY_DEFAULT, self.cancel, callback)

    def _finish_line(self, stream, res):
        try:
            line, _ = stream.read_line_finish_utf8(res)
        except GLib.Error:
            return None
        return line

    def _on_line(self, stream, res):
        line = self._finish_line(stream, res)
        if line is None:
            return
        try:
            event = json.loads(line) if line.strip() else None
        except json.JSONDecodeError:
            event = None
        if event is not None:
            self.on_event(event)
        self._read(stream, self._on_line)

    def _on_err(self, stream, res):
        line = self._finish_line(stream, res)
        if line is None:
            return
        self.stderr_lines = (self.stderr_lines + [line])[-20:]
        self._read(stream, self._on_err)

    def _on_wait(self, proc, res):
        with contextlib.suppress(GLib.Error):
            proc.wait_finish(res)
        self.alive = False
        if not self.cancel.is_cancelled():
            self.on_exit(self, "\n".join(self.stderr_lines).strip())

    def _write(self, obj):
        self.stdin.write_all((json.dumps(obj) + "\n").encode(), None)
        self.stdin.flush(None)

    def _control(self, request):
        self._write({"type": "control_request", "request_id": uuid.uuid4().hex, "request": request})

    def send(self, content):
        self._write({"type": "user", "message": {"role": "user", "content": content}})

    def set_model(self, model):
        """Switch model in place; the conversation keeps its context."""
        self.model = model
        self._control({"subtype": "set_model", "model": model})

    def interrupt(self):
        self._control({"subtype": "interrupt"})

    def close(self):
        self.cancel.cancel()
        if self.alive:
            self.proc.force_exit()


def tool_args(tool_ids):
    """CLI flags offering web search (Claude Code's own) and our local tools (via MCP)."""
    builtin = ["WebSearch"] if "web" in tool_ids else []
    local = [t for t in tool_ids if t in tools.LOCAL_TOOLS]
    args = ["--tools", ",".join(builtin)]
    if local:
        package_root = str(Path(__file__).resolve().parent.parent)
        server = {"command": sys.executable, "args": ["-m", "btw_llm.mcp", *local],
                  "env": {"PYTHONPATH": package_root}}
        args += ["--mcp-config", json.dumps({"mcpServers": {"btw": server}})]
    allowed = builtin + [f"mcp__btw__{t}" for t in local]
    if allowed:
        # Pre-approve exactly these; anything else would need a prompt, which is denied.
        args += ["--allowedTools", *allowed, "--permission-prompts", "none"]
    return args


def tool_id(name):
    """Map a Claude Code tool name to our tool id."""
    if name == "WebSearch":
        return "web"
    return name.removeprefix("mcp__btw__")
