"""Tests for vocaudio.py.

All tests that would invoke Google TTS or write MP3 audio mock out
``tts_segment`` and ``AudioSegment`` so the suite runs offline and instantly.

Run with:
    python -m pytest tests/test_vocaudio.py -v
    python -m pytest tests/test_vocaudio.py -v --tb=short   # compact tracebacks
"""

import argparse
import json
import sys
from unittest.mock import MagicMock, patch

import pytest

import vocaudio
from vocaudio import (
    _UNSET,
    apply_mode_defaults,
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
        mode="learning",
        reverse=False,
        slow=False,
        no_titles=False,
        repeat_source=None,
        repeat_target=_UNSET,
        pause_source=None,
        pause_target=None,
        pause_section=None,
        pause_between_repeats=_UNSET,
        output="output.mp3",
        input=None,
    )
    defaults.update(kwargs)
    return argparse.Namespace(**defaults)


# ---------------------------------------------------------------------------
# apply_mode_defaults
# ---------------------------------------------------------------------------

class TestApplyModeDefaults:

    def test_learning_defaults(self):
        cfg = make_cfg(mode="learning")
        apply_mode_defaults(cfg)
        assert cfg.pause_source          == 1500
        assert cfg.pause_target          == 1000
        assert cfg.pause_section         == 3000
        assert cfg.repeat_source         == 2
        assert cfg.repeat_target         == 1
        assert cfg.pause_between_repeats == 600

    def test_test_defaults(self):
        cfg = make_cfg(mode="test")
        apply_mode_defaults(cfg)
        assert cfg.pause_source  == 4000
        assert cfg.pause_target  ==  500
        assert cfg.repeat_source ==    1

    def test_speed_defaults(self):
        cfg = make_cfg(mode="speed")
        apply_mode_defaults(cfg)
        assert cfg.pause_source  == 600
        assert cfg.pause_target  == 400
        assert cfg.pause_section == 1500

    def test_explicit_values_not_overwritten(self):
        cfg = make_cfg(mode="learning", pause_source=9999, repeat_source=5)
        apply_mode_defaults(cfg)
        assert cfg.pause_source  == 9999
        assert cfg.repeat_source == 5

    def test_explicit_repeat_target_not_overwritten(self):
        cfg = make_cfg(mode="learning", repeat_target=3)
        apply_mode_defaults(cfg)
        assert cfg.repeat_target == 3

    def test_explicit_pause_between_repeats_not_overwritten(self):
        cfg = make_cfg(mode="learning", pause_between_repeats=300)
        apply_mode_defaults(cfg)
        assert cfg.pause_between_repeats == 300

    def test_all_modes_defined(self):
        for mode in ("learning", "test", "speed"):
            cfg = make_cfg(mode=mode)
            apply_mode_defaults(cfg)
            assert cfg.pause_source is not None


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

    def test_default_mode_is_learning(self):
        cfg = self.parser.parse_args(["-i", "deck.json"])
        assert cfg.mode == "learning"

    def test_default_output(self):
        cfg = self.parser.parse_args(["-i", "deck.json"])
        assert cfg.output == "output.mp3"

    def test_mode_choices(self):
        for mode in ("learning", "test", "speed"):
            cfg = self.parser.parse_args(["-i", "deck.json", "--mode", mode])
            assert cfg.mode == mode

    def test_invalid_mode_exits(self):
        with pytest.raises(SystemExit):
            self.parser.parse_args(["-i", "deck.json", "--mode", "invalid"])

    def test_reverse_flag(self):
        cfg = self.parser.parse_args(["-i", "deck.json", "--reverse"])
        assert cfg.reverse is True

    def test_slow_flag(self):
        cfg = self.parser.parse_args(["-i", "deck.json", "--slow"])
        assert cfg.slow is True

    def test_repeat_source_parsed(self):
        cfg = self.parser.parse_args(["-i", "deck.json", "--repeat-source", "3"])
        assert cfg.repeat_source == 3

    def test_repeat_target_default_is_unset(self):
        cfg = self.parser.parse_args(["-i", "deck.json"])
        assert cfg.repeat_target is _UNSET

    def test_repeat_target_explicit(self):
        cfg = self.parser.parse_args(["-i", "deck.json", "--repeat-target", "2"])
        assert cfg.repeat_target == 2

    def test_pause_between_repeats_default_is_unset(self):
        cfg = self.parser.parse_args(["-i", "deck.json"])
        assert cfg.pause_between_repeats is _UNSET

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
# Audio builders (mocked TTS)
# ---------------------------------------------------------------------------

