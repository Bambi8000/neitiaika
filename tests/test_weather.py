from contextlib import redirect_stderr
from dataclasses import asdict
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse
import wave

from calendar_speech import date_fragment_texts
from neitiaika import finnish_number
from speaking_clock import render
from speech_local import LocalNooraSpeech, fragment_texts
from weather import (CONDITIONS, LOCATIONS, MAX_AGE, WeatherReport, WeatherService,
                     rounded, weather_fragment_names, weather_fragment_texts, weather_phrase)

NOW = 1800000000


def payload():
    return [{"current_units": {"time": "unixtime", "temperature_2m": "°C", "wind_speed_10m": "m/s"},
             "current": {"time": NOW - 100, "temperature_2m": -2.6 + i, "wind_speed_10m": 1.2, "weather_code": 3}}
            for i in range(len(LOCATIONS))]


def opener_for(data):
    opener = Mock()
    opener.return_value.__enter__ = Mock(return_value=io.BytesIO(json.dumps(data).encode()))
    opener.return_value.__exit__ = Mock(return_value=False)
    return opener


class WeatherTests(unittest.TestCase):
    def test_batch_fetch_units_city_order_and_persistent_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "weather.json"
            opener = opener_for(payload())
            service = WeatherService(path, clock=lambda: NOW, opener=opener)
            service.refresh()
            request = opener.call_args.args[0]
            query = parse_qs(urlparse(request.full_url).query)
            self.assertEqual(len(query["latitude"][0].split(",")), 5)
            self.assertEqual(query["wind_speed_unit"], ["ms"])
            self.assertEqual(opener.call_args.kwargs["timeout"], 5)
            for i, zone in enumerate(LOCATIONS):
                self.assertAlmostEqual(service.current(zone).temperature, -2.6 + i)
            offline = Mock(side_effect=AssertionError("No network when reading cache"))
            restored = WeatherService(path, clock=lambda: NOW, opener=offline)
            self.assertEqual(restored.current("Asia/Seoul"), service.current("Asia/Seoul"))
            offline.assert_not_called()

    def test_old_future_and_unknown_city_data_are_never_announced_as_current(self):
        with tempfile.TemporaryDirectory() as directory:
            service = WeatherService(Path(directory) / "cache.json", clock=lambda: NOW)
            for timestamp in (NOW - MAX_AGE - 1, NOW + 301):
                service.reports["Europe/Helsinki"] = WeatherReport(timestamp, 1, 1, 0)
                self.assertIsNone(service.current("Europe/Helsinki"))
            self.assertIsNone(service.current("Europe/Paris"))
            self.assertIn("ei juuri nyt", weather_phrase(None, "Europe/Helsinki"))
            self.assertIn("unavailable", weather_phrase(None, "Europe/Helsinki", "en"))

    def test_bad_units_missing_values_and_incomplete_batches_preserve_good_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cache.json"
            service = WeatherService(path, clock=lambda: NOW, opener=opener_for(payload()))
            service.refresh()
            good = path.read_bytes()
            bad_units = payload()
            bad_units[0]["current_units"]["wind_speed_10m"] = "km/h"
            bad_null = payload()
            bad_null[0]["current"]["temperature_2m"] = None
            for invalid in (bad_units, bad_null, payload()[:2], {"error": True}):
                service.opener = opener_for(invalid)
                with self.assertRaises((ValueError, KeyError, TypeError)):
                    service.refresh()
                self.assertEqual(path.read_bytes(), good)
                self.assertIsNotNone(service.current("Europe/Helsinki"))

    def test_invalid_numeric_values_and_corrupt_disk_cache(self):
        for value in (None, float("nan"), float("inf"), True, -100, 100):
            with self.assertRaises(ValueError):
                WeatherReport(NOW, value, 1, 0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cache.json"
            for text in ("invalid json", "[]", '{"source":"Open-Meteo","version":1,"reports":null}'):
                path.write_text(text)
                service = WeatherService(path)
                self.assertIsNone(service.current("Europe/Helsinki"))

    def test_rounding_singular_negative_and_english_units(self):
        self.assertEqual([rounded(n) for n in (-2.5, -0.4, 0.4, 2.5)], [-3, 0, 0, 3])
        self.assertEqual(weather_phrase(WeatherReport(NOW, 4.2, 6.1, 3), "Europe/Helsinki"),
                         "Sää Helsingissä, pilvistä. Lämpötila neljä astetta, tuuli kuusi metriä sekunnissa.")
        report = WeatherReport(NOW, -1.2, 1.2, 71)
        self.assertIn("miinus yksi aste", weather_phrase(report, "Europe/Helsinki"))
        self.assertIn("yksi metri sekunnissa", weather_phrase(report, "Europe/Helsinki"))
        texts = {**{f"number-{i:02d}": finnish_number(i) for i in range(60)}, **weather_fragment_texts()}
        for zone in LOCATIONS:
            parts = [texts[name].removesuffix(",") if name in ("weather-temperature", "weather-minus", "weather-wind")
                     else texts[name] for name in weather_fragment_names(report, zone)]
            self.assertEqual(" ".join(parts), weather_phrase(report, zone))
        english = weather_phrase(report, "Europe/London", "en")
        self.assertIn("light snow in London", english)
        self.assertIn("minus one degree Celsius", english)
        self.assertIn("one metre per second", english)
        self.assertNotIn("weather-minus", weather_fragment_names(WeatherReport(NOW, -0.1, 0, 0), "Asia/Seoul"))

    def test_offline_vocabulary_covers_all_cities_codes_and_temperature_extremes(self):
        available = set(fragment_texts([finnish_number(i) for i in range(60)])) | set(date_fragment_texts()) | set(weather_fragment_texts())
        for zone in LOCATIONS:
            for code in (*CONDITIONS, 42):
                for temperature in (-99, -1, 0, 1, 70):
                    report = WeatherReport(NOW, temperature, 99, code)
                    self.assertLessEqual(set(weather_fragment_names(report, zone)), available)
        self.assertLessEqual(set(weather_fragment_names(None, "Europe/Helsinki")), available)

    def test_weather_fragments_render_offline_and_missing_fragment_falls_back_offline(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "weather-unavailable.wav"
            with wave.open(str(path), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(24000)
                wav.writeframes(b"\xe8\x03" * 2400)
            fallback = Mock()
            fallback.audio.return_value = path.read_bytes()
            voice = LocalNooraSpeech(fallback, 10, "test", [], library=directory)
            with patch("subprocess.run", side_effect=AssertionError("No online speech helper")):
                clip = render(voice, "Säätietoja ei juuri nyt ole saatavilla.", fragments=["weather-unavailable"])
                self.assertAlmostEqual(clip.duration, 0.1)
                fallback.audio.assert_not_called()
                with redirect_stderr(io.StringIO()):
                    render(voice, "Sää.", fragments=["weather-temperature"])
                fallback.audio.assert_called_once_with("Sää.")


if __name__ == "__main__":
    unittest.main()
