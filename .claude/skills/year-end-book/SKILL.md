---
name: year-end-book
description: Use when Dan wants a printed photo book, coffee table book or Blurb book of his favorite photos of the year, when /year-end-posts has just finished, or when he types /year-end-book.
---

# Year end book

One printed copy of the year's favorites, for Dan himself. The session builds the files and Dan exports
the photos, approves the proof, uploads and pays. Never sign in, upload, order or pay for him.

Run the commands from the repository root:

    . ./venv-python.sh && PYTHONPATH=. "$POSTROLL_PYTHON" -m postroll.year_end <command> --year <year>

## Already settled, so don't ask again

| What | Dan's choice |
| --- | --- |
| Printer | Blurb, by PDF upload |
| Book | Standard Landscape 10 x 8 in, Hardcover ImageWrap, Premium Lustre paper, one copy |
| Price | Under $100 with shipping. In December 2026: $46 for 20 pages, $0.45 for each page more, $6.99 for economy shipping |
| Pages | One photo on every page, front and back, in the order they were taken |
| Words | The show, then the venue and date, under each photo |
| Cover | Black, his logo, "PHOTOGRAPHY" and the year, with his name and the year on the spine. No photo |
| Left out | A title page, a thank you, memorial words and pages, empty facing pages |
| Which photos | One from every concert. A different frame from the one in the posts is fine |

An odd number of photos leaves the last page blank, as in 2026.

## Steps

1. **Ask how last year's printed book looked.** The layout is fixed in `postroll/year_end/book.py`, so a
   change he wants is a change to the code. Then put the export on the steps card, because the photos in
   the posts are too small to print. From Lightroom, into a new folder:
   - The year's favorites, at least one from every concert.
   - JPEG, sRGB, full size with no resizing. Each has to be at least 2,475 pixels wide.
   - Landscape photos only, 3:2 as shot or 4:3. The tool refuses anything taller (5:4, square, upright),
     so ask him for another frame or crop.
   - His usual file names, `Show (Venue)-12.jpg`, and the date taken left in the metadata. The captions
     and the check for a missing concert are read from these.

   Ask for the folder's path. It must hold nothing else, since the tool reads every folder inside it.
2. **Draft it.** `book-draft --photos "<that folder>" --output "<folder>"` writes
   `~/Library/Application Support/PostRoll/year-end/<year>/book.json`. The output folder is a new one
   each year, such as that year's finished posts folder. Tell him each show it lists with no photo.
3. **Correct the captions in `book.json`.** They come from file names, and in 2026 a third needed work.
   Fix spelling, and name the group where the title alone says nothing ("Spring Concert"). Take the
   names from the `show` lines in that year's `plan.json`, or PostRoll's `events.json`, and never guess
   one. The book commands do not read `do-not-show.json`: ask Dan about any name on it that turns up here.
4. **Check it.** `book-check` lists every caption, the page count and every broken rule. Correct all but
   the missing measurements. Two answers are only Dan's: `cameraWrong` on a page, with his reason, when
   the camera's date is wrong, and a show named in `leftOut`, spelled as the check spells it. To add or
   swap a photo, change the folder and that photo's entry in `pages`, or delete `book.json` and draft
   again if no caption has been corrected yet.
5. **Measure the cover**, once the page count is settled. Open
   https://www.blurb.com/make/pdf_to_book/booksize_calculator in Chrome and work the page by hand, since
   Blurb blocks scripts. Choose the book above with that many pages, and copy the inches into `blurb`.
   The spine grows with the page count, so never reuse another year's numbers. This is 2026's, for 44
   pages:

   ```json
   "blurb": {"pages": 44, "checked": "2026-12-25", "page": [9.625, 8.25], "bleed": 0.125,
             "cover": [20.597, 9.0], "coverBleed": 0.306, "spine": 0.458}
   ```

   `page` and `cover` are the full PDF sizes, bleed included, and `checked` is today. Work out the price
   from the table and compare it with Blurb's own pricing page. If it passes $100, stop and tell Dan
   before building. Run `book-check` again until it breaks no rule.
6. **Build it.** `book` writes `Print files/1 Cover.pdf`, `Print files/2 Pages.pdf` and
   `<year> book proof.pdf`. Look at every sheet of the proof yourself, then open it for Dan in Preview and
   ask him to approve the photos, the captions and the cover. The first sheet is the whole
   cover laid flat: back, spine, front. Tell him the printed blacks come out as dark charcoal. After any
   change, build again and show him the new proof. The tool stops when a finished file was changed by
   hand, a proof saved again from Preview included: ask him before moving one.
7. **Hand over the order.** Put these on the steps card:
   1. Sign in at https://www.blurb.com/pdf-to-book and choose the book above.
   2. Put `1 Cover.pdf` in the Cover PDF box and `2 Pages.pdf` in the Pages PDF box.
   3. Look through Blurb's own preview, keep the book private, and check the price against yours.
   4. Order one copy with economy shipping. Skip the extra charge that removes Blurb's logo.

   If Blurb refuses a file, ask for its exact words and correct the measurements. Never resize a file by
   hand. Printing takes 4 to 5 business days before it ships.
