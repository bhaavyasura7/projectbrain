"""Offline, opt-in transcription for the existing Standups text importer."""
import argparse
import os
from math import isfinite
from pathlib import Path


def clock(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}"


def render(result):
    lines = []
    last = 0
    for segment in result["segments"]:
        start, end = float(segment["start"]), float(segment["end"])
        if not (isfinite(start) and isfinite(end) and last <= start <= end < 86400):
            raise ValueError("Invalid segment time range")
        last = start
        text = " ".join(segment["text"].split())
        if text:
            lines.append(f"{clock(start)} – {clock(end)} Unknown: {text}")
    draft = "\n".join(lines)
    if not draft or len(draft) > 100000:
        raise ValueError("Empty or oversized transcript. Split long recordings before retrying.")
    return draft


def transcribe(audio, model, output, consent, loader=None):
    if not consent:
        raise ValueError("Confirm participant consent first")
    if not audio.is_file() or not model.is_file() or model.suffix != ".pt":
        raise ValueError("Provide a local recording and trusted local Whisper .pt checkpoint")
    if output.exists() or output.suffix.lower() != ".txt":
        raise ValueError("Choose a fresh .txt output path")
    if loader is None:
        from whisper import load_model
        loader = load_model
    device = os.environ.get("PB_WHISPER_DEVICE", "cpu").strip() or "cpu"
    engine = loader(str(model.resolve()), device=device)
    result = engine.transcribe(str(audio.resolve()), task="transcribe", fp16=False, verbose=None)
    draft = render(result)
    with output.open("x", encoding="utf-8") as f:
        output.chmod(0o600)
        f.write(draft)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--consent", action="store_true")
    try:
        transcribe(**vars(parser.parse_args()))
    except ImportError:
        parser.error("Local OpenAI Whisper is unavailable. Use visible captions or import a transcript.")
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
