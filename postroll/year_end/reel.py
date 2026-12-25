from __future__ import annotations

import json
import os
import wave
from pathlib import Path
from typing import Any

from postroll.temp_files import temp_sibling

from .plan import PlanError, Year, folder, read_json

LAYOUT_SEED = 7
SILENCE_RATE = 44_100


def photos(year: Year) -> list[Path]:
    rows = [(s.date, post.number, s.number, s.photo) for post in year.posts for s in post.photos]
    return [row[3] for row in sorted(rows, key=lambda row: row[:3])]


def recipe(year: Year) -> dict[str, Any]:
    return {"seconds": year.reel.seconds, "seed": LAYOUT_SEED, "photos": [
        [str(p), p.stat().st_size, p.stat().st_mtime_ns] for p in photos(year)]}


def path(year: Year) -> Path:
    return folder(year.year) / "reel.mp4"


def render(year: Year) -> Path:
    from postroll.media import generate_reel_scroll as scroll

    if year.reel is None:
        raise PlanError(f"The plan for {year.year} has no reel")
    made, target = recipe(year), path(year)
    record = target.with_suffix(".json")
    record.unlink(missing_ok=True)
    silence = temp_sibling(target, "silence.wav")
    seconds = year.reel.seconds + scroll.HOLD_END + scroll.CLOSING_FRAME_DURATION
    try:
        with wave.open(str(silence), "wb") as sound:
            sound.setnchannels(2)
            sound.setsampwidth(2)
            sound.setframerate(SILENCE_RATE)
            sound.writeframes(bytes(4 * round(SILENCE_RATE * seconds)))
        scroll.generate_reel_scroll(
            [str(p) for p in photos(year)], str(silence), str(target), event_name=str(year.year),
            logo_path=scroll.DEFAULT_LOGO, seed=LAYOUT_SEED, scroll_duration=year.reel.seconds)
    finally:
        Path(silence).unlink(missing_ok=True)
    part = temp_sibling(record, "tmp")
    Path(part).write_text(json.dumps(made))
    os.replace(part, record)
    return target


def finished(year: Year) -> Path:
    record = path(year).with_suffix(".json")
    if not path(year).is_file() or not record.is_file() or read_json(record, "The reel's record") != recipe(year):
        raise PlanError("The reel has not been made from the photos in the plan: run the reel command first")
    return path(year)
