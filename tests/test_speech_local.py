import contextlib
from datetime import datetime
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave

from neitiaika import finnish_number, precise_phrase, signal_phrase, time_phrase
from speech_local import LocalNooraSpeech, fragments_for, fragment_texts
from speaking_clock import read_clip, render

WORDS = [finnish_number(i) for i in range(60)]


def sample(path):
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(b"\xe8\x03" * 2400)


class LocalVoiceTests(unittest.TestCase):
    def test_library_covers_entire_clock_range(self):
        available = set(fragment_texts(WORDS))
        self.assertEqual(len(available), 66)
        for hour in range(24):
            for minute in range(60):
                for second in (0, 1, 10, 59):
                    moment = datetime(2026, 12, 6, hour, minute, second)
                    self.assertLessEqual(set(fragments_for(signal_phrase(moment), WORDS)), available)
                    self.assertLessEqual(set(fragments_for(precise_phrase(moment), WORDS)), available)
                    self.assertLessEqual(set(fragments_for(time_phrase(moment, True), WORDS)), available)

    def test_singular_second_and_minute_only_speech(self):
        self.assertEqual(fragments_for("Kello on yksi kaksi ja yksi sekunti.", WORDS),
                         ["prefix-now", "number-01", "number-02", "and", "number-01", "second"])
        self.assertEqual(fragments_for("Kello on yksi kaksi.", WORDS),
                         ["prefix-now", "number-01", "number-02"])
        with self.assertRaises(ValueError):
            fragments_for("Kello on kaksikymmentäneljä nolla.", WORDS)

    def test_reads_local_files_without_network_and_keeps_fragments_in_memory(self):
        with tempfile.TemporaryDirectory() as directory:
            for name in fragment_texts(WORDS):
                sample(Path(directory) / (name + ".wav"))
            fallback = Mock()
            voice = LocalNooraSpeech(fallback, 10, "test", WORDS, library=directory)
            phrase = "Seuraavalla äänimerkillä kello on yksi kaksi ja nolla sekuntia."
            with patch("subprocess.run", side_effect=AssertionError("No network/helper process allowed")):
                first = voice.audio(phrase)
                for file in Path(directory).iterdir():
                    file.unlink()
                second = voice.audio(phrase)
            self.assertEqual(first, second)
            # Kuusi 100 ms katkelmaa ja viisi 70 ms taukoa.
            self.assertAlmostEqual(read_clip(first).duration, 0.95)
            fallback.say.assert_not_called()
            fallback.audio.assert_not_called()

    def test_missing_fragment_uses_only_the_offline_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            wav = Path(directory) / "reference.wav"
            sample(wav)
            fallback = Mock()
            fallback.audio.return_value = wav.read_bytes()
            voice = LocalNooraSpeech(fallback, 10, "test", WORDS, library=directory)
            with patch("subprocess.run", side_effect=AssertionError("No helper process allowed")):
                with contextlib.redirect_stderr(io.StringIO()):
                    clip = render(voice, "Kello on yksi kaksi.")
            self.assertAlmostEqual(clip.duration, 0.1)
            fallback.audio.assert_called_once_with("Kello on yksi kaksi.")


if __name__ == "__main__":
    unittest.main()
