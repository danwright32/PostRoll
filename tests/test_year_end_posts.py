from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from postroll.year_end import captions, crops, plan, reel, slides
from postroll.year_end.__main__ import main


def event(name, *, org="", venue="Harbor Hall", handles="", photo=None, tags=(), year=2031):
    days = {"monday": {"photoTags": {photo: list(tags)} if photo else {}, "photoPaths": []}}
    return {"name": name, "org": org, "venue": venue, "eventHandles": handles, "date": (year - 2001) * 31_556_952.0 + 86400 * 90, "days": days,
            "ocrResult": {"performers": []}, "weekResult": {"monday": {"caption": f"{name} with @harborchoir"}}}


@pytest.fixture
def year(tmp_path, monkeypatch):
    monkeypatch.setenv("POSTROLL_DATA_DIR", str(tmp_path / "data"))
    photos = tmp_path / "favorites"
    photos.mkdir()
    names = [f"Show {n} (Harbor Hall)-{n}.jpg" for n in range(1, 13)]
    for n, name in enumerate(names):
        Image.new("RGB", (300, 200), (20 * n, 90, 120)).save(photos / name)
    home = tmp_path / "data" / "year-end"
    (home / "2031").mkdir(parents=True)
    (home / "do-not-show.json").write_text(json.dumps(["Quiet Quartet"]))
    (tmp_path / "data" / "events.json").write_text(json.dumps([event("Show 1", handles="@harborchoir")]))
    (tmp_path / "data" / "accounts.json").write_text(json.dumps({"records": []}))
    rows = [{"photo": n, "show": f"Show {i} at Harbor Hall", "tags": ["harborchoir"], "alt": "A choir sings."} for i, n in enumerate(names, 1)]
    rows.insert(0, {"number": "12", "label": "performances", "photo": names[0], "alt": "White text reading 12 performances."})
    rows.append({"thanks": "Thank you to everyone who came", "photo": names[-1], "alt": "White text reading Thank you."})
    data = {"year": 2031, "photos": str(photos), "output": str(tmp_path / "year end"), "handleSources": {},
            "posts": [{"opening": "Here is the year with @harborchoir.", "hashtags": ["#dwphotony"], "location": "New York, New York",
                       "collaborators": ["harborchoir"], "coverAlt": "A grid of photos reading 2031.", "slides": rows}]}
    path = home / "2031" / "plan.json"
    path.write_text(json.dumps(data))
    box = {s["id"]: {"scale": 1.5, "x": 0.1, "y": 0.1, "dim": 0.4, "wx": 0, "wy": 0} for s in crops.word_slides(plan.load(2031))}
    (home / "2031" / "crops.json").write_text(json.dumps(box))

    def change(edit):
        edit(data)
        path.write_text(json.dumps(data))
        return plan.load(2031)

    change.data, change.out, change.photos, change.home = data, tmp_path / "year end", photos, home
    return change


def problems(year, edit):
    return captions.problems(year(edit))


def test_the_cover_is_slide_one_and_every_caption_number_follows_it(year):
    text = captions.caption(year(lambda d: None).posts[0])
    assert "\n3. Show 1 at Harbor Hall\n" in text
    assert "\n14. Show 12 at Harbor Hall\n" in text
    assert "\n1. " not in text and "\n2. " not in text


def test_a_good_plan_has_no_problems(year):
    assert problems(year, lambda d: None) == []


@pytest.mark.parametrize("edit, said", [
    (lambda p: p["slides"].extend(p["slides"][1:8]), "22 slides"),
    (lambda p: p.update(hashtags=[f"#t{n}" for n in range(6)]), "6 hashtags"),
    (lambda p: p.update(opening="x" * 2200), "characters"),
    (lambda p: p.update(opening=" ".join(f"@a{n}" for n in range(21))), "21 mentions"),
    (lambda p: p["slides"][1].update(tags=[f"a{n}" for n in range(21)]), "tagged accounts"),
    (lambda p: p.update(collaborators=[f"a{n}" for n in range(6)]), "6 collaborators"),
    (lambda p: p.update(collaborators=["somebodyelse"]), "@somebodyelse is a collaborator but is not tagged"),
    (lambda p: p["slides"][1].update(show="@harborchoir at Harbor Hall"), "@harborchoir is mentioned twice"),
    (lambda p: p["slides"][1].update(tags=["neverseen"]), "@neverseen"),
    (lambda p: p["slides"][1].update(tags=["not a handle"]), "not a handle"),
    (lambda p: p["slides"][2].update(alt=""), "slide 4 has no alt text"),
    (lambda p: p["slides"][2].update(show=""), "slide 4 has no caption line"),
    (lambda p: p.update(coverAlt=""), "slide 1 has no alt text"),
    (lambda p: p["slides"][2].update(show="A Quiet-Quartet evening"), "Quiet Quartet"),
    (lambda p: p["slides"][2].update(tags=["quiet.quartet"]), "Quiet Quartet"),
    (lambda p: p.update(opening="I took 40,000 photos."), "photos taken"),
    (lambda p: p.update(opening="A year \u2014 done."), "dash"),
])
def test_each_rule_is_refused_by_name(year, edit, said):
    found = problems(year, lambda d: edit(d["posts"][0]))
    assert any(said in p for p in found), found


def test_a_show_corrected_in_postroll_is_not_held_to_the_name_the_draft_copied(year):
    def edit(d):
        d["posts"][0]["slides"][2]["fromPostRoll"] = {"org": "The Quiet Quartet", "handles": []}
    assert problems(year, edit) == []


def test_twenty_repeats_of_one_account_count_once(year):
    def edit(d):
        for s in d["posts"][0]["slides"][1:-1]:
            s["tags"] = ["harborchoir", "HarborChoir"]
    assert problems(year, edit) == []


