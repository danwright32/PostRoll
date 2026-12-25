---
name: year-end-posts
description: Use when Dan wants his year end wrap up posts for Instagram, such as carousels of his favorite photos of the year, number slides, a reel of the year, or their captions, tags and collaborators, or when he types /year-end-posts.
---

# Year end posts

Three carousels of the year's favorites and a reel of all of them, each with a caption, photo tags,
alt text, location and collaborators, saved in folders Dan uploads from. He posts them himself.
Nothing is published or sent for him.

One plan file holds everything. `python -m postroll.year_end` checks it, draws from it and writes the
finished folders. Run it from the repository root:

    PYTHONPATH=. venv/bin/python -m postroll.year_end <command> --year <year>

In a worktree, use the interpreter `venv-python.sh` prints.

## Where things are

| What | Where |
| --- | --- |
| The plan | `~/Library/Application Support/PostRoll/year-end/<year>/plan.json` |
| Names never to show | `~/Library/Application Support/PostRoll/year-end/do-not-show.json`, every year's |
| Last year's plan, for the voice and the shape | the same folder, one year back |
| The finished posts | the folder Dan names; in 2026, `~/Downloads/socials/year end` |

This repository is public. Client names, the numbers and the do-not-show list stay in those private
files, never in the code, a test, an issue or a commit.

## Rules

- No number of photos taken, anywhere. Photos delivered is fine.
- Nobody on the do-not-show list appears: no photo, no name, no handle, no caption line. They still
  count in the totals.
- Dan's favorites and anything he added to the finished folder are never moved, changed or deleted.
- A number is one Dan can defend. Take it from his records and say where it came from.
- The limits for a post: 20 slides, 2,200 characters, 20 mentions, 5 hashtags, 20 tagged accounts, 5
  collaborators. The tool refuses to write anything while one is broken.

## Steps

1. **Ask first, one picker at a time.** Where are the favorites? Has anybody asked not to have their
   photos shared this year? What counts as a performance (in 2026 rehearsals did, and portraits,
   birds and misc did not)? Which days does he want: carousels, a reel, both? Add new names to
   `do-not-show.json` before drafting.
2. **Work out the numbers.** Performances, clients and how many were new, venues, hours and photos
   delivered come from his hours spreadsheet and the delivered galleries. Show him each with its
   source, and let him choose which ones become slides.
3. **Start the plan.**
   `draft --photos <favorites> --output <finished folder>` deals the photos into three posts and fills
   in the show, venue, date, organization and handles PostRoll knows. It prints the photos it could
   not match and the shows with no favorite. The finished folder is a new one, never the one the
   favorites are in. Ask Dan about a missing show: it may be on purpose.
4. **Arrange the slides.** Mix shows, venues and kinds of performance within each post, and put a
   strong photo third, right after the cover and the first number. Each post opens with a number
   slide, has one more a few slides in, and ends with a thank you. A number slide uses a photo from
   the same post. The slide shapes are below.
5. **Set the crops.** `crops` writes a page. Open it in Chrome; Dan drags each photo, then presses
   Save my crops. `crops --use ~/Downloads/year-end-crops.json` checks and keeps what he saved.
6. **Write the captions.** Fill in each opening, the caption line for every photo (`show`), the photo
   tags, five hashtags and the location. `tags` holds the people and groups in that photo. Tag the
   presenter too, and the venue only where the post stays within 20 accounts. Mention an account with
   an @ once per post and write its name plainly after that. A handle PostRoll does not know is looked
   up on the group's own site, with where it was found written under `handleSources`. Never guess one.
   An opening gives one or two numbers and says which set this is; count the reel when it does.
7. **Choose collaborators.** `collaborators` ranks every tagged account by likes and comments. Pick five
   a post. Skip any marked never invite, and spread the invitations so one account is not asked on
   two posts.
8. **Write the reel.** `reel` in the plan holds its caption, tags, hashtags, collaborators and music.
   It runs every photo in date order, so each photo needs its `date`. Reels have no tags on the photos,
   so `tags` is one list. The file has no sound: suggest three tracks that suit the year with a picker,
   and Dan adds his choice in Instagram. `reel` makes it, in about a minute.
9. **Look at the drawn slides and write the alt text.** Alt text describes what is in the finished
   slide, in a sentence of up to about 25 words. Read each photo to write it; never write it from
   the file name.
10. **Check, then show him.** `check` lists every broken rule. `preview` draws everything and writes one
    page with each slide beside its line, tags and alt text. Run `/no-ai-tells` on the captions, open
    the page in Chrome, and ask Dan to approve the words, the covers and the collaborators.
11. **Finish.** `finish` writes `Post 1` onwards and `Captions.txt`. Every file is numbered in upload
    order, so a file's number is its slide number in the caption. If Dan has added or changed a file
    there, it stops and names it: ask him, never clear it for him.

## The plan

```json
{
  "year": 2031,
  "photos": "/path/to/favorites",
  "output": "/path/to/year end",
  "handleSources": {"harborchoir": "linked from the choir's own site"},
  "posts": [{
    "opening": "I photographed 40 performances this year. Here's the first of three sets of favorites.",
    "hashtags": ["#dwphotony"],
    "location": "New York, New York",
    "collaborators": ["harborchoir"],
    "coverAlt": "A grid of 14 performance photos with white text reading 2031 on a black tile.",
    "slides": [
      {"number": "40", "label": "performances", "photo": "Spring Gala (Harbor Hall)-12.jpg", "alt": "..."},
      {"photo": "Spring Gala (Harbor Hall)-12.jpg", "show": "@harborchoir's Spring Gala at Harbor Hall",
       "tags": ["harborchoir"], "date": "2031-04-02", "alt": "..."},
      {"photo": "...", "show": "...", "tags": [], "date": "...", "alt": "...", "memorial": "A Person's Name"},
      {"thanks": "Thank you to everyone who filled the seats.", "photo": "...", "alt": "..."}
    ]
  }],
  "reel": {"caption": "...", "hashtags": [], "location": "...", "collaborators": [], "tags": [],
           "music": "Title, artist", "seconds": 20}
}
```

The cover is made for you as slide 1: every photo in the post around the year. Leave `reel` out for a
year without one. `memorial` writes In memoriam and the name across the top of that photo. Ask Dan
before using it.
