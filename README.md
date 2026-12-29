# vocaudio

![GitHub release](https://img.shields.io/github/v/release/DevBytAmir/vocaudio?style=for-the-badge&color=FF8C00)
![Python](https://img.shields.io/badge/python-3.10+-455A64?style=for-the-badge&logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/platform-cross--platform-455A64?style=for-the-badge)
![License](https://img.shields.io/badge/license-MIT-388E3C?style=for-the-badge)

A command-line tool that converts a JSON vocabulary deck into an MP3 audio study file. Supports any language pair available via Google Text-to-Speech.

```
source word  ->  [pause]  ->  translation  ->  [pause]  ->  next word ...
```

## Features

- Any language pair - Finnish→English, Japanese→Spanish, Arabic→French, etc.
- Three study-mode presets: `learning`, `test`, `speed`
- Reverse mode for active recall - hear the translation first, produce the source word
- Filter by section ID or tag to drill specific word groups
- Shuffle words and/or sections for varied sessions
- Reproducible shuffles via `--seed`
- Slow TTS for phonetically difficult languages
- JSON config file for persistent personal defaults
- Dry-run `--preview` before committing to audio generation


## Requirements

- Python 3.10+
- ffmpeg and ffprobe on PATH (both ship with ffmpeg)

**Install ffmpeg:**

```bash
# macOS
brew install ffmpeg

# Ubuntu / Debian
sudo apt install ffmpeg

# Fedora
sudo dnf install ffmpeg

# Windows - download from https://ffmpeg.org and add to PATH
```

**Install Python dependencies:**

```bash
pip install -r requirements.txt
```

## Quick Start

```bash
# Learning mode - source ×2, then translation ×1
python vocaudio.py -i example_deck.json -o study.mp3

# Self-test - hear each word once, long pause, then translation
python vocaudio.py -i example_deck.json --mode test

# Active recall - hear translation first, recall the source word
python vocaudio.py -i example_deck.json --mode test --reverse --shuffle

# Drill words tagged "verbs", spoken slowly
python vocaudio.py -i example_deck.json --tags verbs --slow

# Drill specific sections
python vocaudio.py -i example_deck.json --sections nouns,verbs

# Preview the session plan without generating audio
python vocaudio.py -i example_deck.json --preview

# List all sections in a deck
python vocaudio.py -i example_deck.json --list-sections

# List all supported language codes
python vocaudio.py --list-languages
```

## Options

### Input / Output

| Flag | Default | Description |
|---|---|---|
| `-i / --input` | required | Vocabulary JSON deck file (CLI or config) |
| `-o / --output` | `output.mp3` | Output MP3 filename in an existing folder |
| `--config` | - | JSON config file for persistent defaults |

The destination is replaced only after the MP3 export succeeds. If a speech
request fails, the error identifies the text and section.

### Languages

| Flag | Default | Description |
|---|---|---|
| `--lang-source` | from deck | Language code for the language being learned (e.g. `fi`, `ja`, `de`) |
| `--lang-target` | from deck | Language code for your native language (e.g. `en`, `fr`, `es`) |

Priority order: CLI flag -> config file -> deck `meta` block.

### Study Mode

| Flag | Default | Description |
|---|---|---|
| `--mode` | `learning` | `learning`, `test`, or `speed` |
| `--reverse` / `--no-reverse` | off | Hear translation first - harder self-test direction |

**Mode presets:**

| Mode | Pause after prompt | Pause after answer | Pause between sections | Repeat source |
|---|---|---|---|---|
| `learning` | 1500 ms | 1000 ms | 3000 ms | 2× |
| `test` | 4000 ms | 500 ms | 3000 ms | 1× |
| `speed` | 600 ms | 400 ms | 1500 ms | 2× |

### Repetition

| Flag | Default | Description |
|---|---|---|
| `--repeat-source N` | mode preset | Times to repeat the source word |
| `--repeat-target N` | `1` | Times to repeat the translation |
| `--slow` / `--no-slow` | off | Slow TTS for the source language |

Repeat counts must be at least 1.

### Pauses (milliseconds - each overrides the mode preset)

| Flag | Description |
|---|---|
| `--pause-source MS` | Silence after the prompt word |
| `--pause-target MS` | Silence after the answer word |
| `--pause-section MS` | Silence between sections |
| `--pause-between-repeats MS` | Silence between repeated utterances (default: 600) |

Pauses must be zero or greater. In reverse mode the translation is the prompt and the source word is
the answer. A fixed 1000 ms gap follows a spoken section title. The section
pause is used only between sections.

### Filtering

| Flag | Description |
|---|---|
| `--sections ID,ID,...` | Only include these section IDs |
| `--exclude-sections ID,ID,...` | Exclude these section IDs |
| `--tags TAG,TAG,...` | Only include sections matching any of these tags |

IDs and tags are matched without regard to case. Empty items in comma-separated
filters are ignored.

### Order

| Flag | Description |
|---|---|
| `--shuffle` / `--no-shuffle` | Shuffle words within each section |
| `--shuffle-sections` / `--no-shuffle-sections` | Shuffle section order |
| `--seed N` | Random seed for reproducible shuffles |

### Utility

| Flag | Description |
|---|---|
| `--titles` / `--no-titles` | Speak section titles (on by default) |
| `--preview` | Print the session plan without generating audio |
| `--list-sections` | Print all section IDs, tags, and word counts without requiring language codes |
| `--list-languages` | Print all supported gTTS language codes, then exit |
| `--version` | Print version and exit |

The preview shows the playback order, including shuffling and reverse mode,
whether titles will be spoken, and the resolved pause and repeat settings.
Use the same seed and options to reproduce that order when generating audio.

Informational output (preview, section list, and language list) goes to stdout.
Progress and errors go to stderr.

## Deck Format

```json
{
  "meta": {
    "title":       "My Vocabulary Deck",
    "lang_source": "fi",
    "lang_target": "en"
  },
  "sections": [
    {
      "id":           "nouns",
      "title_source": "Substantiivit",
      "title_target": "Nouns",
      "tags":         ["nouns"],
      "words": [
        { "source": "koira", "target": "dog" },
        { "source": "kissa", "target": "cat" }
      ]
    }
  ]
}
```

### Field Reference

| Field | Required | Description |
|---|---|---|
| `meta` | optional | Object containing deck metadata |
| `meta.lang_source` | recommended | String with the gTTS code for the language being learned |
| `meta.lang_target` | recommended | String with the gTTS code for your native language |
| `sections` | ✅ | Non-empty array of section objects |
| `sections[].id` | ✅ | Non-empty string, unique regardless of case |
| `sections[].title_source` | recommended | String with the section title in the source language |
| `sections[].title_target` | recommended | String with the section title in your native language |
| `sections[].tags` | optional | Array of strings used with `--tags` |
| `sections[].words` | ✅ | Non-empty array of word objects |
| `sections[].words[].source` | ✅ | Non-empty string in the language being learned |
| `sections[].words[].target` | ✅ | Non-empty string in your native language |

The deck must be a JSON object. Unreadable files and invalid decks produce an
error. Validation errors identify the affected field, such as
`sections[1].words[0].target`. Unknown fields are silently ignored, so you can
annotate entries freely without breaking anything.

## Config File

Copy `config.example.json` to `config.json` and edit your defaults. Settings are resolved in this order:

1. CLI flags, including negative flags such as `--no-shuffle`.
2. Config file values, including `input` and `output`.
3. The deck `meta` block for language codes.
4. The selected mode preset for its pauses and source repeat count.
5. Built-in defaults listed above.

```json
{
  "input": "deck.json",
  "output": "study.mp3",
  "lang_source": "fi",
  "lang_target": "en",
  "mode": "learning",
  "slow": false
}
```

```bash
python vocaudio.py --config config.json
```

The config must be a JSON object with option names as keys, without the
leading `--`. Use `"titles": false` to turn off titles. Use JSON booleans for
flags, strings for paths, languages, modes and comma-separated filters, and
integers for numeric options. Unknown keys,
invalid values, and unreadable files produce an error. Config validation also
checks values that CLI flags override.

## Study Progression

| Session | Suggested flags |
|---|---|
| First listen | `--mode learning --slow` |
| Reinforce | `--mode learning` |
| Self-test | `--mode test` |
| Active recall | `--mode test --reverse --shuffle` |
| Drill weak sections | `--tags hard --repeat-source 3 --slow` |
| Speed run | `--mode speed --shuffle --shuffle-sections` |

## Supported Languages

Run `python vocaudio.py --list-languages` to see all supported codes. Common ones:

| Code | Language | Code | Language |
|---|---|---|---|
| `fi` | Finnish | `en` | English |
| `de` | German | `fr` | French |
| `ja` | Japanese | `es` | Spanish |
| `zh-CN` | Chinese (Simplified) | `ar` | Arabic |
| `ru` | Russian | `pt` | Portuguese |
| `ko` | Korean | `it` | Italian |
| `sv` | Swedish | `nl` | Dutch |

---

## Running Tests

```bash
pip install pytest
python -m pytest tests/ -v
```

---

## License

This project is licensed under the **MIT License**.
See the [LICENSE](LICENSE) file for details.
