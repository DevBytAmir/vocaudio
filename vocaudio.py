"""VocAudio - Vocabulary Audio Trainer.

VocAudio generates spoken study audio from a structured JSON vocabulary
deck using Google Text-to-Speech (gTTS). Vocabulary pairs are rendered
into a timed audio sequence designed for listening-based language learning
and spaced recall practice.

Workflow::

    deck.json -> build audio timeline -> MP3

Typical usage::

    vocaudio -i deck.json

Terminology:

    source language - the language the user is actively learning.
    target language - the user's native or reference language.
"""

__version__ = "1.0.0"
__author__  = "DevBytAmir"
__license__ = "MIT"

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import NoReturn

from gtts import gTTS
from pydub import AudioSegment


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


PAUSE_SOURCE_MS = 1500
PAUSE_TARGET_MS = 1000
PAUSE_SECTION_MS = 3000


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------


def _err(msg: str = "") -> None:
    """Write a message to stderr.

    All diagnostic output (errors, warnings, progress) is routed here
    so that stdout remains clean for machine-readable commands.

    Args:
        msg: Text to print. Defaults to an empty line.
    """
    print(msg, file=sys.stderr)


def _die(msg: str) -> NoReturn:
    """Write an error message to stderr and exit with a non-zero status.

    Args:
        msg: Error message. The prefix ``ERROR: `` is added automatically.
    """
    _err(f"ERROR: {msg}")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Audio primitives
# ---------------------------------------------------------------------------


def tts_segment(text: str, lang: str) -> AudioSegment:
    """Convert text to an AudioSegment using Google Text-to-Speech.

    gTTS writes audio to a file rather than a buffer, so a temporary MP3
    is created on disk, loaded into pydub, and immediately deleted.

    Args:
        text: Text to synthesize.
        lang: BCP-47 language code recognised by gTTS (e.g. ``"en"``, ``"fi"``).

    Returns:
        AudioSegment containing the synthesized speech.

    Raises:
        gTTSError: If the gTTS request fails.
        OSError: If the temporary file cannot be created or removed.
    """
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        tmp_path = f.name
    try:
        gTTS(text=text, lang=lang).save(tmp_path)
        return AudioSegment.from_mp3(tmp_path)
    finally:
        os.unlink(tmp_path)


def silence(ms: int) -> AudioSegment:
    """Create a silent AudioSegment of the given duration.

    Args:
        ms: Duration of silence in milliseconds.

    Returns:
        AudioSegment representing silence.
    """
    return AudioSegment.silent(duration=ms)


# ---------------------------------------------------------------------------
# Audio builders
# ---------------------------------------------------------------------------


def build_section_title(section: dict, cfg: argparse.Namespace) -> AudioSegment:
    """Generate spoken audio for a section title.

    The source-language title is spoken first. If a target-language title
    is also present, a short gap and the translated title follow. A section
    pause is appended at the end.

    Args:
        section: Section dictionary containing ``title_source`` and
            optionally ``title_target``.
        cfg: Resolved CLI configuration namespace.

    Returns:
        AudioSegment representing the section introduction.
    """
    audio     = AudioSegment.empty()
    title_src = section.get("title_source", "")
    title_tgt = section.get("title_target", "")

    if title_src:
        audio += tts_segment(title_src, cfg.lang_source)
    if title_src and title_tgt:
        audio += silence(400)
    if title_tgt:
        audio += tts_segment(title_tgt, cfg.lang_target)

    audio += silence(PAUSE_SECTION_MS)
    return audio


def build_pair(source: str, target: str, cfg: argparse.Namespace) -> AudioSegment:
    """Build the audio sequence for a single vocabulary pair.

    The source is spoken once, followed by the target, with fixed pauses.

    Args:
        source: Word or phrase in the language being learned.
        target: Translation in the learner's native language.
        cfg: Resolved CLI configuration namespace.

    Returns:
        AudioSegment representing the complete vocabulary sequence.
    """
    audio  = tts_segment(source, cfg.lang_source)
    audio += silence(PAUSE_SOURCE_MS)
    audio += tts_segment(target, cfg.lang_target)
    audio += silence(PAUSE_TARGET_MS)

    return audio


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------


