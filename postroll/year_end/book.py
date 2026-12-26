from __future__ import annotations

import io
import json
import re
import shutil
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pypdfium2
from PIL import Image, ImageCms, ImageOps
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DictionaryObject, NameObject, NumberObject, StreamObject, TextStringObject
from reportlab import rl_config
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from . import deliver, plan
from .crops import FONTS
from .plan import PlanError, folder, read_json, squash

IN = 72
PRESS = Path("/Library/Application Support/Adobe/Color/Profiles/Recommended/CoatedGRACoL2006.icc")
LOGO = FONTS.parent / "logo-white-name-only.png"
PAGE, BLEED = (9.625, 8.25), 0.125
OVERHANG = 0.6
PHOTO_WIDTH, PHOTO_TOP, EDGE = 8.25, 0.74, 0.375
SHARP, FINEST = 300, 400
SHORTEST, LONGEST = 20, 240
LINES = {"title": ("Title", 11, 25), "details": ("Body", 8.5, 39)}
INK, PAPER, COVER = (0, 0, 0, 1), (0, 0, 0, 0), (102 / 255, 77 / 255, 77 / 255, 1)
SIDEWAYS, ORIENTATION = (5, 6, 7, 8), 0x0112
PROOF_DOTS, PROOF_MARGIN = 130, 40
AT_ONCE = 4
NAMED = re.compile(r"^(.*?)\s*\(([^()]*)\)\s*(?:@\w+)?(?:-\d+)?$")
EXPORT_NUMBER = re.compile(r"\s*(?:@\w+)?(?:-\d+)?$")
ROOM = re.compile(r"\b([A-Z][\w.\u2019]*)-+(?=[A-Z])")

rl_config.useA85 = 0
pdfmetrics.registerFont(TTFont("Title", str(FONTS / "merriweather.ttf")))
pdfmetrics.registerFont(TTFont("Body", str(FONTS / "lato.ttf")))


@dataclass
class Page:
    photo: str
    title: str
    venue: str
    date: str
    camera_wrong: str = ""

    @property
    def details(self) -> str:
        return f"{self.venue}, {written(self.date)}"


@dataclass
class Blurb:
    pages: int
    checked: str
    page: tuple[float, float]
    bleed: float
    cover: tuple[float, float]
    cover_bleed: float
    spine: float


@dataclass
class Book:
    year: int
    photos: Path
    output: Path
    pages: list[Page]
    blurb: Blurb | None
    left_out: list[str]

    @property
    def length(self) -> int:
        return len(self.pages) + len(self.pages) % 2


@dataclass
class Files:
    cover: Path
    pages: Path
    proof: Path


def written(day: str) -> str:
    try:
        d = date.fromisoformat(day)
    except ValueError:
        return day
    return f"{d:%B} {d.day}, {d.year}"


def tidy(words: str) -> str:
    return re.sub(r"\s*- ", ": ", unicodedata.normalize("NFC", words).replace("'", "\u2019")).strip()


def caption_from(stem: str) -> tuple[str, str]:
    named = NAMED.match(stem)
    if not named:
        return tidy(EXPORT_NUMBER.sub("", stem)), ""
    return tidy(named[1]), ROOM.sub(r"\1, ", tidy(named[2]))


def path_of(year: int) -> Path:
    return folder(year) / "book.json"


def draft(year: int, photos: Path, output: Path) -> tuple[Path, list[str], list[str]]:
    target = path_of(year)
    if target.exists():
        raise PlanError(f"There is already a book for {year}, and it was left alone: {target}")
    shows, used, rows = plan.events(year), [], []
    for photo in sorted(plan.photos_in(photos), key=plan.moment_taken):
        title, venue = caption_from(photo.stem)
        event = plan.matching_event(photo, shows)
        if event:
            used.append(event)
            if squash(event["name"]) == squash(title):
                title = tidy(event["name"])
            venue = venue or tidy(event.get("venue") or "")
        rows.append({"photo": str(photo.relative_to(photos)), "title": title, "venue": venue, "date": plan.day_taken(photo)})
    raw = {"year": year, "photos": str(photos), "output": str(output), "blurb": None, "leftOut": [], "pages": rows}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(raw, indent=2, ensure_ascii=False) + "\n")
    return (target, [row["photo"] for row in rows if not row["venue"] or not row["date"]],
            sorted(e["name"] for e in shows if not any(e is u for u in used)))


