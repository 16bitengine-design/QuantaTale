"""Kokoro narration for documentary beats, with real durations and word timing.

``synthesize`` turns each beat's narration into audio and measures it, so scenes last
exactly as long as the voice speaks. The engine is injectable: tests use a fake one, and
GitHub Actions uses Kokoro-82M (``pip install -e ".[tts]"`` plus ``apt-get install espeak-ng``).
Nothing here posts anything.
"""

from __future__ import annotations

import wave
from array import array
from pathlib import Path
from typing import Any, Callable

from factflow.production_standards import validate_production_voice

SAMPLE_RATE = 24000
#: engine(text, voice) -> (samples as floats in [-1, 1], sample_rate, word_timings or None)
Engine = Callable[[str, str], tuple[list[float], int, "list[tuple[str, float, float]] | None"]]


def kokoro_engine() -> Engine:
    """Build the real engine. Imported lazily so the package works without the TTS extra."""
    from kokoro import KPipeline  # type: ignore[import-not-found]

    pipeline = KPipeline(lang_code="a")

    def run(text: str, voice: str):
        samples: list[float] = []
        words: list[tuple[str, float, float]] = []
        for result in pipeline(text, voice=voice, speed=1.0):
            offset = len(samples) / SAMPLE_RATE
            audio = result.audio
            samples.extend(float(x) for x in (audio.numpy() if hasattr(audio, "numpy") else audio))
            for token in getattr(result, "tokens", None) or []:
                start, end = getattr(token, "start_ts", None), getattr(token, "end_ts", None)
                if start is not None and end is not None and str(token.text).strip():
                    words.append((str(token.text), offset + float(start), offset + float(end)))
        return samples, SAMPLE_RATE, words or None

    return run


def estimate_word_timings(text: str, duration: float) -> list[tuple[str, float, float]]:
    """Fallback: spread words across the clip in proportion to their length."""
    words = text.split()
    weights = [len(w) + 1 for w in words]
    total = sum(weights) or 1
    out, cursor = [], 0.0
    for word, weight in zip(words, weights):
        span = duration * weight / total
        out.append((word, cursor, cursor + span))
        cursor += span
    return out


def write_wav(path: Path, samples: list[float], rate: int) -> None:
    pcm = array("h", (max(-32768, min(32767, int(x * 32767))) for x in samples))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(pcm.tobytes())


def synthesize(script: dict[str, Any], out_dir: str | Path, engine: Engine | None = None,
               voice: str | None = None, gap: float = 0.12) -> dict[str, Any]:
    """Write one WAV per beat and return a timeline: per-beat start, duration and word timings."""
    voice = validate_production_voice({"voice": voice} if voice else {})
    engine = engine or kokoro_engine()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    beats: list[dict[str, Any]] = []
    cursor = 0.0
    for ci, chapter in enumerate(script.get("chapters", [])):
        for bi, beat in enumerate(chapter.get("beats", [])):
            text = beat["narration"].strip()
            samples, rate, words = engine(text, voice)
            if not samples:
                raise RuntimeError(f"narration engine returned no audio for chapter {ci + 1} beat {bi + 1}")
            samples = samples + [0.0] * int(gap * rate)
            duration = len(samples) / rate
            name = f"c{ci + 1:02d}b{bi + 1:02d}.wav"
            write_wav(out / name, samples, rate)
            beats.append({"file": name, "start": cursor, "seconds": duration, "text": text,
                          "words": [{"word": w, "start": s, "end": e} for w, s, e in (words or estimate_word_timings(text, duration))],
                          "timing": "engine" if words else "estimated"})
            cursor += duration
    return {"voice": voice, "sample_rate": SAMPLE_RATE, "total_seconds": cursor, "beats": beats}


def concat_audio(timeline: dict[str, Any], directory: str | Path, output: str | Path) -> Path:
    """Join the beat WAVs into one file using the standard library (all beats share a format)."""
    directory = Path(directory)
    with wave.open(str(output), "wb") as target:
        for index, beat in enumerate(timeline["beats"]):
            with wave.open(str(directory / beat["file"]), "rb") as source:
                if index == 0:
                    target.setparams(source.getparams())
                target.writeframes(source.readframes(source.getnframes()))
    return Path(output)


def apply_timeline(scenes: list[dict[str, Any]], timeline: dict[str, Any]) -> list[dict[str, Any]]:
    """Make each scene last as long as its narration."""
    if len(scenes) != len(timeline["beats"]):
        raise ValueError("scene count and narrated beat count differ")
    return [{**scene, "seconds": beat["seconds"]} for scene, beat in zip(scenes, timeline["beats"])]
