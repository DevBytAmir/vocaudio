# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.1.0] - 2026-12-29

### Added

- `--no-reverse`, `--no-slow`, `--no-shuffle`, `--no-shuffle-sections` and `--titles`, to turn off a setting from the config file.
- GitHub Actions CI that runs ruff and mypy, and the tests on Python 3.10 to 3.14 on Linux and on macOS and Windows.
- Ruff settings in `pyproject.toml`.

### Changed

- A spoken section title is followed by a 1 second gap instead of the section pause.
- The unknown config key, slow speech and filtering tests now fail when the behaviour they cover is broken.
- README says which output goes to stdout and which to stderr, and covers the config, deck and timing changes.
- README rewritten, with badges, a demo recording and install steps for installing from GitHub.

### Fixed

- vocaudio failed on import on Python 3.13 and newer, which removed the `audioop` module that pydub uses. `audioop-lts` is now installed there.
- `mode`, `output` and `input` in a config file were ignored.
- Config values were not checked, so `"reverse": "false"` turned reverse on and a list for `sections` crashed. Unknown keys and wrong types are now errors, and an unreadable config no longer shows a traceback.
- `config.example.json` set `repeat_source`, which overrode every mode's repeat count.
- Malformed decks crashed with a traceback or were partly skipped. Decks are now checked when loaded, and an error names the field, such as `sections[1].words[0].target`. Section IDs must be unique.
- `--list-sections` asked for language codes it does not need.
- Empty items in `--sections`, `--exclude-sections` and `--tags`, as in `nouns,`, matched sections without an ID or with an empty tag.
- Negative repeat counts and pauses were accepted, so `--repeat-source -1` silently dropped every source word.
- The section pause was added after the last section, so every file ended in silence.
- With `--reverse`, the long pause in test mode came after the answer instead of after the prompt. `--pause-source` and `--pause-target` are now the pauses after the prompt and after the answer.
- `--preview` ignored the shuffle order, the seed, `--no-titles`, `--reverse` and the pause settings. It now shows the same session that is generated, with every pause and repeat count.
- A missing ffmpeg or output folder was only found after all the speech was generated. Both are now checked first.
- A failed speech request showed a traceback. The error now names the text and the section.
- A failed export could leave a broken MP3 in place of the old one. The MP3 is written to a temporary file and moved into place when it is complete.

## [1.0.0] - 2026-03-04

### Added

- MIT license.
- `vocaudio -i deck.json -o study.mp3` reads a JSON deck and speaks each word and its translation into one MP3, with Google Text-to-Speech.
- Spoken section titles, and `--no-titles` to leave them out.
- `--lang-source` and `--lang-target`, which override the languages in the deck's `meta`.
- Study modes `learning`, `test` and `speed` with `--mode`.
- `--repeat-source`, `--repeat-target`, `--pause-source`, `--pause-target`, `--pause-section`, `--pause-between-repeats` and `--slow`.
- `--reverse` plays the translation first.
- `--sections`, `--exclude-sections` and `--tags`.
- `--shuffle`, `--shuffle-sections` and `--seed`.
- Language codes are checked against the ones Google Text-to-Speech supports, with suggestions for a close match.
- `--list-languages`.
- `--preview` prints the session without generating audio, and `--list-sections` prints each section's ID, tags and word count.
- `--config` reads default settings from a JSON file, and `config.example.json` shows one.
- README with installation, usage, the options, the deck format and the config file.

[Unreleased]: https://github.com/DevBytAmir/vocaudio/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/DevBytAmir/vocaudio/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/DevBytAmir/vocaudio/releases/tag/v1.0.0
