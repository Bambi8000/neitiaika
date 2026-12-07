from pathlib import Path
from datetime import datetime
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from clock_control import ClockControl
from speaking_clock import AlsaOutput, PlaybackCancelled


class ControlTests(unittest.TestCase):
    def test_settings_and_date_mode_persist_without_resetting_other_choices(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            control = ClockControl("test", settings_path=path)
            control.press(6)
            control.press(11)
            control.press(13)
            loaded = ClockControl("test", settings_path=path)
            self.assertEqual(loaded.snapshot()["timezone"], "Europe/London")
            self.assertEqual(loaded.snapshot()["voice"], "retro")
            self.assertEqual(loaded.snapshot()["volume"], 12)
            loaded.press(14)
            restored = ClockControl("test", settings_path=path)
            self.assertEqual(restored.snapshot()["timezone"], "Europe/London")
            self.assertEqual(restored.snapshot()["voice"], "retro")
            self.assertEqual(restored.snapshot()["volume"], 12)
            self.assertEqual(restored.snapshot()["selected_mode"], "date")

    def test_volume_is_bounded_and_network_voice_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            control = ClockControl("test", settings_path=Path(directory) / "settings.json")
            control.configure(volume=30)
            control.press(13)
            self.assertEqual(control.snapshot()["volume"], 32)
            control.configure(volume=60)
            control.press(13)
            self.assertEqual(control.snapshot()["volume"], 60)
            restored = ClockControl("test", settings_path=Path(directory) / "settings.json")
            self.assertEqual(restored.snapshot()["volume"], 60)
            with self.assertRaises(ValueError):
                control.configure(volume=61)
            control.configure(volume=0)
            control.press(12)
            self.assertEqual(control.snapshot()["volume"], 0)
            with self.assertRaises(ValueError):
                control.configure(voice="noora")

    def test_new_request_cancels_old_audio_without_overlap(self):
        with tempfile.TemporaryDirectory() as directory:
            first = threading.Event()
            second = threading.Event()
            active = 0
            maximum = 0
            observed = []

            def player(mode, settings, cancel):
                nonlocal active, maximum
                active += 1
                maximum = max(maximum, active)
                observed.append((mode, settings.timezone, settings.volume))
                (first if len(observed) == 1 else second).set()
                try:
                    if cancel.wait(3):
                        raise PlaybackCancelled()
                finally:
                    active -= 1

            control = ClockControl("test", settings_path=Path(directory) / "settings.json", player=player)
            control.start()
            try:
                control.request("signal")
                self.assertTrue(first.wait(2))
                control.configure(timezone="Europe/London", volume=12)
                control.request("time")
                self.assertTrue(second.wait(2))
                self.assertEqual(maximum, 1)
                self.assertEqual(observed, [("signal", "Europe/Helsinki", 10), ("time", "Europe/London", 12)])
            finally:
                control.close()

    def test_second_handset_press_cancels_continuous_mode_and_its_current_announcement(self):
        with tempfile.TemporaryDirectory() as directory:
            entered = threading.Event()

            def player(mode, settings, cancel):
                entered.set()
                if cancel.wait(3):
                    raise PlaybackCancelled()

            control = ClockControl("test", settings_path=Path(directory) / "settings.json", player=player)
            control.start()
            try:
                control.select_mode("continuous")
                self.assertFalse(control.snapshot()["continuous"])
                control.trigger()
                self.assertTrue(entered.wait(2))
                self.assertTrue(control.snapshot()["continuous"])
                control.trigger()
                with control.condition:
                    self.assertTrue(control.condition.wait_for(lambda: not control.busy, timeout=2))
                self.assertFalse(control.snapshot()["continuous"])
                self.assertIsNone(control.pending)
            finally:
                control.close()

    def test_cancelled_output_does_not_open_an_audio_device(self):
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(PlaybackCancelled):
            AlsaOutput("must-not-be-opened", 24000, cancel=cancel)

    def test_seconds_button_announces_a_future_signal_instead_of_press_time(self):
        with tempfile.TemporaryDirectory() as directory:
            control = ClockControl("test", settings_path=Path(directory) / "settings.json")
            with patch("clock_control.make_speech"), patch("clock_control.announce_signal") as announce:
                control._play("precise", control.settings, threading.Event())
            self.assertEqual(announce.call_args.kwargs["interval"], 1)
            self.assertEqual(announce.call_args.kwargs["lead"], 8)

    def test_english_retro_uses_english_announcement_text(self):
        with tempfile.TemporaryDirectory() as directory:
            control = ClockControl("test", settings_path=Path(directory) / "settings.json")
            with patch("clock_control.make_speech", return_value=Mock(language="en")):
                with patch("clock_control.announce_signal") as announce:
                    control._play("precise", control.settings, threading.Event())
            builder = announce.call_args.args[4]
            self.assertEqual(builder(datetime(2026, 12, 6, 22, 30, 40)),
                             "At the tone, the time will be twenty two thirty and forty seconds.")

    def test_every_mode_button_only_selects_a_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            player = Mock()
            control = ClockControl("test", settings_path=Path(directory) / "settings.json", player=player)
            control.start()
            try:
                for key, mode in ((0, "time"), (1, "precise"), (4, "weather"), (14, "date")):
                    control.press(key)
                    self.assertEqual(control.snapshot()["selected_mode"], mode)
                    self.assertFalse(control.snapshot()["busy"])
                    self.assertFalse(control.snapshot()["continuous"])
                    self.assertIsNone(control.pending)
                player.assert_not_called()
            finally:
                control.close()

    def test_handset_trigger_uses_selected_mode_and_changing_mode_stops_loop(self):
        with tempfile.TemporaryDirectory() as directory:
            entered = threading.Event()
            played = []

            def player(mode, settings, cancel):
                played.append(mode)
                entered.set()
                if cancel.wait(3):
                    raise PlaybackCancelled()

            control = ClockControl("test", settings_path=Path(directory) / "settings.json", player=player)
            control.start()
            try:
                control.select_mode("continuous")
                control.trigger()
                self.assertTrue(entered.wait(2))
                control.select_mode("date")
                with control.condition:
                    self.assertTrue(control.condition.wait_for(lambda: not control.busy, timeout=2))
                self.assertEqual(played, ["signal"])
                self.assertFalse(control.continuous)
                entered.clear()
                control.trigger()
                self.assertTrue(entered.wait(2))
                self.assertEqual(played, ["signal", "date"])
            finally:
                control.close()

    def test_old_continuous_selection_migrates_to_seconds_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            original = ClockControl("test", settings_path=path)
            original.select_mode("continuous")
            player = Mock()
            restored = ClockControl("test", settings_path=path, player=player)
            restored.start()
            try:
                self.assertEqual(restored.settings.selected_mode, "precise")
                self.assertFalse(restored.continuous)
                self.assertIsNone(restored.pending)
                player.assert_not_called()
            finally:
                restored.close()

    def test_old_settings_without_selected_mode_still_load(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text('{"voice":"retro","timezone":"Asia/Seoul","volume":12}')
            control = ClockControl("test", settings_path=path)
            self.assertEqual(control.settings.selected_mode, "precise")
            self.assertEqual(control.settings.timezone, "Asia/Seoul")

    def test_pips_toggle_is_independent_silent_and_persistent(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            control = ClockControl("test", settings_path=path)
            control.select_mode("weather")
            control.press(2)
            self.assertFalse(control.snapshot()["pips"]["enabled"])
            self.assertEqual(control.settings.selected_mode, "weather")
            self.assertIsNone(control.pending)
            restored = ClockControl("test", settings_path=path)
            self.assertFalse(restored.snapshot()["pips"]["enabled"])
            restored.press(2)
            self.assertTrue(restored.snapshot()["pips"]["enabled"])

    def test_old_signal_selection_migrates_to_seconds_without_resetting_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text('{"voice":"retro","timezone":"Asia/Seoul","volume":42,"selected_mode":"signal"}')
            control = ClockControl("test", settings_path=path)
            self.assertEqual(control.settings.selected_mode, "precise")
            self.assertEqual(control.settings.volume, 42)
            self.assertEqual(control.settings.voice, "retro")

    def test_signal_selection_cycles_without_speech_or_enabling_automatic_sound(self):
        from pips_generator import PROFILES
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            control = ClockControl("test", settings_path=path)
            control.select_mode("weather")
            control.press(2)
            self.assertFalse(control.pips.config.enabled)
            for expected in (*PROFILES[1:], PROFILES[0]):
                control.press(3)
                self.assertEqual(control.snapshot()["pips"]["profile"], expected)
                self.assertFalse(control.pips.config.enabled)
                self.assertEqual(control.settings.selected_mode, "weather")
                self.assertIsNone(control.pending)
            control.press(3)
            restored = ClockControl("test", settings_path=path)
            self.assertEqual(restored.pips.config.profile, "japan")
            self.assertFalse(restored.pips.config.enabled)

    def test_date_mode_formats_current_date_in_selected_voice_language(self):
        with tempfile.TemporaryDirectory() as directory:
            control = ClockControl("test", settings_path=Path(directory) / "settings.json")
            moment = datetime(2026, 12, 7)
            with patch("clock_control.make_speech", return_value=Mock(language="en")):
                with patch("clock_control.datetime") as date, patch("clock_control.render") as render, patch("clock_control.AlsaOutput"):
                    date.now.return_value = moment
                    render.return_value.rate = 24000
                    render.return_value.data = bytes(480)
                    control._play("date", control.settings, threading.Event())
            self.assertEqual(render.call_args.args[1], "Today is Monday, December seventh, two thousand twenty six.")
            self.assertEqual(render.call_args.kwargs["date_moment"], moment)

    def test_weather_uses_selected_city_and_cached_data_without_network_at_trigger(self):
        from weather import WeatherReport
        with tempfile.TemporaryDirectory() as directory:
            control = ClockControl("test", settings_path=Path(directory) / "settings.json")
            control.press(6)
            control.press(4)
            self.assertEqual(control.settings.selected_mode, "weather")
            report = WeatherReport(control.weather.clock(), -1.2, 1, 3)
            control.weather.reports["Europe/London"] = report
            control.weather.opener = Mock(side_effect=AssertionError("PTT must not fetch weather"))
            with patch("clock_control.make_speech", return_value=Mock(language="fi")):
                with patch("clock_control.render") as render, patch("clock_control.AlsaOutput"):
                    render.return_value.rate = 24000
                    render.return_value.data = bytes(480)
                    control._play("weather", control.settings, threading.Event())
            self.assertIn("Lontoossa", render.call_args.args[1])
            self.assertIn("miinus yksi aste", render.call_args.args[1])
            self.assertEqual(render.call_args.kwargs["fragments"][0], "weather-city-1")
            control.weather.opener.assert_not_called()


if __name__ == "__main__":
    unittest.main()
