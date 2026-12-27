"""Regression tests for deck validation and language-independent listing."""

import json
from unittest.mock import patch

import pytest

import vocaudio

WORD = {"source": "dog", "target": "koira"}
SECTION = {"id": "Nouns", "words": [WORD]}


@pytest.mark.parametrize(
    ("deck", "message"),
    [
        ([], "deck must be an object"),
        ({"meta": None}, "meta must be an object"),
        ({"meta": {"lang_source": 0}}, "meta.lang_source must be a string"),
        ({"meta": {"lang_target": []}}, "meta.lang_target must be a string"),
        ({}, "sections must be a non-empty list"),
        ({"sections": []}, "sections must be a non-empty list"),
        ({"sections": [None]}, "sections[0] must be an object"),
        ({"sections": [{}]}, "sections[0].id must be a non-empty string"),
        ({"sections": [SECTION, {**SECTION, "id": "nouns"}]},
         "sections[1].id must be unique"),
        ({"sections": [{**SECTION, "title_target": 2}]},
         "sections[0].title_target must be a string"),
        ({"sections": [{**SECTION, "tags": "nouns"}]},
         "sections[0].tags must be a list of strings"),
        ({"sections": [{**SECTION, "tags": [2]}]},
         "sections[0].tags[0] must be a string"),
        ({"sections": [{**SECTION, "words": []}]},
         "sections[0].words must be a non-empty list"),
        ({"sections": [{**SECTION, "words": [None]}]},
         "sections[0].words[0] must be an object"),
        ({"sections": [{**SECTION, "words": [{"target": "koira"}]}]},
         "sections[0].words[0].source must be a non-empty string"),
        ({"sections": [SECTION, {"id": "verbs", "words": [{**WORD, "target": ""}]}]},
         "sections[1].words[0].target must be a non-empty string"),
    ],
)
def test_invalid_deck_names_json_path(deck, message, tmp_path, capsys):
    path = tmp_path / "deck.json"
    path.write_text(json.dumps(deck), encoding="utf-8")
    with pytest.raises(SystemExit, match="^1$"):
        vocaudio.load_deck(path)
    assert capsys.readouterr().err.startswith(f"ERROR: {message}")


@pytest.mark.parametrize("content", [None, b"{", b"\xff", "directory"])
def test_deck_read_failure(content, tmp_path, capsys):
    path = tmp_path / "deck.json"
    if content == "directory":
        path.mkdir()
    elif content is not None:
        path.write_bytes(content)
    with pytest.raises(SystemExit, match="^1$"):
        vocaudio.load_deck(path)
    assert capsys.readouterr().err.startswith(f"ERROR: Could not read deck '{path}'")


@pytest.mark.parametrize("meta", [{}, {"lang_source": "unsupported"}])
def test_list_sections_without_usable_languages(meta, tmp_path, monkeypatch, capsys):
    path = tmp_path / "deck.json"
    path.write_text(json.dumps({"meta": meta, "sections": [SECTION]}), encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["vocaudio", "-i", str(path), "--list-sections"])
    with patch("vocaudio.tts_langs") as langs, pytest.raises(SystemExit, match="^0$"):
        vocaudio.main()
    langs.assert_not_called()
    assert "Nouns" in capsys.readouterr().out


def test_filters_ignore_empty_tokens():
    sections = [{**SECTION, "tags": [""]}]
    parser = vocaudio.build_parser()
    assert vocaudio.filter_sections(sections, parser.parse_args(["--tags", " ,"])) == []
    cfg = parser.parse_args(["--sections", "nouns,", "--exclude-sections", ",verbs"])
    assert vocaudio.filter_sections(sections, cfg) == sections
