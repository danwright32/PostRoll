from __future__ import annotations

import json
import os
import wave
from pathlib import Path
from typing import Any

from postroll.temp_files import temp_sibling

from . import music
from .plan import PlanError, Year, by_date, folder, read_json

LAYOUT_SEED = 7
SOLO_ROWS = False
SILENCE_RATE = 44_100


def photos(year: Year) -> list[Path]:
    return [s.photo for s in by_date(year)]


def recipe(year: Year) -> dict[str, Any]:
    return {"seconds": year.reel.seconds, "seed": LAYOUT_SEED, "solo_rows": SOLO_ROWS, "photos": [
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
            logo_path=scroll.DEFAULT_LOGO, seed=LAYOUT_SEED, scroll_duration=year.reel.seconds,
            solo_rows=SOLO_ROWS)
    finally:
        Path(silence).unlink(missing_ok=True)
    _keep(record, made)
    return target


def _keep(record: Path, made: dict[str, Any]) -> None:
    part = temp_sibling(record, "tmp")
    Path(part).write_text(json.dumps(made))
    os.replace(part, record)


def with_music(year: Year) -> Path:
    return folder(year.year) / "reel with music.mp4"


def music_recipe(year: Year) -> dict[str, Any]:
    track, movie = year.reel.track, path(year)
    if not track.is_file():
        raise PlanError(f"The reel's track is not there: {track}")
    return {"start": year.reel.track_start, "files": [
        [str(p), p.stat().st_size, p.stat().st_mtime_ns] for p in (track, movie)]}


def add_music(year: Year) -> float:
    if year.reel is None or year.reel.track is None:
        raise PlanError("Give the reel a `track` in the plan first: the path of the music file")
    silent, target = picture(year), with_music(year)
    made, record = music_recipe(year), target.with_suffix(".json")
    record.unlink(missing_ok=True)
    start = music.lay(silent, year.reel.track, year.reel.track_start, target)
    _keep(record, made)
    return start


def finished(year: Year) -> dict[str, Path]:
    movies = {year.silent_name: picture(year)}
    if year.reel.track:
        target = with_music(year)
        record = target.with_suffix(".json")
        if (not target.is_file() or not record.is_file()
                or read_json(record, "The record of the reel's music") != music_recipe(year)):
            raise PlanError("The music on the reel is not the music in the plan: run the music command first")
        movies[year.music_name] = target
    return movies


def picture(year: Year) -> Path:
    record = path(year).with_suffix(".json")
    if not path(year).is_file() or not record.is_file() or read_json(record, "The reel's record") != recipe(year):
        raise PlanError("The reel has not been made from the photos in the plan: run the reel command first")
    return path(year)
