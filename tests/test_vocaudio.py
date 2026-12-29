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
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

import vocaudio
from vocaudio import (
    apply_config,
    apply_mode_defaults,
    build_parser,
    filter_sections,
    load_config,
    load_deck,
    resolve_languages,
    show_languages,
    show_preview,
    show_sections,
    validate_languages,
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
        shuffle=False,
        shuffle_sections=False,
        seed=None,
        sections=None,
        exclude_sections=None,
        tags=None,
        titles=True,
        repeat_source=None,
        repeat_target=None,
        pause_source=None,
        pause_target=None,
        pause_section=None,
        pause_between_repeats=None,
        preview=False,
        list_sections=False,
        list_languages=False,
        config=None,
        output="output.mp3",
        input=None,
    )
    defaults.update(kwargs)
    return argparse.Namespace(**defaults)


SAMPLE_SECTIONS = [
    {
        "id": "nouns",
        "title_source": "Nouns",
        "title_target": "Nouns",
        "tags": ["nouns"],
        "words": [
            {"source": "cat", "target": "kissa"},
            {"source": "dog", "target": "koira"},
        ],
    },
    {
        "id": "verbs",
        "title_source": "Verbs",
        "title_target": "Verbs",
        "tags": ["verbs"],
        "words": [
            {"source": "to go", "target": "mennä"},
        ],
    },
    {
        "id": "places",
        "title_source": "Places",
        "title_target": "Places",
        "tags": ["places"],
        "words": [
            {"source": "park", "target": "puisto"},
        ],
    },
]


# ---------------------------------------------------------------------------
# filter_sections
# ---------------------------------------------------------------------------

class TestFilterSections:

    def test_no_filters_returns_all(self):
        cfg = make_cfg()
        result = filter_sections(SAMPLE_SECTIONS, cfg)
        assert result == SAMPLE_SECTIONS

    def test_sections_inclusion(self):
        cfg = make_cfg(sections="nouns")
        result = filter_sections(SAMPLE_SECTIONS, cfg)
        assert len(result) == 1
        assert result[0]["id"] == "nouns"

    def test_sections_inclusion_multiple(self):
        cfg = make_cfg(sections="nouns,verbs")
        result = filter_sections(SAMPLE_SECTIONS, cfg)
        ids = [s["id"] for s in result]
        assert "nouns" in ids
        assert "verbs" in ids
        assert "places" not in ids

    def test_sections_inclusion_case_insensitive(self):
        cfg = make_cfg(sections="NOUNS")
        result = filter_sections(SAMPLE_SECTIONS, cfg)
        assert len(result) == 1

    def test_sections_inclusion_whitespace_stripped(self):
        cfg = make_cfg(sections=" nouns , verbs ")
        result = filter_sections(SAMPLE_SECTIONS, cfg)
        assert len(result) == 2

    def test_exclude_sections(self):
        cfg = make_cfg(exclude_sections="nouns")
        result = filter_sections(SAMPLE_SECTIONS, cfg)
        ids = [s["id"] for s in result]
        assert "nouns" not in ids
        assert len(result) == 2

    def test_exclude_sections_multiple(self):
        cfg = make_cfg(exclude_sections="nouns,places")
        result = filter_sections(SAMPLE_SECTIONS, cfg)
        assert len(result) == 1
        assert result[0]["id"] == "verbs"

    def test_tags_single_match(self):
        cfg = make_cfg(tags="verbs")
        result = filter_sections(SAMPLE_SECTIONS, cfg)
        assert len(result) == 1
        assert result[0]["id"] == "verbs"

    def test_tags_any_match(self):

        cfg = make_cfg(tags="nouns,places")
        result = filter_sections(SAMPLE_SECTIONS, cfg)
        ids = [s["id"] for s in result]
        assert "nouns" in ids
        assert "places" in ids
        assert "verbs" not in ids

    def test_tags_case_insensitive(self):
        cfg = make_cfg(tags="NOUNS")
        result = filter_sections(SAMPLE_SECTIONS, cfg)
        assert len(result) == 1

    def test_include_then_exclude(self):
        cfg = make_cfg(sections="nouns,verbs", exclude_sections="verbs")
        result = filter_sections(SAMPLE_SECTIONS, cfg)
        assert len(result) == 1
        assert result[0]["id"] == "nouns"

    def test_no_match_returns_empty(self):
        cfg = make_cfg(sections="nonexistent")
        result = filter_sections(SAMPLE_SECTIONS, cfg)
        assert result == []

    def test_original_order_preserved(self):
        cfg = make_cfg(sections="places,nouns")
        result = filter_sections(SAMPLE_SECTIONS, cfg)

        assert result[0]["id"] == "nouns"
        assert result[1]["id"] == "places"


