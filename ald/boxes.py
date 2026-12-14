"""Find where a quoted answer sits on the page image, using Tesseract's word boxes, so the page can highlight it.
A quote that cannot be placed is simply not highlighted; it is never used to decide anything."""

import re

from rapidfuzz import fuzz


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def locate(quote, pages_ocr, min_score=72):
    """Returns (page_index, [x, y, w, h]) or None."""
    q = norm(quote)
    if len(q) < 3:
        return None
    nwords = max(1, len(quote.split()))
    best = (0, None)
    for pi, o in enumerate(pages_ocr):
        words = o["words"]
        for size in {max(1, nwords - 1), nwords, nwords + 1}:
            for i in range(0, max(1, len(words) - size + 1)):
                span = words[i : i + size]
                text = norm("".join(w[0] for w in span))
                if not text:
                    continue
                sc = fuzz.ratio(q, text)
                if sc > best[0]:
                    x0 = min(w[1] for w in span)
                    y0 = min(w[2] for w in span)
                    x1 = max(w[1] + w[3] for w in span)
                    y1 = max(w[2] + w[4] for w in span)
                    if x1 - x0 < 900 and y1 - y0 < 160:  # one line or two, not a scattered match
                        best = (sc, (pi, [x0, y0, x1 - x0, y1 - y0]))
    return best[1] if best[0] >= min_score else None
