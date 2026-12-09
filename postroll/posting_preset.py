"""Posting presets: how the week's photos are shaped per day.

A preset decides, for each posting day, whether it is a ``single`` post (one
feed photo + a story image) or a ``collage_carousel`` post (a multi-photo
carousel feed plus a collage that doubles as the story), and how many photos it
uses.

Three presets ship today:

* ``balanced`` (the default) — Sunday, Monday, and Wednesday each carry a
  4 photo carousel plus a 4 photo collage story.
* ``classic`` — the original layout: Sunday and Monday are single feed photos,
  Wednesday is a 10 photo carousel + collage.
* ``opening``: Sunday carries 7, Monday and Wednesday stay at 4 (#900).

One more layout is set per event rather than named here:

* ``custom``: the manifest's ``custom_counts`` gives Sunday, Monday and
  Wednesday each a count from 1 to 20. A count of 1 is a single post; above 1
  the day is a carousel, and its collage uses the first 10 at most.

Tuesday, Thursday, and Friday are not governed by the preset; their format is
fixed (speed-edit reel, scroll reel, before/after) regardless of preset.

This module is the single source of truth so the asset generator, the caption
pipeline, and both export paths can never drift.
"""

from __future__ import annotations

from collections.abc import Mapping

# Post formats a day can take.
SINGLE = "single"                      # one feed photo + story.png
COLLAGE_CAROUSEL = "collage_carousel"  # carousel feed + collage.png (story)

DEFAULT_PRESET = "balanced"
CUSTOM = "custom"

#: Instagram's carousel limit, and so the largest count a Custom day can post.
CUSTOM_MAX_COUNT = 20

#: The most photos a collage holds. No arrangement the collage renderer has
#: fits more than 10 landscape photos inside its crop budget (measured: 20 of
#: 20 arrangements fit at 10, none at 11 to 13), so a day posting more uses
#: its first 10 for the collage and posts the rest in the carousel only.
COLLAGE_MAX_PHOTOS = 10

_CUSTOM_DAYS = ("sunday", "monday", "wednesday")

# preset -> day -> (format, photo_count)
# Only the preset-governed days appear here; other days fall through to None.
_PRESETS: dict[str, dict[str, tuple[str, int]]] = {
    "balanced": {
        "sunday":    (COLLAGE_CAROUSEL, 4),
        "monday":    (COLLAGE_CAROUSEL, 4),
        "wednesday": (COLLAGE_CAROUSEL, 4),
    },
    "classic": {
        "sunday":    (SINGLE, 1),
        "monday":    (SINGLE, 1),
        "wednesday": (COLLAGE_CAROUSEL, 10),
    },
    # #900. Sunday's post for Battery Dance Festival had 7 photos worth using
    # and the app used 4. The Photo Assignment screen said so, so nothing was
    # hidden; there was simply no way to ask for all 7, because the count is
    # fixed by the preset and 7 was not a count any preset could name.
    #
    # A preset governs all three collage days at once, so this cannot express
    # "Sunday only" without also declaring what Monday and Wednesday do. They
    # are pinned at 4, which is what they already were. Decided by Dan on
    # 2026-08-27, choosing a preset over a per day override.
    "opening": {
        "sunday":    (COLLAGE_CAROUSEL, 7),
        "monday":    (COLLAGE_CAROUSEL, 4),
        "wednesday": (COLLAGE_CAROUSEL, 4),
    },
}


def _normalize(preset: str | None) -> str:
    return preset if preset in _PRESETS else DEFAULT_PRESET


def _checked_custom_counts(custom_counts: object) -> dict[str, int]:
    """The three counts of a custom layout, or ValueError naming what is wrong.

    Refused rather than repaired: the app clamps every count it stores to 1 to
    20, so counts arriving here outside that are a defect in the app, and
    guessing a layout would post a week nobody chose.
    """
    if not isinstance(custom_counts, Mapping):
        raise ValueError(
            f"A custom posting layout needs custom_counts, got {custom_counts!r}")
    checked: dict[str, int] = {}
    for day in _CUSTOM_DAYS:
        value = custom_counts.get(day)
        if (isinstance(value, bool) or not isinstance(value, int)
                or not 1 <= value <= CUSTOM_MAX_COUNT):
            raise ValueError(
                f"A custom posting layout needs a whole number from 1 to "
                f"{CUSTOM_MAX_COUNT} for {day}, got {value!r}")
        checked[day] = value
    return checked


