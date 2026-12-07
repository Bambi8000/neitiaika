"""Luo yksi Noora-tallenne verkkopalvelussa ja julkaise se atomisesti WAV-muodossa."""

import argparse
import asyncio
from pathlib import Path
import sys
import tempfile
import wave

import edge_tts
import miniaudio


async def synthesize(text, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".noora-", dir=output.parent) as temp_dir:
        mp3 = Path(temp_dir) / "speech.mp3"
        await asyncio.wait_for(edge_tts.Communicate(text, "fi-FI-NooraNeural").save(str(mp3)), timeout=10)
        audio = miniaudio.decode_file(str(mp3), output_format=miniaudio.SampleFormat.SIGNED16,
                                      nchannels=1, sample_rate=24000)
        if not audio.samples or not any(audio.samples):
            raise ValueError("Puhepalvelusta saatiin tyhjä tallenne.")
        if sys.byteorder != "little":
            audio.samples.byteswap()
        wav_path = Path(temp_dir) / "speech.wav"
        with wave.open(str(wav_path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(24000)
            wav.writeframes(audio.samples.tobytes())
        wav_path.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--text", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        asyncio.run(synthesize(args.text, args.output))
    except Exception as error:
        print(f"Noora-puheen luonti epäonnistui: {error}", file=sys.stderr)
        raise SystemExit(1)
