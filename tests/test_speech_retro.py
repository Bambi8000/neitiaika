import array
from datetime import datetime
import io
import subprocess
import sys
import unittest
from unittest.mock import patch
import wave

from neitiaika import english_number, precise_phrase, signal_phrase, time_phrase
from speech_retro import RetroSpeech
from speaking_clock import read_clip


def wav_bytes():
    samples = array.array("h", [12000, -12000, 30000, -30000] * 500)
    if sys.byteorder != "little":
        samples.byteswap()
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(samples.tobytes())
    return output.getvalue()


class RetroTests(unittest.TestCase):
    def test_english_time_and_singular_second(self):
        self.assertEqual(english_number(59), "fifty nine")
        with self.assertRaises(ValueError):
            english_number(60)
        moment = datetime(2026, 12, 6, 23, 40, 1)
        self.assertEqual(time_phrase(moment, True, "en"), "The time is twenty three forty and one second.")
        self.assertEqual(precise_phrase(moment, "en"), "At the tone, the time will be twenty three forty and one second.")
        self.assertIn("At the next tone, the time will be", signal_phrase(moment, "en"))

    def test_english_robot_uses_english_voice_and_flat_pitch(self):
        voice = RetroSpeech(preset="robot-en")
        audio = wav_bytes()
        with patch("speech_retro.subprocess.run", return_value=subprocess.CompletedProcess("espeak-ng", 0, stdout=audio)) as run:
            self.assertEqual(voice.audio("The time is one zero."), audio)
        command = run.call_args.args[0]
        self.assertEqual(command[command.index("-v") + 1], "en-us+robosoft3")
        self.assertEqual(command[command.index("-P") + 1], "0")
        self.assertEqual(voice.language, "en")

    def test_digital_effect_preserves_duration_and_limits_amplitude(self):
        original = wav_bytes()
        voice = RetroSpeech(volume=10, preset="computer-en")
        with patch("speech_retro.subprocess.run", return_value=subprocess.CompletedProcess("espeak-ng", 0, stdout=original)):
            transformed = voice.audio("The time is one zero.")
        clip = read_clip(transformed)
        self.assertEqual(clip.rate, 24000)
        self.assertEqual(clip.duration, read_clip(original).duration)
        samples = array.array("h", clip.data)
        if sys.byteorder != "little":
            samples.byteswap()
        self.assertLessEqual(max(abs(value) for value in samples), 3277)
        self.assertNotEqual(clip.data, read_clip(original).data)