def load(year: int) -> Book:
    raw = read_json(path_of(year), f"The book for {year}")
    try:
        return Book(raw["year"], Path(raw["photos"]), Path(raw["output"]),
                    [Page(p["photo"], p["title"].strip(), p["venue"].strip(), p["date"], p.get("cameraWrong", "").strip())
                     for p in raw["pages"]],
                    _measured(raw["blurb"]) if raw["blurb"] else None, raw["leftOut"])
    except KeyError as error:
        raise PlanError(f"The book for {year} has no {error} where one is needed") from None


def _measured(raw: dict[str, Any]) -> Blurb:
    found = Blurb(raw["pages"], raw["checked"], tuple(raw["page"]), raw["bleed"], tuple(raw["cover"]), raw["coverBleed"], raw["spine"])
    numbers = [found.pages, *found.page, found.bleed, *found.cover, found.cover_bleed, found.spine]
    if len(numbers) != 8 or not all(type(n) in (int, float) and n > 0 for n in numbers):
        raise PlanError("Every measurement under blurb has to be a number above zero, in inches")
    return found


def captions(book: Book) -> list[str]:
    return [f"{n}. {p.title} | {p.venue} | {written(p.date)}" for n, p in enumerate(book.pages, 1)]


def problems(book: Book) -> list[str]:
    here = {_same(p.relative_to(book.photos)): p for p in plan.photos_in(book.photos)}
    times = Counter(_same(p.photo) for p in book.pages)
    found = [f"{name} is in the folder and not in the book" for name in here if name not in times]
    found += [f"{name} is in the book {n} times" for name, n in times.items() if n > 1]
    for n, page in enumerate(book.pages, 1):
        photo = here.get(_same(page.photo))
        found += [f"Page {n} {fault}" for fault in _caption_faults(page, book.year)]
        if photo is None:
            found.append(f"Page {n}: {page.photo} is not in the folder {book.photos}")
        else:
            found += [f"Page {n}: {page.photo} {fault}" for fault in _photo_faults(photo, page)]
    days = [p.date for p in book.pages if _is_day(p.date, book.year)]
    if days != sorted(days):
        found.append("The pages are not in the order the photos were taken")
    return found + _missing_shows(book) + _blurb_faults(book)


def _same(name: str | Path) -> str:
    return unicodedata.normalize("NFC", str(name))


def _is_day(day: str, year: int) -> bool:
    return bool(re.fullmatch(rf"{year}-\d\d-\d\d", day)) and written(day) != day


def _caption_faults(page: Page, year: int) -> list[str]:
    found = [f"has no {part}" for part in ("title", "venue") if not getattr(page, part)]
    if not _is_day(page.date, year):
        found.append(f"has the date {page.date!r}, which is not a day in {year}")
    for part, (font, size, _) in LINES.items():
        words = getattr(page, part)
        lacking = sorted({c for c in words if ord(c) not in pdfmetrics.getFont(font).face.charToGlyph})
        if lacking:
            found.append(f"uses letters the book's font does not have: {' '.join(lacking)}")
        elif pdfmetrics.stringWidth(words, font, size) > PHOTO_WIDTH * IN:
            found.append(f"has a {part} line wider than the photo: {words}")
    return found


def _photo_faults(photo: Path, page: Page) -> list[str]:
    found, taken = [], plan.day_taken(photo)
    if taken and taken != page.date and not page.camera_wrong:
        found.append(f"is dated {page.date} and the camera says {taken}. Correct the date, "
                     "or once Dan confirms it give the reason as cameraWrong")
    with Image.open(photo) as im:
        wide, tall = im.size[::-1] if im.getexif().get(ORIENTATION) in SIDEWAYS else im.size
        profile = im.info.get("icc_profile")
    if PHOTO_TOP + PHOTO_WIDTH * tall / wide + LINES["details"][2] / IN > PAGE[1] - 2 * BLEED - EDGE:
        found.append("is not a landscape photo that leaves room for its caption")
    if (dots := round(wide / PHOTO_WIDTH)) < SHARP:
        found.append(f"prints at {dots} dots an inch, and needs {SHARP}")
    if "srgb" not in _profile_name(profile).lower():
        found.append("is not sRGB, so its colors would print wrong")
    return found


def _profile_name(profile: bytes | None) -> str:
    if not profile:
        return ""
    try:
        return ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(io.BytesIO(profile)))
    except (OSError, ImageCms.PyCMSError):
        return ""


