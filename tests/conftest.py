"""Keep tests offline, including tests that do not exercise speech."""

from unittest.mock import patch

import pytest


@pytest.fixture(autouse=True)
def mock_gtts():
    with patch("vocaudio.gTTS", side_effect=AssertionError("Unexpected gTTS call")):
        yield
