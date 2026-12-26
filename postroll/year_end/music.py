from __future__ import annotations

import array
import math
import os
import subprocess
from pathlib import Path

from postroll.media.probe import probe_duration
from postroll.temp_files import temp_sibling

from .plan import PlanError

RATE, STEP = 10_000, 0.02
RINGS_OUT = 30
SILENCE = -90.0
QUIET_AT_THE_END = 1.5
LEAD = 0.03
HEADROOM = "-1.5dB"
FADE_AFTER_THE_END, FADE_MID_TRACK = 0.3, 3.0


def levels_of(track: Path) -> list[float]:
    heard = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(track), "-map", "0:a:0", "-ac", "1",
                            "-ar", str(RATE), "-f", "s16le", "-"], capture_output=True)
    if heard.returncode != 0 or not heard.stdout:
        raise PlanError(f"The music cannot be read: {track}")
    samples = array.array("h", heard.stdout[:len(heard.stdout) // 2 * 2])
    size = round(RATE * STEP)
    out = []
    for i in range(0, len(samples) - size + 1, size):
        power = sum(v * v for v in samples[i:i + size]) / size
        out.append(max(10 * math.log10(power / 32768 ** 2), SILENCE) if power else SILENCE)
    return out


def end_of(levels: list[float]) -> float:
    heard = max(levels) - RINGS_OUT
    return (max(i for i, level in enumerate(levels) if level >= heard) + 1) * STEP


def start_of(levels: list[float], seconds: float) -> float:
    earliest = end_of(levels) - seconds
    if earliest <= 0:
        return 0.0

    def attack(i: int) -> float:
        return sum(levels[i:i + 2]) / 2 - sum(levels[i - 2:i]) / 2

    first = max(2, round(earliest / STEP))
    last = min(len(levels) - 2, round((earliest + QUIET_AT_THE_END) / STEP))
    strongest = max(range(first, last + 1), key=lambda i: round(attack(i), 1), default=first)
    return max(0.0, strongest * STEP - LEAD)


def lay(silent: Path, track: Path, start: float | None, output: Path) -> float:
    seconds, length = probe_duration(silent), probe_duration(track)
    if seconds is None:
        raise PlanError(f"The reel cannot be read: {silent}")
    if length is None:
        raise PlanError(f"The music cannot be read: {track}")
    if length < seconds:
        raise PlanError(f"The music is {length:.0f} seconds and the reel is {seconds:.0f}, so choose a longer one")
    levels = levels_of(track)
    if max(levels) <= SILENCE:
        raise PlanError(f"The music is silent all the way through: {track}")
    if start is None:
        start = min(start_of(levels, seconds), length - seconds)
    if start < 0:
        raise PlanError(f"trackStart is {start}, which is before the track begins")
    if start + seconds > length + STEP:
        raise PlanError(f"From {start:.1f} seconds in, the music runs out before the reel does: "
                        f"trackStart can be {length - seconds:.1f} at the latest")
    fade = FADE_AFTER_THE_END if start + seconds >= end_of(levels) - LEAD - STEP else FADE_MID_TRACK
    part = temp_sibling(output, "tmp.mp4")
    made = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(track), "-filter_complex",
         f"[1:a:0]atrim=start={start:.3f}:duration={seconds:.3f},asetpts=PTS-STARTPTS,volume={HEADROOM},"
         f"afade=t=in:d=0.02,afade=t=out:st={max(seconds - fade, 0):.3f}:d={fade}[music]",
         "-map", "0:v:0", "-map", "[music]", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-t", f"{seconds:.3f}",
         "-map_metadata", "-1", "-movflags", "+faststart", str(part)], capture_output=True, text=True)
    if made.returncode != 0 or probe_duration(part) is None:
        Path(part).unlink(missing_ok=True)
        raise PlanError(f"The music could not be put on the reel: {made.stderr.strip()}")
    os.replace(part, output)
    return start