def _show_named(photo: str) -> str:
    return caption_from(Path(photo).stem)[0]


def posts_path(book: Book) -> Path:
    return folder(book.year) / "plan.json"


def _missing_shows(book: Book) -> list[str]:
    if not posts_path(book).exists():
        return []
    concerts: dict[str, set[str]] = {}
    for post in read_json(posts_path(book), "The year end posts")["posts"]:
        for slide in post["slides"]:
            if "show" in slide:
                concerts.setdefault(_show_named(slide["photo"]), set()).update(filter(None, [slide.get("date")]))
    ours, skipped = Counter(squash(_show_named(p.photo)) for p in book.pages), {squash(name) for name in book.left_out}
    found = []
    for name, days in sorted(concerts.items()):
        have = ours[squash(name)]
        if have >= max(1, len(days)) or squash(name) in skipped:
            continue
        found.append(f"{name} is in the year end posts{f' from {len(days)} days' if len(days) > 1 else ''} and the book has "
                     f"{have or 'no'} photo{'' if have == 1 else 's'} of it. Add one, or once Dan agrees list it in leftOut")
    return found


def _blurb_faults(book: Book) -> list[str]:
    found = []
    if not SHORTEST <= book.length <= LONGEST:
        found.append(f"This book has {book.length} pages, and Blurb prints {SHORTEST} to {LONGEST} pages")
    if not PRESS.is_file():
        found.append(f"The print color profile is not on this Mac. Adobe's apps install it here: {PRESS}")
    blurb = book.blurb
    if blurb is None:
        found.append(f"Blurb's measurements are missing. Look them up for {book.length} pages")
    elif blurb.pages != book.length:
        found.append(f"The cover was measured for {blurb.pages} pages and this book has {book.length}. Look it up again")
    elif (blurb.page, blurb.bleed) != (PAGE, BLEED):
        found.append(f"This layout is for pages of {PAGE[0]} x {PAGE[1]} inches with a bleed of {BLEED}, and Blurb now asks "
                     f"for {blurb.page[0]} x {blurb.page[1]} with {blurb.bleed}")
    elif not _boards_fit(blurb):
        found.append(f"A cover {blurb.cover[0]} x {blurb.cover[1]} inches and a spine of {blurb.spine} do not fit together "
                     "around these pages. Copy them from Blurb again")
    elif not blurb.checked.startswith(f"{book.year}-") and not blurb.checked.startswith(f"{book.year + 1}-"):
        found.append(f"Blurb's measurements were looked up on {blurb.checked or 'no recorded day'}. Look them up again")
    return found


def _boards_fit(blurb: Blurb) -> bool:
    wide, high = (side - 2 * blurb.cover_bleed for side in blurb.cover)
    paper = PAGE[0] - BLEED, PAGE[1] - 2 * BLEED
    return all(0 <= board - leaf <= OVERHANG for board, leaf in zip(((wide - blurb.spine) / 2, high), paper))


def build(book: Book) -> Files:
    if found := problems(book):
        raise PlanError("\n".join(found))
    staging = folder(book.year) / "book-staging"
    if staging.exists():
        shutil.rmtree(staging)
    names = Files(Path("Print files/1 Cover.pdf"), Path("Print files/2 Pages.pdf"), Path(f"{book.year} book proof.pdf"))
    files = Files(*(staging / name for name in vars(names).values()))
    files.cover.parent.mkdir(parents=True)
    _draw_pages(book, staging)
    _print_format(staging / "raw.pdf", files.pages, str(book.year))
    _draw_cover(book, staging)
    _print_format(staging / "raw.pdf", files.cover, f"{book.year} cover")
    if wrong := [f"{p.name}: {fault}" for p in (files.cover, files.pages) for fault in faults(p)]:
        shutil.rmtree(staging)
        raise PlanError("The finished files are not ready to print, so nothing was delivered:\n" + "\n".join(wrong))
    _draw_proof(book, files)
    out = deliver.hand_over(staging, book.output, [str(n) for n in vars(names).values()], folder(book.year) / "book-finished.json")
    return Files(*(out / name for name in vars(names).values()))


def _sheet(path: Path, size: tuple[float, float]) -> canvas.Canvas:
    return canvas.Canvas(str(path), pagesize=size, pageCompression=1, initialFontName="Body", pdfVersion=(1, 3))


