# Auth letter desk

Reads the prior authorization letters that payers fax to an ABA practice, turns each one into an authorization record, checks the record in code against the practice's own data, and keeps the reauthorization calendar. When a check can't confirm a letter, it goes to a person instead of the calendar.

Page: https://pranavgudise.dev/auth-letter-desk/

## What it does

1. **Read.** Claude reads the page images of each letter and returns what is printed: letter type, member ID, authorization number, dates as printed, servicing NPI, and every service line with its decision, amount and period. Each field comes with a short quote from the page.
2. **Convert.** Code does the arithmetic. Hours become 15-minute units, a "for 180 days beginning" phrase becomes an end date, and a denied line gets zero units.
3. **Check.** Code checks each record against what the practice already knows:
   - the member is on the roster
   - every quote is on the page (fuzzy match against Tesseract text)
   - the dates parse and make sense
   - each code is an ABA code and appears once
   - approved units are no more than the treatment plan asked for
   - the NPI passes its check digit and belongs to the practice or one of its BCBAs
   - an extension points to an authorization on file
   - a pended letter has a respond-by date and no approved services

   A record that fails any check is held for a person.
4. **Calendar.** Released records go on the reauthorization calendar. Each payer's lead time is a setting. The calendar also flags every child whose schedule books more hours than the payer approved, which is where partial approvals turn into unpaid sessions.

The gate is **no wrong record reaches the calendar**. A held letter costs a person a minute or two. A wrong record that gets released costs unpaid sessions or a missed reauthorization.

## Results

Same 40 letters, same checks, gate = no wrong record reaches the calendar.

| Reader | Right, straight to the calendar | Held for a person | Wrong and released |
|---|---|---|---|
| Tesseract text read with regular expressions | 15 | 21 | 4 |
| Claude (claude-opus-5-5), run 1 | 28 | 12 | 0 |
| Claude, run 2 | 28 | 12 | 0 |
| Claude, run 3 | 28 | 12 | 0 |

All 28 clean and scanned letters went through right on every run, and all 12 faxed letters were held. The quote check holds every fax, because Tesseract can't read a fax well enough to confirm the quoted words. In 8 to 10 of the 12 a real misread was caught, like a digit in a member ID, NPI or authorization number, or an end date. On one letter the quote check was the only check that caught the misread. The prompt and code fixes were made after run 1 on these same 40 letters, so the results are tuned on the letters they report. Across all three runs, Claude cost $1.52 for 120 letter reads through the Batches API.

The invented schedule books exactly what each treatment plan requested, so every cut shows up as hours above approval. On the calendar, 8 children on partial approvals are scheduled for 40 hours a week more than their payers approved, one child with a denied request is still scheduled for 26 hours a week, and 2 reauthorization requests are due within 45 days. The baseline returns no quotes, so the quote check never fires on it. Its 4 wrong records were all clean or scanned letters.

## Data

Everything here is invented: the 40 letters, the six payers, the practice, its 40 children, and every ID. No real health information is used. The six letter layouts follow common payer styles:

- a table with requested and approved columns
- prose letters
- two-page notices with units on page 2
- dense authorization forms with distractor numbers
- pended and extension letters
- fax covers with "for N days beginning"

The ABA codes (CPT 97151 to 97158, in 15-minute units) are real. Pages were printed and then degraded: 14 clean, 14 scanned, 12 faxed.

## Run it yourself

Python 3.12 and Tesseract.

```
pip install -r requirements.txt
python scripts/generate.py      # practice, requests, truth
python scripts/letters.py       # letter HTML
python scripts/render.py        # page images, clean / scan / fax
python scripts/ocr.py           # Tesseract text and word boxes
python scripts/read.py --runs 3 # Claude via the Message Batches API (needs ANTHROPIC_API_KEY)
python scripts/assemble.py      # score every reader against the truth
python scripts/build_page.py    # docs/index.html
python -m pytest -q tests
```

Claude's answers are recorded in `runs/`, so `assemble.py` and `build_page.py` rebuild everything without an API key. The baseline reads Tesseract text with regular expressions under the same checks.
