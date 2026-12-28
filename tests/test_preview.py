"""Preview the same ordered session that will be sent to audio generation."""

import json
from copy import deepcopy
from unittest.mock import patch

import pytest

import vocaudio

from .test_vocaudio import make_cfg


def test_session_shuffle_is_reproducible_and_leaves_input_alone():
    sections = [
        {"id": sid, "words": [{"source": word, "target": word.upper()} for word in sid]}
        for sid in ("abc", "def", "ghi")
    ]
    original = deepcopy(sections)
    cfg = make_cfg(shuffle_sections=True, shuffle=True, seed=42)
    session = vocaudio.build_session(sections, cfg)

    assert session == vocaudio.build_session(sections, cfg)
    assert sections == original
    assert [section["id"] for section in session] == ["def", "abc", "ghi"]
    assert [word["source"] for word in session[0]["words"]] == ["f", "e", "d"]


def test_preview_order_and_settings_match_playback(tmp_path, monkeypatch, capsys):
    sections = [
        {
            "id": sid, "title_source": sid.upper(),
            "words": [{"source": word, "target": word.upper()} for word in sid],
        }
        for sid in ("abc", "def", "ghi")
    ]
    deck = tmp_path / "deck.json"
    deck.write_text(json.dumps({
        "meta": {"lang_source": "fi", "lang_target": "en"},
        "sections": sections,
    }), encoding="utf-8")
    args = [
        "vocaudio", "-i", str(deck), "--shuffle", "--shuffle-sections", "--seed", "42",
        "--no-titles", "--reverse", "--repeat-source", "3", "--repeat-target", "2",
        "--pause-source", "1100", "--pause-target", "700", "--pause-section", "300",
        "--pause-between-repeats", "30",
    ]
    monkeypatch.setattr("sys.argv", [*args, "--preview"])
    with pytest.raises(SystemExit, match="^0$"):
        vocaudio.main()
    out = capsys.readouterr().out
    monkeypatch.setattr("sys.argv", args)
    with (
        patch("vocaudio.which", return_value="/mock/bin"),
        patch("vocaudio.generate", side_effect=SystemExit(0)) as generate,
    ):
        with pytest.raises(SystemExit, match="^0$"):
            vocaudio.main()
    session, cfg = generate.call_args.args
    pairs = [f"{word['target']} -> {word['source']}"
             for section in session for word in section["words"]]
    displayed = [" ".join(line.split()) for line in out.splitlines() if "->" in line]
    assert displayed == pairs
    assert cfg.titles is False
    for setting in (
        "Spoken titles : False", "Spoken title: no", "Repeat source : 3x",
        "Repeat target : 2x", "Pause after prompt : 1100 ms",
        "Pause after answer : 700 ms", "Pause between sections : 300 ms",
        "Pause between repeats : 30 ms",
    ):
        assert setting in " ".join(out.split())
