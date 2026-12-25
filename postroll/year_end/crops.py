from __future__ import annotations

import base64
import io
import json
from collections import Counter
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from .plan import PlanError, Year, folder, read_json

PAGE = Path(__file__).with_name("crops.html")
FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
START = {"scale": 1.4, "x": 0.14, "y": 0.14, "dim": 0.35, "wx": 0, "wy": 0}
LIMITS = {"scale": (1, 3), "x": (0, 1), "y": (0, 1), "dim": (0.1, 1), "wx": (-0.5, 0.5), "wy": (-0.5, 0.5)}


def word_slides(year: Year) -> list[dict[str, Any]]:
    out = []
    for post in year.posts:
        for s in post.slides:
            if s.kind == "number":
                out.append({"id": s.title, "post": f"Post {post.number}", "label": s.title,
                            "lines": [["big", s.big], ["small", s.label]], "photo": s.photo})
            elif s.kind == "thanks":
                out.append({"id": f"Thank you, post {post.number}", "post": f"Post {post.number}",
                            "label": s.thanks, "lines": [["ty", s.thanks]], "photo": s.photo})
    twice = [i for i, n in Counter(s["id"] for s in out).items() if n > 1]
    if twice:
        raise PlanError(f"Two slides with words read the same, so they would share a crop: {', '.join(twice)}")
    return out


def _data_uri(photo: Path) -> str:
    source = Image.open(photo)
    image = ImageOps.fit(ImageOps.exif_transpose(source).convert("RGB"), (1500, 1000), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=86, icc_profile=source.info.get("icc_profile"))
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


def font_faces() -> str:
    return "\n".join(
        f"@font-face{{font-family:'{name}';src:url(data:font/ttf;base64,"
        f"{base64.b64encode((FONTS / file).read_bytes()).decode()})}}"
        for name, file in (("Merriweather", "merriweather.ttf"), ("Lato", "lato.ttf")))


def write_page(year: Year) -> Path:
    path = folder(year.year) / "crops.json"
    kept = read_json(path, "The saved crops") if path.exists() else {}
    slides = [{**{k: v for k, v in s.items() if k != "photo"}, "src": _data_uri(s["photo"]),
               "start": kept.get(s["id"], START)} for s in word_slides(year)]
    page = PAGE.read_text()
    for mark, value in (("/*FONTS*/", font_faces()), ("/*YEAR*/", str(year.year)),
                        ("/*DATA*/", json.dumps(slides).replace("</", "<\\/"))):
        page = page.replace(mark, value)
    target = folder(year.year) / "crops.html"
    target.write_text(page)
    return target


def checked(crops: Any, year: Year) -> dict[str, dict[str, float]]:
    if not isinstance(crops, dict):
        raise PlanError("The crops file does not hold crops")
    for slide in word_slides(year):
        crop = crops.get(slide["id"])
        if crop is None:
            raise PlanError(f"No crop has been set for {slide['id']}: open the crop page first")
        for key, (low, high) in LIMITS.items():
            value = crop.get(key)
            if not isinstance(value, (int, float)) or not low <= value <= high:
                raise PlanError(f"The crop for {slide['id']} has {key} {value}, "
                                f"outside {low} to {high}")
        if max(crop["x"], crop["y"]) > 1 - 1 / crop["scale"] + 1e-6:
            raise PlanError(f"The crop for {slide['id']} runs off the edge of its photo")
    return crops


def saved(year: Year) -> dict[str, dict[str, float]]:
    return checked(read_json(folder(year.year) / "crops.json", "The saved crops"), year)


def keep(source: Path, year: Year) -> Path:
    crops = checked(read_json(source, "The crops file"), year)
    target = folder(year.year) / "crops.json"
    target.write_text(json.dumps(crops, indent=1) + "\n")
    return target
