from __future__ import annotations

import json
import random
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from PIL import Image

from postroll.caption_blocks import bare_username, is_real_handle, photo_tag_is_account
from postroll.data_root import data_root

APPLE_EPOCH = 978_307_200
EXIF_DETAILS, DATE_TAKEN = 0x8769, 0x9003
MENTION = re.compile(r"@([A-Za-z0-9_.]+)")
LEADING_NUMBER = re.compile(r"^\d\d ")
PLAIN_LETTERS = str.maketrans({"\u00f8": "o", "\u0142": "l", "\u0111": "d", "\u00f0": "d", "\u0131": "i",
                               "\u0127": "h", "\u00e6": "ae", "\u0153": "oe", "\u00fe": "th"})


class PlanError(Exception):
    pass


@dataclass
class Slide:
    number: int
    kind: str
    photo: Path | None = None
    show: str = ""
    tags: list[str] = field(default_factory=list)
    alt: str = ""
    big: str = ""
    label: str = ""
    thanks: str = ""
    memorial: str = ""
    date: str = ""

    @property
    def filename(self) -> str:
        return f"{self.number:02d} {self.title}.jpg"

    @property
    def title(self) -> str:
        if self.kind == "number":
            return f"{self.big} {self.label}".replace("/", "-")
        if self.kind == "thanks":
            return "Thank you"
        if self.kind == "cover":
            return self.label
        return LEADING_NUMBER.sub("", self.photo.stem)


@dataclass
class Post:
    number: int
    opening: str
    hashtags: list[str]
    location: str
    collaborators: list[str]
    slides: list[Slide]

    @property
    def photos(self) -> list[Slide]:
        return [s for s in self.slides if s.kind == "photo"]

    @property
    def tags(self) -> list[str]:
        return list(dict.fromkeys(t for s in self.slides for t in s.tags))


@dataclass
class Reel:
    number: int
    caption: str
    hashtags: list[str]
    location: str
    collaborators: list[str]
    tags: list[str]
    music: str
    seconds: float
    track: Path | None = None
    track_start: float | None = None


@dataclass
class Year:
    year: int
    output: Path
    posts: list[Post]
    reel: Reel | None
    handle_sources: dict[str, str]

    @property
    def silent_name(self) -> str:
        return f"{self.year} reel, no music.mp4"

    @property
    def music_name(self) -> str:
        return f"{self.year} reel.mp4"


def home() -> Path:
    return data_root() / "year-end"


def folder(year: int) -> Path:
    return home() / str(year)


def read_json(path: Path, what: str) -> Any:
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        raise PlanError(f"{what} is not there: {path}") from None
    except json.JSONDecodeError as error:
        raise PlanError(f"{what} cannot be read ({error}): {path}") from None


def do_not_show() -> list[str]:
    path = home() / "do-not-show.json"
    names = read_json(path, "The do-not-show list, which may be an empty list but has to exist,")
    if not isinstance(names, list) or not all(isinstance(n, str) and squash(n) for n in names):
        raise PlanError(f"The do-not-show list has to be a list of names: {path}")
    return names


def squash(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).casefold().translate(PLAIN_LETTERS)
    return "".join(c for c in plain if c.isalnum())


def handle(text: str) -> str:
    return bare_username(text).lower()


def handles_in(field_text: str) -> list[str]:
    out = []
    for piece in field_text.split(","):
        named = MENTION.findall(piece)
        out += named or ([piece] if len(bare_username(piece).split()) == 1 else [])
    return [handle(h).rstrip(".") for h in out if is_real_handle(h.rstrip("."))]


def load(year: int) -> Year:
    raw = read_json(folder(year) / "plan.json", f"The plan for {year}")
    try:
        return _read(raw)
    except KeyError as error:
        raise PlanError(f"The plan for {year} has no {error} where one is needed") from None


def _read(raw: dict[str, Any]) -> Year:
    base = Path(raw["photos"])
    posts = []
    for n, p in enumerate(raw["posts"], 1):
        slides = [Slide(1, "cover", alt=p["coverAlt"], label=f"{raw['year']} cover")]
        for s in p["slides"]:
            photo = base / s["photo"]
            if not photo.is_file():
                raise PlanError(f"Post {n}: the photo {s['photo']} is not in {base}")
            kind = "number" if "number" in s else "thanks" if "thanks" in s else "photo"
            slides.append(Slide(
                len(slides) + 1, kind, photo, show=s.get("show", ""), tags=[handle(t) for t in s.get("tags", [])],
                alt=s.get("alt", ""), big=str(s.get("number", "")), label=s.get("label", ""),
                thanks=s.get("thanks", ""), memorial=s.get("memorial", ""), date=s.get("date", "")))
        posts.append(Post(n, p["opening"], p["hashtags"], p["location"],
                          [handle(c) for c in p["collaborators"]], slides))
    reel = raw.get("reel")
    start = (reel or {}).get("trackStart")
    if start is not None and type(start) not in (int, float):
        raise PlanError(f"The reel's trackStart is {start!r}, and it has to be a number of seconds, such as 45.5")
    return Year(
        raw["year"], Path(raw["output"]), posts,
        Reel(len(posts) + 1, reel["caption"], reel["hashtags"], reel["location"],
             [handle(c) for c in reel["collaborators"]], [handle(t) for t in reel["tags"]], reel.get("music", ""), reel.get("seconds", 20),
             folder(raw["year"]) / Path(reel["track"]).expanduser() if reel.get("track") else None, start)
        if reel else None,
        {handle(k): v for k, v in raw["handleSources"].items() if v})


def by_date(year: Year) -> list[Slide]:
    rows = [(s.date, post.number, s.number, s) for post in year.posts for s in post.photos]
    return [row[3] for row in sorted(rows, key=lambda row: row[:3])]


