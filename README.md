<div align="center">

# vocaudio

**A command line tool that turns a JSON vocabulary deck into an MP3 study file.**

[![CI](https://img.shields.io/github/actions/workflow/status/DevBytAmir/vocaudio/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/DevBytAmir/vocaudio/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/DevBytAmir/vocaudio?style=flat-square)](https://github.com/DevBytAmir/vocaudio/releases/latest)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue?style=flat-square)](pyproject.toml)
[![License](https://img.shields.io/github/license/DevBytAmir/vocaudio?style=flat-square)](LICENSE)

<img src="docs/demo.gif" alt="vocaudio lists the sections of the example deck, previews a shuffled reverse test session, then generates the MP3" width="820">

</div>

vocaudio reads a deck of word pairs and speaks them into one MP3 with Google Text-to-Speech: the word you are learning, a pause, its translation, a pause, and on to the next. It works for any language pair that Google Text-to-Speech supports, so you can study by listening, on a walk or on a bus.

## Features

- **Three study modes.** `learning` repeats each word and leaves short pauses, `test` leaves a long pause to answer in, and `speed` runs through the deck quickly.
- **Active recall.** `--reverse` plays the translation first, so you say the word before you hear it.
- **Drill what you need.** Pick sections by ID or tag, shuffle words and sections, and repeat a shuffle with `--seed`.
- **See it before it speaks.** `--preview` prints the session in the order it will play, with every pause and repeat count.
- **Defaults in a file.** A JSON config holds your usual settings, and any flag on the command line overrides it.
- **Clear errors.** A bad deck or config names the field at fault, and a missing ffmpeg or output folder is caught before any speech is generated.

## Install

vocaudio needs Python 3.10 or newer and [ffmpeg](https://ffmpeg.org) on your `PATH` (`brew install ffmpeg` on macOS, `sudo apt install ffmpeg` on Ubuntu or Debian, or a build from ffmpeg.org on Windows).

```sh
pip install git+https://github.com/DevBytAmir/vocaudio
vocaudio --version
```

Speech comes from Google Text-to-Speech, so generating audio needs an internet connection. `--preview`, `--list-sections` and `--list-languages` work offline.

## Quick start

```sh
vocaudio -i example_deck.json -o study.mp3                          # learning mode
vocaudio -i example_deck.json --mode test --reverse --shuffle       # active recall
vocaudio -i example_deck.json --tags verbs --repeat-source 3 --slow # drill one tag
vocaudio -i example_deck.json --preview                             # show the plan, no audio
vocaudio -i example_deck.json --list-sections
vocaudio --list-languages
```

## Study modes

| Mode | Pause after prompt | Pause after answer | Pause between sections | Source repeats |
| --- | --- | --- | --- | --- |
| `learning` | 1500 ms | 1000 ms | 3000 ms | 2 |
| `test` | 4000 ms | 500 ms | 3000 ms | 1 |
| `speed` | 600 ms | 400 ms | 1500 ms | 2 |

The prompt is the word you hear first: the source word, or the translation with `--reverse`. Each pause and repeat count can be changed with its own flag.

## Options

| Option | Default | What it does |
| --- | --- | --- |
| `-i`, `--input FILE` | | The deck to read |
| `-o`, `--output FILE` | `output.mp3` | The MP3 to write, in a folder that exists |
| `--config FILE` | | A JSON file of default settings |
| `--lang-source CODE`, `--lang-target CODE` | from the deck | Language codes, such as `fi` and `en` |
| `--mode MODE` | `learning` | `learning`, `test` or `speed` |
| `--reverse` | off | Play the translation first |
| `--repeat-source N`, `--repeat-target N` | mode, 1 | Times each word is said, at least 1 |
| `--slow` | off | Slower speech for the source language |
| `--pause-source MS`, `--pause-target MS` | mode | Silence after the prompt and after the answer |
| `--pause-section MS` | mode | Silence between sections |
| `--pause-between-repeats MS` | 600 | Silence between repeats of a word |
| `--sections ID,...`, `--exclude-sections ID,...` | | Keep or drop sections by ID |
| `--tags TAG,...` | | Keep sections with any of these tags |
| `--shuffle`, `--shuffle-sections` | off | Shuffle the words in each section, or the sections |
| `--seed N` | | Make a shuffle repeatable |
| `--no-titles` | titles on | Skip the spoken section titles |
| `--preview` | | Print the session without generating audio |
| `--list-sections` | | Print each section's ID, tags and word count |
| `--list-languages` | | Print the supported language codes |

Every on and off option also has a `--no-` form, such as `--no-reverse`, to turn off a setting from the config file. Informational output goes to stdout, and progress and errors go to stderr.

## Deck format

```json
{
  "meta": { "title": "Finnish basics", "lang_source": "fi", "lang_target": "en" },
  "sections": [
    {
      "id": "nouns",
      "title_source": "Substantiivit",
      "title_target": "Nouns",
      "tags": ["nouns"],
      "words": [
        { "source": "koira", "target": "dog" },
        { "source": "kissa", "target": "cat" }
      ]
    }
  ]
}
```

Each section needs a unique `id` and at least one word, and each word needs a `source` and a `target`. Titles, tags and `meta` are optional, and other fields are ignored, so you can add notes to entries. `example_deck.json` is a complete deck to start from.

## Config file

Copy `config.example.json` to `config.json` and keep the settings you use most. Keys are the option names without the leading `--`, and keys that start with `_` are comments.

```json
{
  "input": "deck.json",
  "lang_source": "fi",
  "lang_target": "en",
  "mode": "test",
  "shuffle": true
}
```

```sh
vocaudio --config config.json --no-shuffle
```

Settings are taken from the command line first, then the config file, then the deck's `meta` for the languages, then the mode, then the defaults above.

## Development

```sh
pip install -e . pytest ruff mypy
python -m pytest
ruff check .
mypy vocaudio.py --ignore-missing-imports
```

The tests never call Google Text-to-Speech.

## License

[MIT](LICENSE)