def test_a_handle_postroll_does_not_know_passes_once_its_source_is_written_down(year):
    def edit(d):
        d["posts"][0]["slides"][1]["tags"] = ["neverseen"]
        d["handleSources"]["neverseen"] = "linked from the group's own site"
    assert problems(year, edit) == []


def test_no_do_not_show_list_is_a_refusal_not_an_empty_list(year):
    (year.home / "do-not-show.json").unlink()
    with pytest.raises(plan.PlanError, match="do-not-show"):
        problems(year, lambda d: None)


def test_a_photo_that_is_not_there_is_named(year):
    with pytest.raises(plan.PlanError, match="gone.jpg"):
        year(lambda d: d["posts"][0]["slides"][1].update(photo="gone.jpg"))


def test_one_photo_used_on_two_photo_slides_is_named(year):
    found = problems(year, lambda d: d["posts"][0]["slides"][1].update(photo="Show 2 (Harbor Hall)-2.jpg"))
    assert any("used twice" in p for p in found)


def test_the_finished_folder_is_the_whole_post_in_upload_order(year):
    assert main(["finish", "--year", "2031"]) == 0
    names = sorted(p.name for p in (year.out / "Post 1").iterdir())
    assert names[0] == "01 2031 cover.jpg"
    assert names[1] == "02 12 performances.jpg"
    assert names[2] == "03 Show 1 (Harbor Hall)-1.jpg"
    assert names[-1] == "15 Thank you.jpg"
    assert sorted(p.name for p in year.out.iterdir()) == ["Captions.txt", "Post 1"]
    assert (year.out / "Post 1" / names[2]).read_bytes() == (year.photos / "Show 1 (Harbor Hall)-1.jpg").read_bytes()
    text = (year.out / "Captions.txt").read_text()
    assert "3: harborchoir" in text and "15: White text reading Thank you." in text


def test_finishing_again_after_a_reorder_leaves_no_old_slide_behind(year):
    main(["finish", "--year", "2031"])
    year(lambda d: d["posts"][0]["slides"].pop(5))
    assert main(["finish", "--year", "2031"]) == 0
    assert len(list((year.out / "Post 1").iterdir())) == 14


@pytest.mark.parametrize("touch", ["added", "changed"])
def test_a_file_dan_added_or_changed_is_never_written_over(year, touch, capsys):
    main(["finish", "--year", "2031"])
    target = year.out / "Post 1" / ("mine.jpg" if touch == "added" else "01 2031 cover.jpg")
    target.write_bytes(b"his")
    assert main(["finish", "--year", "2031"]) == 1
    assert target.read_bytes() == b"his"
    assert target.name in capsys.readouterr().err


def test_a_folder_of_his_own_exports_is_never_written_into(year, capsys):
    (year.out / "Post 1").mkdir(parents=True)
    (year.out / "Post 1" / "Export-1.jpg").write_bytes(b"his")
    assert main(["finish", "--year", "2031"]) == 1
    assert [p.name for p in (year.out / "Post 1").iterdir()] == ["Export-1.jpg"]


def test_nothing_is_written_while_a_rule_is_broken(year, capsys):
    year(lambda d: d["posts"][0]["slides"][1].update(alt=""))
    assert main(["finish", "--year", "2031"]) == 1
    assert not year.out.exists()
    assert "slide 3 has no alt text" in capsys.readouterr().err


def test_a_word_slide_with_no_crop_is_refused(year, capsys):
    (year.home / "2031" / "crops.json").write_text("{}")
    assert main(["finish", "--year", "2031"]) == 1
    assert "12 performances" in capsys.readouterr().err


@pytest.mark.parametrize("count", range(8, 17))
def test_every_photo_has_a_place_on_the_cover(count):
    cells = slides.cover_cells(count)
    assert len(cells) == count + 1
    x0, y0 = min(c[0] for c in cells), min(c[1] for c in cells)
    x1, y1 = max(c[0] + c[2] for c in cells), max(c[1] + c[3] for c in cells)
    assert (x0, y0, x1, y1) == (0, 0, 2000, 1333)
    for i, a in enumerate(cells):
        for b in cells[i + 1:]:
            assert a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]


def test_this_years_settled_cover_rows_are_kept():
    assert slides.cover_rows(14) == [4, "year", 4, 4]
    assert slides.cover_rows(15) == [4, "year", 4, 5]


def test_drawn_slides_are_the_size_of_the_photos_he_exports(year):
    main(["finish", "--year", "2031"])
    for name in ("01 2031 cover.jpg", "02 12 performances.jpg", "15 Thank you.jpg"):
        assert Image.open(year.out / "Post 1" / name).size == (2000, 1333)


def test_the_words_are_drawn_in_white_over_a_darkened_photo(tmp_path):
    src = tmp_path / "a.jpg"
    Image.new("RGB", (2000, 1333), (200, 200, 200)).save(src)
    crop = {"scale": 1.0, "x": 0, "y": 0, "dim": 0.5, "wx": 0, "wy": 0}
    im = slides.words(src, crop, number="44", label="performances")
    assert max(abs(v - 100) for v in im.getpixel((5, 5))) <= 2
    white = [(x, y) for x in range(0, 2000, 5) for y in range(0, 1333, 5) if min(im.getpixel((x, y))) > 240]
    middle = sum(x for x, _ in white) / len(white)
    assert abs(middle - 1000) < 25


def test_a_long_thank_you_is_wrapped_into_even_lines():
    lines = slides.balanced("Thank you to every artist and client who had me there this year", slides.font("title", 128), 1652)
    widths = [slides.font("title", 128).getlength(line) for line in lines]
    assert len(lines) == 3 and max(widths) <= 1652 and min(widths) > 0.6 * max(widths)


