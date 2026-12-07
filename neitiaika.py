"""Neiti Ajan ensimmäinen paikallinen puheprototyyppi (Python 3.9+)."""

import argparse
from datetime import datetime
from functools import partial
import subprocess
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

VOICE_HAT_DEVICE = "plughw:CARD=sndrpigooglevoi,DEV=0"


def finnish_number(value: int) -> str:
    """Kellonajan luvut 0–59 ilman riippuvuutta puhemoottorista."""
    if not 0 <= value <= 59:
        raise ValueError("Kellonajan luvun pitää olla välillä 0–59.")
    units = (
        "nolla", "yksi", "kaksi", "kolme", "neljä", "viisi",
        "kuusi", "seitsemän", "kahdeksan", "yhdeksän",
    )
    if value < 10:
        return units[value]
    if value == 10:
        return "kymmenen"
    if value < 20:
        return units[value - 10] + "toista"
    tens, ones = divmod(value, 10)
    return units[tens] + "kymmentä" + (units[ones] if ones else "")


def english_number(value: int) -> str:
    if not 0 <= value <= 59:
        raise ValueError("Kellonajan luvun pitää olla välillä 0–59.")
    units = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
             "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen")
    if value < 20:
        return units[value]
    tens, ones = divmod(value, 10)
    return ("", "", "twenty", "thirty", "forty", "fifty")[tens] + (" " + units[ones] if ones else "")


def time_phrase(moment: datetime, include_seconds: bool = False, language: str = "fi") -> str:
    """Muodosta annetun paikallisajan puhe; kutsuja valitsee aikavyöhykkeen."""
    if language == "en":
        phrase = f"The time is {english_number(moment.hour)} {english_number(moment.minute)}"
        if include_seconds:
            unit = "second" if moment.second == 1 else "seconds"
            phrase += f" and {english_number(moment.second)} {unit}"
        return phrase + "."
    if language != "fi":
        raise ValueError("Tuntematon puhekieli.")
    phrase = f"Kello on {finnish_number(moment.hour)} {finnish_number(moment.minute)}"
    if include_seconds:
        unit = "sekunti" if moment.second == 1 else "sekuntia"
        phrase += f" ja {finnish_number(moment.second)} {unit}"
    return phrase + "."


def signal_phrase(moment: datetime, language: str = "fi") -> str:
    if language == "en":
        return "At the next tone, the time will be " + time_phrase(moment, True, language)[len("The time is "):]
    return "Seuraavalla äänimerkillä kello on " + time_phrase(moment, True)[len("Kello on "):]


def precise_phrase(moment: datetime, language: str = "fi") -> str:
    if language == "en":
        return "At the tone, the time will be " + time_phrase(moment, True, language)[len("The time is "):]
    return "Äänimerkillä kello on " + time_phrase(moment, True)[len("Kello on "):]


class EspeakSpeech:
    """Vaihdettava paikallinen puhemoottori. Ei verkkoyhteyttä."""

    def __init__(self, volume: int = 10, device: str = VOICE_HAT_DEVICE):
        if not 0 <= volume <= 100:
            raise ValueError("Äänenvoimakkuuden pitää olla välillä 0–100.")
        self.volume = volume
        self.device = device

    def audio(self, text: str) -> bytes:
        # eSpeakin amplitudi ei ole mitattu äänenpainetaso.
        audio = subprocess.run(
            ["espeak-ng", "-v", "fi", "-s", "150", "-a", str(self.volume), "--stdout", text],
            stdout=subprocess.PIPE,
            check=True,
        )
        return audio.stdout

    def say(self, text: str) -> None:
        # ALSA:n plug-muunnos sovittaa puheen formaatin Voice HATille. Kortin
        # nimi säilyy, vaikka sen numero muuttuisi uudelleenkäynnistyksessä.
        subprocess.run(
            ["aplay", "-q", "-D", self.device], input=self.audio(text), check=True,
        )


