from __future__ import annotations

import array
import json
import math
import re
import subprocess
import wave

import pytest

from postroll.media.probe import probe_duration
from postroll.year_end import captions, music, plan, reel
from postroll.year_end.__main__ import main
from tests.conftest import needs_ffmpeg
from tests.test_year_end_posts import problems, with_reel, year  # noqa: F401

SECOND = round(1 / music.STEP)


def levels(*parts):
    return [level for level, seconds in parts for _ in range(round(seconds * SECOND))]


def test_the_cut_covers_the_end_of_the_music_and_starts_on_the_strongest_attack():
    track = levels((-14, 40), (-20, 0.5), (-18, 0.4), (-24, 0.2), (-12, 28.9), (-60, 5))
    start = music.start_of(track, 30)
    assert start == pytest.approx(41.1 - music.LEAD, abs=0.03)
    assert music.end_of(track) == pytest.approx(70, abs=0.03)


def test_a_track_with_a_long_silent_tail_never_leaves_the_reel_silent():
    track = levels((-14, 60), (-90, 40))
    start = music.start_of(track, 20)
    assert 40 - music.LEAD - 0.01 <= start <= 40 + music.QUIET_AT_THE_END


def test_music_no_longer_than_the_reel_starts_at_its_beginning():
    assert music.start_of(levels((-14, 19), (-90, 3)), 20) == 0


def pulses(path, seconds, ends):
    rate = 8000
    samples = array.array("h", (
        int(9000 * math.sin(i * 0.3) * math.exp(-3 * ((i / rate) % 0.5))) if i / rate < ends else 0
        for i in range(int(seconds * rate))))
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(rate)
        f.writeframes(samples.tobytes())
    return path


def movie(photos, audio, output, **kwargs):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=red:s=64x64:r=10:d=4",
                    "-i", audio, "-t", "4", "-shortest", "-f", "mp4", output], check=True)


@pytest.fixture
def with_track(with_reel, monkeypatch):  # noqa: F811
    monkeypatch.setattr("postroll.media.generate_reel_scroll.generate_reel_scroll", movie)
    pulses(with_reel.home / "2031" / "song.wav", 12, 10)
    with_reel(lambda d: d["reel"].update(track="song.wav"))
    return with_reel


def picture(path):
    return subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-map", "0:v", "-c", "copy", "-f", "md5", "-"],
                          capture_output=True, check=True).stdout


@needs_ffmpeg
def test_the_reel_is_delivered_with_its_music_and_without(with_track, capsys):
    assert main(["reel", "--year", "2031"]) == 0
    assert "6.0 seconds into the track" in capsys.readouterr().out
    assert main(["finish", "--year", "2031"]) == 0
    folder = with_track.out / "Post 2"
    assert sorted(p.name for p in folder.iterdir()) == ["2031 reel, no music.mp4", "2031 reel.mp4"]
    loud, silent = folder / "2031 reel.mp4", folder / "2031 reel, no music.mp4"
    assert picture(loud) == picture(silent)
    assert probe_duration(loud) == pytest.approx(4, abs=0.1)
    assert max(music.levels_of(loud)) > -25
    assert max(music.levels_of(silent)) < -80


@needs_ffmpeg
def test_a_start_he_chose_is_the_one_used(with_track, capsys):
    with_track(lambda d: d["reel"].update(trackStart=2.5))
    assert main(["reel", "--year", "2031"]) == 0
    assert "2.5 seconds into the track" in capsys.readouterr().out


@needs_ffmpeg
@pytest.mark.parametrize("start, faded", [(None, False), (2.5, True)])
def test_music_cut_off_mid_track_fades_and_music_that_ends_is_left_to_ring(with_track, start, faded):
    with_track(lambda d: d["reel"].update(trackStart=start))
    main(["reel", "--year", "2031"])
    heard = music.levels_of(reel.with_music(plan.load(2031)))
    early, late = (max(heard[round(s * SECOND):round((s + 0.5) * SECOND)]) for s in (0.2, 3.0))
    assert (early - late > 6) is faded


