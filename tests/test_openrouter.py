from btw_llm.openrouter import _compact, reasoning_params

MODEL = {
    "id": "acme/fast-1:free",
    "name": "Acme: Fast 1 (free)",
    "context_length": 131072,
    "created": 1700000000,
    "pricing": {"prompt": "0", "completion": "0"},
    "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
    "reasoning": {"supported_efforts": ["high", "low", "none"], "mandatory": False,
                  "default_effort": "low"},
    "links": {"details": "/api/v1/models/acme/fast-1/endpoints"},
}


def test_compact_model_fields():
    m = _compact(MODEL)
    assert m["free"] is True
    assert m["img"] is True and m["text"] is True
    assert m["ctx"] == 131072
    assert m["reasoning"] == {"efforts": ["high", "low", "none"], "mandatory": False, "default": "low"}


def test_prices_are_per_million_tokens():
    m = _compact({**MODEL, "id": "acme/paid", "pricing": {"prompt": "0.00000015", "completion": "0.0000006"}})
    assert (m["in"], m["out"], m["free"]) == (0.15, 0.6, False)


def test_negative_price_means_variable():
    m = _compact({**MODEL, "id": "openrouter/auto", "pricing": {"prompt": "-1", "completion": "-1"}})
    assert m["in"] is None and m["free"] is False


def test_reasoning_params():
    info = _compact(MODEL)
    assert reasoning_params(info, "") == {}
    assert reasoning_params(info, "high") == {"reasoning": {"effort": "high"}}
    assert reasoning_params(info, "off") == {"reasoning": {"effort": "none"}}
    no_none = {"reasoning": {"efforts": ["low", "high"]}}
    assert reasoning_params(no_none, "off") == {"reasoning": {"enabled": False}}
    assert reasoning_params(None, "on") == {"reasoning": {"enabled": True}}
