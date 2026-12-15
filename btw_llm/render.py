"""Markdown to HTML for answers, with Pygments highlighting and copyable code blocks."""

import html
import re

import markdown
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.util import ClassNotFound

_FENCE_RE = re.compile(r"^\s{0,3}(```|~~~)", re.M)
_CODE_RE = re.compile(r'<pre><code(?: class="language-([^"]+)")?>(.*?)</code></pre>', re.S)
_FORMATTER = HtmlFormatter(nowrap=True)


def _new_md():
    md = markdown.Markdown(extensions=["fenced_code", "tables", "sane_lists"])
    # Never pass model-generated raw HTML through to the page.
    md.preprocessors.deregister("html_block")
    md.inlinePatterns.deregister("html")
    return md


def _code_block(m):
    lang = html.unescape(m.group(1) or "")
    code = html.unescape(m.group(2))
    try:
        lexer = get_lexer_by_name(lang) if lang else TextLexer()
    except ClassNotFound:
        lexer = TextLexer()
    body = highlight(code, lexer, _FORMATTER)
    label = html.escape(lang or "text")
    return (
        f'<div class="code"><div class="code-h"><span>{label}</span>'
        f'<button class="copy" data-copy="code">Copy</button></div>'
        f"<pre><code>{body}</code></pre></div>"
    )


def render_markdown(text):
    # Close a dangling fence while streaming so partial code renders as code.
    if len(_FENCE_RE.findall(text)) % 2:
        text += "\n```"
    return _CODE_RE.sub(_code_block, _new_md().convert(text))


def pygments_css():
    dark = HtmlFormatter(style="github-dark").get_style_defs(".dark .code pre")
    light = HtmlFormatter(style="default").get_style_defs(".light .code pre")
    return dark + "\n" + light


# ---- tool calls

TOOL_META = {  # icon, while running, when done
    "web": ("🔍", "Searching the web", "Searched the web"),
    "calculator": ("🧮", "Calculating", "Calculated"),
    "python": ("🐍", "Running Python", "Ran Python"),
}
_PY_FORMATTER = HtmlFormatter(nowrap=True)


def render_answer(parts):
    """An answer is a list of {"type": "text", "md"} and {"type": "tool", ...} parts."""
    return "".join(render_markdown(p["md"]) if p["type"] == "text" else render_tool(p) for p in parts)


def _link(src):
    url = src.get("url", "")
    if not url.startswith(("http://", "https://")):
        return ""
    title = src.get("title") or url
    host = url.split("/")[2].removeprefix("www.")
    return (f'<li><a href="{html.escape(url)}">{html.escape(title)}</a>'
            f' <span class="host">{html.escape(host)}</span></li>')


def render_tool(p):
    tool, status, args = p["tool"], p["status"], p.get("input") or {}
    icon, running, done = TOOL_META.get(p["tool"], ("🛠️", f"Using {p['name']}", f"Used {p['name']}"))
    label = {"running": running + "…", "error": done + " (failed)"}.get(status, done)
    detail, body = "", ""
    result = p.get("result") or ""
    if tool == "web":
        if args.get("query"):
            detail = f'“{html.escape(args["query"])}”'
        sources = [s for s in p.get("sources") or [] if s.get("url", "").startswith(("http://", "https://"))]
        if sources:
            detail += f' <span class="muted">· {len(sources)} source{"s" * (len(sources) != 1)}</span>'
            body = '<ul class="sources">' + "".join(_link(s) for s in sources[:12]) + "</ul>"
        if p.get("note"):
            detail += f' <span class="muted">· {html.escape(p["note"])}</span>'
    elif tool == "calculator":
        expr = html.escape(args.get("expression", ""))
        detail = f"<code>{expr}</code>"
        if result and status == "done":
            detail += f' = <code class="result">{html.escape(result)}</code>'
    elif tool == "python":
        code = args.get("code", "")
        lines = code.count("\n") + 1 if code else 0
        detail = f'<span class="muted">{lines} line{"s" * (lines != 1)}</span>' if code else ""
        if code:
            body = ('<div class="code"><div class="code-h"><span>python</span>'
                    '<button class="copy" data-copy="code">Copy</button></div>'
                    f"<pre><code>{highlight(code, get_lexer_by_name('python'), _PY_FORMATTER)}"
                    "</code></pre></div>")
    else:
        detail = f"<code>{html.escape(str(args))[:200]}</code>" if args else ""
    if result and (tool not in ("web", "calculator") or status == "error"):
        body += f'<pre class="out">{html.escape(result[:4000])}</pre>'
    spin = '<span class="spin"></span>' if status == "running" else ""
    tag = "details" if body else "div"
    summary = (f'<span class="ti">{icon}</span>{spin}<span class="tl">{label}</span>'
               f'<span class="td">{detail}</span>')
    head = f"<summary>{summary}</summary>" if body else f'<div class="tool-head">{summary}</div>'
    return (f'<{tag} class="tool {status}" data-tid="{html.escape(p["id"])}">{head}'
            f'{f"<div class=tool-body>{body}</div>" if body else ""}</{tag}>')
