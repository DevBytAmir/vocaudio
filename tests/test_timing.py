"""Check study audio timing with mocked speech and silence."""

from unittest.mock import Mock, call, patch

import pytest

import vocaudio

from .test_vocaudio import make_cfg


@pytest.mark.parametrize("reverse", [False, True])
def test_pair_pauses_follow_prompt_then_answer(reverse):
    cfg = make_cfg(mode="test", reverse=reverse, repeat_target=1)
    vocaudio.apply_mode_defaults(cfg)
    timeline = Mock()
    with (
        patch("vocaudio.tts_segment", timeline.speech),
        patch("vocaudio.silence", timeline.pause),
        patch("vocaudio.AudioSegment.empty"),
    ):
        vocaudio.build_pair("koira", "dog", cfg)
    source = call.speech("koira", "fi", slow=False)
    target = call.speech("dog", "en", slow=False)
    prompt, answer = (target, source) if reverse else (source, target)
    assert timeline.mock_calls == [prompt, call.pause(4000), answer, call.pause(500)]


def test_title_gap_and_section_pause_only_where_needed():
    sections = [
        {"id": "a", "title_source": "Title", "words": [{"source": "a", "target": "A"}]},
        {"id": "b", "words": [{"source": "b", "target": "B"}]},
    ]
    cfg = make_cfg(pause_section=2750)
    timeline = Mock()
    with (
        patch("vocaudio.tts_segment", timeline.speech),
        patch("vocaudio.silence", timeline.pause),
        patch("vocaudio.build_pair", timeline.pair),
        patch("vocaudio.AudioSegment.empty"),
    ):
        vocaudio.generate(sections, cfg)
    assert timeline.mock_calls == [
        call.speech("Title", "fi", slow=False),
        call.pause(1000),
        call.pair("a", "A", cfg),
        call.pause(2750),
        call.pair("b", "B", cfg),
    ]
