"""VocAudio - Vocabulary Audio Trainer.

VocAudio generates spoken study audio from a structured JSON vocabulary
deck using Google Text-to-Speech (gTTS). Vocabulary pairs are rendered
into a timed audio sequence designed for listening-based language learning
and spaced recall practice.

Workflow::

    deck.json -> filter sections -> build audio timeline -> MP3

Typical usage::

    vocaudio -i deck.json
    vocaudio -i deck.json --mode test --reverse
    vocaudio --config config.json -i deck.json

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
import random
import sys
import tempfile
from functools import partial
from pathlib import Path
from typing import NoReturn

from gtts import gTTS
from gtts.lang import tts_langs
from pydub import AudioSegment
from pydub.utils import which

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


# Timing and repetition presets for each named study mode.
#
# Each value is a tuple of:
#   (pause_after_prompt_ms, pause_after_answer_ms, pause_section_ms, repeat_source)
#
# These defaults can be overridden individually by CLI flags or a config file.
MODE_PRESETS: dict[str, tuple[int, int, int, int]] = {
    "learning": (1500, 1000, 3000, 2),
    "test":     (4000,  500, 3000, 1),
    "speed":    ( 600,  400, 1500, 2),
}

TITLE_GAP_MS = 1000
TITLE_TRANSLATION_GAP_MS = 400

# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------


def _out(msg: str = "") -> None:
    """Write a message to stdout.

    Args:
        msg: Text to print. Defaults to an empty line.
    """
    print(msg)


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


def tts_segment(text: str, lang: str, slow: bool = False) -> AudioSegment:
    """Convert text to an AudioSegment using Google Text-to-Speech.

    gTTS writes audio to a file rather than a buffer, so a temporary MP3
    is created on disk, loaded into pydub, and immediately deleted.

    Args:
        text: Text to synthesize.
        lang: BCP-47 language code recognised by gTTS (e.g. ``"en"``, ``"fi"``).
        slow: Whether to request slower pronunciation. Useful for phonetically
            complex languages at the beginner stage.

    Returns:
        AudioSegment containing the synthesized speech.

    Raises:
        gTTSError: If the gTTS request fails.
        OSError: If the temporary file cannot be created or removed.
    """
    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        tmp_path = f.name
    try:
        gTTS(text=text, lang=lang, slow=slow).save(tmp_path)
        return AudioSegment.from_mp3(tmp_path)
    finally:
        os.unlink(tmp_path)


class SpeechRequestError(Exception):
    """Carry the text and cause of a failed speech request."""

    def __init__(self, text: str, cause: Exception) -> None:
        self.text = text
        super().__init__(str(cause))


def _speak(text: str, lang: str, slow: bool = False) -> AudioSegment:
    """Render speech and attach its text to any synthesis error.

    Args:
        text: Text to synthesize.
        lang: gTTS language code.
        slow: Whether to use slow pronunciation.

    Returns:
        AudioSegment containing the synthesized speech.

    Raises:
        SpeechRequestError: If speech cannot be rendered.
    """
    try:
        return tts_segment(text, lang, slow=slow)
    except Exception as exc:
        raise SpeechRequestError(text, exc) from exc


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
    is also present, a short gap and the translated title follow. A fixed
    gap follows the last spoken title.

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
        audio += _speak(title_src, cfg.lang_source, slow=cfg.slow)
    if title_src and title_tgt:
        audio += silence(TITLE_TRANSLATION_GAP_MS)
    if title_tgt:
        audio += _speak(title_tgt, cfg.lang_target)

    if title_src or title_tgt:
        audio += silence(TITLE_GAP_MS)
    return audio


def _repeated(
    text: str,
    lang: str,
    slow: bool,
    n: int,
    gap_ms: int,
) -> AudioSegment:
    """Speak a single phrase n times with a gap between each utterance.

    Args:
        text: Text to synthesize.
        lang: BCP-47 language code.
        slow: Whether to use slow TTS.
        n: Number of repetitions.
        gap_ms: Silence in milliseconds inserted between repetitions.

    Returns:
        AudioSegment containing the repeated phrase.
    """
    seg = AudioSegment.empty()
    for i in range(n):
        if i > 0:
            seg += silence(gap_ms)
        seg += _speak(text, lang, slow=slow)
    return seg


def build_pair(source: str, target: str, cfg: argparse.Namespace) -> AudioSegment:
    """Build the audio sequence for a single vocabulary pair.

    Playback order is determined by the ``cfg.reverse`` flag:

    Normal (learn)::

        source x N -> pause -> target x M -> pause

    Reverse (recall)::

        target x M -> pause -> source x N -> pause

    The prompt is followed by ``cfg.pause_source`` and the answer by
    ``cfg.pause_target``, in either direction.

    Args:
        source: Word or phrase in the language being learned.
        target: Translation in the learner's native language.
        cfg: Resolved CLI configuration namespace.

    Returns:
        AudioSegment representing the complete vocabulary sequence.
    """
    gap = cfg.pause_between_repeats

    if cfg.reverse:
        audio  = _repeated(target, cfg.lang_target, False,    cfg.repeat_target, gap)
        audio += silence(cfg.pause_source)
        audio += _repeated(source, cfg.lang_source, cfg.slow, cfg.repeat_source, gap)
        audio += silence(cfg.pause_target)
    else:
        audio  = _repeated(source, cfg.lang_source, cfg.slow, cfg.repeat_source, gap)
        audio += silence(cfg.pause_source)
        audio += _repeated(target, cfg.lang_target, False,    cfg.repeat_target, gap)
        audio += silence(cfg.pause_target)

    return audio


# ---------------------------------------------------------------------------
# Filtering
# ---------------------------------------------------------------------------


def filter_sections(sections: list, cfg: argparse.Namespace) -> list:
    """Filter deck sections according to CLI options.

    Filters are applied in the following order:

    1. Explicit inclusion via ``--sections``.
    2. Explicit exclusion via ``--exclude-sections``.
    3. Tag filtering via ``--tags`` (any-match).

    Args:
        sections: Full list of section dictionaries from the deck.
        cfg: Resolved CLI configuration namespace.

    Returns:
        Filtered list of section dictionaries, preserving original order.
    """
    result = sections

    if cfg.sections:
        wanted = {s.strip().lower() for s in cfg.sections.split(",") if s.strip()}
        result = [s for s in result if s.get("id", "").lower() in wanted]

    if cfg.exclude_sections:
        excluded = {
            s.strip().lower() for s in cfg.exclude_sections.split(",") if s.strip()
        }
        result   = [s for s in result if s.get("id", "").lower() not in excluded]

    if cfg.tags:
        wanted_tags = {t.strip().lower() for t in cfg.tags.split(",") if t.strip()}
        result = [
            s for s in result
            if wanted_tags & {t.lower() for t in s.get("tags", [])}
        ]

    return result


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------


def build_session(sections: list, cfg: argparse.Namespace) -> list:
    """Build the playback order without mutating the deck's lists.

    Args:
        sections: Filtered sections in deck order.
        cfg: Resolved CLI configuration namespace.

    Returns:
        Section dictionaries with word lists in playback order.
    """
    rng = random.Random(cfg.seed)
    session = [{**section, "words": list(section["words"])} for section in sections]
    if cfg.shuffle_sections:
        rng.shuffle(session)
    if cfg.shuffle:
        for section in session:
            rng.shuffle(section["words"])
    return session


def generate(sections: list, cfg: argparse.Namespace) -> AudioSegment:
    """Generate the complete study audio track from filtered sections.

    Sections and word pairs are rendered sequentially into a single
    AudioSegment. Progress is written to stderr so it does not interfere
    with stdout.

    This function performs audio composition only; it does not write to disk.

    Args:
        sections: Filtered, ordered list of section dictionaries.
        cfg: Resolved CLI configuration namespace.

    Returns:
        AudioSegment containing the final study audio.
    """
    combined = AudioSegment.empty()

    total = sum(len(s.get("words", [])) for s in sections)
    done  = 0

    for index, section in enumerate(sections):
        if index > 0:
            combined += silence(cfg.pause_section)

        title_src = section.get("title_source", section.get("id", ""))
        title_tgt = section.get("title_target", "")
        label     = f"{title_src} / {title_tgt}" if title_tgt else title_src
        words     = section["words"]

        _err(f"\n  ▶  {label}  ({len(words)} words)")

        try:
            if cfg.titles:
                combined += build_section_title(section, cfg)

            for w in words:
                combined += build_pair(w["source"], w["target"], cfg)
                done += 1
                pct = int(done / total * 100)
                bar = ("█" * (pct // 5)).ljust(20)
                print(
                    f"\r      [{bar}] {pct:3d}%  ({done}/{total})",
                    end="",
                    flush=True,
                    file=sys.stderr,
                )
        except SpeechRequestError as exc:
            sid = section["id"]
            _die(f"speech request failed for '{exc.text}' in section '{sid}': {exc}")

    _err()
    return combined


def export_audio(audio: AudioSegment, path: Path) -> None:
    """Export an MP3 and replace the destination after a successful write.

    Args:
        audio: Complete audio track.
        path: Destination MP3 path.

    Raises:
        SystemExit: If the export or replacement fails.
    """
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent, suffix=".mp3", mode="w+b", delete=False,
        ) as temp_file:
            temp_path = Path(temp_file.name)
            audio.export(temp_file, format="mp3")
        # The temporary file is private; give the MP3 the mode a new file
        # would get, or keep the mode of the file it replaces.
        if path.exists():
            mode = path.stat().st_mode & 0o777
        else:
            umask = os.umask(0)
            os.umask(umask)
            mode = 0o666 & ~umask
        os.chmod(temp_path, mode)
        os.replace(temp_path, path)
    except Exception as exc:
        _die(f"could not export '{path}': {exc}")
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Informational display
# ---------------------------------------------------------------------------


def show_preview(sections: list, cfg: argparse.Namespace) -> None:
    """Print a human-readable preview of the study session.

    Outputs the active configuration, section list, and all vocabulary
    pairs without generating audio. Output is written to stdout.

    Args:
        sections: Filtered deck sections and words in playback order.
        cfg: Resolved CLI configuration namespace.
    """
    langs    = tts_langs()
    src_name = langs.get(cfg.lang_source, cfg.lang_source)
    tgt_name = langs.get(cfg.lang_target, cfg.lang_target)
    total    = sum(len(s.get("words", [])) for s in sections)

    _out(f"\n{'━'*56}")
    _out("  PREVIEW")
    reverse  = "  [REVERSE]" if cfg.reverse else ""
    rows = [
        ("Source language", f"{src_name} ({cfg.lang_source})"),
        ("Target language", f"{tgt_name} ({cfg.lang_target})"),
        ("Mode", f"{cfg.mode.upper()}{reverse}"),
        ("Shuffle words", cfg.shuffle),
        ("Shuffle sections", cfg.shuffle_sections),
        ("Seed", cfg.seed),
        ("Repeat source", f"{cfg.repeat_source}x"),
        ("Repeat target", f"{cfg.repeat_target}x"),
        ("Slow TTS", cfg.slow),
        ("Spoken titles", cfg.titles),
        ("Pause after prompt", f"{cfg.pause_source} ms"),
        ("Pause after answer", f"{cfg.pause_target} ms"),
        ("Pause between repeats", f"{cfg.pause_between_repeats} ms"),
        ("Pause between sections", f"{cfg.pause_section} ms"),
    ]
    if cfg.titles:
        rows.append(("Gap after a title", f"{TITLE_GAP_MS} ms"))
    for label, value in rows:
        _out(f"  {label:<23s}: {value}")
    _out(f"{'━'*56}\n")

    for section in sections:
        sid       = section.get("id", "?")
        title_src = section.get("title_source", "")
        title_tgt = section.get("title_target", "")
        tags      = ", ".join(section.get("tags", [])) or "-"
        words     = section.get("words", [])
        label     = f"{title_src} ({title_tgt})" if title_tgt else title_src

        _out(f"  [{sid}]  {label}")
        _out(f"      tags: {tags}  |  {len(words)} word(s)")
        spoken = "yes" if cfg.titles and (title_src or title_tgt) else "no"
        _out(f"      Spoken title: {spoken}")
        prompt, answer = ("target", "source") if cfg.reverse else ("source", "target")
        for w in words:
            _out(f"      {w[prompt]:30s}->  {w[answer]}")
        _out()

    _out(f"  Total sections : {len(sections)}")
    _out(f"  Total words    : {total}\n")


def show_sections(deck_path: Path, sections: list) -> None:
    """Print all sections in the deck with their IDs, titles, tags, and counts.

    Output is written to stdout.

    Args:
        deck_path: Path to the deck file, used in the header.
        sections: Full list of section dictionaries from the deck.
    """
    _out(f"\n  Sections in '{deck_path.name}':\n")
    for s in sections:
        sid   = s.get("id", "(no id)")
        tsrc  = s.get("title_source", "")
        ttgt  = s.get("title_target", "")
        tags  = ", ".join(s.get("tags", [])) or "-"
        count = len(s.get("words", []))
        _out(f"  {sid:<35s} {tsrc} / {ttgt}")
        _out(f"  {'':35s} tags: {tags}  |  words: {count}\n")


def show_languages() -> None:
    """Print all gTTS-supported language codes and their names to stdout."""
    langs = tts_langs()
    width = max(len(k) for k in langs)
    _out(f"\n  {'CODE':<{width+2}}LANGUAGE")
    _out(f"  {'────':<{width+2}}────────")
    for code, name in sorted(langs.items(), key=lambda x: x[1]):
        _out(f"  {code:<{width+2}}{name}")
    _out(f"\n  {len(langs)} languages supported.\n")


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


def load_config(path: str) -> dict:
    """Load a JSON configuration file.

    Args:
        path: Path to the configuration file.

    Returns:
        Dictionary of configuration key-value pairs.

    Raises:
        SystemExit: If the file cannot be read or is not a JSON object.
    """
    try:
        with open(path, encoding="utf-8") as f:
            config = json.load(f)
    except (OSError, ValueError) as exc:
        _die(f"Could not read config '{path}': {exc}")
    if not isinstance(config, dict):
        _die(f"Config '{path}' must be a JSON object")
    return config


def _bounded_int(value: str | int, *, minimum: int) -> int:
    """Parse an integer option and enforce its inclusive lower bound.

    Args:
        value: CLI token or an already type-checked config value.
        minimum: Smallest permitted integer.

    Returns:
        Parsed integer.

    Raises:
        argparse.ArgumentTypeError: If the value is invalid or too small.
    """
    message = f"must be an integer at least {minimum}"
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(message) from exc
    if number < minimum:
        raise argparse.ArgumentTypeError(message)
    return number


def apply_config(cfg: argparse.Namespace, config: dict) -> None:
    """Validate config values and fill options absent from the command line.

    Keys may use underscores or hyphens, and keys that start with ``_`` are
    comments. Every other key and value is checked, including values that an
    explicit CLI option overrides.

    Args:
        cfg: Parsed CLI namespace (mutated in place).
        config: Configuration dictionary loaded from a JSON file.

    Raises:
        SystemExit: If a key is unknown or a value is invalid.
    """
    for key, value in config.items():
        if key.startswith("_"):
            continue
        attr = key.replace("-", "_")
        expected: type
        if attr in {
            "input", "output", "lang_source", "lang_target", "mode",
            "sections", "exclude_sections", "tags",
        }:
            expected = str
        elif attr in {
            "reverse", "slow", "shuffle", "shuffle_sections", "titles",
            "preview", "list_sections", "list_languages",
        }:
            expected = bool
        elif attr in {
            "repeat_source", "repeat_target", "pause_source", "pause_target",
            "pause_section", "pause_between_repeats", "seed",
        }:
            expected = int
        else:
            _die(f"Unknown config key '{key}'")

        if type(value) is not expected:
            _die(f"Config key '{key}' must be of type {expected.__name__}")
        if attr == "mode" and value not in MODE_PRESETS:
            _die(f"Config key '{key}' must be one of: {', '.join(MODE_PRESETS)}")
        if attr.startswith(("repeat_", "pause_")):
            minimum = 1 if attr.startswith("repeat_") else 0
            try:
                _bounded_int(value, minimum=minimum)
            except argparse.ArgumentTypeError as exc:
                _die(f"Config key '{key}' {exc}")
        if getattr(cfg, attr) is None:
            setattr(cfg, attr, value)


def apply_mode_defaults(cfg: argparse.Namespace) -> None:
    """Fill unset options from the selected preset and built-in defaults.

    Args:
        cfg: Parsed CLI namespace (mutated in place).
    """
    if cfg.mode is None:
        cfg.mode = "learning"
    pause_src, pause_tgt, pause_sec, rep_src = MODE_PRESETS[cfg.mode]

    defaults = {
        "pause_source":          pause_src,
        "pause_target":          pause_tgt,
        "pause_section":         pause_sec,
        "repeat_source":         rep_src,
        "repeat_target":         1,
        "pause_between_repeats": 600,
        "output":                "output.mp3",
        "titles":                True,
        "reverse":               False,
        "slow":                  False,
        "shuffle":               False,
        "shuffle_sections":      False,
    }
    for attr, value in defaults.items():
        if getattr(cfg, attr) is None:
            setattr(cfg, attr, value)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def validate_languages(cfg: argparse.Namespace) -> None:
    """Validate source and target language codes against the gTTS support list.

    Args:
        cfg: Resolved CLI configuration namespace.

    Raises:
        SystemExit: If either language code is unsupported.
    """
    supported = tts_langs()
    errors: list[str] = []

    for attr, label in [("lang_source", "source"), ("lang_target", "target")]:
        code = getattr(cfg, attr)
        if code not in supported:
            candidates = [k for k in supported if k.startswith(code[:2])]
            hint = f"  Did you mean: {', '.join(candidates)}" if candidates else ""
            errors.append(f"  Unsupported {label} language code: '{code}'.{hint}")

    if errors:
        _err("ERROR: Invalid language code(s):")
        for msg in errors:
            _err(msg)
        _err("\nRun with --list-languages to see all supported codes.")
        sys.exit(1)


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
        argument_default=None,
        epilog="""
