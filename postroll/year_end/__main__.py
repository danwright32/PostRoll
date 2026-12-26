from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import book, captions, crops, deliver, plan, reel


def parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(prog="python -m postroll.year_end")
    commands = top.add_subparsers(dest="command", required=True)
    for name, help_text in (
            ("draft", "start a plan from the favorites and what PostRoll knows"),
            ("order", "write a page showing the slides in order, before any words are written"),
            ("crops", "write the page where the word slides are cropped, or keep what it saved"),
            ("check", "list every rule the plan breaks"),
            ("collaborators", "rank each post's tagged accounts"),
            ("credits", "draft the reel's caption, every show in date order"),
            ("reel", "make the reel of every photo, with its music when the plan has a track"),
            ("music", "put the plan's track on the reel already made"),
            ("preview", "draw everything and write the page to approve it on"),
            ("finish", "write the finished posts and captions"),
            ("book-draft", "start the printed book from a folder of full size photos"),
            ("book-check", "list every caption in the book, and every rule it breaks"),
            ("book", "write the book's cover and pages for Blurb, and a proof made from them")):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--year", type=int, required=True)
        if name in ("draft", "book-draft"):
            command.add_argument("--photos", type=Path, required=True)
            command.add_argument("--output", type=Path, required=True)
        if name == "crops":
            command.add_argument("--use", type=Path, help="the file the crop page saved")
    return top


def tell_music(year: plan.Year) -> None:
    start = reel.add_music(year)
    print(f"{reel.with_music(year)}\nThe music starts {start:.1f} seconds into the track")


def run_book(args: argparse.Namespace) -> int:
    if args.command == "book-draft":
        target, unread, unused = book.draft(args.year, args.photos, args.output)
        made = book.load(args.year)
        print(f"Book started with {len(made.pages)} photos, which makes {made.length} pages: {target}")
        for photo in unread:
            print(f"The venue or the date could not be read from this photo: {photo}")
        for show in unused:
            print(f"No photo from this show: {show}")
        return 0
    made = book.load(args.year)
    if args.command == "book-check":
        found = book.problems(made)
        print("\n".join([*book.captions(made), "", f"{made.length} pages"
                         + (", the last one blank" if made.length > len(made.pages) else "")]))
        if not book.posts_path(made).exists():
            print(f"There are no year end posts for {args.year}, so nothing checked that every concert is here")
        print("\n".join(found) or "The book breaks no rule.")
        return 1 if found else 0
    files = book.build(made)
    print(f"Cover PDF: {files.cover}\nPages PDF: {files.pages}\nProof: {files.proof}")
    return 0


def run(args: argparse.Namespace) -> int:
    if args.command.startswith("book"):
        return run_book(args)
    if args.command == "draft":
        target, unknown, unused = plan.draft(args.year, args.photos, args.output)
        print(f"Plan started: {target}")
        for photo in unknown:
            print(f"No PostRoll show matches this photo: {photo}")
        for show in unused:
            print(f"No favorite from this show: {show}")
        return 0
    year = plan.load(args.year)
    if args.command == "crops":
        print(crops.keep(args.use, year) if args.use else crops.write_page(year))
    elif args.command == "order":
        print(deliver.order(year))
    elif args.command == "check":
        found = captions.problems(year)
        print("\n".join(found) or "The plan breaks no rule.")
        if unknown := captions.unknown_photos(year):
            print("\nPostRoll has no show with this name on this day, so make sure none is by somebody on the do-not-show list:\n"
                  + "\n".join(unknown))
        return 1 if found else 0
    elif args.command == "collaborators":
        for post in year.posts:
            print(f"Post {post.number}")
            for c in captions.collaborators(post):
                score = "not measured" if c.interactions is None else (
                    f"{'about ' if c.estimated else ''}{round(c.interactions)} interactions a post")
                notes = [f"{c.followers} followers" if c.followers is not None else "followers unknown"]
                notes += ["quiet"] if c.interactions is not None and not c.lively else []
                notes += ["estimated"] if c.estimated else []
                notes += ["private"] if c.private else []
                notes += ["declines more invites than they accept"] if c.declines else []
                notes += ["never invite"] if c.never_invite else []
                print(f"  {c.handle}: {score}, {', '.join(notes)}, slides {', '.join(map(str, c.slides))}")
    elif args.command == "reel":
        print(reel.render(year))
        if year.reel.track:
            tell_music(year)
    elif args.command == "music":
        tell_music(year)
    elif args.command == "credits":
        text, unnamed = captions.credits(year)
        print(f"{text}\n\n{len(text):,} characters before any hashtags. Instagram takes {captions.CHARACTERS:,}.")
        if unnamed:
            print(f"Write these by name: {', '.join(unnamed)}")
    elif args.command == "preview":
        print(deliver.preview(year))
    else:
        print(f"Finished posts are in {deliver.finish(year)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        return run(parser().parse_args(argv))
    except plan.PlanError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