# ---------------------------------------------------------------------------
# apply_mode_defaults
# ---------------------------------------------------------------------------

class TestApplyModeDefaults:

    def test_learning_defaults(self):
        cfg = make_cfg(mode=None, output=None)
        apply_mode_defaults(cfg)
        assert cfg.mode                == "learning"
        assert cfg.output              == "output.mp3"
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
# apply_config
# ---------------------------------------------------------------------------

class TestApplyConfig:

    def test_fills_none_values(self):
        cfg    = make_cfg(lang_source=None)
        config = {"lang_source": "fi"}
        apply_config(cfg, config)
        assert cfg.lang_source == "fi"

    def test_skips_comment_keys(self):
        cfg    = make_cfg(lang_source=None)
        config = {"_comment": "this should be ignored", "lang_source": "fi"}
        apply_config(cfg, config)
        assert cfg.lang_source == "fi"
        assert not hasattr(cfg, "_comment")

    def test_does_not_overwrite_explicit_value(self):
        cfg    = make_cfg(lang_source="fi")
        config = {"lang_source": "de"}
        apply_config(cfg, config)
        assert cfg.lang_source == "fi"

    def test_fills_missing_bool(self):
        cfg    = make_cfg(reverse=None)
        config = {"reverse": True}
        apply_config(cfg, config)
        assert cfg.reverse is True

    def test_does_not_overwrite_true_bool(self):
        cfg    = make_cfg(slow=True)
        config = {"slow": False}
        apply_config(cfg, config)
        assert cfg.slow is True

    def test_fills_missing_integer(self):
        cfg    = make_cfg(repeat_target=None)
        config = {"repeat_target": 3}
        apply_config(cfg, config)
        assert cfg.repeat_target == 3

    def test_rejects_unknown_keys(self, capsys):
        cfg    = make_cfg()
        config = {"totally_unknown_key": "value"}
        with pytest.raises(SystemExit, match="^1$"):
            apply_config(cfg, config)
        assert capsys.readouterr().err == (
            "ERROR: Unknown config key 'totally_unknown_key'\n"
        )

    def test_hyphen_to_underscore_key_conversion(self):
        cfg    = make_cfg(lang_source=None)
        config = {"lang-source": "ja"}
        apply_config(cfg, config)
        assert cfg.lang_source == "ja"

    def test_explicit_repeat_target_1_not_overwritten(self):
        """Regression: config must not clobber --repeat-target 1."""
        cfg             = make_cfg()
        cfg.repeat_target = 1
        config          = {"repeat_target": 5}
        apply_config(cfg, config)
        assert cfg.repeat_target == 1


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
# validate_languages
# ---------------------------------------------------------------------------

class TestValidateLanguages:

    SUPPORTED = {"fi": "Finnish", "en": "English", "de": "German", "ja": "Japanese"}

    @patch("vocaudio.tts_langs", return_value=SUPPORTED)
    def test_valid_codes_pass(self, _mock):
        cfg = make_cfg(lang_source="fi", lang_target="en")
        validate_languages(cfg)

    @patch("vocaudio.tts_langs", return_value=SUPPORTED)
    def test_invalid_source_exits(self, _mock):
        cfg = make_cfg(lang_source="xx", lang_target="en")
        with pytest.raises(SystemExit):
            validate_languages(cfg)

    @patch("vocaudio.tts_langs", return_value=SUPPORTED)
    def test_invalid_target_exits(self, _mock):
        cfg = make_cfg(lang_source="fi", lang_target="zz")
        with pytest.raises(SystemExit):
            validate_languages(cfg)

    @patch("vocaudio.tts_langs", return_value=SUPPORTED)
    def test_both_invalid_exits(self, _mock):
        cfg = make_cfg(lang_source="xx", lang_target="zz")
        with pytest.raises(SystemExit):
            validate_languages(cfg)


# ---------------------------------------------------------------------------
# load_deck
# ---------------------------------------------------------------------------

class TestLoadDeck:

    def test_loads_valid_json(self, tmp_path):
        deck = {"meta": {}, "sections": SAMPLE_SECTIONS}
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
        deck = {"sections": [{
            "id": "ä", "title_source": "Äänet",
            "words": [{"source": "ääni", "target": "sound"}],
        }]}
        p    = tmp_path / "deck.json"
        p.write_text(json.dumps(deck, ensure_ascii=False), encoding="utf-8")
        result = load_deck(p)
        assert result["sections"][0]["title_source"] == "Äänet"