def layout_from_manifest(manifest: Mapping) -> tuple[str, dict[str, int] | None]:
    """The layout a manifest asks for, as ``(preset, custom_counts)``.

    ``custom_counts`` is None for every named layout, whatever the manifest
    carries beside it, and checked for a custom one, so a bad manifest fails
    when it is read rather than partway through a render.
    """
    preset = manifest.get("preset", DEFAULT_PRESET)
    if preset == CUSTOM:
        return CUSTOM, _checked_custom_counts(manifest.get("custom_counts"))
    return preset, None


def day_format(preset: str | None, day: str, *,
               custom_counts: Mapping | None = None) -> tuple[str, int] | None:
    """Return ``(format, photo_count)`` for a preset-governed day, else None.

    ``None`` means the day's format is not controlled by the preset (Tuesday,
    Thursday, Friday) and the caller should use that day's fixed handling.
    ``custom_counts`` is read only when ``preset`` is ``custom``.
    """
    if preset == CUSTOM:
        counts = _checked_custom_counts(custom_counts)
        if day not in counts:
            return None
        count = counts[day]
        return (SINGLE, 1) if count == 1 else (COLLAGE_CAROUSEL, count)
    return _PRESETS[_normalize(preset)].get(day)


def collage_count(preset: str | None, day: str, *,
                  custom_counts: Mapping | None = None) -> int | None:
    """How many photos a ``collage_carousel`` day's collage takes, else None.

    The day's count capped at ``COLLAGE_MAX_PHOTOS``. Every named layout is at
    or under the cap, so for them this is the count itself.
    """
    fmt = day_format(preset, day, custom_counts=custom_counts)
    if fmt and fmt[0] == COLLAGE_CAROUSEL:
        return min(fmt[1], COLLAGE_MAX_PHOTOS)
    return None


def collage_effective_count(preset: str | None, day: str, assigned: int, *,
                            custom_counts: Mapping | None = None) -> int | None:
    """How many of `day`'s assigned photos its collage actually uses.

    ``min(assigned, collage_count)``, because ``generate_media`` renders the
    collage from the first ``collage_count`` photos. None for a day that makes
    no collage.
    """
    cap = collage_count(preset, day, custom_counts=custom_counts)
    if cap is None:
        return None
    return min(assigned, cap)


def is_collage_carousel(preset: str | None, day: str, *,
                        custom_counts: Mapping | None = None) -> bool:
    fmt = day_format(preset, day, custom_counts=custom_counts)
    return bool(fmt and fmt[0] == COLLAGE_CAROUSEL)


def effective_count(preset: str | None, day: str, assigned: int, *,
                    custom_counts: Mapping | None = None) -> int | None:
    """How many of `day`'s assigned photos this preset actually posts (#1010).

    ``min(assigned, target)``, because ``generate_media`` renders
    ``photos[:count]``. A preset target above the assigned count changes
    nothing: a Sunday with three photos posts three under every preset that
    governs it.

    ``None`` for a day no preset governs, the same as ``day_format``, so the
    absence keeps meaning "this day's own handling decides" rather than "zero".
    """
    fmt = day_format(preset, day, custom_counts=custom_counts)
    if fmt is None:
        return None
    return min(assigned, fmt[1])


def post_type(preset: str | None, day: str, assigned: int, *,
              custom_counts: Mapping | None = None) -> str:
    """What kind of post `day` is, given how many photos are assigned to it.

    The single home for the rule ``generate_week._auto_post_type`` applies, so
    the app and the pipeline cannot answer this differently. Two same-named
    functions on either side of a boundary are never compared and can implement
    different rules indefinitely (L263).

    The ``assigned > 1`` clause is why this is not the same question as the
    format: a collage day with ONE photo is a ``feed_photo``, exactly like a
    single day with one. So a Balanced to Classic switch on such a day changes
    the format and does NOT change the post, which is the difference between a
    caption rebuild that is needed and one that is money spent for nothing.
    """
    if is_collage_carousel(preset, day, custom_counts=custom_counts) and assigned > 1:
        return "carousel"
    if day == "thursday" and assigned > 1:
        return "scroll_reel"
    return "feed_photo"
