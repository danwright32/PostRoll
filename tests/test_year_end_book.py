from __future__ import annotations

import hashlib
import json
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

import pypdfium2
import pytest
from PIL import Image, ImageCms
from pypdf import PdfReader

from postroll.year_end import book, plan
from postroll.year_end.__main__ import main

PROFILE = Path("/System/Library/ColorSync/Profiles/Generic CMYK Profile.icc")
SRGB = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
ON_A_MAC = sys.platform == "darwin"
SIZE = (2520, 1680)
APRIL = date(2031, 4, 1)


def shot(path, day, *, size=SIZE, profile=SRGB, shade=90, hour=20):
    exif = Image.Exif()
    exif.get_ifd(plan.EXIF_DETAILS)[plan.DATE_TAKEN] = f"{day:%Y:%m:%d} {hour}:00:00"
    Image.new("RGB", size, (shade, 90, 120)).save(path, exif=exif, icc_profile=profile, quality=40)


@pytest.fixture(scope="module")
def exposures(tmp_path_factory):
    photos = tmp_path_factory.mktemp("exposures")
    for n in range(19):
        shot(photos / f"Show {n:02d} (Harbor Hall-Main Stage)-{n}.jpg", APRIL + timedelta(days=n), shade=10 * n)
    return photos


@pytest.fixture
def shelf(tmp_path, monkeypatch, exposures):
    return shelve(tmp_path, monkeypatch, exposures)


def shelve(tmp_path, monkeypatch, exposures):
    monkeypatch.setenv("POSTROLL_DATA_DIR", str(tmp_path / "data"))
    stand_in = tmp_path / "stand-in.icc"
    stand_in.touch()
    monkeypatch.setattr(book, "PRESS", PROFILE if ON_A_MAC else stand_in)
    photos = tmp_path / "hi-res"
    shutil.copytree(exposures, photos)
    home = tmp_path / "data" / "year-end" / "2031"
    home.mkdir(parents=True)
    (tmp_path / "data" / "events.json").write_text("[]")
    book.draft(2031, photos, tmp_path / "year end")
    path = home / "book.json"

    def change(edit=None):
        raw = json.loads(path.read_text())
        if edit:
            edit(raw)
        path.write_text(json.dumps(raw))
        return book.load(2031)

    def measured(raw):
        raw["blurb"] = {"pages": 20, "checked": "2031-12-20", "page": [9.625, 8.25], "bleed": 0.125,
                        "cover": [20.5, 9.0], "coverBleed": 0.306, "spine": 0.4}

    change(measured)
    change.photos, change.out, change.home, change.path = photos, tmp_path / "year end", home, path
    return change


def only(found, words):
    assert len(found) == 1 and words in found[0], found


@pytest.mark.parametrize("stem, title, venue", [
    ("A Legacy of Song (Carnegie Hall-Stern Auditorium)-31", "A Legacy of Song", "Carnegie Hall, Stern Auditorium"),
    ("Stabat Mater (Carnegie Hall--Stern Auditorium)-84", "Stabat Mater", "Carnegie Hall, Stern Auditorium"),
    ("Works (Carnegie Hall, Weill Recital Hall) @dwphotonyc-73", "Works", "Carnegie Hall, Weill Recital Hall"),
    ("24 Preludes (Harbor Hall)-8", "24 Preludes", "Harbor Hall"),
    ("BLUDLINE- A Hip-Hop Odyssey (Greenwich House) @dwphotony-41", "BLUDLINE: A Hip-Hop Odyssey", "Greenwich House"),
    ("Home'r Bust! (St. John's by-the-Sea)-9", "Home\u2019r Bust!", "St. John\u2019s by-the-Sea"),
    ("Vocal Colors (Geffen Hall) @dwphotony", "Vocal Colors", "Geffen Hall"),
    ("Backyard concert-12", "Backyard concert", ""),
])
def test_a_caption_is_read_from_the_file_name(stem, title, venue):
    assert book.caption_from(stem) == (title, venue)


def test_the_draft_holds_every_photo_once_in_the_order_they_were_taken(shelf):
    pages = json.loads(shelf.path.read_text())["pages"]
    assert [p["photo"] for p in pages] == sorted(p.name for p in shelf.photos.iterdir())
    assert pages[3] == {"photo": "Show 03 (Harbor Hall-Main Stage)-3.jpg", "title": "Show 03",
                        "venue": "Harbor Hall, Main Stage", "date": "2031-04-04"}


