"""Shared editable transcript representation. Stored source quotes stay verbatim."""
from math import isfinite
import re

from fastapi import HTTPException

from ..local_speech import clock
from ..sources import LINE, normalized_time


def timestamp(value):
    if value is None or value == "":
        return None
    if type(value) in (int, float) and 0 <= value < 86400 and isfinite(value):
        return clock(value)
    if isinstance(value, str) and re.fullmatch(r"\d{1,2}:\d\d(:\d\d)?", value):
        result = normalized_time(value)
        if result:
            return result
    raise ValueError("Invalid segment time")


def editable(items):
    rows = []
    total = 0
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str):
            raise ValueError("Malformed transcript segment")
        text = " ".join(item["text"].split())
        if not text:
            continue
        start = timestamp(item.get("start"))
        end = timestamp(item.get("end"))
        if end and (not start or end < start):
            raise ValueError("Invalid segment range")
        speaker = item.get("speaker") or "Unknown"
        if not isinstance(speaker, str) or len(speaker) > 50 or any(x in speaker for x in ":\n\r"):
            raise ValueError("Invalid speaker")
        speaker = speaker.strip() or "Unknown"
        total += len(text) + len(speaker) + 3 + (9 if start else 0) + (11 if end else 0)
        if total > 100000:
            raise ValueError("Transcript too long. Split it before importing.")
        rows.append(dict(start=start, end=end, speaker=speaker, text=text))
    if not rows:
        raise ValueError("No transcript segments")
    return rows


def import_draft(text):
    items = []
    for line in text.splitlines():
        if not line.strip():
            continue
        match = LINE.fullmatch(line)
        if not match:
            raise HTTPException(422, "Invalid transcript line")
        start, end, speaker, body = match.groups()
        items.append(dict(start=start, end=end, speaker=speaker, text=body))
    try:
        return {"segments": editable(items)}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def import_captions(text):
    """Read WebVTT/SRT cues with optional voice spans and cue identifiers."""
    items = []
    for block in re.split(r"\n[ \t]*\n", text.replace("\r", "").strip()):
        lines = block.splitlines()
        if lines[0].startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        timing = next((i for i, line in enumerate(lines[:2]) if "-->" in line), None)
        if timing is None:
            raise ValueError("Missing cue timing")
        match = re.fullmatch(
            r"\s*((?:\d{2}:)?\d{2}:\d{2})(?:[.,]\d{3})?\s+-->\s+"
            r"((?:\d{2}:)?\d{2}:\d{2})(?:[.,]\d{3})?(?:\s+.*)?", lines[timing]
        )
        if not match:
            raise ValueError("Invalid cue timing")
        start, end = (t if t.count(":") == 2 else "00:" + t for t in match.groups())
        body = " ".join(lines[timing + 1:]).strip()
        voice = re.fullmatch(r"<v\s+([^>]+)>\s*(.*?)(?:</v>)?", body)
        if voice:
            speaker, body = voice.groups()
        else:
            speaker, sep, content = body.partition(": ")
            if sep and len(speaker) <= 50:
                body = content
            else:
                speaker = None
        items.append(dict(start=start, end=end, speaker=speaker, text=body))
    return {"segments": editable(items)}
