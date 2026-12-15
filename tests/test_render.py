from btw_llm.render import pygments_css, render_markdown


def test_basic_markdown():
    html = render_markdown("**bold** and `code`\n\n- one\n- two")
    assert "<strong>bold</strong>" in html
    assert "<code>code</code>" in html
    assert html.count("<li>") == 2


def test_code_block_gets_header_copy_button_and_highlighting():
    html = render_markdown("```python\nprint('hi')\n```")
    assert '<div class="code">' in html
    assert "<span>python</span>" in html
    assert 'data-copy="code"' in html
    assert '<span class="nb">print</span>' in html  # Pygments token classes


def test_unknown_language_falls_back_to_plain_text():
    html = render_markdown("```notalanguage\nx = 1\n```")
    assert "<span>notalanguage</span>" in html
    assert "x = 1" in html


def test_dangling_fence_renders_as_code_while_streaming():
    html = render_markdown("Run this:\n\n```text\nls -la")
    assert '<div class="code">' in html
    assert "ls -la" in html


def test_raw_html_from_the_model_is_escaped():
    html = render_markdown('<img src=x onerror="alert(1)">\n\nhi <script>alert(1)</script>')
    assert "<img" not in html
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_tables():
    html = render_markdown("| a | b |\n|---|---|\n| 1 | 2 |")
    assert "<table>" in html and "<td>2</td>" in html


def test_pygments_css_covers_both_themes():
    css = pygments_css()
    assert ".dark .code pre" in css and ".light .code pre" in css
