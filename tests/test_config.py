"""Regression tests for CLI and config resolution."""

import json
from unittest.mock import patch

import pytest

import vocaudio


@pytest.mark.parametrize(
    "option", ["reverse", "slow", "shuffle", "shuffle-sections", "titles"],
)
def test_negative_flag_overrides_config(option):
    cfg = vocaudio.build_parser().parse_args([f"--no-{option}"])
    vocaudio.apply_config(cfg, {option: True})
    assert getattr(cfg, option.replace("-", "_")) is False


@pytest.mark.parametrize(
    ("key", "value"),
    [("reverse", "false"), ("sections", ["nouns"]), ("repeat_target", None),
     ("seed", True), ("mode", "unknown"), ("output", 42)],
)
def test_config_rejects_invalid_values(key, value, capsys):
    cfg = vocaudio.build_parser().parse_args(["--output", "explicit.mp3"])
    with pytest.raises(SystemExit, match="^1$"):
        vocaudio.apply_config(cfg, {key: value})
    assert f"ERROR: Config key '{key}'" in capsys.readouterr().err


@pytest.mark.parametrize("content", [None, b"{", b"\xff", b"[]", "directory"])
def test_config_file_errors(content, tmp_path, monkeypatch, capsys):
    config = tmp_path / "config.json"
    if content == "directory":
        config.mkdir()
    elif content is not None:
        config.write_bytes(content)
    monkeypatch.setattr("sys.argv", ["vocaudio", "--config", str(config)])
    with pytest.raises(SystemExit, match="^1$"):
        vocaudio.main()
    error = capsys.readouterr().err
    assert error.startswith("ERROR: ")
    assert str(config) in error


def test_config_supplies_input_output_and_mode(tmp_path, monkeypatch):
    deck = tmp_path / "deck.json"
    deck.write_text(json.dumps({
        "meta": {"lang_source": "en", "lang_target": "fi"},
        "sections": [{"id": "nouns", "words": [{"source": "dog", "target": "koira"}]}],
    }), encoding="utf-8")
    config = tmp_path / "config.json"
    config.write_text(json.dumps({
        "input": str(deck), "output": "study.mp3", "mode": "test",
        "lang_source": "de", "lang_target": "fr", "reverse": True,
    }), encoding="utf-8")
    monkeypatch.setattr("sys.argv", [
        "vocaudio", "--config", str(config), "--lang-target", "en",
        "--no-reverse", "--preview",
    ])
    with (
        patch("vocaudio.show_preview") as preview,
        pytest.raises(SystemExit, match="^0$"),
    ):
        vocaudio.main()
    _, cfg = preview.call_args.args
    assert (cfg.input, cfg.output, cfg.mode) == (str(deck), "study.mp3", "test")
    assert (cfg.lang_source, cfg.lang_target) == ("de", "en")
    assert (cfg.repeat_source, cfg.pause_source, cfg.reverse) == (1, 4000, False)