def test_two_shows_on_one_day_are_drafted_in_the_order_they_were_taken(shelf):
    shot(shelf.photos / "An Evening (Hall)-1.jpg", APRIL, hour=22)
    shot(shelf.photos / "Zoo Matinee (Hall)-1.jpg", APRIL, hour=14)
    shelf.path.unlink()
    book.draft(2031, shelf.photos, shelf.out)
    titles = [p["title"] for p in json.loads(shelf.path.read_text())["pages"]]
    assert titles[:4] == ["Zoo Matinee", "Show 00", "An Evening", "Show 01"]


def test_the_draft_uses_the_name_postroll_has_for_the_show(shelf):
    noon = (date(2031, 4, 3) - date(2001, 1, 1)).days * 86400 + 61200
    (shelf.home.parent.parent / "events.json").write_text(json.dumps(
        [{"name": "Show: 02", "venue": "Harbor Hall", "date": noon}, {"name": "Unseen", "venue": "", "date": noon + 864000}]))
    shelf.path.unlink()
    _, unread, unused = book.draft(2031, shelf.photos, shelf.out)
    page = json.loads(shelf.path.read_text())["pages"][2]
    assert (page["title"], page["venue"], unread, unused) == ("Show: 02", "Harbor Hall, Main Stage", [], ["Unseen"])


def test_a_second_draft_leaves_the_first_alone(shelf):
    before = shelf.path.read_bytes()
    with pytest.raises(plan.PlanError, match="left alone"):
        book.draft(2031, shelf.photos, shelf.out)
    assert shelf.path.read_bytes() == before


def test_a_sound_book_breaks_no_rule(shelf):
    assert book.problems(shelf()) == []


def test_a_photo_left_out_of_the_book_is_named(shelf):
    shot(shelf.photos / "Late Show (Hall)-1.jpg", APRIL)
    only(book.problems(shelf()), "Late Show (Hall)-1.jpg is in the folder and not in the book")


def test_a_photo_twice_in_the_book_is_named(shelf):
    found = book.problems(shelf(lambda raw: raw["pages"][1].update(photo=raw["pages"][0]["photo"], date=raw["pages"][0]["date"])))
    assert any("is in the book 2 times" in f for f in found)


def test_a_photo_that_is_gone_is_named(shelf):
    (shelf.photos / "Show 04 (Harbor Hall-Main Stage)-4.jpg").unlink()
    only(book.problems(shelf()), "is not in the folder")


@pytest.mark.parametrize("part", ["title", "venue"])
def test_a_blank_part_of_a_caption_is_named(shelf, part):
    only(book.problems(shelf(lambda raw: raw["pages"][5].update({part: " "}))), f"Page 6 has no {part}")


def test_a_date_the_camera_disagrees_with_needs_a_reason(shelf):
    only(book.problems(shelf(lambda raw: raw["pages"][5].update(date="2031-04-07"))), "the camera says 2031-04-06")
    assert book.problems(shelf(lambda raw: raw["pages"][5].update(cameraWrong="Dan said the clock was off"))) == []


@pytest.mark.parametrize("day", ["2030-04-06", "April 6", ""])
def test_a_date_outside_the_year_is_named_even_with_a_reason(shelf, day):
    only(book.problems(shelf(lambda raw: raw["pages"][5].update(date=day, cameraWrong="x"))), "is not a day in 2031")


@pytest.mark.parametrize("wrong, words", [
    ({"size": (2400, 1600)}, "prints at 291 dots an inch"),
    ({"size": (2600, 2600)}, "is not a landscape photo"),
    ({"profile": None}, "is not sRGB"),
])
def test_a_photo_that_would_print_badly_is_named(shelf, wrong, words):
    shot(shelf.photos / "Show 04 (Harbor Hall-Main Stage)-4.jpg", APRIL + timedelta(days=4), **wrong)
    only(book.problems(shelf()), words)


def test_the_cover_has_to_be_measured_for_this_many_pages(shelf):
    only(book.problems(shelf(lambda raw: raw["blurb"].update(pages=46))), "measured for 46 pages and this book has 20")
    only(book.problems(shelf(lambda raw: raw.update(blurb=None))), "20 pages")


def test_pages_out_of_date_order_are_named(shelf):
    only(book.problems(shelf(lambda raw: raw["pages"].reverse())), "not in the order the photos were taken")


def test_measurements_from_another_year_are_named(shelf):
    only(book.problems(shelf(lambda raw: raw["blurb"].update(checked="2030-12-20"))), "Look them up again")


def test_a_page_size_the_layout_was_not_made_for_is_named(shelf):
    only(book.problems(shelf(lambda raw: raw["blurb"].update(page=[12.875, 11.0]))), "This layout is for pages of 9.625 x 8.25")


@pytest.mark.parametrize("wrong", [{"spine": 4.0}, {"cover": [9.0, 20.5]}, {"cover": [24.0, 9.0]}])
def test_a_cover_and_spine_that_cannot_both_be_right_are_named(shelf, wrong):
    only(book.problems(shelf(lambda raw: raw["blurb"].update(wrong))), "do not fit together")