def listen_button(announce) -> None:
    """Voice HAT V1:n painike BCM 23; ei päällekkäistä puhetta tai toistojonoa."""
    from gpiozero import Button
    from gpiozero.pins.lgpio import LGPIOFactory

    with LGPIOFactory() as factory:
        with Button(23, pull_up=True, bounce_time=0.1, pin_factory=factory) as button:
            print("Neiti Aika valmis. Odotan Voice HATin painiketta (GPIO 23).", flush=True)
            button.wait_for_release()
            while True:
                button.wait_for_press()
                announce()
                button.wait_for_release()


def make_speech(voice, volume, device):
    if voice == "retro":
        from speech_retro import RetroSpeech
        return RetroSpeech(volume, device)
    speech = EspeakSpeech(volume, device)
    if voice == "noora":
        from speech_noora import NooraSpeech
        return NooraSpeech(fallback=speech, volume=volume, device=device)
    if voice == "noora-local":
        from speech_local import LocalNooraSpeech
        return LocalNooraSpeech(speech, volume, device, [finnish_number(i) for i in range(60)])
    return speech


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Neiti Aika kertoo kellonajan suomeksi.")
    parser.add_argument("--dry-run", action="store_true", help="Tulosta teksti ilman puhetta.")
    parser.add_argument("--seconds", action="store_true", help="Sisällytä lukuhetken sekunnit.")
    parser.add_argument("--signal", action="store_true", help="Ilmoita tuleva aika sekunteineen ja toista ajoitettu aikamerkki.")
    parser.add_argument("--button", action="store_true", help="Odota Voice HAT V1:n painalluksia.")
    parser.add_argument("--streamdeck", action="store_true", help="Itsenäinen 15 painikkeen Stream Deck -ohjaus.")
    parser.add_argument("--voice", choices=("espeak", "retro", "noora", "noora-local"), default="espeak", help="Puheääni (oletus espeak).")
    parser.add_argument("--timezone", default="Europe/Helsinki", help="IANA-aikavyöhyke.")
    parser.add_argument("--volume", type=int, default=10, help="Puheen amplitudi 0–100 (oletus 10).")
    parser.add_argument("--device", default=VOICE_HAT_DEVICE, help="ALSA-äänilaite (oletus Voice HAT V1).")
    args = parser.parse_args(argv)
    if not 0 <= args.volume <= 100:
        parser.error("Äänenvoimakkuuden pitää olla välillä 0–100.")
    try:
        timezone = ZoneInfo(args.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        parser.error(f"Aikavyöhykettä ei löydy: {args.timezone}")

    if args.streamdeck and args.voice == "noora":
        parser.error("Stream Deckin itsenäiseen käyttöön valitse noora-local tai espeak.")
    speech = make_speech(args.voice, args.volume, args.device)
    language = getattr(speech, "language", "fi")

    def announce():
        if args.signal:
            from speaking_clock import announce_signal
            announce_signal(speech, timezone, args.volume, args.device,
                            partial(signal_phrase, language=language), dry_run=args.dry_run)
            return
        phrase = time_phrase(datetime.now(timezone), args.seconds, language=language)
        print(phrase, flush=True)
        if not args.dry_run:
            speech.say(phrase)

    try:
        if args.streamdeck:
            from streamdeck_control import run_controls
            run_controls(args)
        elif args.button:
            listen_button(announce)
        else:
            announce()
    except KeyboardInterrupt:
        return 0
    except ImportError as error:
        print(f"GPIO-kirjasto puuttuu: {error}. Asenna: sudo apt install python3-gpiozero python3-lgpio", file=sys.stderr)
        return 1
    except FileNotFoundError:
        print("Ääniohjelma puuttuu. Asenna Raspberry Pi:lle: sudo apt install espeak-ng alsa-utils", file=sys.stderr)
        return 1
    except (subprocess.SubprocessError, OSError, RuntimeError) as error:
        print(f"Puhetoisto epäonnistui: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