def test_photos_with_different_color_profiles_are_refused_for_the_cover(tmp_path):
    a, b = tmp_path / "a.jpg", tmp_path / "b.jpg"
    Image.new("RGB", (300, 200)).save(a, icc_profile=b"one")
    Image.new("RGB", (300, 200)).save(b, icc_profile=b"two")
    with pytest.raises(plan.PlanError, match="b.jpg"):
        slides.shared_profile([a, b])


def test_an_upright_photo_is_named(year):
    Image.new("RGB", (200, 300)).save(year.photos / "Show 2 (Harbor Hall)-2.jpg")
    assert any("Show 2" in p and "landscape" in p for p in problems(year, lambda d: None))


def test_the_draft_fills_in_what_postroll_knows_and_names_what_is_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("POSTROLL_DATA_DIR", str(tmp_path / "data"))
    photos = tmp_path / "favorites"
    photos.mkdir()
    (tmp_path / "data").mkdir()
    for name in ("Moon-Rise- A Cantata (Harbor Hall)-7.jpg", "Unknown Evening (Pier 9)-1.jpg"):
        Image.new("RGB", (300, 200)).save(photos / name)
    path = "file:///x/Moon-Rise-%20A%20Cantata%20(Harbor%20Hall)-7.jpg"
    (tmp_path / "data" / "events.json").write_text(json.dumps([
        event("Moon/Rise: A Cantata", org="Harbor Choir", handles="@harborchoir", photo=path, tags=["@soprano.one", "A Name"]),
        event("Left Out Gala"), event("Last Year Gala", year=2030)]))
    args = ["draft", "--year", "2031", "--photos", str(photos), "--output", str(tmp_path / "out")]
    assert main(args) == 0
    made = json.loads((tmp_path / "data" / "year-end" / "2031" / "plan.json").read_text())
    rows = {r["photo"]: r for p in made["posts"] for r in p["slides"]}
    moon = rows["Moon-Rise- A Cantata (Harbor Hall)-7.jpg"]
    assert moon["tags"] == ["soprano.one"]
    assert moon["show"] == "Moon/Rise: A Cantata at Harbor Hall"
    assert moon["fromPostRoll"]["handles"] == ["harborchoir", "soprano.one"]
    said = capsys.readouterr().out
    assert "Unknown Evening" in said and "Left Out Gala" in said and "Last Year Gala" not in said
    assert main(args) == 1


def test_collaborators_are_ranked_and_an_unmeasured_account_is_not_called_zero(year, capsys):
    record = {"handle": "harborchoir", "stats": {"followers": 1000, "likes": 40, "comments": 5}}
    (year.home.parent / "accounts.json").write_text(json.dumps({"records": [record]}))
    year(lambda d: d["posts"][0]["slides"][1].update(tags=["harborchoir", "quieter"]))
    ranked = captions.collaborators(plan.load(2031).posts[0])
    assert ranked[0].handle == "harborchoir" and ranked[0].interactions == 55
    assert ranked[-1].handle == "quieter" and ranked[-1].interactions is None


def test_the_crop_page_carries_every_word_slide_and_nothing_from_the_network(year):
    assert main(["crops", "--year", "2031"]) == 0
    page = (year.home / "2031" / "crops.html").read_text()
    assert "12 performances" in page and "Thank you to everyone who came" in page
    assert "http://" not in page and "https://" not in page
    assert "/*" + "DATA" not in page


def test_saved_crops_are_checked_before_they_are_kept(year, tmp_path, capsys):
    saved = tmp_path / "year-end-crops.json"
    saved.write_text(json.dumps({"12 performances": {"scale": 9, "x": 0, "y": 0, "dim": 1, "wx": 0, "wy": 0}}))
    before = (year.home / "2031" / "crops.json").read_text()
    assert main(["crops", "--year", "2031", "--use", str(saved)]) == 1
    assert (year.home / "2031" / "crops.json").read_text() == before


@pytest.fixture
def with_reel(year, monkeypatch):
    def edit(d):
        for n, slide in enumerate(d["posts"][0]["slides"][1:-1]):
            slide["date"] = f"2031-{12 - n:02d}-01"
        d["reel"] = {"caption": "The year in order.", "hashtags": ["#dwphotony"], "location": "New York, New York",
                     "collaborators": [], "tags": ["harborchoir"], "music": "A Song, Somebody", "seconds": 4}
    year(edit)

    def write(photos, audio, output, **kwargs):
        with open(output, "wb") as f:
            f.write("\n".join(photos).encode())
    monkeypatch.setattr("postroll.media.generate_reel_scroll.generate_reel_scroll", write)
    return year


def test_the_reel_runs_in_date_order_and_lands_in_the_next_folder(with_reel):
    assert main(["reel", "--year", "2031"]) == 0
    assert main(["finish", "--year", "2031"]) == 0
    made = with_reel.out / "Post 2" / "2031 reel, no music.mp4"
    order = [line.rsplit("-", 1)[1] for line in made.read_text().splitlines()]
    assert order == [f"{n}.jpg" for n in range(12, 0, -1)]
    day = captions.sheet(plan.load(2031)).partition("=== DAY 2, REEL (folder Post 2) ===\n")[2]
    assert day.startswith("The year in order.\n\n#dwphotony")
    assert day.endswith("A Song, Somebody\n")


def test_a_reel_made_before_the_plan_changed_is_refused(with_reel, capsys):
    main(["reel", "--year", "2031"])
    with_reel(lambda d: d["posts"][0]["slides"].pop(5))
    assert main(["finish", "--year", "2031"]) == 1
    assert "reel" in capsys.readouterr().err
    assert not with_reel.out.exists()