@pytest.mark.parametrize("wrong", [{"spine": "0.4"}, {"cover": [20.5]}, {"bleed": 0}])
def test_a_measurement_that_is_not_a_number_is_refused(shelf, wrong):
    with pytest.raises(plan.PlanError, match="number above zero"):
        shelf(lambda raw: raw["blurb"].update(wrong))


def test_a_book_shorter_than_blurb_prints_is_named(shelf):
    def shorten(raw):
        gone = raw["pages"].pop()
        (shelf.photos / gone["photo"]).unlink()
        gone = raw["pages"].pop()
        (shelf.photos / gone["photo"]).unlink()
        raw["blurb"]["pages"] = 18
    only(book.problems(shelf(shorten)), "20 to 240 pages")


def test_a_caption_wider_than_the_photo_is_named(shelf):
    only(book.problems(shelf(lambda raw: raw["pages"][5].update(title="A Very Long Concert Name " * 8))), "wider than the photo")


def test_a_letter_the_book_font_lacks_is_named(shelf):
    only(book.problems(shelf(lambda raw: raw["pages"][5].update(title="\u97f3\u6a02 Gala"))), "\u97f3")


def test_a_show_from_the_posts_has_to_be_in_the_book_or_left_out_by_name(shelf):
    posts = {"posts": [{"slides": [{"photo": "Show 02 (Harbor Hall)-77.jpg", "show": "x"},
                                   {"photo": "Lost Gala (Harbor Hall)-7.jpg", "show": "x"},
                                   {"thanks": "Thank you", "photo": "Other (Hall)-1.jpg"}]}]}
    (shelf.home / "plan.json").write_text(json.dumps(posts))
    only(book.problems(shelf()), "Lost Gala is in the year end posts")
    assert book.problems(shelf(lambda raw: raw.update(leftOut=["Lost Gala"]))) == []


def test_each_concert_in_the_posts_needs_one_photo_however_many_were_posted(shelf):
    def posted(second_day):
        rows = [{"photo": f"Show 02 (Harbor Hall)-{n}.jpg", "show": "x", "date": day}
                for n, day in enumerate(("2031-04-03", second_day))]
        (shelf.home / "plan.json").write_text(json.dumps({"posts": [{"slides": rows}]}))
        return book.problems(shelf())
    assert posted("2031-04-03") == []
    assert posted("") == []
    only(posted("2031-06-03"), "Show 02 is in the year end posts from 2 days")


def test_a_missing_print_profile_is_named(shelf, monkeypatch, tmp_path):
    monkeypatch.setattr(book, "PRESS", tmp_path / "none.icc")
    only(book.problems(shelf()), "print color profile")


def test_a_broken_book_writes_nothing(shelf):
    with pytest.raises(plan.PlanError, match="has no title"):
        book.build(shelf(lambda raw: raw["pages"][5].update(title="")))
    assert not shelf.out.exists()


@pytest.fixture(scope="module")
def built(tmp_path_factory, exposures):
    with pytest.MonkeyPatch.context() as patch:
        return small(shelve(tmp_path_factory.mktemp("built"), patch, exposures), patch)


def few(raw):
    raw["pages"] = raw["pages"][:3]
    raw["blurb"]["pages"] = 4


def small(shelf, patch, edit=None):
    if not ON_A_MAC:
        pytest.skip("printing inks need the color profile macOS carries")
    patch.setattr(book, "SHORTEST", 4)
    for photo in sorted(shelf.photos.iterdir())[3:]:
        photo.unlink()
    return book.build(shelf(edit or few))


@pytest.fixture
def made(shelf, monkeypatch):
    return small(shelf, monkeypatch), shelf


def test_the_print_files_are_what_blurb_asks_for(built):
    files = built
    pages, cover = PdfReader(files.pages), PdfReader(files.cover)
    assert len(pages.pages) == 4 and len(cover.pages) == 1
    assert {tuple(round(float(v) / 72, 3) for v in p.mediabox[2:]) for p in pages.pages} == {(9.625, 8.25)}
    assert tuple(round(float(v) / 72, 3) for v in cover.pages[0].mediabox[2:]) == (20.5, 9.0)
    assert [round(float(p.trimbox[0]) / 72, 3) for p in pages.pages[:2]] == [0, 0.125]
    for path, reader in ((files.pages, pages), (files.cover, cover)):
        assert path.read_bytes()[:8] == b"%PDF-1.3"
        assert reader.metadata["/GTS_PDFXVersion"] == "PDF/X-3:2002"
        assert book.faults(path) == []


