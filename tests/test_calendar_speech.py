from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave
from zoneinfo import ZoneInfo

from calendar_speech import date_fragment_names, date_fragment_texts, date_phrase, integer_words
from neitiaika import finnish_number
from speech_local import LocalNooraSpeech, fragment_texts
from speaking_clock import read_clip, render


class DateTests(unittest.TestCase):
    def test_date_in_finnish_and_english(self):
        moment = datetime(2026, 12, 7)
        self.assertEqual(date_phrase(moment), "Tänään on maanantai, seitsemäs joulukuuta kaksituhattakaksikymmentäkuusi.")
        self.assertEqual(date_phrase(moment, "en"), "Today is Monday, December seventh, two thousand twenty six.")
        self.assertEqual(integer_words(2100), "kaksituhattasata")
        self.assertEqual(integer_words(2099), "kaksituhattayhdeksänkymmentäyhdeksän")

    def test_date_uses_local_day_across_timezone_boundary(self):
        moment = datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc)
        self.assertIn("maanantai, seitsemäs", date_phrase(moment.astimezone(ZoneInfo("Europe/Helsinki"))))
        self.assertIn("sunnuntai, kuudes", date_phrase(moment.astimezone(ZoneInfo("America/Los_Angeles"))))

    def test_fragments_cover_leap_year_and_all_four_digit_years(self):
        available = set(fragment_texts([finnish_number(i) for i in range(60)])) | set(date_fragment_texts())
        self.assertEqual(len(available), 175)
        start = datetime(2028, 1, 1)
        for day in range(366):
            self.assertLessEqual(set(date_fragment_names(start + timedelta(days=day))), available)
        for year in range(1, 10000):
            self.assertLessEqual(set(date_fragment_names(datetime(year, 12, 31))), available)

    def test_neiti_date_is_built_entirely_from_local_files(self):
        words = [finnish_number(i) for i in range(60)]
        moment = datetime(2026, 12, 7)
        with tempfile.TemporaryDirectory() as directory:
            for name in set(date_fragment_names(moment)):
                with wave.open(str(Path(directory) / (name + ".wav")), "wb") as wav:
                    wav.setnchannels(1)
                    wav.setsampwidth(2)
                    wav.setframerate(24000)
                    wav.writeframes(b"\xe8\x03" * 2400)
            fallback = Mock()
            voice = LocalNooraSpeech(fallback, 10, "test", words, library=directory)
            with patch("subprocess.run", side_effect=AssertionError("Date must not use a network helper")):
                clip = render(voice, date_phrase(moment), date_moment=moment)
            self.assertGreater(clip.duration, 0)
            fallback.audio.assert_not_called()
            self.assertEqual(clip.rate, 24000)


if __name__ == "__main__":
    unittest.main()