def test_a_photo_with_no_date_is_named_when_there_is_a_reel(with_reel):
    found = problems(with_reel, lambda d: d["posts"][0]["slides"][3].update(date=""))
    assert any("slide 5 has no date" in p for p in found)


def test_the_reel_is_held_to_the_same_rules(with_reel):
    found = problems(with_reel, lambda d: d["reel"].update(caption="A Quiet Quartet year", tags=[f"a{n}" for n in range(21)]))
    assert any("The reel: 21 tagged accounts" in p for p in found)
    assert any("The reel: Quiet Quartet is on the do-not-show list" in p for p in found)


def test_a_memorial_darkens_the_top_and_leaves_the_rest_of_the_photo(tmp_path):
    src = tmp_path / "a.jpg"
    Image.new("RGB", (2000, 1333), (200, 200, 200)).save(src)
    im = slides.memorial(src, "Somebody Kind")
    assert max(im.getpixel((5, 5))) < 45
    assert min(im.getpixel((5, 800))) >= 198


def test_the_review_page_shows_every_slide_from_the_files_it_drew(year):
    assert main(["preview", "--year", "2031"]) == 0
    home = year.home / "2031"
    page = (home / "review.html").read_text()
    for n in range(1, 16):
        assert f"<b>{n}</b>" in page
    assert len(list((home / "preview" / "Post 1").iterdir())) == 15
    assert not year.out.exists()


@pytest.mark.parametrize("text, refused", [
    ("I shot 40 performances and delivered 9,100 photos.", False),
    ("I delivered 9,100 photos.", False),
    ("40,000 photos taken", True),
    ("I shot over 9,000 frames", True),
])
def test_photos_delivered_can_be_said_and_photos_taken_cannot(text, refused):
    assert bool(captions.PHOTOS_TAKEN.search(text)) is refused


def save_taken(path, day):
    exif = Image.Exif()
    exif.get_ifd(0x8769)[0x9003] = f"{day.replace('-', ':')} 19:30:00"
    Image.new("RGB", (300, 200)).save(path, exif=exif)


@pytest.fixture
def drafted(tmp_path, monkeypatch):
    monkeypatch.setenv("POSTROLL_DATA_DIR", str(tmp_path / "data"))
    (tmp_path / "favorites").mkdir()
    (tmp_path / "data").mkdir()

    def run(photos, events):
        for name, day in photos.items():
            save_taken(tmp_path / "favorites" / name, day)
        (tmp_path / "data" / "events.json").write_text(json.dumps(events))
        assert main(["draft", "--year", "2031", "--photos", str(tmp_path / "favorites"), "--output", str(tmp_path / "out")]) == 0
        made = json.loads((tmp_path / "data" / "year-end" / "2031" / "plan.json").read_text())
        return [r for p in made["posts"] for r in p["slides"]]
    return run


def test_a_show_with_the_exact_name_wins_over_a_longer_one(drafted):
    rows = drafted({"Spring Concert (Pier 9)-1.jpg": "2031-05-12"},
                   [event("Spring Concert for the Harbor", venue="Pier 1"), event("Spring Concert", venue="Pier 9")])
    assert rows[0]["show"] == "Spring Concert at Pier 9"


def test_a_partly_matching_name_on_another_day_is_no_match(drafted, capsys):
    rows = drafted({"Spring Concert (Pier 9)-1.jpg": "2031-05-12"}, [event("Spring Concert for the Harbor")])
    assert rows[0]["show"] == ""
    assert "No PostRoll show matches this photo: Spring Concert" in capsys.readouterr().out


def test_the_date_is_the_day_the_photo_was_taken_even_with_no_match(drafted):
    rows = drafted({"Harbor Jazz (Pier 9)-1.jpg": "2031-04-20", "Unknown (Pier 9)-1.jpg": "2031-06-02"}, [event("Harbor Jazz")])
    assert {r["photo"]: r["date"] for r in rows} == {"Harbor Jazz (Pier 9)-1.jpg": "2031-04-20", "Unknown (Pier 9)-1.jpg": "2031-06-02"}
    assert next(r["show"] for r in rows if "Jazz" in r["photo"]) == "Harbor Jazz at Harbor Hall"


def test_a_draft_does_not_start_in_alphabetical_order(drafted):
    rows = drafted({f"{letter} Show (Pier 9)-1.jpg": "2031-04-20" for letter in "ABCDEFGHIJKLMNOPQR"}, [])
    names = [r["photo"] for r in rows]
    for post in (names[:6], names[6:12], names[12:]):
        assert post != sorted(post)


def test_the_order_can_be_seen_before_any_caption_is_written(year, capsys):
    def blank(d):
        for s in d["posts"][0]["slides"]:
            s["alt"] = ""
            s.pop("show", None)
    year(blank)
    assert main(["order", "--year", "2031"]) == 0
    page = (year.home / "2031" / "order.html").read_text()
    assert "<b>2</b> 12 performances" in page and "<b>3</b> Show 1 (Harbor Hall)-1" in page and "<b>15</b>" in page


@pytest.mark.parametrize("size", [(1600, 900), (400, 300)])
def test_a_photo_that_is_not_three_by_two_is_named(year, size):
    Image.new("RGB", size).save(year.photos / "Show 1 (Harbor Hall)-1.jpg")
    found = problems(year, lambda d: None)
    assert any("slide 2" in p and "3:2" in p for p in found) and any("slide 3" in p and "3:2" in p for p in found)


def test_a_show_with_no_venue_in_postroll_does_not_end_in_at(drafted):
    rows = drafted({"Harbor Jazz (Pier 9)-1.jpg": "2031-04-20"}, [event("Harbor Jazz", venue="")])
    assert rows[0]["show"] == "Harbor Jazz"


