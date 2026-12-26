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

    . ./venv-python.sh && PYTHONPATH=. "$POSTROLL_PYTHON" -m postroll.year_end <command> --year <year>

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

1. **Ask first, one picker at a time.** Which folder are the favorites in? Dan exports them himself with
   his own Lightroom filter, one per show, from separate concert, theater and dance catalogs. Has
   anybody asked not to have their photos shared this year? Which days does he want: carousels, a
   reel, both? Add new names to `do-not-show.json` before drafting.
2. **Work out the numbers** from his hours spreadsheet and the archive of delivered galleries. Show him
   each with its source, and let him choose which become slides. His definitions:
   - Rehearsals count as performances. Portraits, birds and misc are left out of everything.
   - Delivered counts color photos only, never the black and white copies. Look for a gallery whose
     delivered cell is blank.
   - Carnegie Hall is one venue, and performances there cover all its rooms.
   - Two groups at one school are two clients. A client is new when neither the archive nor the older
     shoots in the spreadsheet has them.
   - He turned down days to delivery, photos an hour and photos a gallery. Don't offer those again.
3. **Start the plan.**
   `draft --photos <favorites> --output <finished folder>` shuffles the photos into three posts and fills
   in the date each was taken, with the show, venue, organization and handles PostRoll knows. It prints
   the photos it could not match, and PostRoll's shows with no favorite. PostRoll does not hold every
   show, so also compare the favorites with the spreadsheet's list, and ask Dan about each show with
   none: it may be an oversight or on purpose. The finished folder is a new one, never the one the
   favorites are in.
4. **Arrange the slides.** Give each post a theme that its two numbers and its thank you share. In 2026:
   the year (performances, clients, thanks to artists and clients), the work (photos delivered, hours,
   thanks to audiences) and the places (venues, performances at Carnegie Hall, thanks to venues and
   crews). In each post:
   - Slide 1 is the cover and slide 2 the opening number. Three photos follow, then the second number
     as slide 6. The thank you is last, over the post's last photo.
   - A number goes over a photo from the same post.
   - Mix shows, venues and kinds of performance, and never leave them in alphabetical order.
   - Photo slides carry no words. A memorial is the only exception.

   `order` writes a page of the slides with their finished numbers. Open it in Chrome and settle the
   order with Dan before any crop or caption. He names slides by those numbers.
5. **Set the crops.** `crops` writes a page. Open it in Chrome; Dan drags each photo, then presses
   Save my crops. Chrome adds a number to the name when an older file is in Downloads, so find the
   newest `year-end-crops*.json` and give its path to `crops --use`, which checks and keeps it. The
   words stay centered. When a photo needs them higher or lower, set that slide's `wy` in `crops.json`
   (negative is up; -0.17 cleared a row of dancers in 2026).
6. **Write the captions.** Fill in each opening, the caption line for every photo (`show`), the photo
   tags, five hashtags and the location. `tags` holds the people and groups in that photo. Tag the
   presenter too, and the venue only where the post stays within 20 accounts. Mention an account with
   an @ once per post and write its name plainly after that. A handle PostRoll does not know is looked
   up on the group's own site, with where it was found written under `handleSources`. Never guess one.
   `fromPostRoll` holds the organization, handles and names PostRoll has for that show, to write the
   credit from. No check reads it.
   An opening gives one or two numbers and says which set this is; count the reel when it does.
7. **Choose collaborators.** `collaborators` ranks every tagged account by likes and comments. Pick five
   a post. Skip any marked never invite, and spread the invitations so one account is not asked on
   two posts.
8. **Write the reel.** `reel` in the plan holds its caption, tags, hashtags, collaborators and music. It
   runs every photo in date order, two or three to a row, so each photo needs its `date`.
   - **The caption** is "My <year> favorites" and then every show's credits as one plain list, in the
     order the reel shows them. `credits` drafts it from the caption lines and says how it compares with
     the limits. Shorten it by hand: use a comma in place of "at" before a venue, and leave Carnegie Hall
     off its shows. In 2026 Dan turned down grouping by venue, month headings and an asterisk for
     Carnegie Hall, and naming its rooms ran past the limit.
   - **No account gets an @ in this caption**, because there is room for only 20 and Dan does not want
     some mentioned and others not. Write everybody by the name PostRoll holds, never one guessed from a
     handle; `credits` lists the handles that still need one. The accounts go in `tags`, one list for the
     whole reel. It takes 20, so tell Dan who is left off it.
   - **The music goes on the file**, because Dan schedules his posts and cannot add it in Instagram
     afterwards. Suggest three tracks that suit the year with a picker, and ask him for the file of the
     one he picks. Copy it into the plan's folder, give its name as `track`, and write its title and
     artist as `music`. The music ends as the reel does and starts on a strong beat. For another part of
     the track, set `trackStart`, in seconds.
   - `reel` makes it, in about a minute. `music` changes only the music, in a few seconds. Open the
     result for Dan to hear, since nobody else can.
   - Two files are delivered, one with the music and one without. Tell him Instagram may mute a
     commercial recording inside a file. If it does, he posts the silent one and adds the track there.
9. **Look at the drawn slides and write the alt text.** `preview` draws every slide without
   needing any alt text, and saves them in the `preview` folder beside the plan. Alt text describes
   what is in the finished slide, in a sentence of up to about 25 words. Read each photo to write it;
   never write it from the file name.
10. **Check, then show him.**
    - `check` lists every broken rule. It looks every photo up in PostRoll and names any that could be
      from a show by somebody on the do-not-show list. Take that photo out and ask Dan for
      another. Nothing overrides this, even when he is sure of the show: somebody asked not to be shown.
    - It also names each photo whose name and day match no show in PostRoll. Read
      those against `do-not-show.json` yourself.
    - Run `/no-ai-tells` on the captions, then `preview` again: it writes one page with each slide
      beside its line, tags and alt text. Open the page in Chrome and ask Dan to approve the words, the
      covers and the collaborators.
11. **Finish.** `finish` writes `Post 1` onwards and `Captions.txt`. Every file is numbered in upload
    order, so a file's number is its slide number in the caption. If Dan has added or changed a file
    there, it stops and names it: ask him, never clear it for him.
12. **Offer the book.** Ask Dan whether he wants the year's favorites printed. If he does, use the
    year-end-book skill.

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
           "music": "Title, artist", "track": "song.mp3", "seconds": 20}
}
```

The cover is made for you as slide 1: every photo in the post around the year. Leave `reel` out for a
year without one, and leave `track` out for a silent reel. `memorial` writes In memoriam and the name
across the top of that photo. Ask Dan before using it.