def _mock_segment(duration_ms: int = 100) -> MagicMock:
    """Return a MagicMock AudioSegment of the given duration."""
    seg          = MagicMock()
    seg.__len__  = MagicMock(return_value=duration_ms)
    seg.__add__  = MagicMock(return_value=seg)
    seg.__iadd__ = MagicMock(return_value=seg)
    return seg


class TestBuildPair:

    def _make_audio_cfg(self, **kwargs) -> argparse.Namespace:
        cfg = make_cfg(**kwargs)
        apply_mode_defaults(cfg)
        return cfg

    @patch("vocaudio.tts_segment", return_value=_mock_segment())
    @patch("vocaudio.silence",     return_value=_mock_segment())
    def test_normal_calls_source_first(self, _sil, mock_tts):
        cfg = self._make_audio_cfg(reverse=False, lang_source="fi", lang_target="en")
        vocaudio.build_pair("koira", "dog", cfg)
        calls = [c.args[1] for c in mock_tts.call_args_list]
        assert calls.index("fi") < calls.index("en")

    @patch("vocaudio.tts_segment", return_value=_mock_segment())
    @patch("vocaudio.silence",     return_value=_mock_segment())
    def test_reverse_calls_target_first(self, _sil, mock_tts):
        cfg = self._make_audio_cfg(reverse=True, lang_source="fi", lang_target="en")
        vocaudio.build_pair("koira", "dog", cfg)
        calls = [c.args[1] for c in mock_tts.call_args_list]
        assert calls.index("en") < calls.index("fi")

    @patch("vocaudio.tts_segment", return_value=_mock_segment())
    @patch("vocaudio.silence",     return_value=_mock_segment())
    def test_repeat_source_count(self, _sil, mock_tts):
        cfg = self._make_audio_cfg(reverse=False, repeat_source=3, lang_source="fi", lang_target="en")
        vocaudio.build_pair("koira", "dog", cfg)
        fi_calls = [c for c in mock_tts.call_args_list if c.args[1] == "fi"]
        assert len(fi_calls) == 3

    @patch("vocaudio.tts_segment", return_value=_mock_segment())
    @patch("vocaudio.silence",     return_value=_mock_segment())
    def test_slow_passed_for_source(self, _sil, mock_tts):
        cfg = self._make_audio_cfg(slow=True, lang_source="fi", lang_target="en")
        vocaudio.build_pair("koira", "dog", cfg)
        fi_calls = [c for c in mock_tts.call_args_list if c.args[1] == "fi"]
        assert all(c.kwargs.get("slow") is True for c in fi_calls)

    @patch("vocaudio.tts_segment", return_value=_mock_segment())
    @patch("vocaudio.silence",     return_value=_mock_segment())
    def test_slow_not_passed_for_target(self, _sil, mock_tts):
        cfg = self._make_audio_cfg(slow=True, lang_source="fi", lang_target="en")
        vocaudio.build_pair("koira", "dog", cfg)
        en_calls = [c for c in mock_tts.call_args_list if c.args[1] == "en"]
        assert all(c.kwargs.get("slow", False) is False for c in en_calls)


# ---------------------------------------------------------------------------
# Integration: main() with mocked I/O
# ---------------------------------------------------------------------------

class TestMainIntegration:
    """End-to-end tests for main() that mock out gTTS and pydub."""

    def test_missing_input_exits(self):
        sys.argv = ["vocaudio"]
        with pytest.raises(SystemExit):
            vocaudio.main()

    def test_bad_deck_path_exits(self):
        sys.argv = ["vocaudio", "-i", "/nonexistent/deck.json"]
        with pytest.raises(SystemExit):
            vocaudio.main()