def test_two_shows_with_the_same_name_and_no_matching_day_are_left_for_dan(drafted):
    rows = drafted({"Spring Concert (Pier 9)-1.jpg": "2031-05-12"},
                   [event("Spring Concert", venue="Pier 1"), event("Spring Concert", venue="Pier 2")])
    assert rows[0]["show"] == ""


def test_words_around_a_handle_in_postroll_are_not_accounts():
    show = {"eventHandles": "presented by @harborchoir, pierorchestra, The Pier Band", "days": {}, "weekResult": {}}
    assert plan.event_handles(show) == ["harborchoir", "pierorchestra"]


def test_handles_typed_on_a_day_are_known():
    assert plan.event_handles({"days": {"monday": {"tagHandles": ["@Day.Guest", "unknown"]}}}) == ["day.guest"]


def test_the_draft_tags_no_ordinary_word(drafted):
    rows = drafted({"Harbor Jazz (Pier 9)-1.jpg": "2031-04-20"}, [event("Harbor Jazz", handles="presented by @harborchoir")])
    assert rows[0]["tags"] == ["harborchoir"]


def test_a_person_tagged_by_name_is_caught_by_the_do_not_show_list(drafted, tmp_path):
    name = "Harbor Jazz (Pier 9)-1.jpg"
    drafted({name: "2031-04-20"}, [event("Harbor Jazz", photo=f"file:///x/{name}", tags=["Quiet Person", "@harborchoir"])])
    (tmp_path / "data" / "year-end" / "do-not-show.json").write_text(json.dumps(["Quiet Person"]))
    (tmp_path / "data" / "accounts.json").write_text(json.dumps({"records": []}))
    assert any("Quiet Person is on the do-not-show list" in p for p in captions.problems(plan.load(2031)))


@pytest.mark.parametrize("listed, written", [("Beyonce", "Beyonc\u00e9"), ("Beyonc\u00e9", "BEYONCE"), ("Beyonc\u00e9", "Beyonce\u0301"), ("Soren Lukasz", "S\u00f8ren \u0141ukasz"), ("\u00c6gir", "Aegir"), ("\u5f35\u4e09", "\u5f35\u4e09")])
def test_the_do_not_show_list_ignores_accents_and_case(year, listed, written):
    (year.home / "do-not-show.json").write_text(json.dumps([listed]))
    found = problems(year, lambda d: d["posts"][0]["slides"][2].update(show=f"An evening with {written}"))
    assert any("do-not-show" in p for p in found)


@pytest.mark.parametrize("edit", [
    lambda d: d["posts"][0]["slides"][0].update(number="40,000", label="photos taken"),
    lambda d: d["posts"][0].update(location="Quiet Quartet Hall"),
])
def test_everything_that_is_published_is_checked(year, edit):
    assert problems(year, edit)


@pytest.mark.parametrize("key", ["location", "music"])
def test_the_reels_location_and_music_are_checked(with_reel, key):
    found = problems(with_reel, lambda d: d["reel"].update({key: "Quiet Quartet"}))
    assert any("The reel: Quiet Quartet" in p for p in found)


def test_a_dash_in_a_photos_file_name_is_fine(year):
    (year.photos / "Show 2 (Harbor Hall)-2.jpg").rename(year.photos / "Show 2 \u2013 Harbor-2.jpg")
    assert problems(year, lambda d: d["posts"][0]["slides"][2].update(photo="Show 2 \u2013 Harbor-2.jpg")) == []


def test_a_collaborator_matches_its_tag_whatever_the_case(year):
    assert problems(year, lambda d: d["posts"][0].update(collaborators=["@HarborChoir"])) == []


def test_two_photos_with_one_name_in_different_folders_are_two_photos(year):
    (year.photos / "dance").mkdir()
    (year.photos / "Show 2 (Harbor Hall)-2.jpg").rename(year.photos / "dance" / "Show 1 (Harbor Hall)-1.jpg")
    assert problems(year, lambda d: d["posts"][0]["slides"][2].update(photo="dance/Show 1 (Harbor Hall)-1.jpg")) == []


def test_a_number_written_without_quotes_still_loads(year):
    assert year(lambda d: d["posts"][0]["slides"][0].update(number=40)).posts[0].slides[1].big == "40"


def test_two_word_slides_that_read_the_same_are_refused(year, capsys):
    year(lambda d: d["posts"][0]["slides"].insert(3, dict(d["posts"][0]["slides"][0])))
    assert main(["crops", "--year", "2031"]) == 1
    assert "12 performances" in capsys.readouterr().err


def test_a_label_that_changes_only_its_case_keeps_its_slide(year):
    main(["finish", "--year", "2031"])
    year(lambda d: d["posts"][0]["slides"][0].update(label="Performances"))
    saved = year.home / "2031" / "crops.json"
    saved.write_text(saved.read_text().replace("12 performances", "12 Performances"))
    assert main(["finish", "--year", "2031"]) == 0
    names = sorted(p.name for p in (year.out / "Post 1").iterdir())
    assert len(names) == 15 and names[1] == "02 12 Performances.jpg"


def test_a_copy_cut_short_does_not_block_the_next_run(year):
    main(["finish", "--year", "2031"])
    left = year.out / "Post 1" / ".01 2031 cover.jpg.part"
    left.write_bytes(b"half")
    assert main(["finish", "--year", "2031"]) == 0
    assert not left.exists()


def test_the_slides_can_be_seen_before_their_alt_text_is_written(year, capsys):
    year(lambda d: [s.update(alt="") for s in d["posts"][0]["slides"]])
    assert main(["preview", "--year", "2031"]) == 0
    assert "no alt text yet" in (year.home / "2031" / "review.html").read_text().lower()
    assert main(["finish", "--year", "2031"]) == 1