def _draw_pages(book: Book, staging: Path) -> None:
    wide, high, bleed = PAGE[0] * IN, PAGE[1] * IN, book.blurb.bleed * IN
    net, photo = wide - bleed, PHOTO_WIDTH * IN
    c = _sheet(staging / "raw.pdf", (wide, high))
    here = {_same(p.relative_to(book.photos)): p for p in plan.photos_in(book.photos)}
    ready = [staging / f"{n}.jpg" for n in range(len(book.pages))]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        shapes = list(pool.map(_for_press, [here[_same(p.photo)] for p in book.pages], ready))
    for n in range(book.length):
        binding = 0 if n % 2 == 0 else bleed
        c.setTrimBox((binding, bleed, binding + net, high - bleed))
        c.setBleedBox((0, 0, wide, high))
        if n < len(book.pages):
            page, shape = book.pages[n], shapes[n]
            left, foot = binding + (net - photo) / 2, high - bleed - PHOTO_TOP * IN - photo * shape
            c.drawImage(str(ready[n]), left, foot, photo, photo * shape)
            for part, (font, size, drop) in LINES.items():
                _words(c, left, foot - drop, getattr(page, part), font, size, INK)
        c.showPage()
    c.save()
    for photo_file in ready:
        photo_file.unlink()


def _for_press(photo: Path, target: Path) -> float:
    im = ImageOps.exif_transpose(Image.open(photo)).convert("RGB")
    wide = min(im.width, round(PHOTO_WIDTH * FINEST))
    im = im.resize((wide, round(wide * im.height / im.width)), Image.LANCZOS)
    ink = ImageCms.profileToProfile(im, ImageCms.createProfile("sRGB"), str(PRESS),
                                    renderingIntent=ImageCms.Intent.PERCEPTUAL, outputMode="CMYK")
    ink.save(target, quality=95, subsampling=0)
    return im.height / im.width


def _words(c: canvas.Canvas, x: float, y: float, words: str, font: str, size: float,
           color: tuple[float, ...], spacing: float = 0) -> None:
    c.setFillColorCMYK(*color)
    line = c.beginText(x, y)
    line.setFont(font, size)
    line.setCharSpace(spacing)
    line.textOut(words)
    c.drawText(line)


def _width(words: str, size: float, spacing: float) -> float:
    return pdfmetrics.stringWidth(words, "Body", size) + spacing * (len(words) - 1)


def _draw_cover(book: Book, staging: Path) -> None:
    blurb, year = book.blurb, str(book.year)
    wide, high, trim = blurb.cover[0] * IN, blurb.cover[1] * IN, blurb.cover_bleed * IN
    c = _sheet(staging / "raw.pdf", (wide, high))
    c.setTrimBox((trim, trim, wide - trim, high - trim))
    c.setBleedBox((0, 0, wide, high))
    c.setFillColorCMYK(*COVER)
    c.rect(0, 0, wide, high, stroke=0, fill=1)
    spine = f"DAN WRIGHT PHOTOGRAPHY   {year}"
    c.saveState()
    c.translate(wide / 2, high / 2)
    c.rotate(-90)
    _words(c, -_width(spine, 9, 1.8) / 2, -3.2, spine, "Body", 9, PAPER, 1.8)
    c.restoreState()
    alpha = Image.open(LOGO).convert("RGBA").getchannel("A")
    alpha = alpha.crop(alpha.getbbox())
    mark = Image.merge("CMYK", [alpha.point(lambda a, ink=ink: round(ink * (255 - a))) for ink in COVER])
    logo = 3.6 * IN
    middle = ((wide + blurb.spine * IN) / 2 + 0.4 * IN + wide - trim) / 2
    left, foot = middle - logo / 2, high / 2 + 0.1 * IN
    c.drawImage(ImageReader(mark), left, foot, logo, logo * mark.height / mark.width)
    under_the_name = left + logo * 0.3018
    _words(c, under_the_name, foot - 0.13 * IN, "PHOTOGRAPHY", "Body", 8, PAPER, 2)
    _words(c, left + logo - _width(year, 8, 2), foot - 0.13 * IN, year, "Body", 8, PAPER, 2)
    c.save()