@needs_ffmpeg
def test_a_track_cut_short_is_judged_by_the_sound_in_it(with_track, capsys, monkeypatch):
    real = music.probe_duration
    monkeypatch.setattr(music, "probe_duration", lambda path: 60 if str(path).endswith(".wav") else real(path))
    with_track(lambda d: d["reel"].update(trackStart=9))
    assert main(["reel", "--year", "2031"]) == 1
    assert "runs out" in capsys.readouterr().err


@needs_ffmpeg
def test_the_latest_start_it_offers_is_one_it_takes(with_track, capsys):
    pulses(with_track.home / "2031" / "song.wav", 9.96, 9.96)
    with_track(lambda d: d["reel"].update(trackStart=9))
    main(["reel", "--year", "2031"])
    latest = float(re.search(r"can be ([\d.]+) at the latest", capsys.readouterr().err)[1])
    with_track(lambda d: d["reel"].update(trackStart=latest))
    assert main(["music", "--year", "2031"]) == 0


@needs_ffmpeg
def test_new_music_needs_no_new_picture_and_old_music_is_not_delivered(with_track, capsys, monkeypatch):
    main(["reel", "--year", "2031"])
    with_track(lambda d: d["reel"].update(trackStart=1))
    assert main(["finish", "--year", "2031"]) == 1
    assert "music command" in capsys.readouterr().err
    monkeypatch.setattr("postroll.media.generate_reel_scroll.generate_reel_scroll",
                        lambda *a, **k: pytest.fail("the picture was drawn again"))
    assert main(["music", "--year", "2031"]) == 0
    assert main(["finish", "--year", "2031"]) == 0


@needs_ffmpeg
@pytest.mark.parametrize("edit, said", [
    ({"trackStart": 9}, "runs out"),
    ({"trackStart": -1}, "before the track begins"),
    ({"track": "short.wav"}, "choose a longer one"),
    ({"track": "words.wav"}, "cannot be read"),
    ({"track": "silent.wav"}, "silent all the way through"),
])
def test_music_that_cannot_cover_the_reel_is_refused(with_track, capsys, edit, said):
    home = with_track.home / "2031"
    pulses(home / "short.wav", 2, 2)
    pulses(home / "silent.wav", 12, 0)
    (home / "words.wav").write_text("not a sound")
    with_track(lambda d: d["reel"].update(edit))
    assert main(["reel", "--year", "2031"]) == 1
    assert said in capsys.readouterr().err
    assert not reel.with_music(plan.load(2031)).exists()


def test_the_music_command_with_no_track_says_what_to_add(with_reel, capsys):  # noqa: F811
    assert main(["music", "--year", "2031"]) == 1
    assert "`track`" in capsys.readouterr().err


def test_a_track_that_is_missing_or_has_no_credit_is_named(with_reel):  # noqa: F811
    found = problems(with_reel, lambda d: d["reel"].update(track="gone.mp3", music=""))
    assert any("gone.mp3 is not there" in p for p in found)
    assert any("does not say what the music is" in p for p in found)


def test_the_captions_file_says_where_the_music_is(with_reel):  # noqa: F811
    assert "MUSIC (add it in Instagram):" in captions.sheet(with_reel(lambda d: None))
    (with_reel.home / "2031" / "song.wav").write_bytes(b"x")
    text = captions.sheet(with_reel(lambda d: d["reel"].update(track="song.wav")))
    assert "already on 2031 reel.mp4" in text and "2031 reel, no music.mp4" in text
    assert "add it in Instagram" not in text


def test_the_credits_are_one_list_in_the_order_of_the_reel(with_reel, capsys):  # noqa: F811
    def edit(d):
        rows = d["posts"][0]["slides"]
        rows[1].update(show="Harbor Choir's (@harborchoir) Winter Concert", date="2031-12-20")
        rows[2].update(show="@harborchoir's Spring Concert", date="2031-03-02")
        rows[3].update(date="2031-03-01")
    year = with_reel(edit)
    text, unnamed = captions.credits(year)
    assert unnamed == ["harborchoir"]
    title, gap, *listed = text.splitlines()
    assert (title, gap) == ("My 2031 favorites", "")
    assert listed[2:5] == ["Show 3 at Harbor Hall", "Show 10 at Harbor Hall", "harborchoir's Spring Concert"]
    assert listed[-1] == "Harbor Choir's Winter Concert"
    assert len(listed) == len(plan.by_date(year)) == 12
    assert main(["credits", "--year", "2031"]) == 0
    said = capsys.readouterr().out
    assert "2,200" in said
    assert "Write these by name: harborchoir" in said