def test_a_photo_name_with_a_hash_or_percent_still_shows_in_the_preview(year):
    (year.photos / "Show 2 (Harbor Hall)-2.jpg").rename(year.photos / "50% #2 Show-2.jpg")
    year(lambda d: d["posts"][0]["slides"][2].update(photo="50% #2 Show-2.jpg"))
    main(["preview", "--year", "2031"])
    assert "50%25%20%232%20Show-2.jpg" in (year.home / "2031" / "review.html").read_text()


def test_the_crop_page_shows_the_photo_turned_and_colored_as_it_is_drawn(tmp_path):
    import base64
    import io
    src = tmp_path / "a.jpg"
    exif = Image.Exif()
    exif[0x0112] = 3
    im = Image.new("RGB", (300, 200), "black")
    im.paste("white", (0, 0, 300, 100))
    im.save(src, exif=exif, icc_profile=b"wide")
    shown = Image.open(io.BytesIO(base64.b64decode(crops._data_uri(src).split(",")[1])))
    assert shown.getpixel((750, 50))[0] < 20 and shown.info["icc_profile"] == b"wide"


def test_a_second_show_of_the_same_name_with_no_favorite_is_still_named(drafted, capsys):
    taken = plan.event_day(event("Student Recitals"))
    other = event("Student Recitals")
    other["date"] += 86400 * 40
    drafted({"Student Recitals (Harbor Hall)-1.jpg": taken}, [event("Student Recitals"), other])
    assert "No favorite from this show: Student Recitals" in capsys.readouterr().out


def test_collaborators_are_ranked_as_postroll_ranks_them(year):
    stats = {"followers": 1000, "outcome": "measured", "likesSource": "measured"}
    records = [{"handle": "shut", "stats": {**stats, "likes": 900, "isPrivate": True}},
               {"handle": "hides", "stats": {**stats, "comments": 1, "likesSource": "hidden"}},
               {"handle": "refused", "stats": {"followers": 500, "outcome": "not_professional"}},
               {"handle": "unclear", "stats": {"followers": 9000, "outcome": "could_not_classify"}}]
    (year.home.parent / "accounts.json").write_text(json.dumps({"records": records}))
    year(lambda d: d["posts"][0]["slides"][1].update(tags=[r["handle"] for r in records]))
    ranked = {c.handle: c for c in captions.collaborators(plan.load(2031).posts[0])}
    names = [h for h in ranked if h != "harborchoir"]
    assert names == ["hides", "refused", "shut", "unclear"]
    assert ranked["hides"].estimated and ranked["refused"].estimated and not ranked["shut"].estimated
    assert ranked["unclear"].interactions is None


@pytest.mark.parametrize("favorite, held", [
    ("25 Years Gala-3.jpg", "25 Years Gala-3.jpg"),
    ("Harbor Jazz-1.jpg", "04 Harbor Jazz-1.jpg"),
    ("07 Harbor Jazz-1.jpg", "Harbor Jazz-1.jpg"),
])
def test_a_number_at_the_start_of_a_photo_name_does_not_hide_its_tags(tmp_path, favorite, held):
    show = event("Gala", photo=f"file:///x/{held}", tags=["Quiet Person"])
    assert plan.tagged_on(tmp_path / favorite, show) == ["Quiet Person"]


def test_a_photo_on_two_days_keeps_the_tags_of_both(tmp_path):
    show = {"days": {"monday": {"photoTags": {"file:///x/a-1.jpg": []}},
                     "tuesday": {"photoTags": {"file:///x/a-1.jpg": ["@harborchoir"]}},
                     "friday": {"photoTags": {"file:///x/a-1.jpg": ["@harborchoir", "Quiet Person"]}}}}
    assert plan.tagged_on(tmp_path / "a-1.jpg", show) == ["@harborchoir", "Quiet Person"]


def test_a_number_sign_in_a_shows_name_counts_as_a_hashtag(year):
    tags = [f"#t{n}" for n in range(5)]
    found = problems(year, lambda d: (d["posts"][0].update(hashtags=tags),
                                      d["posts"][0]["slides"][2].update(show="Symphony #5")))
    assert any("6 hashtags" in p for p in found)


@pytest.mark.parametrize("key", ["@NeverSeen", "https://www.instagram.com/neverseen/"])
def test_a_handle_source_counts_however_the_handle_is_written(year, key):
    assert problems(year, lambda d: (d["posts"][0]["slides"][2].update(tags=["neverseen"]),
                                     d.update(handleSources={key: "their website"}))) == []


def test_the_review_page_shows_where_each_post_is_placed(with_reel):
    with_reel(lambda d: (d["posts"][0].update(location="Harbor Hall, Pier 9"), d["reel"].update(location="Pier 12")))
    main(["reel", "--year", "2031"])
    assert main(["preview", "--year", "2031"]) == 0
    page = (with_reel.home / "2031" / "review.html").read_text()
    assert "Location: Harbor Hall, Pier 9" in page and "Location: Pier 12" in page


def test_an_account_that_keeps_declining_ranks_below_one_that_does_not(year):
    base = {"followers": 1000, "outcome": "measured", "likesSource": "measured"}
    records = [{"handle": "declines", "stats": {**base, "likes": 900, "declinedInvites": 2, "acceptedInvites": 1}},
               {"handle": "willing", "stats": {**base, "likes": 100, "declinedInvites": 1, "acceptedInvites": 1}}]
    (year.home.parent / "accounts.json").write_text(json.dumps({"records": records}))
    year(lambda d: d["posts"][0]["slides"][1].update(tags=["declines", "willing"]))
    ranked = [c.handle for c in captions.collaborators(plan.load(2031).posts[0]) if c.interactions is not None]
    assert ranked == ["willing", "declines"]


