"""Local tools the models can call, shared by both backends.

OpenRouter models get them as function tools (the app runs the tool loop);
Claude gets them through a small MCP server (see mcp.py). Web search is not
here: each backend has its own (Claude Code's WebSearch, OpenRouter's
openrouter:web_search server tool).

Kept free of GTK imports so the MCP server starts fast.
"""

import functools
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request

MAX_OUTPUT = 20_000


class Tool:
    name = ""
    description = ""
    schema = {}
    timeout = 10

    def available(self):
        return True

    def run(self, args):
        raise NotImplementedError


class Calculator(Tool):
    name = "calculator"
    description = (
        "Evaluate math, unit and currency conversions, dates and percentages exactly with "
        "qalc (libqalculate). Input examples: '17.3 kg to lb', 'sqrt(2)^10', "
        "'5% of 230', '2026-12-24 - today'. Use it instead of doing arithmetic in your head."
    )
    schema = {
        "type": "object",
        "properties": {"expression": {"type": "string", "description": "Expression for qalc"}},
        "required": ["expression"],
    }

    def available(self):
        return shutil.which("qalc") is not None

    def run(self, args):
        result = subprocess.run(
            ["qalc", "-t", "--", args["expression"]],
            capture_output=True, text=True, timeout=self.timeout,
        )
        return (result.stdout or result.stderr).strip() or "(no result)"


class Python(Tool):
    name = "python"
    description = (
        "Run a Python 3 script and get its stdout/stderr. It runs in a sandbox: no network, "
        "no access to the user's files, a fresh empty working directory, 20 s time limit. "
        "Print what you want to see. Use it for computation, data processing or checking "
        "code, not for anything that needs the internet or the user's files."
    )
    schema = {
        "type": "object",
        "properties": {"code": {"type": "string", "description": "Python 3 source to run"}},
        "required": ["code"],
    }
    timeout = 20

    def available(self):
        return shutil.which("python3") is not None and sandbox_works()

    def run(self, args):
        cmd = [*sandbox_argv(), "python3", "-I", "-c", args["code"]]
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout,
                                    preexec_fn=_limit_resources)
        except subprocess.TimeoutExpired:
            return f"Timed out after {self.timeout} s."
        out = result.stdout
        if result.stderr:
            out += ("\n" if out else "") + result.stderr
        if result.returncode:
            out += f"\n(exit code {result.returncode})"
        return out.strip() or "(no output)"


class WebSearch(Tool):
    """Web search through your own Tavily or Exa key (both have free monthly quotas)."""

    name = "web_search"
    description = (
        "Search the web for current or niche information. Returns titles, URLs and text "
        "snippets of the top results. Use specific queries; cite the URLs you rely on."
    )
    schema = {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "Search query"}},
        "required": ["query"],
    }
    timeout = 20

    def __init__(self, provider, key):
        self.provider, self.key = provider, key

    def search(self, query):
        if self.provider == "tavily":
            url, headers = "https://api.tavily.com/search", {"Authorization": f"Bearer {self.key}"}
            body = {"query": query, "max_results": 5, "search_depth": "basic"}
        else:
            url, headers = "https://api.exa.ai/search", {"x-api-key": self.key}
            body = {"query": query, "type": "auto", "numResults": 5,
                    "contents": {"highlights": {"maxCharacters": 600}}}
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
            **headers, "Content-Type": "application/json", "User-Agent": "btw-llm"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            results = json.load(r).get("results") or []
        return [{"title": x.get("title") or x.get("url", ""), "url": x.get("url", ""),
                 "snippet": x.get("content") or " … ".join(x.get("highlights") or [])}
                for x in results]

    def run(self, args):
        try:
            results = self.search(args["query"])
        except urllib.error.HTTPError as e:
            raise OSError(f"{self.provider} returned HTTP {e.code}") from e
        if not results:
            return "No results."
        return "\n\n".join(f"[{i}] {r['title']}\nURL: {r['url']}\n{r['snippet'].strip()}"
                           for i, r in enumerate(results, 1))


def result_links(text):
    """Sources from a WebSearch.run() result, for the UI."""
    links, title = [], ""
    for line in (text or "").splitlines():
        if line.startswith("[") and "] " in line:
            title = line.split("] ", 1)[1]
        elif line.startswith("URL: "):
            links.append({"url": line[5:].strip(), "title": title})
    return links


@functools.cache
def sandbox_works():
    """Whether bubblewrap can create its namespaces here. Some systems (Ubuntu 23.10+
    by default) block unprivileged user namespaces, which bubblewrap needs."""
    if shutil.which("bwrap") is None:
        return False
    try:
        probe = subprocess.run(["bwrap", "--unshare-user", "--ro-bind", "/", "/", "true"],
                               capture_output=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return probe.returncode == 0


def sandbox_argv():
    """bubblewrap: read-only system, private /tmp as home, no network or user files."""
    argv = ["bwrap", "--ro-bind", "/usr", "/usr", "--ro-bind", "/etc", "/etc"]
    for d in ("bin", "sbin", "lib", "lib64", "lib32"):
        path = "/" + d
        if os.path.islink(path):
            argv += ["--symlink", os.readlink(path), path]
        elif os.path.isdir(path):
            argv += ["--ro-bind", path, path]
    argv += [
        "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--chdir", "/tmp",
        "--unshare-all", "--die-with-parent", "--new-session",
        "--clearenv", "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "HOME", "/tmp",
        "--setenv", "LANG", "C.UTF-8",
    ]
    return argv


def _limit_resources():
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))  # 2 GiB address space
    resource.setrlimit(resource.RLIMIT_FSIZE, (100 << 20, 100 << 20))  # 100 MiB files


LOCAL_TOOLS = {t.name: t for t in (Calculator(), Python())}


def available_ids():
    """Tool ids usable on this machine (web search is always offered)."""
    return ["web"] + [name for name, t in LOCAL_TOOLS.items() if t.available()]


def run_tool(name, args, extra=None):
    """Run a local tool; returns (text, is_error). extra: {name: Tool} beyond LOCAL_TOOLS."""
    tool = (extra or {}).get(name) or LOCAL_TOOLS.get(name)
    if not tool or not tool.available():
        return f"Unknown or unavailable tool: {name}", True
    try:
        text = tool.run(args)
    except (KeyError, TypeError):
        return f"Bad arguments for {name}: {args!r}", True
    except (OSError, subprocess.SubprocessError) as e:
        return f"{name} failed: {e}", True
    if len(text) > MAX_OUTPUT:
        text = text[:MAX_OUTPUT] + f"\n… (truncated, {len(text)} characters total)"
    return text, False


def openai_spec(tool):
    return {"type": "function", "function": {"name": tool.name, "description": tool.description,
                                             "parameters": tool.schema}}


def openai_specs(names):
    return [openai_spec(LOCAL_TOOLS[n]) for n in names if n in LOCAL_TOOLS]


def mcp_specs(names):
    return [{"name": n, "description": LOCAL_TOOLS[n].description, "inputSchema": LOCAL_TOOLS[n].schema}
            for n in names if n in LOCAL_TOOLS]


TOOLS_PROMPT = (
    "\n\nYou have tools. Use them only when they clearly help: web search for current or "
    "niche facts you aren't sure about, the calculator for exact math and conversions, "
    "Python for real computation. For questions you can answer reliably, answer directly."
)
