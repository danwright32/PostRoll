from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .crops import FONTS
from .plan import PlanError, Post, Slide

WIDTH, HEIGHT = 2000, 1333
GAP = 8
FEWEST_COVER_PHOTOS = 8
FILES = {"title": "merriweather.ttf", "body": "lato.ttf"}
BIG, SMALL, THANKS, COVER_YEAR = 19.49, 4.87, 6.41, 8.8
MEMORIAL_LEAD, MEMORIAL_NAME = 3.85, 6.41
WORDS_WIDTH = 82.6


def percent(value: float) -> float:
    return value * WIDTH / 100


@lru_cache(maxsize=None)
def font(kind: str, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / FILES[kind]), size)


def cover_rows(count: int) -> list[int | str]:
    if count < FEWEST_COVER_PHOTOS:
        raise PlanError(f"A cover needs at least {FEWEST_COVER_PHOTOS} photos, and this post has {count}")
    beside_the_year = 2
    rest = count - beside_the_year
    rows = 3 if rest >= 9 else 2
    each, extra = divmod(rest, rows)
    sizes = [each + (1 if i >= rows - extra else 0) for i in range(rows)]
    return [sizes[0], "year", *sizes[1:]]


def _split(length: int, weights: Sequence[float]) -> list[tuple[int, int]]:
    free = length - GAP * (len(weights) - 1)
    out, used = [], 0.0
    for i, weight in enumerate(weights):
        start = round(used * free / sum(weights)) + GAP * i
        used += weight
        out.append((start, round(used * free / sum(weights)) + GAP * i - start))
    return out


def cover_cells(count: int) -> list[tuple[int, int, int, int]]:
    rows = cover_rows(count)
    heights = _split(HEIGHT, [12 / (4 if row == "year" else row) for row in rows])
    cells = []
    for row, (y, h) in zip(rows, heights):
        columns = _split(WIDTH, [1] * (4 if row == "year" else row))
        if row == "year":
            columns = [columns[0], (columns[1][0], columns[2][0] + columns[2][1] - columns[1][0]), columns[3]]
        cells += [(x, y, w, h) for x, w in columns]
    return cells


def year_cell(count: int) -> int:
    return cover_rows(count)[0] + 1


def shared_profile(photos: Sequence[Path]) -> bytes | None:
    first = Image.open(photos[0]).info.get("icc_profile")
    odd = [p.name for p in photos if Image.open(p).info.get("icc_profile") != first]
    if odd:
        raise PlanError("These photos were exported in a different color space from the rest, "
                        f"so their colors would shift on the cover: {', '.join(odd)}")
    return first


def _spaced(draw: ImageDraw.ImageDraw, text: str, x: float, y: float, face: ImageFont.FreeTypeFont,
            spacing: float) -> float:
    for i, letter in enumerate(text):
        if letter.strip():
            draw.text((x, y), letter, font=face, fill="white", anchor="ls")
        after = text[i + 1:i + 2]
        x += face.getlength(letter + after) - (face.getlength(after) if after else 0) + spacing
    return x


def _line(draw: ImageDraw.ImageDraw, text: str, center: float, top: float, face: ImageFont.FreeTypeFont,
          line_height: float, spacing: float = 0) -> float:
    ascent, descent = face.getmetrics()
    baseline = top + (line_height - ascent - descent) / 2 + ascent
    if spacing:
        width = face.getlength(text) + spacing * len(text)
        _spaced(draw, text, center - width / 2, baseline, face, spacing)
    else:
        draw.text((center - face.getlength(text) / 2, baseline), text, font=face, fill="white", anchor="ls")
    return top + line_height


def wrapped(text: str, face: ImageFont.FreeTypeFont, width: float) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        joined = f"{lines[-1]} {word}" if lines else word
        if lines and face.getlength(joined) <= width:
            lines[-1] = joined
        else:
            lines.append(word)
    return lines


def balanced(text: str, face: ImageFont.FreeTypeFont, width: float) -> list[str]:
    count = len(wrapped(text, face, width))
    low, high = 0.0, float(width)
    while high - low > 1:
        middle = (low + high) / 2
        if len(wrapped(text, face, middle)) <= count:
            high = middle
        else:
            low = middle
    return wrapped(text, face, high)


