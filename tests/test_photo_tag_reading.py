"""How one tag on one photo is read (#1668).

A performer with no account is offered in the tagging sheet by name, and a one
word name is stored as one bare word. Read as a handle, it reached the caption
as an account to mention and the tag list as an account to tag, and the mention
goes to whoever owns that username.

Mirrors `PostRollApp/Tests/PhotoTagReadingTests.swift`. Both read
`tests/fixtures/photo_tag_reading.json`, which states every case once.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from postroll.caption_blocks import photo_tag_is_account, week_tags

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "photo_tag_reading.json"
CASES = json.loads(FIXTURE.read_text())["cases"]


def test_the_fixture_carries_every_answer():
    answers = {case["reads"] for case in CASES}
    assert answers == {"mention", "name", "nothing"}, (
        f"the shared cases only ever answer {sorted(answers)}, so a reading that "
        "never gives one of the three would still satisfy them"
    )


@pytest.mark.parametrize("case", CASES, ids=[repr(c["value"]) for c in CASES])
def test_every_shared_case(case):
    assert photo_tag_is_account(case["value"]) == (case["reads"] == "mention"), case["why"]


def test_a_one_word_name_on_a_photo_never_reaches_the_tag_list():
    days = [({"tag_handles": []}, {"a.jpg": ["Examplaholics", "@asinger"]}, ["a.jpg"])]

    kept, dropped = week_tags(days)

    assert kept == ["asinger"]
    assert dropped == []


def test_a_bare_word_in_the_day_handles_is_still_an_account():
    days = [({"tag_handles": ["dciny"]}, {}, [])]

    assert week_tags(days) == (["dciny"], [])