def test_the_credits_name_a_photo_with_no_caption_line(with_reel, capsys):  # noqa: F811
    with_reel(lambda d: d["posts"][0]["slides"][3].update(show=""))
    assert main(["credits", "--year", "2031"]) == 1
    assert "slide 5 has no caption line" in capsys.readouterr().err


@pytest.mark.parametrize("start", ["0:45", "12", True])
def test_a_start_that_is_not_a_number_of_seconds_is_refused(with_reel, capsys, start):  # noqa: F811
    with pytest.raises(plan.PlanError, match="trackStart"):
        with_reel(lambda d: d["reel"].update(track="song.wav", trackStart=start))


@pytest.mark.parametrize("day, counts", [
    ("2031-02-28", True), ("2031-02-30", False), ("2031-13-01", False), ("2030-02-28", False), ("20310228", False), ("", False)])
def test_a_photo_needs_a_real_day_of_that_year(day, counts):
    assert plan.has_date(plan.Slide(2, "photo", date=day), 2031) is counts


def test_an_account_mentioned_in_the_reels_caption_is_refused(with_reel):  # noqa: F811
    found = problems(with_reel, lambda d: d["reel"].update(caption="The year with @harborchoir."))
    assert found == ["The reel: @harborchoir is in the caption, and its accounts go in the tags only"]


def test_the_credits_name_a_photo_with_no_date(with_reel, capsys):  # noqa: F811
    with_reel(lambda d: d["posts"][0]["slides"][3].update(date=""))
    assert main(["credits", "--year", "2031"]) == 1
    assert "slide 5" in capsys.readouterr().err


@needs_ffmpeg
def test_the_review_page_plays_the_reel_with_its_music(with_track):
    main(["reel", "--year", "2031"])
    assert main(["preview", "--year", "2031"]) == 0
    page = (with_track.home / "2031" / "review.html").read_text()
    assert re.findall(r"<video ([^>]*)>", page) == ['src="reel%20with%20music.mp4" controls playsinline']
    assert re.findall(r"<p>(Music[^:]*):", page) == ["Music"]


def test_no_photo_in_the_year_end_reel_has_a_row_to_itself():
    from postroll.media.generate_reel_scroll import row_pattern

    for count in range(2, 60):
        rows = row_pattern(count, solo_rows=False)
        assert sum(rows) == count
        assert set(rows) <= {2, 3}, count


def test_the_year_end_reel_asks_for_no_solo_rows(with_reel, monkeypatch):  # noqa: F811
    asked = {}
    monkeypatch.setattr("postroll.media.generate_reel_scroll.generate_reel_scroll",
                        lambda photos, audio, output, **kwargs: (asked.update(kwargs), open(output, "wb").close()))
    assert main(["reel", "--year", "2031"]) == 0
    assert asked["solo_rows"] is False


def test_the_strip_is_laid_out_without_solo_rows_only_when_asked(tmp_path):
    from PIL import Image

    from postroll.media.generate_reel_scroll import CANVAS_W, SIDE_MARGIN, build_collage_strip

    photos = []
    for n in range(20):
        photos.append(str(tmp_path / f"{n}.jpg"))
        Image.new("RGB", (30, 20), (n, 90, 120)).save(photos[-1])
    widest = {solo: max(c["w"] for c in build_collage_strip(photos, 7, return_layout=True, logo_path=None, solo_rows=solo)[1])
              for solo in (True, False)}
    assert widest[True] == CANVAS_W - 2 * SIDE_MARGIN
    assert widest[False] < 0.6 * CANVAS_W


def test_a_reel_made_with_a_solo_row_has_to_be_made_again(with_reel, capsys):  # noqa: F811
    main(["reel", "--year", "2031"])
    record = with_reel.home / "2031" / "reel.json"
    made = json.loads(record.read_text())
    del made["solo_rows"]
    record.write_text(json.dumps(made))
    assert main(["finish", "--year", "2031"]) == 1
    assert "run the reel command" in capsys.readouterr().err
