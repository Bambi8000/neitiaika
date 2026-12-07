from datetime import datetime
import io
import struct
import unittest
from unittest.mock import patch
import wave
from zoneinfo import ZoneInfo

from neitiaika import signal_phrase
from speaking_clock import Clip, announce_signal, next_target, play_signal, read_clip, tone


class Clock:
    def __init__(self):
        self.elapsed = 0.0
        self.step = 0.0

    def time(self):
        return self.elapsed + self.step

    def monotonic(self):
        return self.elapsed


class Output:
    """Toistojono, jossa kirjoitus odottaa tilaa kuten sadan ms:n ALSA-puskurissa."""

    def __init__(self, clock, rate):
        self.clock = clock
        self.rate = rate
        self.tail = 0.0
        self.writes = []

    def write(self, data):
        self.writes.append((self.tail, data))
        self.tail += len(data) / (2 * self.rate)
        self.clock.elapsed = max(self.clock.elapsed, self.tail - 0.1)

    def start(self):
        pass

    def tail_time(self):
        return self.tail

    def drain(self):
        self.clock.elapsed = self.tail


class SignalTests(unittest.TestCase):
    def test_phrase_contains_future_seconds(self):
        moment = datetime(2026, 12, 6, 23, 59, 50)
        self.assertEqual(signal_phrase(moment),
                         "Seuraavalla äänimerkillä kello on kaksikymmentäkolme "
                         "viisikymmentäyhdeksän ja viisikymmentä sekuntia.")

    def test_target_rolls_over_to_next_year(self):
        zone = ZoneInfo("Europe/Helsinki")
        now = datetime(2026, 12, 31, 23, 59, 49, tzinfo=zone).timestamp()
        target = datetime.fromtimestamp(next_target(now), zone)
        self.assertEqual(target, datetime(2027, 1, 1, tzinfo=zone))

    def test_precise_target_is_a_whole_second_with_sufficient_lead(self):
        self.assertEqual(next_target(10.2, lead=8, interval=1), 19)

    def test_wav_duration_uses_actual_data_instead_of_stdout_header(self):
        audio = io.BytesIO()
        with wave.open(audio, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(24000)
            wav.writeframes(bytes(48000))
        data = bytearray(audio.getvalue())
        struct.pack_into("<I", data, 4, 0x7FFFF000)
        struct.pack_into("<I", data, 40, 0x7FFFF000)
        self.assertEqual(read_clip(bytes(data)).duration, 1.0)

    def test_signal_is_queued_at_announced_time_despite_output_buffer(self):
        for rate in (22050, 24000):
            with self.subTest(rate=rate):
                clock = Clock()
                output = Output(clock, rate)
                speech = Clip(b"\x01\x00" * rate * 2, rate)
                error = play_signal(output, speech, target=10, volume=10, clock=clock)
                beep_start, beep = output.writes[-1]
                self.assertAlmostEqual(beep_start, 10.0, delta=1 / rate)
                self.assertAlmostEqual(error, 0, delta=1 / rate)
                self.assertEqual(beep, tone(rate, 10))
                self.assertEqual(len(beep), round(rate * 0.1) * 2)

    def test_insufficient_lead_does_not_play_or_beep(self):
        clock = Clock()
        output = Output(clock, 24000)
        with self.assertRaisesRegex(RuntimeError, "ei ehtisi"):
            play_signal(output, Clip(bytes(24000 * 2 * 5), 24000), target=3, volume=10, clock=clock)
        self.assertEqual(output.writes, [])

    def test_clock_step_cancels_beep(self):
        clock = Clock()
        output = Output(clock, 24000)
        speech = Clip(b"\x01\x00" * 24000, 24000)
        original_write = output.write

        def jump_after_speech(data):
            original_write(data)
            if data == speech.data:
                clock.step += 1

        output.write = jump_after_speech
        with self.assertRaisesRegex(RuntimeError, "kello siirtyi"):
            play_signal(output, speech, target=10, volume=10, clock=clock)
        self.assertFalse(any(data == tone(24000, 10) for _, data in output.writes))

    def test_missed_deadline_never_plays_a_late_beep(self):
        clock = Clock()
        output = Output(clock, 24000)
        output.tail_time = lambda: 10.1
        with self.assertRaisesRegex(RuntimeError, "määräaika ohitettiin"):
            play_signal(output, Clip(bytes(48000), 24000), target=10, volume=10, clock=clock)
        self.assertFalse(any(data == tone(24000, 10) for _, data in output.writes))

    def test_slow_synthesis_reselects_time_before_speaking(self):
        clock = Clock()
        zone = ZoneInfo("Europe/Helsinki")
        phrases = []

        def render(speech, phrase):
            phrases.append(phrase)
            if len(phrases) == 1:
                clock.elapsed += 12
            return Clip(bytes(24000 * 2 * 5), 24000)

        with patch("speaking_clock.render", side_effect=render), patch("speaking_clock.AlsaOutput"):
            with patch("speaking_clock.play_signal", return_value=0) as play, patch("builtins.print"):
                announce_signal(object(), zone, 10, "test", signal_phrase, clock=clock)
        self.assertEqual(len(phrases), 2)
        self.assertNotEqual(phrases[0], phrases[1])
        self.assertEqual(play.call_args.args[2], 40)


if __name__ == "__main__":
    unittest.main()