def has_date(slide: Slide, year: int) -> bool:
    try:
        return date.fromisoformat(slide.date).year == year and len(slide.date) == 10
    except ValueError:
        return False


def events(year: int | None = None) -> list[dict[str, Any]]:
    found = read_json(data_root() / "events.json", "PostRoll's list of shows")
    if year is None:
        return found
    return [e for e in found if event_day(e).startswith(f"{year}-")]


def event_day(event: dict[str, Any]) -> str:
    moment = datetime.fromtimestamp(event["date"] + APPLE_EPOCH, timezone.utc)
    return moment.astimezone().date().isoformat()


def event_handles(event: dict[str, Any]) -> list[str]:
    handles = handles_in(event.get("eventHandles") or "")
    for day in (event.get("days") or {}).values():
        handles += [h for h in day.get("tagHandles") or [] if is_real_handle(h)]
        for tags in (day.get("photoTags") or {}).values():
            handles += [t for t in tags if photo_tag_is_account(t)]
    for result in (event.get("weekResult") or {}).values():
        if isinstance(result, dict):
            handles += MENTION.findall(result.get("caption") or "")
    for performer in (event.get("ocrResult") or {}).get("performers") or []:
        if is_real_handle(performer.get("handle") or ""):
            handles.append(performer["handle"])
    return list(dict.fromkeys(bare_username(h).rstrip(".").lower() for h in handles))


def known_handles() -> set[str]:
    return {h for event in events() for h in event_handles(event)}


def moment_taken(photo: Path) -> str:
    return str(Image.open(photo).getexif().get_ifd(EXIF_DETAILS).get(DATE_TAKEN) or "")


def day_taken(photo: Path) -> str:
    found = re.match(r"(\d{4}):(\d\d):(\d\d) ", moment_taken(photo))
    return "-".join(found.groups()) if found else ""


def _names_of(photo: Path) -> set[str]:
    stem = unicodedata.normalize("NFC", photo.stem)
    return {stem, LEADING_NUMBER.sub("", stem)}


def _agreeing(photo: Path, shows: list[dict[str, Any]]) -> tuple[list, list, list]:
    names, taken = {squash(n.split(" (")[0]) for n in _names_of(photo)}, day_taken(photo)
    titled = [(squash(e.get("name") or ""), e) for e in shows]
    return ([e for title, e in titled if title and title in names],
            [e for title, e in titled if title and any(title in name or name in title for name in names)],
            [e for e in shows if taken and event_day(e) == taken])


def matching_event(photo: Path, shows: list[dict[str, Any]]) -> dict[str, Any] | None:
    exact, near, same_day = _agreeing(photo, shows)
    if exact:
        found = [e for e in exact if e in same_day] or exact
    else:
        found = [e for e in near if e in same_day] if day_taken(photo) else near
    return found[0] if len(found) == 1 else None


def tagged_on(photo: Path, event: dict[str, Any]) -> list[str]:
    ours = _names_of(photo)
    return list(dict.fromkeys(
        tag for day in (event.get("days") or {}).values()
        for path, tags in (day.get("photoTags") or {}).items() if ours & _names_of(Path(unquote(path)))
        for tag in tags))


def shows_behind(photo: Path, shows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    exact, near, same_day = _agreeing(photo, shows)
    held = [e for e in exact if e in same_day] or [*near, *same_day]
    return [e for e in shows if e in held or tagged_on(photo, e)]


def is_known(photo: Path, shows: list[dict[str, Any]]) -> bool:
    _, near, same_day = _agreeing(photo, shows)
    return any(e in same_day for e in near) or any(tagged_on(photo, e) for e in shows)


def names_held(photo: Path, event: dict[str, Any]) -> list[str]:
    return [event.get("name") or "", event.get("org") or "", *event_handles(event), *tagged_on(photo, event)]


def photos_in(photos: Path) -> list[Path]:
    files = sorted(p for p in photos.rglob("*")
                   if p.suffix.lower() in (".jpg", ".jpeg") and not p.name.startswith("."))
    if not files:
        raise PlanError(f"No photos were found in {photos}")
    return files


def draft(year: int, photos: Path, output: Path) -> tuple[Path, list[str], list[str]]:
    target = folder(year) / "plan.json"
    if target.exists():
        raise PlanError(f"There is already a plan for {year}, and it was left alone: {target}")
    files = photos_in(photos)
    random.Random(year).shuffle(files)
    shows, used, unknown = events(year), [], []
    dealt: list[list[dict[str, Any]]] = [[], [], []]
    for i, photo in enumerate(files):
        event = matching_event(photo, shows)
        row: dict[str, Any] = {"photo": str(photo.relative_to(photos)), "show": "", "tags": [],
                               "alt": "", "date": day_taken(photo)}
        if event is None:
            unknown.append(photo.name)
        else:
            used.append(event)
            tagged = tagged_on(photo, event)
            accounts = [handle(t) for t in tagged if photo_tag_is_account(t)]
            row.update(show=" at ".join(filter(None, (event["name"], event.get("venue")))), tags=accounts if tagged else handles_in(event.get("eventHandles") or ""),
                       date=row["date"] or event_day(event),
                       fromPostRoll={"org": event.get("org", ""), "handles": event_handles(event),
                                     "people": [t for t in tagged if not photo_tag_is_account(t)]})
        dealt[i % 3].append(row)
    plan = {"year": year, "photos": str(photos), "output": str(output), "handleSources": {},
            "posts": [{"opening": "", "hashtags": ["#dwphotony"], "location": "New York, New York",
                       "collaborators": [], "coverAlt": "", "slides": rows}
                      for rows in dealt if rows]}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n")
    return target, unknown, sorted(e["name"] for e in shows if not any(e is u for u in used))
