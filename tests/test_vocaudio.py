"""Tests for vocaudio.py.

Tests mock speech synthesis so the suite runs offline.

Run with:
    python -m pytest tests/test_vocaudio.py -v
    python -m pytest tests/test_vocaudio.py -v --tb=short   # compact tracebacks
"""

import argparse
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

import vocaudio
from vocaudio import (
    build_parser,
    load_deck,
    resolve_languages,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_cfg(**kwargs) -> argparse.Namespace:
    """Return a minimal Namespace with sensible defaults for testing.

    Any keyword argument overrides the default value.
    """
    defaults = dict(
        lang_source="fi",
        lang_target="en",
        no_titles=False,
        output="output.mp3",
        input=None,
    )
    defaults.update(kwargs)
    return argparse.Namespace(**defaults)


# ---------------------------------------------------------------------------
# resolve_languages
# ---------------------------------------------------------------------------

class TestResolveLanguages:

    def test_cli_flags_used_when_set(self):
        cfg  = make_cfg(lang_source="fi", lang_target="en")
        meta = {"lang_source": "de", "lang_target": "fr"}
        resolve_languages(cfg, meta)
        assert cfg.lang_source == "fi"
        assert cfg.lang_target == "en"

    def test_falls_back_to_meta(self):
        cfg  = make_cfg(lang_source=None, lang_target=None)
        meta = {"lang_source": "fi", "lang_target": "en"}
        resolve_languages(cfg, meta)
        assert cfg.lang_source == "fi"
        assert cfg.lang_target == "en"

    def test_partial_fallback(self):
        cfg  = make_cfg(lang_source="fi", lang_target=None)
        meta = {"lang_target": "en"}
        resolve_languages(cfg, meta)
        assert cfg.lang_source == "fi"
        assert cfg.lang_target == "en"

    def test_dies_when_source_missing(self):
        cfg  = make_cfg(lang_source=None, lang_target="en")
        with pytest.raises(SystemExit):
            resolve_languages(cfg, {})

    def test_dies_when_target_missing(self):
        cfg  = make_cfg(lang_source="fi", lang_target=None)
        with pytest.raises(SystemExit):
            resolve_languages(cfg, {})

    def test_dies_when_both_missing(self):
        cfg  = make_cfg(lang_source=None, lang_target=None)
        with pytest.raises(SystemExit):
            resolve_languages(cfg, {})


# ---------------------------------------------------------------------------
# load_deck
# ---------------------------------------------------------------------------

class TestLoadDeck:

    def test_loads_valid_json(self, tmp_path):
        deck = {"meta": {}, "sections": []}
        p    = tmp_path / "deck.json"
        p.write_text(json.dumps(deck), encoding="utf-8")
        result = load_deck(p)
        assert result == deck

    def test_missing_file_exits(self, tmp_path):
        with pytest.raises(SystemExit):
            load_deck(tmp_path / "nonexistent.json")

    def test_invalid_json_exits(self, tmp_path):
        p = tmp_path / "bad.json"
        p.write_text("{not valid json", encoding="utf-8")
        with pytest.raises(SystemExit):
            load_deck(p)

    def test_unicode_content_loaded(self, tmp_path):
        deck = {"sections": [{"id": "ä", "title_source": "Äänet"}]}
        p    = tmp_path / "deck.json"
        p.write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")
        result = load_deck(p)
        assert result["sections"][0]["title_source"] == "Äänet"


# ---------------------------------------------------------------------------
# build_parser
# ---------------------------------------------------------------------------

class TestBuildParser:

    def setup_method(self):
        self.parser = build_parser()

    def test_default_output(self):
        cfg = self.parser.parse_args(["-i", "deck.json"])
        assert cfg.output == "output.mp3"

    def test_lang_source_and_target(self):
        cfg = self.parser.parse_args([
            "-i", "deck.json",
            "--lang-source", "ja",
            "--lang-target", "fr",
        ])
        assert cfg.lang_source == "ja"
        assert cfg.lang_target == "fr"


# ---------------------------------------------------------------------------
# show_* output routing
# ---------------------------------------------------------------------------

class TestOutputRouting:
    def test_err_writes_to_stderr(self, capsys):
        vocaudio._err("hello stderr")
        out, err = capsys.readouterr()
        assert "hello stderr" in err
        assert out == ""

    def test_die_exits_nonzero(self):
        with pytest.raises(SystemExit) as exc_info:
            vocaudio._die("fatal error")
        assert exc_info.value.code != 0

    def test_die_writes_to_stderr(self, capsys):
        with pytest.raises(SystemExit):
            vocaudio._die("something went wrong")
        _, err = capsys.readouterr()
        assert "something went wrong" in err


# ---------------------------------------------------------------------------
# Integration: main() with mocked I/O
# ---------------------------------------------------------------------------

class TestMainIntegration:
    """End-to-end tests for main() with mocked speech."""

    def _write_deck(self, tmp_path: Path) -> Path:
        deck = {
            "meta": {"lang_source": "en", "lang_target": "fi"},
            "sections": [
                {
                    "id": "nouns",
                    "title_source": "Nouns",
                    "title_target": "Nouns",
                    "tags": ["nouns"],
                    "words": [{"source": "cat", "target": "kissa"}],
                }
            ],
        }
        p = tmp_path / "deck.json"
        p.write_text(json.dumps(deck), encoding="utf-8")
        return p

    def test_missing_input_exits(self):
        sys.argv = ["vocaudio"]
        with pytest.raises(SystemExit):
            vocaudio.main()

    def test_bad_deck_path_exits(self):
        sys.argv = ["vocaudio", "-i", "/nonexistent/deck.json"]
        with pytest.raises(SystemExit):
            vocaudio.main()

    @pytest.mark.parametrize("no_titles", [False, True])
    def test_exports_mp3_with_fixed_pauses(self, tmp_path, monkeypatch, capsys, no_titles):
        deck_path = self._write_deck(tmp_path)
        out_path = tmp_path / "out.mp3"
        argv = [
            "vocaudio", "-i", str(deck_path), "-o", str(out_path),
            "--lang-source", "de", "--lang-target", "fr",
        ]
        if no_titles:
            argv.append("--no-titles")
        monkeypatch.setattr(sys, "argv", argv)

        speech = vocaudio.silence(100)
        with (
            patch("vocaudio.tts_segment", return_value=speech) as speak,
            patch("vocaudio.silence", wraps=vocaudio.silence) as pause,
        ):
            vocaudio.main()

        expected = [("cat", "de"), ("kissa", "fr")]
        if not no_titles:
            expected = [("Nouns", "de"), ("Nouns", "fr")] + expected
        assert [call.args for call in speak.call_args_list] == expected
        expected_pauses = [1500, 1000, 3000]
        if not no_titles:
            expected_pauses = [400, 3000] + expected_pauses
        assert [call.args[0] for call in pause.call_args_list] == expected_pauses
        assert len(vocaudio.AudioSegment.from_mp3(out_path)) > 0
        err = capsys.readouterr().err
        assert all(label in err for label in ("100%", "Saved:", "Duration", "Size"))

    def test_version_exits_without_input(self, monkeypatch, capsys):
        monkeypatch.setattr(sys, "argv", ["vocaudio", "--version"])
        with pytest.raises(SystemExit) as exc_info:
            vocaudio.main()
        assert exc_info.value.code == 0
        assert capsys.readouterr().out.strip() == f"vocaudio {vocaudio.__version__}"
