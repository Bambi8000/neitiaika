import contextlib
from datetime import datetime, timezone
import io
import subprocess
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

from neitiaika import EspeakSpeech, finnish_number, main, time_phrase


class ClockTests(unittest.TestCase):
    def test_number_boundaries(self):
        expected = {
            0: "nolla", 1: "yksi", 10: "kymmenen", 11: "yksitoista",
            19: "yhdeksäntoista", 20: "kaksikymmentä",
            23: "kaksikymmentäkolme", 59: "viisikymmentäyhdeksän",
        }
        for value, word in expected.items():
            with self.subTest(value=value):
                self.assertEqual(finnish_number(value), word)
        for value in (-1, 60):
            with self.assertRaises(ValueError):
                finnish_number(value)

    def test_midnight_and_seconds(self):
        self.assertEqual(time_phrase(datetime(2026, 12, 6)), "Kello on nolla nolla.")
        moment = datetime(2026, 12, 6, 22, 30, 1)
        self.assertEqual(time_phrase(moment), "Kello on kaksikymmentäkaksi kolmekymmentä.")
        self.assertEqual(
            time_phrase(moment, True),
            "Kello on kaksikymmentäkaksi kolmekymmentä ja yksi sekunti.",
        )
        self.assertTrue(time_phrase(moment.replace(second=0), True).endswith("nolla sekuntia."))

    def test_helsinki_seasonal_time(self):
        helsinki = ZoneInfo("Europe/Helsinki")
        for month, expected in ((1, "neljätoista"), (7, "viisitoista")):
            local = datetime(2026, month, 1, 12, 0, tzinfo=timezone.utc).astimezone(helsinki)
            self.assertEqual(time_phrase(local), f"Kello on {expected} nolla.")

    def test_dry_run_never_starts_audio(self):
        with patch("neitiaika.subprocess.run") as run, contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["--dry-run"]), 0)
        run.assert_not_called()
        self.assertTrue(output.getvalue().startswith("Kello on "))

    def test_invalid_configuration_does_not_start_audio(self):
        for args in (["--timezone", "Missing/Zone"], ["--volume", "101"]):
            with patch("neitiaika.subprocess.run") as run, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    main(args)
                self.assertEqual(error.exception.code, 2)
                run.assert_not_called()

    def test_missing_speech_engine_is_reported(self):
        with patch("neitiaika.subprocess.run", side_effect=FileNotFoundError):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as output:
                self.assertEqual(main([]), 1)
        self.assertIn("sudo apt install espeak-ng", output.getvalue())

    def test_speech_uses_finnish_and_requested_volume(self):
        with patch("neitiaika.subprocess.run") as run:
            run.return_value.stdout = b"test wave audio"
            EspeakSpeech(volume=10).say("Kello on yksi nolla.")
        command = run.call_args_list[0].args[0]
        self.assertEqual(command[command.index("-v") + 1], "fi")
        self.assertEqual(command[command.index("-a") + 1], "10")
        self.assertIn("--stdout", command)
        self.assertEqual(run.call_args.args[0], ["aplay", "-q", "-D", "plughw:CARD=sndrpigooglevoi,DEV=0"])
        self.assertEqual(run.call_args.kwargs["input"], b"test wave audio")
        self.assertTrue(run.call_args.kwargs["check"])

    def test_synthesis_failure_does_not_play_audio(self):
        with patch("neitiaika.subprocess.run", side_effect=subprocess.CalledProcessError(1, "espeak-ng")) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                EspeakSpeech().say("Kello on yksi nolla.")
        self.assertEqual(run.call_count, 1)

    def test_playback_failure_is_reported(self):
        with patch("neitiaika.subprocess.run", side_effect=[
            subprocess.CompletedProcess("espeak-ng", 0, stdout=b"audio"),
            subprocess.CalledProcessError(1, "aplay"),
        ]):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as output:
                self.assertEqual(main([]), 1)
        self.assertIn("Puhetoisto epäonnistui", output.getvalue())


if __name__ == "__main__":
    unittest.main()
