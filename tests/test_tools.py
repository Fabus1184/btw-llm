import json
import os
import shutil

import pytest

from btw_llm import mcp, tools
from btw_llm.claude import tool_args, tool_id
from btw_llm.content import search_links
from btw_llm.render import render_tool


def _sandbox_works():
    if not tools.LOCAL_TOOLS["python"].available():
        return False
    out, err = tools.run_tool("python", {"code": "print('ok')"})
    return not err and out == "ok"


sandbox = pytest.mark.skipif(not _sandbox_works(), reason="bubblewrap sandbox not usable here")


@pytest.mark.skipif(shutil.which("qalc") is None, reason="qalc not installed")
def test_calculator():
    out, err = tools.run_tool("calculator", {"expression": "2 + 2"})
    assert (out, err) == ("4", False)


@sandbox
def test_python_runs_code():
    out, err = tools.run_tool("python", {"code": "print(sum(range(10)))"})
    assert (out, err) == ("45", False)


@sandbox
def test_python_sandbox_has_no_network_and_no_home():
    out, _ = tools.run_tool("python", {"code": (
        "import os, socket\n"
        "print(os.path.exists('/home'))\n"
        "try:\n    socket.create_connection(('1.1.1.1', 443), 2)\n"
        "except OSError:\n    print('blocked')\n"
    )})
    assert out.splitlines() == ["False", "blocked"]


def test_unknown_tool_and_bad_arguments():
    assert tools.run_tool("rm_rf", {})[1] is True
    assert tools.run_tool("calculator", {"wrong": 1})[1] is True or shutil.which("qalc") is None


def test_specs():
    spec = tools.openai_specs(["calculator", "web"])
    assert [s["function"]["name"] for s in spec] == ["calculator"]
    assert tools.mcp_specs(["python"])[0]["inputSchema"]["required"] == ["code"]


def test_mcp_server_protocol():
    init = mcp.handle({"method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, ["calculator"])
    assert init["capabilities"] == {"tools": {}}
    listed = mcp.handle({"method": "tools/list"}, ["calculator"])
    assert [t["name"] for t in listed["tools"]] == ["calculator"]
    with pytest.raises(LookupError):
        mcp.handle({"method": "tools/call", "params": {"name": "python"}}, ["calculator"])
    with pytest.raises(LookupError):
        mcp.handle({"method": "nope"}, [])


def test_claude_tool_flags():
    assert tool_args([]) == ["--tools", ""]
    args = tool_args(["web", "calculator"])
    assert args[:2] == ["--tools", "WebSearch"]
    server = json.loads(args[args.index("--mcp-config") + 1])["mcpServers"]["btw"]
    assert server["args"][-2:] == ["btw_llm.mcp", "calculator"]
    assert args[args.index("--allowedTools") + 1:args.index("--permission-prompts")] == [
        "WebSearch", "mcp__btw__calculator"]
    assert (tool_id("WebSearch"), tool_id("mcp__btw__python")) == ("web", "python")


def test_search_links_from_claude_websearch_result():
    text = 'Web search results for query: "x"\n\nLinks: [{"title":"A","url":"https://a.org"},' \
           '{"title":"A again","url":"https://a.org"}]\n\nSummary…'
    assert search_links(text) == [{"url": "https://a.org", "title": "A"}]


def test_tool_block_escapes_and_drops_unsafe_links():
    html = render_tool({"id": "1", "tool": "web", "name": "WebSearch", "status": "done",
                        "input": {"query": "<b>x</b>"},
                        "sources": [{"url": "javascript:alert(1)", "title": "bad"},
                                    {"url": "https://ok.org/p", "title": "<i>ok</i>"}]})
    assert "javascript:" not in html and "<b>x</b>" not in html and "<i>ok</i>" not in html
    assert "1 source<" in html and "ok.org" in html


def test_openrouter_search_prices():
    from btw_llm.openrouter import DEFAULT_SEARCH_PARAMS, search_price

    assert search_price(DEFAULT_SEARCH_PARAMS) == 0.001
    assert search_price({"engine": "exa"}) == 0.007
    assert search_price({"engine": "parallel"}) == 0.005
    assert search_price({"engine": "native"}) is None


def test_local_web_search_formats_results_and_links(monkeypatch):
    tool = tools.WebSearch("tavily", "tvly-test")
    monkeypatch.setattr(tool, "search", lambda _query: [
        {"title": "Result A", "url": "https://a.org/x", "snippet": "about a"},
        {"title": "Result B", "url": "https://b.org", "snippet": "about b"}])
    text, err = tools.run_tool("web_search", {"query": "q"}, {"web_search": tool})
    assert not err and text.startswith("[1] Result A\nURL: https://a.org/x\nabout a")
    assert tools.result_links(text) == [{"url": "https://a.org/x", "title": "Result A"},
                                        {"url": "https://b.org", "title": "Result B"}]


def test_python_tool_hidden_when_sandbox_blocked(monkeypatch):
    monkeypatch.setattr(tools, "sandbox_works", lambda: False)
    assert not tools.LOCAL_TOOLS["python"].available()
    assert "python" not in tools.available_ids()


def test_webkit_sandbox_opt_out_sets_env(monkeypatch):
    from btw_llm import app, config

    class Stub:
        def run(self, argv):
            return 0

    monkeypatch.delenv("WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS", raising=False)
    monkeypatch.setattr(app, "BtwLLM", Stub)
    monkeypatch.setattr(app, "load_config", lambda: {**config.DEFAULT_CONFIG, "webkit_sandbox": True})
    app.main()
    assert "WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS" not in os.environ
    monkeypatch.setattr(app, "load_config", lambda: {**config.DEFAULT_CONFIG, "webkit_sandbox": False})
    app.main()
    assert os.environ["WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS"] == "1"
