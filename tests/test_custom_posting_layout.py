"""The Custom posting layout: per event counts for Sunday, Monday and Wednesday.

The cases both languages share are in tests/fixtures/posting_presets.json and
checked by test_posting_preset.py. This file holds what only the pipeline
decides: which manifests it refuses, and that the collage cap holds for every
count a person can enter.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from postroll import posting_preset
from postroll.posting_preset import (
    COLLAGE_CAROUSEL,
    COLLAGE_MAX_PHOTOS,
    CUSTOM,
    CUSTOM_MAX_COUNT,
    SINGLE,
    collage_count,
    collage_effective_count,
    day_format,
    layout_from_manifest,
)

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "posting_presets.json").read_text()
)
GOVERNED_DAYS = ("sunday", "monday", "wednesday")


def test_the_limits_are_instagrams_carousel_and_the_collage_renderers():
    assert CUSTOM_MAX_COUNT == 20
    assert COLLAGE_MAX_PHOTOS == 10


@pytest.mark.parametrize("day", GOVERNED_DAYS)
@pytest.mark.parametrize("count", range(1, CUSTOM_MAX_COUNT + 1))
def test_every_enterable_count_posts_that_many_and_never_collages_more_than_ten(
    day, count
):
    counts = {"sunday": 4, "monday": 4, "wednesday": 4, day: count}
    fmt, posted = day_format(CUSTOM, day, custom_counts=counts)
    assert posted == count
    if count == 1:
        assert fmt == SINGLE
        assert collage_count(CUSTOM, day, custom_counts=counts) is None
    else:
        assert fmt == COLLAGE_CAROUSEL
        assert collage_count(CUSTOM, day, custom_counts=counts) == min(count, 10)
    for assigned in (0, 1, count, CUSTOM_MAX_COUNT):
        used = collage_effective_count(CUSTOM, day, assigned, custom_counts=counts)
        if count == 1:
            assert used is None
        else:
            assert used == min(assigned, count, COLLAGE_MAX_PHOTOS)


def test_the_collage_effective_fixture_is_not_empty():
    assert FIXTURE["collage_effective_counts"], "an empty array would assert nothing"


@pytest.mark.parametrize("case", FIXTURE["collage_effective_counts"])
def test_collage_effective_count_matches_the_fixture(case):
    assert collage_effective_count(
        case["preset"], case["day"], case["assigned"],
        custom_counts=case.get("custom_counts"),
    ) == case["collage_effective"]


@pytest.mark.parametrize("case", FIXTURE["invalid_custom_counts"],
                         ids=[c["why"] for c in FIXTURE["invalid_custom_counts"]])
def test_a_custom_layout_with_unusable_counts_is_refused_not_guessed(case):
    with pytest.raises(ValueError, match="custom"):
        day_format(CUSTOM, "sunday", custom_counts=case["custom_counts"])


def test_a_named_layout_ignores_custom_counts():
    """Counts left on a manifest whose layout is named must change nothing."""
    counts = {"sunday": 6, "monday": 6, "wednesday": 13}
    for day in GOVERNED_DAYS:
        assert day_format("balanced", day, custom_counts=counts) == day_format(
            "balanced", day)


def test_custom_is_not_mistaken_for_an_unknown_layout():
    counts = {"sunday": 6, "monday": 6, "wednesday": 13}
    assert day_format(CUSTOM, "wednesday", custom_counts=counts) == (
        COLLAGE_CAROUSEL, 13)


def test_the_manifest_layout_reads_the_counts_beside_the_name():
    manifest = {"preset": "custom",
                "custom_counts": {"sunday": 6, "monday": 6, "wednesday": 13}}
    assert layout_from_manifest(manifest) == (
        "custom", {"sunday": 6, "monday": 6, "wednesday": 13})


def test_a_manifest_without_a_layout_is_the_default():
    assert layout_from_manifest({}) == (posting_preset.DEFAULT_PRESET, None)


def test_a_manifest_with_a_named_layout_carries_no_counts():
    manifest = {"preset": "classic", "custom_counts": {"sunday": 6}}
    assert layout_from_manifest(manifest) == ("classic", None)


def test_a_custom_manifest_with_bad_counts_is_refused_when_read():
    with pytest.raises(ValueError, match="custom"):
        layout_from_manifest({"preset": "custom", "custom_counts": {"sunday": 6}})


def _custom_wednesday_manifest(photo: str, count: int, assigned: int) -> dict:
    return {
        "event": "Custom Night", "org": "Org", "venue": "Hall",
        "folder_name": "custom_night",
        "preset": "custom",
        "custom_counts": {"sunday": 6, "monday": 6, "wednesday": count},
        "days": {"wednesday": {
            "photos": [photo] * assigned,
            "crop_offsets": [[0.5, 0.5, 1.0]] * assigned,
        }},
    }


def test_a_thirteen_photo_custom_wednesday_collages_its_first_ten(
    monkeypatch, sample_photo, tmp_output
):
    import postroll.ai.generate_media as gm_mod

    seen: dict = {}

    def spy_collage(*, photo_paths, output_path, crop_offsets=None, **kwargs):
        seen["photos"] = list(photo_paths)
        seen["offsets"] = list(crop_offsets or [])
        Path(output_path).write_bytes(b"")

    monkeypatch.setattr(gm_mod, "generate_collage", spy_collage)
    results = gm_mod.generate_media(
        _custom_wednesday_manifest(sample_photo, 13, 13), tmp_output,
        static_only=True)

    assert not results.get("errors"), results.get("errors")
    assert len(seen["photos"]) == COLLAGE_MAX_PHOTOS
    assert len(seen["offsets"]) == COLLAGE_MAX_PHOTOS


def test_a_custom_wednesday_under_ten_collages_every_photo(
    monkeypatch, sample_photo, tmp_output
):
    import postroll.ai.generate_media as gm_mod

    seen: dict = {}

    def spy_collage(*, photo_paths, output_path, **kwargs):
        seen["photos"] = list(photo_paths)
        Path(output_path).write_bytes(b"")

    monkeypatch.setattr(gm_mod, "generate_collage", spy_collage)
    gm_mod.generate_media(
        _custom_wednesday_manifest(sample_photo, 7, 9), tmp_output,
        static_only=True)

    assert len(seen["photos"]) == 7
