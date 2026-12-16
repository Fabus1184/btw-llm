from btw_llm import config


def test_model_ref():
    assert config.model_ref("haiku") == "claude:haiku"
    assert config.model_ref("claude:opus") == "claude:opus"
    assert config.model_ref("or:acme/fast") == "or:acme/fast"


def test_normalize_model():
    assert config.normalize_model("haiku")["name"] == "Claude Haiku"
    custom = config.normalize_model({"id": "claude-x", "name": "X", "desc": "d"})
    assert custom == {"id": "claude-x", "name": "X", "desc": "d"}
    assert config.normalize_model("unknown-model")["name"] == "unknown-model"


def test_load_config_defaults_and_overrides(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "missing.toml")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    cfg = config.load_config()
    assert cfg["model"] == "haiku"
    assert [m["id"] for m in cfg["models"]] == ["haiku", "sonnet", "opus"]

    path = tmp_path / "config.toml"
    path.write_text('model = "claude-custom"\nmodels = []\n')
    monkeypatch.setattr(config, "CONFIG_PATH", path)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    cfg = config.load_config()
    assert [m["id"] for m in cfg["models"]] == ["claude-custom"]
    assert cfg["openrouter_api_key"] == "sk-or-test"


def test_broken_config_falls_back_to_defaults(tmp_path, monkeypatch, capsys):
    path = tmp_path / "config.toml"
    path.write_text("this is = = not toml")
    monkeypatch.setattr(config, "CONFIG_PATH", path)
    assert config.load_config()["model"] == "haiku"
    assert "ignoring broken config" in capsys.readouterr().err


def test_state_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STATE_PATH", tmp_path / "state" / "state.json")
    assert config.load_state() == {}
    config.save_state({"model": "or:acme/fast"})
    assert config.load_state() == {"model": "or:acme/fast"}
    assert (config.STATE_PATH.stat().st_mode & 0o777) == 0o600  # may hold API keys


def test_search_keys_from_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "missing.toml")
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-x")
    cfg = config.load_config()
    assert cfg["tavily_api_key"] == "tvly-x"
    assert cfg["web_search"] == "auto"