def test_every_photo_is_printed_once_with_its_caption_and_the_odd_page_is_blank(built):
    files = built
    pages = PdfReader(files.pages).pages
    assert [len(p.images) for p in pages] == [1] * 3 + [0]
    assert pages[0].extract_text().split("\n") == ["Show 00", "Harbor Hall, Main Stage, April 1, 2031"]
    assert not pages[3].extract_text().strip()


def test_the_cover_carries_the_name_and_the_year(built):
    files = built
    words = PdfReader(files.cover).pages[0].extract_text()
    assert "2031" in words and "PHOTOGRAPHY" in words


def test_the_cover_logo_has_no_web_address_under_the_name():
    alpha = Image.open(book.LOGO).convert("RGBA").getchannel("A")
    alpha = alpha.crop(alpha.getbbox())
    assert alpha.crop((alpha.width // 3, round(alpha.height * 0.8), alpha.width, alpha.height)).getbbox() is None


def test_the_proof_names_the_print_files_it_was_made_from(built):
    files = built
    proof = PdfReader(files.proof)
    assert len(proof.pages) == 1 + 3
    assert proof.metadata["/Subject"] == " ".join(hashlib.sha256(p.read_bytes()).hexdigest() for p in (files.cover, files.pages))


def test_the_proof_opens_with_the_whole_cover_spine_included(built):
    first = pypdfium2.PdfDocument(built.proof)[0].render(scale=1).to_pil().convert("L")
    middle = first.width // 2
    spine = first.crop((middle - 12, first.height // 4, middle + 12, first.height * 3 // 4))
    back = first.crop((first.width // 8, first.height // 4, first.width // 4, first.height * 3 // 4))
    assert spine.getextrema()[0] < 40 and spine.getextrema()[1] > 150
    assert back.getextrema()[1] < 40


def test_an_edited_caption_reaches_the_next_build(made):
    _, shelf = made
    files = book.build(shelf(lambda raw: raw["pages"][0].update(title="Renamed Gala")))
    assert PdfReader(files.pages).pages[0].extract_text().startswith("Renamed Gala")


def test_a_photo_replaced_under_the_same_name_is_drawn_again(made):
    files, shelf = made
    before = PdfReader(files.pages).pages[0].images[0].data
    shot(shelf.photos / "Show 00 (Harbor Hall-Main Stage)-0.jpg", APRIL, shade=250)
    files = book.build(shelf())
    assert PdfReader(files.pages).pages[0].images[0].data != before


def test_a_print_file_changed_by_hand_is_left_alone(made):
    files, shelf = made
    files.cover.write_bytes(b"his own")
    before = files.pages.read_bytes()
    with pytest.raises(plan.PlanError, match="1 Cover.pdf"):
        book.build(shelf(lambda raw: raw["pages"][0].update(title="Renamed Gala")))
    assert files.cover.read_bytes() == b"his own" and files.pages.read_bytes() == before


def test_the_check_on_a_finished_file_sees_a_page_in_the_wrong_color(tmp_path):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(tmp_path / "bad.pdf"), pagesize=(100, 100))
    c.setFillColorRGB(1, 0, 0)
    c.setFillAlpha(0.5)
    c.drawString(10, 10, "hello")
    c.save()
    found = " ".join(book.faults(tmp_path / "bad.pdf"))
    assert "color" in found and "see through" in found and "Helvetica" in found


@pytest.mark.parametrize("title", ["Mass in G Major", "Sonata in g minor", "An RG k evening"])
def test_a_letter_in_a_title_is_not_read_as_a_color(shelf, monkeypatch, title):
    def named(raw):
        few(raw)
        raw["pages"][0].update(title=title)
    assert PdfReader(small(shelf, monkeypatch, named).pages).pages[0].extract_text().startswith(title)


def test_the_commands_draft_check_and_build(shelf, capsys):
    shelf.path.unlink()
    assert main(["book-draft", "--year", "2031", "--photos", str(shelf.photos), "--output", str(shelf.out)]) == 0
    assert "19 photos" in capsys.readouterr().out
    assert main(["book-check", "--year", "2031"]) == 1
    assert "20 pages" in capsys.readouterr().out
    assert main(["book", "--year", "2031"]) == 1
    assert not shelf.out.exists()


def test_the_check_command_lists_every_caption(shelf, capsys):
    assert main(["book-check", "--year", "2031"]) == 0
    out = capsys.readouterr().out
    assert "1. Show 00 | Harbor Hall, Main Stage | April 1, 2031" in out and "breaks no rule" in out
    assert "20 pages, the last one blank" in out and "no year end posts for 2031" in out
    (shelf.home / "plan.json").write_text(json.dumps({"posts": []}))
    main(["book-check", "--year", "2031"])
    assert "no year end posts" not in capsys.readouterr().out
