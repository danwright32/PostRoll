from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from postroll.ai.collaborator_metric import COMMENT_WEIGHT, assumed_rate, liveliness_floor
from postroll.ai.collaborator_metric import load as measured_accounts
from postroll.caption_blocks import MAX_TAGS_PER_POST, is_real_handle
from postroll.data_root import data_root

from .plan import MENTION, PlanError, Post, Reel, Year, by_date, do_not_show, events, has_date, is_known, known_handles, names_held, read_json, shows_behind, squash
from .slides import FEWEST_COVER_PHOTOS

SHAPE, SHAPE_SLACK = 1.5, 0.01
CHARACTERS, MENTIONS, HASHTAGS, SLIDES, COLLABORATORS = 2200, 20, 5, 20, 5
PICTURES = r"(?:photos|photographs|pictures|images|frames|shots)"
TAKEN = r"(?:took|taken|shot|snapped|captured|clicked)"
PHOTOS_TAKEN = re.compile(
    rf"(?i)\b{TAKEN}\b(?:(?!deliver)[^.\n]){{0,30}}?\b\d[\d,]*\+?\s+(?:\w+\s+){{0,2}}{PICTURES}\b"
    rf"|\b\d[\d,]*\+?\s+(?:\w+\s+){{0,2}}{PICTURES}\s+(?:I\s+|were\s+)?{TAKEN}\b")
REFUSED = ("not_professional", "no_such_account")
BESIDE_A_NAME = re.compile(rf"\s*\({MENTION.pattern}\)")
DASHES = re.compile("[\u2013\u2014]")


def mentions(text: str) -> list[str]:
    return [h.rstrip(".").lower() for h in MENTION.findall(text)]


def caption(post: Post) -> str:
    lines = "\n".join(f"{s.number}. {s.show}" for s in post.photos)
    return f"{post.opening}\n\n{lines}\n\n{' '.join(post.hashtags)}"


def reel_caption(reel: Reel) -> str:
    return f"{reel.caption}\n\n{' '.join(reel.hashtags)}"


def credits(year: Year) -> tuple[str, list[str]]:
    undated = [f"Post {post.number} slide {s.number} has no date in {year.year}"
               for post in year.posts for s in post.photos if not has_date(s, year.year)]
    unwritten = [f"Post {post.number} slide {s.number} has no caption line"
                 for post in year.posts for s in post.photos if not s.show]
    if undated or unwritten:
        raise PlanError("\n".join([*undated, *unwritten]))
    lines = [BESIDE_A_NAME.sub("", s.show) for s in by_date(year)]
    unnamed = list(dict.fromkeys(mentions("\n".join(lines))))
    return "\n".join([f"My {year.year} favorites", "", *(MENTION.sub(r"\1", line) for line in lines)]), unnamed


def account_records() -> dict[str, dict]:
    records = read_json(data_root() / "accounts.json", "PostRoll's list of accounts")["records"]
    return {r["handle"].lower(): r.get("stats") or {} for r in records}


def _post_text(post: Post) -> list[str]:
    out = [post.opening, post.location, *post.hashtags, *post.collaborators]
    for s in post.slides:
        out += [s.show, s.alt, f"{s.big} {s.label}", s.thanks, s.memorial, *s.tags]
    return out


def _shared(name: str, text: str, tags: list[str], item: Post | Reel, everything: Iterable[str],
            known: set[str], hidden: list[str], files: Iterable[str] = ()) -> list[str]:
    named = mentions(text)
    found = [f"{name}: {count} {what}, and the limit is {limit}" for what, count, limit in (
        ("characters", len(text), CHARACTERS), ("mentions", len(named), MENTIONS),
        ("hashtags", text.count("#"), HASHTAGS), ("tagged accounts", len(set(tags)), MAX_TAGS_PER_POST),
        ("collaborators", len(item.collaborators), COLLABORATORS)) if count > limit]
    found += [f"{name}: {h} is not one hashtag" for h in item.hashtags if not re.fullmatch(r"#\w+", h)]
    found += [f"{name}: @{h} is mentioned twice" for h, n in Counter(named).items() if n > 1]
    found += [f"{name}: @{h} is a collaborator but is not tagged" for h in item.collaborators if h not in tags]
    for handle in dict.fromkeys([*named, *tags, *item.collaborators]):
        if not is_real_handle(handle):
            found.append(f"{name}: {handle} is not a handle Instagram would accept")
        elif handle.lower() not in known:
            found.append(f"{name}: @{handle} is not in PostRoll, so look it up and write where it "
                         "was found under handleSources")
    everything = list(everything)
    found += [f"{name}: {h} is on the do-not-show list" for h in hidden
              if any(squash(h) in squash(text) for text in [*everything, *files])]
    if any(PHOTOS_TAKEN.search(t) for t in everything):
        found.append(f"{name}: gives a number of photos taken, which is never shared")
    if any(DASHES.search(t) for t in everything):
        found.append(f"{name}: has a dash used as punctuation")
    if not item.location:
        found.append(f"{name}: has no location")
    return found


