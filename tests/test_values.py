"""Repeat and pause limits apply to both CLI and config values."""

import pytest

import vocaudio


@pytest.mark.parametrize(
    ("option", "minimum"),
    [
        ("repeat-source", 1),
        ("repeat-target", 1),
        ("pause-source", 0),
        ("pause-target", 0),
        ("pause-section", 0),
        ("pause-between-repeats", 0),
    ],
)
def test_cli_and_config_numeric_limits(option, minimum, capsys):
    parser = vocaudio.build_parser()
    attr = option.replace("-", "_")
    with pytest.raises(SystemExit, match="^2$"):
        parser.parse_args([f"--{option}", str(minimum - 1)])
    message = f"--{option}: must be an integer at least {minimum}"
    assert message in capsys.readouterr().err
    cfg = parser.parse_args([f"--{option}", str(minimum)])
    assert getattr(cfg, attr) == minimum

    cfg = parser.parse_args([])
    with pytest.raises(SystemExit, match="^1$"):
        vocaudio.apply_config(cfg, {attr: minimum - 1})
    assert capsys.readouterr().err == (
        f"ERROR: Config key '{attr}' must be an integer at least {minimum}\n"
    )
    vocaudio.apply_config(cfg, {attr: minimum})
    assert getattr(cfg, attr) == minimum