def words(photo: Path, crop: dict[str, float], *, number: str = "", label: str = "",
          thanks: str = "") -> Image.Image:
    source = ImageOps.exif_transpose(Image.open(photo)).convert("RGB")
    left, top = crop["x"] * source.width, crop["y"] * source.height
    box = (left, top, min(source.width, left + source.width / crop["scale"]),
           min(source.height, top + source.height / crop["scale"]))
    image = source.resize((WIDTH, HEIGHT), Image.LANCZOS, box=box)
    image = image.point([round(v * crop["dim"]) for v in range(256)] * 3)
    draw = ImageDraw.Draw(image)
    center = WIDTH / 2 + crop["wx"] * WIDTH
    middle = HEIGHT / 2 + crop["wy"] * HEIGHT
    if thanks:
        face, tall = font("title", percent(THANKS)), percent(THANKS) * 1.45
        lines = balanced(thanks, face, percent(WORDS_WIDTH))
        y = middle - tall * len(lines) / 2
        for line in lines:
            y = _line(draw, line, center, y, face, tall)
        return image
    big, small = percent(BIG), percent(SMALL)
    lines = wrapped(label, font("body", small), percent(WORDS_WIDTH))
    space = percent(2.05)
    y = middle - (big + space + small * 1.35 * len(lines)) / 2
    y = _line(draw, number, center, y, font("title", big), big, -0.02 * big) + space
    for line in lines:
        y = _line(draw, line, center, y, font("body", small), small * 1.35)
    return image


def cover(post: Post, year: int) -> Image.Image:
    photos = [s.photo for s in post.photos]
    cells, at = cover_cells(len(photos)), year_cell(len(photos))
    image = Image.new("RGB", (WIDTH, HEIGHT), "black")
    for cell, photo in zip(cells[:at] + cells[at + 1:], photos, strict=True):
        source = ImageOps.exif_transpose(Image.open(photo)).convert("RGB")
        image.paste(ImageOps.fit(source, cell[2:], Image.LANCZOS), cell[:2])
    x, y, w, h = cells[at]
    size = percent(COVER_YEAR)
    _line(ImageDraw.Draw(image), str(year), x + w / 2, y + (h - size) / 2, font("title", size), size, -0.02 * size)
    return image


def _shade(height: int) -> Image.Image:
    stops = ((0, 0.82), (0.28, 0.72), (0.40, 0.0), (1, 0.0))
    column = Image.new("L", (1, height))
    for y in range(height):
        at = (y + 0.5) / height
        for (a, dark), (b, darker) in zip(stops, stops[1:]):
            if a <= at <= b:
                column.putpixel((0, y), round(255 * (dark + (darker - dark) * (at - a) / (b - a))))
                break
    return column


def memorial(photo: Path, name: str) -> Image.Image:
    image = ImageOps.fit(ImageOps.exif_transpose(Image.open(photo)).convert("RGB"), (WIDTH, HEIGHT), Image.LANCZOS)
    image.paste(Image.new("RGB", image.size), mask=_shade(HEIGHT).resize(image.size))
    draw = ImageDraw.Draw(image)
    lead, who = percent(MEMORIAL_LEAD), percent(MEMORIAL_NAME)
    y = _line(draw, "In memoriam", WIDTH / 2, percent(6.92), font("body", lead), lead * 1.3)
    _line(draw, name, WIDTH / 2, y, font("title", who), who * 1.35)
    return image


def draw_slide(slide: Slide, post: Post, year: int, crops: dict[str, Any], target: Path) -> None:
    if slide.kind == "cover":
        profile, image = shared_profile([s.photo for s in post.photos]), cover(post, year)
    else:
        profile = Image.open(slide.photo).info.get("icc_profile")
        if slide.kind == "number":
            image = words(slide.photo, crops[slide.title], number=slide.big, label=slide.label)
        elif slide.kind == "thanks":
            image = words(slide.photo, crops[f"Thank you, post {post.number}"], thanks=slide.thanks)
        else:
            image = memorial(slide.photo, slide.memorial)
    image.save(target, "JPEG", quality=95, subsampling=0, icc_profile=profile)
