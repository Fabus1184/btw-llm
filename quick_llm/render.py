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
