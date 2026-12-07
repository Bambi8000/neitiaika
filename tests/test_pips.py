import array
from dataclasses import replace
from datetime import datetime
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

from pips import PipsService, next_boundary, play_at, quiet_at
from pips_generator import PROFILES, PROFILE_EVENTS, PipsConfig, make_pips
from speaking_clock import PlaybackCancelled
from test_speaking_clock import Clock, Output


class PipsTests(unittest.TestCase):
    def test_bbc_buffer_has_exact_lengths_frequency_and_silences(self):
        config = PipsConfig()
        clip = make_pips(config)
        self.assertEqual(clip.rate, 48000)
        self.assertEqual(clip.duration, 5.5)
        samples = array.array("h", clip.data)
        for index in range(6):
            start = index * 48000
            count = 24000 if index == 5 else 4800
            self.assertGreater(max(samples[start:start + count]), 15000)
            self.assertEqual(samples[start], 0)
            self.assertEqual(samples[start + count - 1], 0)
            crossings = sum(a <= 0 < b for a, b in zip(samples[start:start + count - 1], samples[start + 1:start + count]))
            self.assertEqual(crossings, 500 if index == 5 else 100)
            if index < 5:
                self.assertFalse(any(samples[start + count:(index + 1) * 48000]))

    def test_all_profiles_have_their_own_final_marker_and_bounded_audio(self):
        expected = {"bbc": (5, 0.5), "japan": (3, 1.2), "wwv": (5, 0.8),
                    "westminster": (4.4, 2.5), "neiti": (1, 0.5), "china": (5, 0.5)}
        for profile in PROFILES:
            with self.subTest(profile=profile):
                config = PipsConfig(profile=profile, volume_percent=50)
                clip = make_pips(config)
                self.assertEqual((config.lead_seconds, config.tail_seconds), expected[profile])
                self.assertAlmostEqual(clip.duration, sum(expected[profile]))
                self.assertLessEqual(max(abs(value) for value in array.array("h", clip.data)), 16384)
                clock = Clock()
                output = Output(clock, clip.rate)
                error = play_at(output, clip, 10, config, clock=clock)
                first = next(at for at, data in output.writes if any(data))
                self.assertAlmostEqual(first + config.lead_seconds, 10, delta=1 / clip.rate)
                self.assertAlmostEqual(error, 0, delta=1 / clip.rate)
                self.assertAlmostEqual(clock.elapsed, 10 + config.tail_seconds, delta=1 / clip.rate)

    def test_china_has_five_lower_notes_and_a_higher_final_note(self):
        events = PROFILE_EVENTS["china"]
        self.assertEqual([event.frequency for event in events], [800] * 5 + [1600])
        self.assertEqual([event.onset for event in events], list(range(6)))
        samples = array.array("h", make_pips(PipsConfig(profile="china")).data)
        self.assertTrue(any(samples[:12000]))
        self.assertFalse(any(samples[12000:48000]))

    def test_profile_change_cancels_the_old_buffer_and_keeps_off_state(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pips.json"
            service = PipsService(path)
            service.toggle()
            old_cancel = service.cancel
            service.next_profile()
            self.assertTrue(old_cancel.is_set())
            self.assertEqual(service.config.profile, "japan")
            self.assertFalse(service.config.enabled)
            restored = PipsService(path)
            self.assertEqual(restored.config.profile, "japan")
            self.assertFalse(restored.config.enabled)

    def test_zero_volume_is_silent_and_invalid_config_is_rejected(self):
        self.assertFalse(any(make_pips(PipsConfig(volume_percent=0)).data))
        for changes in ({"enabled": 1}, {"volume_percent": 101}, {"sample_rate": 8000, "frequency_hz": 5000},
                        {"interval_minutes": 0}, {"short_pip_ms": 1000}, {"quiet_hours_start": "25:00"}):
            with self.assertRaises((ValueError, TypeError)):
                PipsConfig(**changes)

    def test_hour_target_rolls_year_and_respects_half_hour_timezone(self):
        zone = ZoneInfo("Europe/Helsinki")
        now = datetime(2026, 12, 31, 23, 59, 54, tzinfo=zone).timestamp()
        self.assertEqual(datetime.fromtimestamp(next_boundary(now), zone), datetime(2027, 1, 1, tzinfo=zone))
        zone = ZoneInfo("Asia/Kolkata")
        now = datetime(2026, 12, 7, 12, 1, tzinfo=zone).timestamp()
        self.assertEqual(datetime.fromtimestamp(next_boundary(now, timezone=zone.key), zone).hour, 13)
        self.assertEqual(datetime.fromtimestamp(next_boundary(now, timezone=zone.key), zone).minute, 0)

    def test_repeated_dst_hour_uses_distinct_real_instants(self):
        zone = ZoneInfo("Europe/Helsinki")
        first = datetime(2026, 10, 25, 3, 0, tzinfo=zone, fold=0).timestamp()
        second = next_boundary(first, timezone=zone.key)
        self.assertEqual(second - first, 3600)
        self.assertEqual(datetime.fromtimestamp(second, zone).hour, 3)
        self.assertEqual(datetime.fromtimestamp(second, zone).fold, 1)

    def test_quiet_hours_cross_midnight_and_use_pips_timezone(self):
        config = PipsConfig(quiet_hours_enabled=True)
        zone = ZoneInfo(config.timezone)
        for hour, expected in ((22, False), (23, True), (0, True), (6, True), (7, False)):
            self.assertEqual(quiet_at(config, datetime(2026, 12, 7, hour, tzinfo=zone).timestamp()), expected)

    def test_final_pip_alignment_and_latency_compensation_use_audio_queue(self):
        for compensation in (0, 35, -20):
            clock = Clock()
            config = PipsConfig(latency_compensation_ms=compensation)
            clip = make_pips(config)
            output = Output(clock, clip.rate)
            error = play_at(output, clip, 10, config, clock=clock)
            audible_start = next(at for at, data in output.writes if any(data))
            self.assertAlmostEqual(audible_start + 5 + compensation / 1000, 10, delta=1 / clip.rate)
            self.assertAlmostEqual(error, 0, delta=1 / clip.rate)

    def test_unsynced_late_and_clock_step_signals_are_aborted(self):
        config = PipsConfig()
        clip = make_pips(config)
        clock = Clock()
        output = Output(clock, clip.rate)
        with self.assertRaisesRegex(RuntimeError, "synkronoitu"):
            play_at(output, clip, 10, config, synchronized=lambda: False, clock=clock)
        self.assertFalse(output.writes)
        with self.assertRaisesRegex(RuntimeError, "myöhästyisi"):
            play_at(output, clip, 5, config, clock=clock)
        self.assertFalse(output.writes)
        original = output.write

        def jump(data):
            original(data)
            if any(data):
                clock.step += 1

        output.write = jump
        with self.assertRaisesRegex(RuntimeError, "kello siirtyi"):
            play_at(output, clip, 10, config, clock=clock)
        self.assertLess(clock.elapsed, 6)

    def test_off_cancels_active_playback_and_claim_survives_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pips.json"
            service = PipsService(path)
            cancel = service.cancel
            service.toggle()
            self.assertTrue(cancel.is_set())
            service.state_path.write_text(json.dumps({"last_attempted": 1800000000}))
            restored = PipsService(path)
            self.assertFalse(restored.config.enabled)
            self.assertEqual(restored.last_attempted, 1800000000)
            self.assertGreater(next_boundary(max(1799999900, restored.last_attempted)), restored.last_attempted)

    def test_scheduler_claims_once_before_playback_and_persists_the_claim(self):
        with tempfile.TemporaryDirectory() as directory:
            clock = Clock()
            clock.elapsed = 53.5
            service = PipsService(Path(directory) / "pips.json", sync=Mock(ready=lambda: True), clock=clock)
            service.config = replace(service.config, interval_minutes=1)
            output = Output(clock, 48000)
            context = Mock()
            context.__enter__ = Mock(return_value=output)

            def finish(*args):
                service.closed = True

            context.__exit__ = Mock(side_effect=finish)
            with patch("pips.AlsaOutput", return_value=context) as opened:
                service._run()
            self.assertEqual(opened.call_count, 1)
            self.assertEqual(json.loads(service.state_path.read_text())["last_attempted"], 60)
            self.assertAlmostEqual(clock.elapsed, 60.5)
            restored = PipsService(service.path, clock=clock)
            self.assertEqual(restored.last_attempted, 60)

    def test_scheduler_waits_for_sync_without_opening_audio(self):
        with tempfile.TemporaryDirectory() as directory:
            service = PipsService(Path(directory) / "pips.json", sync=Mock(ready=lambda: False))
            with patch.object(service.condition, "wait", side_effect=lambda *args: setattr(service, "closed", True)):
                with patch("pips.AlsaOutput") as opened:
                    service._run()
            opened.assert_not_called()
            self.assertIsNone(service.next_target)
            self.assertFalse(service.state_path.exists())

    def test_turning_off_during_series_stops_before_the_hour_pip(self):
        with tempfile.TemporaryDirectory() as directory:
            clock = Clock()
            clock.elapsed = 53.5
            service = PipsService(Path(directory) / "pips.json", sync=Mock(ready=lambda: True), clock=clock)
            service.config = replace(service.config, interval_minutes=1)
            output = Output(clock, 48000)
            original = output.write

            def write(data):
                if service.cancel.is_set():
                    raise PlaybackCancelled()
                original(data)
                if any(data):
                    service.toggle()

            output.write = write
            context = Mock()
            context.__enter__ = Mock(return_value=output)
            context.__exit__ = Mock(side_effect=lambda *args: setattr(service, "closed", True))
            with patch("pips.AlsaOutput", return_value=context):
                service._run()
            self.assertFalse(service.config.enabled)
            self.assertLess(clock.elapsed, 56)


if __name__ == "__main__":
    unittest.main()