BROWSER = Path(__file__).parent / "fixtures" / "crop_page_browser.mjs"
FIRST = "12 performances"


@pytest.fixture
def crop_page(year):
    main(["crops", "--year", "2031"])
    page = year.home / "2031" / "crops.html"

    def use(*steps, **browser):
        ran = subprocess.run(["node", str(BROWSER), str(page), json.dumps({"steps": steps, **browser})],
                             capture_output=True, text=True, timeout=30)
        assert ran.returncode == 0, ran.stderr[-2000:]
        return json.loads(ran.stdout)
    return use


def test_dragging_a_photo_moves_it_with_the_pointer(crop_page):
    crop = crop_page(["drag", 0, 60, -40])["kept"][FIRST]
    assert crop["x"] == pytest.approx(0.1 - 0.1 / 1.5) and crop["y"] == pytest.approx(0.1 + 0.1 / 1.5)


def test_a_photo_cannot_be_dragged_past_its_edge(crop_page):
    crop = crop_page(["drag", 0, -9000, -9000])["kept"][FIRST]
    assert crop["x"] == crop["y"] == pytest.approx(1 - 1 / 1.5)
    crop = crop_page(["drag", 0, 9000, 9000])["kept"][FIRST]
    assert crop["x"] == crop["y"] == 0


def test_only_the_main_button_drags(crop_page):
    still = crop_page()["photos"][0]
    assert crop_page(["rightDrag", 0, 60, 60])["photos"][0] == still
    assert crop_page(["drag", 0, 60, 60])["photos"][0] != still


def test_the_arrow_keys_move_a_photo_and_other_keys_do_not(crop_page):
    crop = crop_page(["key", 0, "ArrowLeft"], ["key", 0, "ArrowDown"])["kept"][FIRST]
    assert crop["x"] == pytest.approx(0.1 + 0.01 / 1.5) and crop["y"] == pytest.approx(0.1 - 0.01 / 1.5)
    assert crop_page(["key", 0, "Enter"])["kept"] is None


def test_zooming_keeps_the_middle_of_the_photo_in_the_middle(crop_page):
    crop = crop_page(["slide", 0, "scale", 2])["kept"][FIRST]
    assert crop["scale"] == 2
    assert crop["x"] + 0.5 / 2 == pytest.approx(0.1 + 0.5 / 1.5)


def test_the_brightness_slider_dims_only_its_own_photo(crop_page):
    seen = crop_page(["slide", 0, "dim", 0.7])
    assert seen["photos"][0]["filter"] == "brightness(0.7)" and seen["photos"][1]["filter"] == "brightness(0.4)"


def test_start_over_can_be_undone_until_the_photo_is_moved_again(crop_page):
    moved = ["slide", 0, "dim", 0.7]
    seen = crop_page(moved, ["reset", 0])
    assert seen["kept"][FIRST]["dim"] == 0.4 and seen["resets"][0] == "Undo"
    seen = crop_page(moved, ["reset", 0], ["reset", 0])
    assert seen["kept"][FIRST]["dim"] == 0.7 and seen["resets"][0] == "Start over"
    assert crop_page(moved, ["reset", 0], ["key", 0, "ArrowLeft"])["resets"][0] == "Start over"


def test_unsaved_changes_come_back_when_the_page_is_opened_again(crop_page):
    first = crop_page(["slide", 0, "dim", 0.7])
    kept = first["kept"]
    assert kept[FIRST]["dim"] == 0.7
    assert crop_page(stored=first["storage"])["photos"][0]["filter"] == "brightness(0.7)"


@pytest.mark.parametrize("stored", ["not json", "null", None])
def test_damaged_or_missing_changes_leave_the_starting_crop(crop_page, stored):
    assert crop_page(stored={"year-end-crops-2031": stored})["photos"][0]["filter"] == "brightness(0.4)"


def test_a_browser_that_keeps_nothing_says_so_and_can_still_save(crop_page):
    assert "isn't keeping your changes" in crop_page(["key", 0, "ArrowLeft"], storage="off")["said"]
    seen = crop_page(["slide", 0, "dim", 0.7], ["save"], storage="off")
    assert json.loads(seen["downloads"][0]["text"])[FIRST]["dim"] == 0.7


def test_what_the_page_saves_is_what_the_crops_command_takes(crop_page, year, tmp_path):
    seen = crop_page(["drag", 0, 60, -40], ["slide", 1, "scale", 3], ["save"])
    assert seen["headings"] == ["Post 1"] and "Saving to Downloads" in seen["said"]
    assert [d["name"] for d in seen["downloads"]] == ["year-end-crops.json"]
    saved = tmp_path / "year-end-crops.json"
    saved.write_text(seen["downloads"][0]["text"])
    assert main(["crops", "--year", "2031", "--use", str(saved)]) == 0
    assert json.loads((year.home / "2031" / "crops.json").read_text()) == seen["kept"]


@pytest.mark.parametrize("held", [
    event("Show 2", org="The Quiet Quartet"),
    event("Show 2", handles="@quietquartet"),
    event("Show 2 Reprise", photo="file:///x/Show 2 (Harbor Hall)-2.jpg", tags=["Quiet Quartet"]),
    event("Another Night", photo="file:///x/Show 2 (Harbor Hall)-2.jpg", tags=["Quiet Quartet"]),
])
def test_postroll_is_asked_about_every_photo_whenever_the_plan_is_checked(year, held):
    (year.home.parent / "events.json").write_text(json.dumps([event("Show 1", handles="@harborchoir"), held]))
    said = [p for p in problems(year, lambda d: None) if "do-not-show" in p]
    assert said == [f"Post 1 slide 4: Show 2 (Harbor Hall)-2.jpg may be from {held['name']}, and Quiet Quartet is on the do-not-show list"]