def problems(year: Year, *, alt_text: bool = True) -> list[str]:
    hidden, shows = do_not_show(), events(year.year)
    known = known_handles() | set(account_records()) | set(year.handle_sources)
    found: list[str] = []
    seen: dict[Path, str] = {}
    for post in year.posts:
        name = f"Post {post.number}"
        found += _shared(name, caption(post), post.tags, post, _post_text(post), known, hidden,
                         [s.photo.stem for s in post.slides if s.photo])
        if not post.opening:
            found.append(f"{name}: has no opening")
        if len(post.slides) > SLIDES:
            found.append(f"{name}: {len(post.slides)} slides, and the limit is {SLIDES}")
        if len(post.photos) < FEWEST_COVER_PHOTOS:
            found.append(f"{name}: {len(post.photos)} photos, and the cover needs {FEWEST_COVER_PHOTOS}")
        for s in post.slides:
            where = f"{name} slide {s.number}"
            if alt_text and not s.alt:
                found.append(f"{where} has no alt text")
            if s.kind == "number" and not (s.big and s.label):
                found.append(f"{where} needs a number and a label")
            if s.kind == "thanks" and not s.thanks:
                found.append(f"{where} has no thank you")
            if s.photo:
                found += [f"{where}: {s.photo.name} may be from {e['name']}, and {h} is on the do-not-show list"
                          for e in shows_behind(s.photo, shows) for h in hidden
                          if any(squash(h) in squash(name) for name in names_held(s.photo, e))]
                wide, high = ImageOps.exif_transpose(Image.open(s.photo)).size
                if abs(wide / high - SHAPE) > SHAPE_SLACK:
                    found.append(f"{where}: {s.photo.name} is {wide} by {high}, and every slide is landscape, 3:2")
            if s.kind != "photo":
                continue
            if not s.show:
                found.append(f"{where} has no caption line")
            if s.photo in seen:
                found.append(f"{where}: {s.photo.name} is used twice, and is also {seen[s.photo]}")
            seen[s.photo] = where
            if year.reel and not has_date(s, year.year):
                found.append(f"{where} has no date in {year.year}, and the reel runs in date order")
    if year.reel:
        text = reel_caption(year.reel)
        found += _shared("The reel", text, year.reel.tags, year.reel,
                         [text, year.reel.location, year.reel.music, *year.reel.tags, *year.reel.collaborators], known, hidden)
        found += [f"The reel: @{h} is in the caption, and its accounts go in the tags only"
                  for h in dict.fromkeys(mentions(year.reel.caption))]
        if not year.reel.caption:
            found.append("The reel: has no caption")
        if year.reel.track and not year.reel.track.is_file():
            found.append(f"The reel: the track {year.reel.track.name} is not there: {year.reel.track}")
        if year.reel.track and not year.reel.music:
            found.append("The reel: has a track and does not say what the music is")
    return found


def unknown_photos(year: Year) -> list[str]:
    shows = events(year.year)
    photos = {s.photo for post in year.posts for s in post.slides if s.photo}
    return sorted(p.name for p in photos if not is_known(p, shows))


def sheet(year: Year) -> str:
    out = []
    for post in year.posts:
        tags = "\n".join(f"{s.number}: {', '.join(s.tags)}" for s in post.slides if s.tags)
        alt = "\n".join(f"{s.number}: {s.alt}" for s in post.slides)
        out.append(f"=== DAY {post.number} (folder Post {post.number}) ===\n{caption(post)}\n\n"
                   f"PHOTO TAGS:\n{tags}\n\nLOCATION:\n{post.location}\n\n"
                   f"COLLABORATORS:\n{', '.join(post.collaborators)}\n\nALT TEXT:\n{alt}\n")
    if year.reel:
        reel = year.reel
        where = (f"already on {year.music_name}. If Instagram mutes it, post {year.silent_name} and add this there"
                 if reel.track else "add it in Instagram")
        music = f"\n\nMUSIC ({where}):\n{reel.music}" if reel.music else ""
        out.append(f"=== DAY {reel.number}, REEL (folder Post {reel.number}) ===\n{reel_caption(reel)}\n\n"
                   f"TAG LIST:\n{', '.join(reel.tags)}\n\nLOCATION:\n{reel.location}\n\n"
                   f"COLLABORATORS:\n{', '.join(reel.collaborators)}{music}\n")
    return "\n\n".join(out)


@dataclass(frozen=True)
class Candidate:
    handle: str
    slides: list[int]
    followers: int | None
    interactions: float | None
    estimated: bool
    lively: bool
    private: bool
    declines: bool
    never_invite: bool


def score(stats: dict[str, Any], assumed: float) -> tuple[float | None, bool]:
    followers, likes, comments = (stats.get(k) for k in ("followers", "likes", "comments"))
    if not followers:
        return None, False
    hidden = stats.get("likesSource") == "hidden"
    if not hidden and (likes is not None or comments is not None):
        return (likes or 0) + COMMENT_WEIGHT * (comments or 0), False
    if hidden or stats.get("outcome") in REFUSED:
        return followers * assumed, True
    return None, False


def collaborators(post: Post) -> list[Candidate]:
    records, population = account_records(), measured_accounts()
    floor, assumed = liveliness_floor(population), assumed_rate(population)
    out = []
    for handle in post.tags:
        stats = records.get(handle, {})
        interactions, estimated = score(stats, assumed)
        followers = stats.get("followers")
        out.append(Candidate(
            handle, [s.number for s in post.slides if handle in s.tags], followers, interactions, estimated,
            interactions is not None and interactions / followers >= floor,
            bool(stats.get("isPrivate")),
            (stats.get("declinedInvites") or 0) > (stats.get("acceptedInvites") or 0), bool(stats.get("neverInvite"))))
    return sorted(out, key=lambda c: (c.never_invite, c.interactions is None, c.private, c.declines,
                                      not c.lively, -(c.interactions or 0), -(c.followers or 0), c.handle))
