"""Generation should fail cleanly and preserve existing output on failure."""

import json
import os
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

import vocaudio


@pytest.fixture
def generation_args(tmp_path, monkeypatch):
    deck = tmp_path / "deck.json"
    deck.write_text(json.dumps({
        "meta": {"lang_source": "fi", "lang_target": "en"},
        "sections": [{
            "id": "nouns", "title_source": "Nouns",
            "words": [{"source": "koira", "target": "dog"}],
        }],
    }), encoding="utf-8")
    args = ["vocaudio", "-i", str(deck), "-o", str(tmp_path / "out.mp3")]
    monkeypatch.setattr("sys.argv", args)
    return args


@pytest.mark.parametrize("missing", ["output folder", "ffmpeg", "ffprobe"])
def test_generation_prerequisites(missing, generation_args, tmp_path, capsys):
    if missing == "output folder":
        generation_args[-1] = str(tmp_path / "missing" / "out.mp3")
        message = f"output folder does not exist: {tmp_path / 'missing'}"
    else:
        message = f"{missing} not found on PATH"
    def find_program(name):
        return None if name == missing else name

    with (
        patch("vocaudio.which", side_effect=find_program),
        patch("vocaudio.generate") as generate,
        pytest.raises(SystemExit, match="^1$"),
    ):
        vocaudio.main()
    generate.assert_not_called()
    assert capsys.readouterr().err == f"ERROR: {message}\n"


@pytest.mark.parametrize(("flag", "text"), [(None, "Nouns"), ("--no-titles", "koira")])
def test_failed_speech_has_text_and_section(flag, text, generation_args, capsys):
    if flag:
        generation_args.append(flag)
    with (
        patch("vocaudio.which", return_value="/mock/bin"),
        patch("vocaudio.gTTS", side_effect=RuntimeError("offline test")) as speech,
        pytest.raises(SystemExit, match="^1$"),
    ):
        vocaudio.main()
    speech.assert_called_once()
    error = capsys.readouterr().err
    message = (
        f"ERROR: speech request failed for '{text}' in section 'nouns': offline test"
    )
    assert message in error


@pytest.mark.parametrize("existing", [False, True])
def test_export_failure_cleans_up_and_preserves_destination(existing, tmp_path, capsys):
    path = tmp_path / "out.mp3"
    if existing:
        path.write_bytes(b"previous export")

    def fail_export(handle, *, format):
        assert format == "mp3"
        assert Path(handle.name).parent == path.parent
        handle.write(b"partial export")
        raise OSError("disk full")

    audio = Mock()
    audio.export.side_effect = fail_export
    with pytest.raises(SystemExit, match="^1$"):
        vocaudio.export_audio(audio, path)
    assert list(tmp_path.iterdir()) == ([path] if existing else [])
    if existing:
        assert path.read_bytes() == b"previous export"
    assert capsys.readouterr().err == f"ERROR: could not export '{path}': disk full\n"


def test_successful_export_replaces_destination(tmp_path):
    path = tmp_path / "out.mp3"
    path.write_bytes(b"previous export")

    def export(handle, *, format):
        assert format == "mp3"
        assert path.read_bytes() == b"previous export"
        handle.write(b"complete export")

    audio = Mock()
    audio.export.side_effect = export
    vocaudio.export_audio(audio, path)
    assert path.read_bytes() == b"complete export"
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
def test_export_gives_new_files_the_usual_mode(tmp_path):
    path = tmp_path / "new.mp3"
    old_umask = os.umask(0o022)
    try:
        vocaudio.export_audio(Mock(export=Mock()), path)
    finally:
        os.umask(old_umask)
    assert path.stat().st_mode & 0o777 == 0o644


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
def test_export_keeps_the_mode_of_a_replaced_file(tmp_path):
    path = tmp_path / "old.mp3"
    path.write_bytes(b"old")
    path.chmod(0o640)
    vocaudio.export_audio(Mock(export=Mock()), path)
    assert path.stat().st_mode & 0o777 == 0o640