def test_a_number_drawn_over_a_photo_no_slide_shows_is_asked_about_too(year):
    held = event("Show 2", photo="file:///x/Show 2 (Harbor Hall)-2.jpg", tags=["Quiet Quartet"])
    (year.home.parent / "events.json").write_text(json.dumps([event("Show 1", handles="@harborchoir"), held]))

    def edit(d):
        rows = d["posts"][0]["slides"]
        rows[0]["photo"] = rows.pop(2)["photo"]
    assert any("do-not-show" in p for p in problems(year, edit))


def test_a_photo_that_could_be_from_either_of_two_shows_is_held_to_both(year):
    shows = [event("Show 1", handles="@harborchoir"), event("Show 2", org="Pier Band"), event("Show 2", org="Quiet Quartet")]
    (year.home.parent / "events.json").write_text(json.dumps(shows))
    assert any("do-not-show" in p for p in problems(year, lambda d: None))


def test_a_show_whose_name_starts_with_a_number_is_matched_by_name(drafted):
    rows = drafted({"25 Years Gala (Pier 9)-1.jpg": "2031-05-12"}, [event("25 Years Gala")])
    assert rows[0]["show"] == "25 Years Gala at Harbor Hall"


def test_a_year_in_the_hashtags_is_counted(year):
    tags = [*(f"#t{n}" for n in range(5)), "#2031"]
    assert any("6 hashtags" in p for p in problems(year, lambda d: d["posts"][0].update(hashtags=tags)))


@pytest.mark.parametrize("name, same_day, caught", [
    ("Harbor Jazz", True, False),
    ("Harbor Jazz", False, True),
    ("Harbor Jazz Late Set", False, True),
    ("Something Else Entirely", True, True),
    ("Something Else Entirely", False, False),
])
def test_only_an_exact_name_on_its_own_day_clears_a_photo_of_other_shows(year, name, same_day, caught):
    ours, theirs = event("Harbor Jazz", org="Pier Band"), event(name, org="Quiet Quartet")
    if name == "Harbor Jazz":
        theirs["date"] += 86400 * 40
        taken = plan.event_day(ours) if same_day else "2031-11-02"
    else:
        ours["date"] += 86400 * 40
        taken = plan.event_day(theirs) if same_day else "2031-11-02"
    save_taken(year.photos / "Harbor Jazz (Pier 9)-9.jpg", taken)
    (year.home.parent / "events.json").write_text(json.dumps([event("Show 1", handles="@harborchoir"), ours, theirs]))
    found = problems(year, lambda d: d["posts"][0]["slides"][2].update(photo="Harbor Jazz (Pier 9)-9.jpg"))
    assert any("do-not-show" in p for p in found) is caught


def test_a_dated_photo_with_its_own_show_is_not_held_to_another_that_day(year):
    ours, theirs = event("Harbor Jazz", org="Pier Band"), event("Something Else Entirely", org="Quiet Quartet")
    save_taken(year.photos / "Harbor Jazz (Pier 9)-9.jpg", plan.event_day(ours))
    (year.home.parent / "events.json").write_text(json.dumps([event("Show 1", handles="@harborchoir"), ours, theirs]))
    assert problems(year, lambda d: d["posts"][0]["slides"][2].update(photo="Harbor Jazz (Pier 9)-9.jpg")) == []


def test_the_check_names_every_photo_postroll_knows_nothing_about(year, capsys):
    save_taken(year.photos / "Show 1 (Harbor Hall)-1.jpg", plan.event_day(event("Show 1")))
    year(lambda d: None)
    assert main(["check", "--year", "2031"]) == 0
    said = capsys.readouterr().out
    assert "Show 2 (Harbor Hall)-2.jpg" in said and "do-not-show list" in said
    assert "Show 1 (Harbor Hall)-1.jpg" not in said


def test_a_photo_whose_name_matches_no_show_is_named_even_when_another_show_was_that_day(year, capsys):
    other = event("Something Else Entirely", org="Pier Band")
    save_taken(year.photos / "Harbor Jazz (Pier 9)-9.jpg", plan.event_day(other))
    (year.home.parent / "events.json").write_text(json.dumps([event("Show 1", handles="@harborchoir"), other]))
    year(lambda d: d["posts"][0]["slides"][2].update(photo="Harbor Jazz (Pier 9)-9.jpg"))
    assert main(["check", "--year", "2031"]) == 0
    assert "Harbor Jazz (Pier 9)-9.jpg" in capsys.readouterr().out


def test_a_photo_postroll_has_tags_for_is_not_called_unknown(year):
    held = event("Another Night", photo="file:///x/Show 2 (Harbor Hall)-2.jpg", tags=["@harborchoir"])
    (year.home.parent / "events.json").write_text(json.dumps([event("Show 1", handles="@harborchoir"), held]))
    unknown = captions.unknown_photos(year(lambda d: None))
    assert "Show 2 (Harbor Hall)-2.jpg" not in unknown and "Show 3 (Harbor Hall)-3.jpg" in unknown


@pytest.mark.parametrize("name, same_day, known", [
    ("Harbor Jazz", True, True),
    ("Harbor Jazz Late Set", True, True),
    ("Harbor Jazz", False, False),
    ("Harbor", False, False),
    ("Something Else Entirely", True, False),
])
def test_a_photo_is_known_only_when_its_name_and_day_agree_with_a_show(tmp_path, name, same_day, known):
    show = event(name)
    photo = tmp_path / "Harbor Jazz (Pier 9)-9.jpg"
    save_taken(photo, plan.event_day(show) if same_day else "2031-11-02")
    assert plan.is_known(photo, [show]) is known