def generate(sections: list, cfg: argparse.Namespace) -> AudioSegment:
    """Generate the complete study audio track from deck sections.

    Sections and word pairs are rendered sequentially into a single
    AudioSegment. Progress is written to stderr so it does not interfere
    with stdout.

    This function performs audio composition only; it does not write to disk.

    Args:
        sections: List of section dictionaries.
        cfg: Resolved CLI configuration namespace.

    Returns:
        AudioSegment containing the final study audio.
    """
    combined = AudioSegment.empty()

    total = sum(len(s.get("words", [])) for s in sections)
    done  = 0

    for section in sections:
        title_src = section.get("title_source", section.get("id", ""))
        title_tgt = section.get("title_target", "")
        label     = f"{title_src} / {title_tgt}" if title_tgt else title_src
        words     = list(section.get("words", []))

        _err(f"\n  ▶  {label}  ({len(words)} words)")

        if not cfg.no_titles:
            combined += build_section_title(section, cfg)

        for w in words:
            src = w.get("source", "")
            tgt = w.get("target", "")

            if not src or not tgt:
                _err(f"\n         Skipping incomplete entry: {w}")
                continue

            combined += build_pair(src, tgt, cfg)
            done += 1
            pct = int(done / total * 100)
            bar = ("█" * (pct // 5)).ljust(20)
            print(
                f"\r      [{bar}] {pct:3d}%  ({done}/{total})",
                end="",
                flush=True,
                file=sys.stderr,
            )

        combined += silence(PAUSE_SECTION_MS)

    _err()
    return combined


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    """Build and return the command-line argument parser.

    Returns:
        Configured ArgumentParser instance.
    """
    p = argparse.ArgumentParser(
        prog="vocaudio",
        description="Generate a language vocabulary audio MP3 from a JSON deck.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  %(prog)s -i deck.json
        """,
    )

    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    g = p.add_argument_group("input / output")
    g.add_argument(
        "-i", "--input",
        metavar="FILE",
        default=None,
        help="Vocabulary JSON deck file (required)",
    )
    g.add_argument(
        "-o", "--output",
        metavar="FILE",
        default="output.mp3",
        help="Output MP3 filename (default: output.mp3)",
    )

    g = p.add_argument_group("languages")
    g.add_argument(
        "--lang-source",
        default=None,
        metavar="CODE",
        help=(
            "gTTS language code for the language being learned "
            "(overrides deck meta; e.g. fi, ja, de, ar)"
        ),
    )
    g.add_argument(
        "--lang-target",
        default=None,
        metavar="CODE",
        help=(
            "gTTS language code for the native reference language "
            "(overrides deck meta; e.g. en, fr, es)"
        ),
    )

    g = p.add_argument_group("presentation")
    g.add_argument(
        "--no-titles",
        action="store_true",
        help="Do not speak section titles",
    )

    return p


# ---------------------------------------------------------------------------
# Deck loading
# ---------------------------------------------------------------------------


def load_deck(path: Path) -> dict:
    """Load and parse a vocabulary deck from a JSON file.

    Args:
        path: Path to the deck JSON file.

    Returns:
        Parsed deck dictionary.

    Raises:
        SystemExit: If the file is missing or contains invalid JSON.
    """
    if not path.exists():
        _die(f"File not found: {path}")

    with open(path, encoding="utf-8") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError as exc:
            _die(f"Invalid JSON in '{path}': {exc}")


def resolve_languages(cfg: argparse.Namespace, meta: dict) -> None:
    """Populate missing language codes from the deck's meta block.

    Priority order: CLI flag -> deck meta.

    Args:
        cfg: Parsed CLI namespace (mutated in place).
        meta: The ``meta`` dictionary from the loaded deck.

    Raises:
        SystemExit: If either language code remains unset after all sources
            have been checked.
    """
    if cfg.lang_source is None:
        cfg.lang_source = meta.get("lang_source")
    if cfg.lang_target is None:
        cfg.lang_target = meta.get("lang_target")

    if not cfg.lang_source or not cfg.lang_target:
        _die(
            "Language codes must be provided via --lang-source / --lang-target, "
            "or the deck's 'meta.lang_source' / 'meta.lang_target' fields."
        )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    """Program entry point.

    Orchestrates CLI parsing, language resolution,
    deck loading, and audio generation.
    """
    parser = build_parser()
    cfg    = parser.parse_args()

    if cfg.input is None:
        parser.error("argument -i/--input is required")

    deck_path = Path(cfg.input)
    deck      = load_deck(deck_path)

    resolve_languages(cfg, deck.get("meta", {}))

    sections = deck.get("sections", [])
    if not sections:
        _die("Deck has no 'sections' key or it is empty.")

    _err(f"\n{'━'*56}")
    _err(f"  vocaudio  v{__version__}")
    _err(f"  Sections  : {len(sections)}")
    _err(f"  Output    : {cfg.output}")
    _err(f"{'━'*56}")

    audio = generate(sections, cfg)

    out_path = Path(cfg.output)
    audio.export(out_path, format="mp3")

    duration_s       = len(audio) / 1000
    minutes, seconds = divmod(int(duration_s), 60)
    size_mb          = out_path.stat().st_size / 1_048_576

    _err(f"\n  ✓  Saved: {out_path}")
    _err(f"     Duration : {minutes}m {seconds}s")
    _err(f"     Size     : {size_mb:.1f} MB\n")


if __name__ == "__main__":
    main()