modes:
  learning  source x2 -> target x1  standard listen-and-learn
  test      source x1 -> long pause -> target  self-testing with recall gap
  speed     rapid cycling through all pairs

examples:
  %(prog)s -i deck.json
  %(prog)s -i deck.json --mode test --reverse --shuffle
  %(prog)s -i deck.json --tags verbs,nouns --repeat-source 3 --slow
  %(prog)s -i deck.json --sections kitchen,bedroom --preview
  %(prog)s -i deck.json --list-sections
  %(prog)s --list-languages
  %(prog)s --config myconfig.json -i deck.json --mode speed
        """,
    )

    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    g = p.add_argument_group("input / output")
    g.add_argument(
        "-i", "--input",
        metavar="FILE",
        help="Vocabulary JSON deck file (can be set in the config)",
    )
    g.add_argument(
        "-o", "--output",
        metavar="FILE",
        help="Output MP3 filename (default: output.mp3)",
    )
    g.add_argument(
        "--config",
        metavar="FILE",
        help="JSON config file supplying persistent defaults",
    )

    g = p.add_argument_group("languages")
    g.add_argument(
        "--lang-source",
        metavar="CODE",
        help=(
            "gTTS language code for the language being learned "
            "(overrides deck meta; e.g. fi, ja, de, ar)"
        ),
    )
    g.add_argument(
        "--lang-target",
        metavar="CODE",
        help=(
            "gTTS language code for the native reference language "
            "(overrides deck meta; e.g. en, fr, es)"
        ),
    )

    g = p.add_argument_group("study mode")
    g.add_argument(
        "--mode",
        choices=["learning", "test", "speed"],
        help="Timing preset (default: learning)",
    )
    g.add_argument(
        "--reverse",
        action=argparse.BooleanOptionalAction,
        help="Hear native language first - harder self-test direction",
    )

    g = p.add_argument_group("repetition")
    g.add_argument(
        "--repeat-source",
        type=partial(_bounded_int, minimum=1),
        metavar="N",
        help="Times to say the source word per entry (overrides mode preset)",
    )
    g.add_argument(
        "--repeat-target",
        type=partial(_bounded_int, minimum=1),
        metavar="N",
        help="Times to say the target word per entry (default: 1)",
    )
    g.add_argument(
        "--slow",
        action=argparse.BooleanOptionalAction,
        help="Request slower TTS pronunciation for the source language",
    )

    g = p.add_argument_group("pauses (milliseconds - each overrides mode preset)")
    g.add_argument(
        "--pause-source",
        type=partial(_bounded_int, minimum=0),
        metavar="MS",
        help="Silence after the prompt word",
    )
    g.add_argument(
        "--pause-target",
        type=partial(_bounded_int, minimum=0),
        metavar="MS",
        help="Silence after the answer word",
    )
    g.add_argument(
        "--pause-section",
        type=partial(_bounded_int, minimum=0),
        metavar="MS",
        help="Silence between sections",
    )
    g.add_argument(
        "--pause-between-repeats",
        type=partial(_bounded_int, minimum=0),
        metavar="MS",
        help="Silence between repeated utterances (default: 600)",
    )

    g = p.add_argument_group("filtering")
    g.add_argument(
        "--sections",
        metavar="ID,ID,...",
        help="Only include these section IDs (comma-separated)",
    )
    g.add_argument(
        "--exclude-sections",
        metavar="ID,ID,...",
        help="Exclude these section IDs (comma-separated)",
    )
    g.add_argument(
        "--tags",
        metavar="TAG,TAG,...",
        help="Only include sections that match any of the given tags",
    )

    g = p.add_argument_group("order")
    g.add_argument(
        "--shuffle",
        action=argparse.BooleanOptionalAction,
        help="Shuffle words within each section",
    )
    g.add_argument(
        "--shuffle-sections",
        action=argparse.BooleanOptionalAction,
        help="Shuffle section order",
    )
    g.add_argument(
        "--seed",
        type=int,
        metavar="N",
        help="Random seed for reproducible shuffles",
    )

    g = p.add_argument_group("presentation")
    g.add_argument(
        "--titles",
        action=argparse.BooleanOptionalAction,
        help="Speak section titles (default: on)",
    )

    g = p.add_argument_group("utility")
    g.add_argument(
        "--preview",
        action="store_true",
        default=None,
        help="Display what would be generated without creating audio",
    )
    g.add_argument(
        "--list-sections",
        action="store_true",
        default=None,
        help="Print all section IDs, tags, and word counts, then exit",
    )
    g.add_argument(
        "--list-languages",
        action="store_true",
        default=None,
        help="Print all gTTS-supported language codes, then exit",
    )

    return p


# ---------------------------------------------------------------------------
# Deck loading
# ---------------------------------------------------------------------------


def load_deck(path: Path) -> dict:
    """Load and validate a vocabulary deck from a JSON file.

    Args:
        path: Path to the deck JSON file.

    Returns:
        Validated deck dictionary.

    Raises:
        SystemExit: If the file cannot be read or the deck is invalid.
    """
    try:
        with open(path, encoding="utf-8") as f:
            deck = json.load(f)
    except (OSError, ValueError) as exc:
        _die(f"Could not read deck '{path}': {exc}")

    if not isinstance(deck, dict):
        _die("deck must be an object")
    meta = deck.get("meta", {})
    if not isinstance(meta, dict):
        _die("meta must be an object")
    for key in ("lang_source", "lang_target"):
        if key in meta and not isinstance(meta[key], str):
            _die(f"meta.{key} must be a string")

    sections = deck.get("sections")
    if not isinstance(sections, list) or not sections:
        _die("sections must be a non-empty list")
    ids: set[str] = set()
    for i, section in enumerate(sections):
        prefix = f"sections[{i}]"
        if not isinstance(section, dict):
            _die(f"{prefix} must be an object")
        sid = section.get("id")
        if not isinstance(sid, str) or not sid.strip():
            _die(f"{prefix}.id must be a non-empty string")
        if sid.lower() in ids:
            _die(f"{prefix}.id must be unique (duplicate '{sid}')")
        ids.add(sid.lower())
        for key in ("title_source", "title_target"):
            if key in section and not isinstance(section[key], str):
                _die(f"{prefix}.{key} must be a string")
        tags = section.get("tags", [])
        if not isinstance(tags, list):
            _die(f"{prefix}.tags must be a list of strings")
        for j, tag in enumerate(tags):
            if not isinstance(tag, str):
                _die(f"{prefix}.tags[{j}] must be a string")

        words = section.get("words")
        if not isinstance(words, list) or not words:
            _die(f"{prefix}.words must be a non-empty list")
        for j, word in enumerate(words):
            word_path = f"{prefix}.words[{j}]"
            if not isinstance(word, dict):
                _die(f"{word_path} must be an object")
            for key in ("source", "target"):
                value = word.get(key)
                if not isinstance(value, str) or not value.strip():
                    _die(f"{word_path}.{key} must be a non-empty string")

    return deck


def resolve_languages(cfg: argparse.Namespace, meta: dict) -> None:
    """Populate missing language codes from the deck's meta block.

    Priority order: CLI flag -> config file -> deck meta.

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
            "a config file, or the deck's 'meta.lang_source' / 'meta.lang_target' fields.\n"
            "Run --list-languages to see all supported codes."
        )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    """Program entry point.

    Orchestrates CLI parsing, configuration resolution, validation,
    deck loading, optional filtering, and audio generation.
    """
    parser = build_parser()
    cfg    = parser.parse_args()

    if cfg.config is not None:
        apply_config(cfg, load_config(cfg.config))

    if cfg.list_languages:
        show_languages()
        sys.exit(0)

    if cfg.input is None:
        parser.error("argument -i/--input is required")

    deck_path = Path(cfg.input)
    deck      = load_deck(deck_path)

    sections = deck["sections"]
    if cfg.list_sections:
        show_sections(deck_path, sections)
        sys.exit(0)

    resolve_languages(cfg, deck.get("meta", {}))
    validate_languages(cfg)
    apply_mode_defaults(cfg)

    sections = filter_sections(sections, cfg)
    if not sections:
        _die("No sections matched the specified filters.")

    sections = build_session(sections, cfg)

    if cfg.preview:
        show_preview(sections, cfg)
        sys.exit(0)

    out_path = Path(cfg.output)
    if not out_path.parent.is_dir():
        _die(f"output folder does not exist: {out_path.parent}")
    for program in ("ffmpeg", "ffprobe"):
        if which(program) is None:
            _die(f"{program} not found on PATH")

    langs    = tts_langs()
    src_name = langs.get(cfg.lang_source, cfg.lang_source)
    tgt_name = langs.get(cfg.lang_target, cfg.lang_target)

    _err(f"\n{'━'*56}")
    _err(f"  vocaudio  v{__version__}")
    _err(f"  Learning  : {src_name} ({cfg.lang_source})")
    _err(f"  Native    : {tgt_name} ({cfg.lang_target})")
    _err(f"  Mode      : {cfg.mode.upper()}{'  [REVERSE]' if cfg.reverse else ''}")
    _err(f"  Sections  : {len(sections)}")
    _err(f"  Output    : {cfg.output}")
    _err(f"{'━'*56}")

    audio = generate(sections, cfg)

    export_audio(audio, out_path)

    duration_s       = len(audio) / 1000
    minutes, seconds = divmod(int(duration_s), 60)
    size_mb          = out_path.stat().st_size / 1_048_576

    _err(f"\n  ✓  Saved: {out_path}")
    _err(f"     Duration : {minutes}m {seconds}s")
    _err(f"     Size     : {size_mb:.1f} MB\n")


if __name__ == "__main__":
    main()