# ---------------------------------------------------------------------------
# load_config
# ---------------------------------------------------------------------------

class TestLoadConfig:

    def test_loads_valid_config(self, tmp_path):
        config = {"lang_source": "fi", "mode": "test"}
        p      = tmp_path / "config.json"
        p.write_text(json.dumps(config), encoding="utf-8")
        result = load_config(str(p))
        assert result == config

    def test_missing_file_exits(self, tmp_path):
        with pytest.raises(SystemExit):
            load_config(str(tmp_path / "missing.json"))

    def test_invalid_json_exits(self, tmp_path):
        p = tmp_path / "bad.json"
        p.write_text("{broken", encoding="utf-8")
        with pytest.raises(SystemExit):
            load_config(str(p))


# ---------------------------------------------------------------------------
# build_parser
# ---------------------------------------------------------------------------

class TestBuildParser:

    def setup_method(self):
        self.parser = build_parser()

    def test_default_mode(self):
        cfg = self.parser.parse_args(["-i", "deck.json"])
        assert cfg.mode is None

    def test_default_output(self):
        cfg = self.parser.parse_args(["-i", "deck.json"])
        assert cfg.output is None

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

    def test_shuffle_flag(self):
        cfg = self.parser.parse_args(["-i", "deck.json", "--shuffle"])
        assert cfg.shuffle is True

    def test_repeat_source_parsed(self):
        cfg = self.parser.parse_args(["-i", "deck.json", "--repeat-source", "3"])
        assert cfg.repeat_source == 3

    def test_repeat_target_default_is_unset(self):
        cfg = self.parser.parse_args(["-i", "deck.json"])
        assert cfg.repeat_target is None

    def test_repeat_target_explicit(self):
        cfg = self.parser.parse_args(["-i", "deck.json", "--repeat-target", "2"])
        assert cfg.repeat_target == 2

    def test_pause_between_repeats_default_is_unset(self):
        cfg = self.parser.parse_args(["-i", "deck.json"])
        assert cfg.pause_between_repeats is None

    def test_seed_parsed(self):
        cfg = self.parser.parse_args(["-i", "deck.json", "--seed", "42"])
        assert cfg.seed == 42

    def test_sections_parsed(self):
        cfg = self.parser.parse_args(["-i", "deck.json", "--sections", "a,b"])
        assert cfg.sections == "a,b"

    def test_list_languages_no_input_required(self):
        cfg = self.parser.parse_args(["--list-languages"])
        assert cfg.list_languages is True
        assert cfg.input is None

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
    """Ensure informational commands write to stdout, not stderr."""

    SUPPORTED = {"fi": "Finnish", "en": "English"}

    @patch("vocaudio.tts_langs", return_value=SUPPORTED)
    def test_show_languages_writes_to_stdout(self, _mock, capsys):
        show_languages()
        out, err = capsys.readouterr()
        assert "Finnish" in out
        assert err == ""

    @patch("vocaudio.tts_langs", return_value=SUPPORTED)
    def test_show_preview_writes_to_stdout(self, _mock, capsys):
        cfg = make_cfg()
        apply_mode_defaults(cfg)
        show_preview(SAMPLE_SECTIONS[:1], cfg)
        out, err = capsys.readouterr()
        assert "PREVIEW" in out
        assert err == ""

    def test_show_sections_writes_to_stdout(self, capsys):
        show_sections(Path("deck.json"), SAMPLE_SECTIONS)
        out, err = capsys.readouterr()
        assert "nouns" in out
        assert err == ""

    def test_err_writes_to_stderr(self, capsys):
        vocaudio._err("hello stderr")
        out, err = capsys.readouterr()
        assert "hello stderr" in err
        assert out == ""

    def test_out_writes_to_stdout(self, capsys):
        vocaudio._out("hello stdout")
        out, err = capsys.readouterr()
        assert "hello stdout" in out
        assert err == ""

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
        cfg = self._make_audio_cfg(
            reverse=False, repeat_source=3, lang_source="fi", lang_target="en",
        )
        vocaudio.build_pair("koira", "dog", cfg)
        fi_calls = [c for c in mock_tts.call_args_list if c.args[1] == "fi"]
        assert len(fi_calls) == 3

    @patch("vocaudio.tts_segment", return_value=_mock_segment())
    @patch("vocaudio.silence",     return_value=_mock_segment())
    def test_slow_passed_for_source(self, _sil, mock_tts):
        cfg = self._make_audio_cfg(slow=True, lang_source="fi", lang_target="en")
        vocaudio.build_pair("koira", "dog", cfg)
        fi_calls = [c for c in mock_tts.call_args_list if c.args[1] == "fi"]
        assert fi_calls == [call("koira", "fi", slow=True)] * cfg.repeat_source

    @patch("vocaudio.tts_segment", return_value=_mock_segment())
    @patch("vocaudio.silence",     return_value=_mock_segment())
    def test_slow_not_passed_for_target(self, _sil, mock_tts):
        cfg = self._make_audio_cfg(slow=True, lang_source="fi", lang_target="en")
        vocaudio.build_pair("koira", "dog", cfg)
        en_calls = [c for c in mock_tts.call_args_list if c.args[1] == "en"]
        assert en_calls == [call("dog", "en", slow=False)]


