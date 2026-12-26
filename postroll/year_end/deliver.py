from __future__ import annotations

import hashlib
import html
import json
import os
import shutil
from pathlib import Path
from urllib.parse import quote

from . import captions, crops, reel, slides
from .plan import PlanError, Year, folder, read_json

IGNORED = {".DS_Store"}


def stage(year: Year, target: Path, *, alt_text: bool = True) -> list[str]:
    found = captions.problems(year, alt_text=alt_text)
    if found:
        raise PlanError("\n".join(found))
    saved = crops.saved(year)
    movies = reel.finished(year) if year.reel else {}
    if target.exists():
        shutil.rmtree(target)
    made = []
    for post in year.posts:
        home = target / f"Post {post.number}"
        home.mkdir(parents=True)
        for s in post.slides:
            to = home / s.filename
            if s.kind == "photo" and not s.memorial:
                shutil.copy2(s.photo, to)
            else:
                slides.draw_slide(s, post, year.year, saved, to)
            made.append(str(to.relative_to(target)))
    for name, movie in movies.items():
        to = target / f"Post {year.reel.number}" / name
        to.parent.mkdir(exist_ok=True)
        shutil.copy2(movie, to)
        made.append(str(to.relative_to(target)))
    (target / "Captions.txt").write_text(captions.sheet(year))
    return [*made, "Captions.txt"]


def _page(title: str, body: str) -> str:
    return (
        '<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        f"<title>{title}</title><style>{crops.font_faces()}"
        "body{margin:0 auto;max-width:1500px;padding:24px 32px 64px;background:#FBF7F1;color:#333;font:16px/1.5 Lato,sans-serif}"
        "h1,h2{font-family:Merriweather,serif;font-weight:400}pre{white-space:pre-wrap;font:inherit;max-width:80ch}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(var(--slide,420px),1fr));gap:28px}figure{margin:0}"
        "img{width:100%;display:block}figcaption p{margin:4px 0 0}video{width:360px}</style>"
        f"<h1>{title}</h1>{body}</html>")


def order(year: Year) -> Path:
    out = []
    for post in year.posts:
        out.append(f'<h2>Post {post.number}</h2><div class="grid" style="--slide:260px">')
        for s in post.slides:
            if s.kind == "cover":
                continue
            out.append(f'<figure><img src="{html.escape(s.photo.absolute().as_uri(), quote=True)}" alt="">'
                       f"<figcaption><b>{s.number}</b> {html.escape(s.title)}</figcaption></figure>")
        out.append("</div>")
    page = folder(year.year) / "order.html"
    page.write_text(_page(f"Year end order, {year.year}", "".join(out)))
    return page


def preview(year: Year) -> Path:
    home = folder(year.year) / "preview"
    stage(year, home, alt_text=False)
    out = []
    for post in year.posts:
        out.append(f"<h2>Post {post.number}</h2><pre>{html.escape(captions.caption(post))}</pre>"
                   f"<p>Location: {html.escape(post.location)}</p>"
                   f"<p>Collaborators: {html.escape(', '.join(post.collaborators))}</p><div class=grid>")
        for s in post.slides:
            src = html.escape(quote(f"preview/Post {post.number}/{s.filename}"), quote=True)
            tags = f"<p>Tags: {html.escape(', '.join(s.tags))}</p>" if s.tags else ""
            out.append(f'<figure><img src="{src}" alt="{html.escape(s.alt, quote=True)}"><figcaption>'
                       f"<b>{s.number}</b> {html.escape(s.show)}{tags}<p>{html.escape(f'Alt text: {s.alt}' if s.alt else 'No alt text yet')}</p>"
                       "</figcaption></figure>")
        out.append("</div>")
    if year.reel:
        shown = reel.with_music(year) if year.reel.track else reel.path(year)
        heard, sound = ("Music", "") if year.reel.track else ("Music, added in Instagram", " muted")
        out.append(f"<h2>Post {year.reel.number}, reel</h2><pre>{html.escape(captions.reel_caption(year.reel))}</pre>"
                   f"<p>Tags: {html.escape(', '.join(year.reel.tags))}</p>"
                   f"<p>Location: {html.escape(year.reel.location)}</p>"
                   f"<p>Collaborators: {html.escape(', '.join(year.reel.collaborators))}</p>"
                   f"<p>{heard}: {html.escape(year.reel.music)}</p>"
                   f'<video src="{quote(shown.name)}" controls{sound} playsinline></video>')
    page = folder(year.year) / "review.html"
    page.write_text(_page(f"Year end posts, {year.year}", "".join(out)))
    return page


def _part(path: Path) -> Path:
    return path.with_name(f".{path.name}.part")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _remember(record: Path, files: dict[str, list[str]]) -> None:
    part = record.with_suffix(".tmp")
    part.write_text(json.dumps(files, indent=1))
    os.replace(part, record)


def finish(year: Year) -> Path:
    staging = folder(year.year) / "staging"
    made = stage(year, staging)
    return hand_over(staging, year.output, made, folder(year.year) / "finished.json")


def hand_over(staging: Path, out: Path, made: list[str], record: Path) -> Path:
    ours = read_json(record, "The record of the finished files") if record.exists() else {}
    homes = {Path(name).parent for name in [*made, *ours]} - {Path(".")}
    for name in {*made, *ours}:
        _part(out / name).unlink(missing_ok=True)
    there = [p for home in homes if (out / home).is_dir() for p in (out / home).iterdir() if p.name not in IGNORED]
    there += [out / name for name in {*made, *ours} if Path(name).parent == Path(".") and (out / name).exists()]
    his = sorted(name for p in there
                 if (name := str(p.relative_to(out))) not in ours or p.is_dir() or digest(p) not in ours[name])
    if his:
        shutil.rmtree(staging)
        raise PlanError(f"These files in {out} were added or changed by hand, so nothing was written: "
                        + ", ".join(his))
    new = {name: digest(staging / name) for name in made}
    _remember(record, {name: sorted({*ours.get(name, []), *([new[name]] if name in new else [])})
                       for name in {*ours, *new}})
    respelled = {name.casefold() for name in new}
    for name in set(ours) - set(new):
        if name.casefold() in respelled:
            (out / name).unlink(missing_ok=True)
    for name in new:
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        part = _part(out / name)
        shutil.copy2(staging / name, part)
        os.replace(part, out / name)
    for name in set(ours) - set(new):
        if name.casefold() not in respelled:
            (out / name).unlink(missing_ok=True)
    for home in homes:
        if (out / home).is_dir() and not any((out / home).iterdir()):
            (out / home).rmdir()
    _remember(record, {name: [value] for name, value in new.items()})
    shutil.rmtree(staging)
    return out