def _print_format(raw: Path, final: Path, title: str) -> None:
    writer, say = PdfWriter(clone_from=str(raw)), TextStringObject
    writer.pdf_header = "%PDF-1.3"
    profile = StreamObject()
    profile.set_data(PRESS.read_bytes())
    profile[NameObject("/N")] = NumberObject(4)
    writer._root_object[NameObject("/OutputIntents")] = ArrayObject([writer._add_object(DictionaryObject({
        NameObject("/Type"): NameObject("/OutputIntent"),
        NameObject("/S"): NameObject("/GTS_PDFX"),
        NameObject("/OutputConditionIdentifier"): say("CGATS TR 006"),
        NameObject("/OutputCondition"): say("Coated GRACoL 2006"),
        NameObject("/RegistryName"): say("http://www.color.org"),
        NameObject("/Info"): say("Coated GRACoL 2006 (ISO 12647-2:2004)"),
        NameObject("/DestOutputProfile"): writer._add_object(profile.flate_encode()),
    }))])
    for page in writer.pages:
        page.pop("/Trans", None)
    zone = datetime.now().astimezone().strftime("%z")
    stamp = datetime.now().strftime(f"D:%Y%m%d%H%M%S{zone[:3]}'{zone[3:]}'")
    writer.add_metadata({"/Title": title, "/Author": "Dan Wright Photography", "/Creator": "Dan Wright Photography",
                         "/CreationDate": stamp, "/ModDate": stamp, "/GTS_PDFXVersion": "PDF/X-3:2002"})
    writer._info[NameObject("/Trapped")] = NameObject("/False")
    writer.generate_file_identifiers()
    writer.write(str(final))
    raw.unlink()


def faults(path: Path) -> list[str]:
    found: dict[str, None] = {}
    for n, page in enumerate(PdfReader(path).pages, 1):
        parts = page["/Resources"]
        for font in parts.get("/Font", {}).values():
            font = font.get_object()
            about = font.get("/FontDescriptor", DictionaryObject()).get_object()
            if not any(f"/FontFile{kind}" in about for kind in ("", "2", "3")):
                found[f"the font {font['/BaseFont'][1:]} is not inside the file"] = None
        images = [x.get_object() for x in parts.get("/XObject", {}).values()]
        contents = page.get_contents()
        drawn = set() if contents is None else {command for _, command in contents.operations}
        if any(i.get("/ColorSpace") != "/DeviceCMYK" for i in images) or {b"rg", b"RG", b"g", b"G"} & drawn:
            found[f"page {n} has color that is not in printing inks"] = None
        if parts.get("/ExtGState") or "/Group" in page or any("/SMask" in i or "/Mask" in i for i in images):
            found[f"page {n} has something see through"] = None
    return list(found)


def _draw_proof(book: Book, files: Files) -> None:
    blurb, margin = book.blurb, PROOF_MARGIN
    bleed, wide, high = blurb.bleed * IN, (PAGE[0] - blurb.bleed) * IN, (PAGE[1] - 2 * blurb.bleed) * IN
    size = (2 * wide + 2 * margin, high + 2 * margin)
    c = canvas.Canvas(str(files.proof), pagesize=size, pageCompression=1)
    c.setTitle(f"{book.year} book proof")
    c.setSubject(" ".join(deliver.digest(p) for p in (files.cover, files.pages)))

    def put(page: pypdfium2.PdfPage, cut: tuple[float, float, float, float], x: float, y: float, w: float, h: float) -> None:
        shot = io.BytesIO()
        page.render(scale=PROOF_DOTS / IN, crop=cut).to_pil().convert("RGB").save(shot, "JPEG", quality=88)
        c.drawImage(ImageReader(shot), x, y, w, h)

    def background() -> None:
        c.setFillGray(0.82)
        c.rect(0, 0, *size, stroke=0, fill=1)

    cover, pages = pypdfium2.PdfDocument(files.cover), pypdfium2.PdfDocument(files.pages)
    trim = blurb.cover_bleed * IN
    across, tall = (side * IN - 2 * trim for side in blurb.cover)
    fit = min(2 * wide / across, high / tall)
    background()
    put(cover[0], (trim, trim, trim, trim), (size[0] - across * fit) / 2, (size[1] - tall * fit) / 2, across * fit, tall * fit)
    c.showPage()
    for right in range(0, len(pages) + 1, 2):
        background()
        for n, x in ((right - 1, margin), (right, margin + wide)):
            if 0 <= n < len(pages):
                inside, outside = (0, bleed) if n % 2 == 0 else (bleed, 0)
                put(pages[n], (inside, bleed, outside, bleed), x, margin, wide, high)
        c.showPage()
    c.save()
    cover.close()
    pages.close()