# ---------------------------------------------------------------------------
# Integration: main() with mocked I/O
# ---------------------------------------------------------------------------

class TestMainIntegration:
    """End-to-end tests for main() that mock out gTTS and pydub."""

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

    @patch("vocaudio.tts_langs", return_value={"fi": "Finnish", "en": "English"})
    @patch("vocaudio.show_sections")
    def test_list_sections_exits_zero(self, mock_show, _mock_langs, tmp_path):
        deck_path = self._write_deck(tmp_path)
        with pytest.raises(SystemExit) as exc_info:
            sys.argv = ["vocaudio", "-i", str(deck_path), "--list-sections"]
            vocaudio.main()
        assert exc_info.value.code == 0
        mock_show.assert_called_once()

    @patch("vocaudio.tts_langs", return_value={"fi": "Finnish", "en": "English"})
    @patch("vocaudio.show_languages")
    def test_list_languages_exits_zero_without_input(self, mock_show, _mock_langs):
        with pytest.raises(SystemExit) as exc_info:
            sys.argv = ["vocaudio", "--list-languages"]
            vocaudio.main()
        assert exc_info.value.code == 0
        mock_show.assert_called_once()

    @patch("vocaudio.tts_langs", return_value={"fi": "Finnish", "en": "English"})
    @patch("vocaudio.show_preview")
    def test_preview_exits_zero(self, mock_show, _mock_langs, tmp_path):
        deck_path = self._write_deck(tmp_path)
        with pytest.raises(SystemExit) as exc_info:
            sys.argv = ["vocaudio", "-i", str(deck_path), "--preview"]
            vocaudio.main()
        assert exc_info.value.code == 0
        mock_show.assert_called_once()

    def test_missing_input_exits(self):
        sys.argv = ["vocaudio"]
        with pytest.raises(SystemExit):
            vocaudio.main()

    def test_bad_deck_path_exits(self):
        sys.argv = ["vocaudio", "-i", "/nonexistent/deck.json"]
        with pytest.raises(SystemExit):
            vocaudio.main()

    @patch("vocaudio.tts_langs", return_value={"fi": "Finnish", "en": "English"})
    def test_filter_no_match_exits(self, _mock, tmp_path):
        deck_path = self._write_deck(tmp_path)
        sys.argv  = ["vocaudio", "-i", str(deck_path), "--sections", "nonexistent"]
        with pytest.raises(SystemExit):
            vocaudio.main()

    @patch("vocaudio.tts_langs",  return_value={"fi": "Finnish", "en": "English"})
    @patch("vocaudio.generate",   return_value=MagicMock())
    def test_generate_called_with_filtered_sections(self, mock_gen, _mock, tmp_path):
        mock_audio          = MagicMock()
        mock_audio.__len__  = MagicMock(return_value=5000)
        mock_gen.return_value = mock_audio

        deck_path = self._write_deck(tmp_path)
        deck      = json.loads(deck_path.read_text(encoding="utf-8"))
        selected  = SAMPLE_SECTIONS[1]
        deck["sections"].append(selected)
        deck_path.write_text(json.dumps(deck), encoding="utf-8")
        out_path  = tmp_path / "out.mp3"

        with patch.object(mock_audio, "export"), \
             patch("vocaudio.which", return_value="/mock/bin"):
            sys.argv = [
                "vocaudio", "-i", str(deck_path),
                "-o", str(out_path), "--sections", "verbs",
            ]
            vocaudio.main()

        mock_gen.assert_called_once()
        assert mock_gen.call_args.args[0] == [selected]
