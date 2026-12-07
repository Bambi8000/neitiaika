import array
import contextlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave

from speech_noora import NooraSpeech


class NooraTests(unittest.TestCase):
    def test_cached_audio_plays_without_network_with_requested_volume(self):
        with tempfile.TemporaryDirectory() as directory:
            fallback = Mock()
            voice = NooraSpeech(fallback, volume=10, device="test-hat", cache_dir=directory)
            cached = voice.cache_path("Kello on yksi nolla.")
            samples = array.array("h", [10000, -10000, 0])
            if sys.byteorder != "little":
                samples.byteswap()
            with wave.open(str(cached), "wb") as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(24000)
                audio.writeframes(samples.tobytes())
            with patch("speech_noora.subprocess.run") as run:
                voice.say("Kello on yksi nolla.")
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0], ["aplay", "-q", "-D", "test-hat"])
            with wave.open(io.BytesIO(run.call_args.kwargs["input"]), "rb") as audio:
                actual = array.array("h", audio.readframes(audio.getnframes()))
                if sys.byteorder != "little":
                    actual.byteswap()
                self.assertEqual(list(actual), [1000, -1000, 0])
            fallback.say.assert_not_called()

    def test_uncached_timeout_uses_fallback_without_partial_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            fallback = Mock()
            voice = NooraSpeech(fallback, volume=10, device="test-hat", cache_dir=directory)
            with patch("speech_noora.subprocess.run", side_effect=subprocess.TimeoutExpired("synthesis", 15)):
                with contextlib.redirect_stderr(io.StringIO()):
                    voice.say("Kello on kaksi nolla.")
            fallback.say.assert_called_once_with("Kello on kaksi nolla.")
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_corrupt_cached_audio_uses_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            fallback = Mock()
            voice = NooraSpeech(fallback, volume=10, device="test-hat", cache_dir=directory)
            voice.cache_path("Kello on kolme nolla.").write_bytes(b"corrupt")
            with patch("speech_noora.subprocess.run") as run, contextlib.redirect_stderr(io.StringIO()):
                voice.say("Kello on kolme nolla.")
            run.assert_not_called()
            fallback.say.assert_called_once_with("Kello on kolme nolla.")
