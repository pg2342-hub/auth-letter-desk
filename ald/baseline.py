"""The comparison point: Tesseract text plus generic regular expressions, the way a first rules-based
parser for payer letters is usually written. It is not tuned to any one payer's layout."""

import re

DATE = r"(\d{1,2}/\d{1,2}/\d{2,4}|[A-Z][a-z]+ \d{1,2}, \d{4}|\d{1,2}-[A-Z][a-z]{2}-\d{4})"


def first(pattern, text, flags=re.I):
    m = re.search(pattern, text, flags)
    return m.group(1) if m else None


def read(text):
    t = text
    low = t.lower()
    if "additional information" in low:
        kind = "pended"
    elif "has been extended" in low or "extension" in low:
        kind = "extension"
    elif "we denied this request" in low:
        kind = "denial"
    elif re.search(r"modified|reduced|partial|approved part|in part", low):
        kind = "partial"
    else:
        kind = "approval"
    tok = r"([A-Z0-9-]*\d[A-Z0-9-]*)"  # an ID has at least one digit
    member = first(r"(?:member id|subscriber id|mbr id|participant id|\bid)\s*[:#]?\s*" + tok, t)
    auth = None
    for label in (
        r"authorization #",
        r"auth #",
        r"authorization number(?: is)?",
        r"approval number",
        r"re: authorization",
        r"authorization",
    ):
        auth = first(label + r"\s*[:#]?\s*" + tok, t)
        if auth and len(auth) >= 6:
            break
    rng = re.search(DATE + r"\s*(?:-|through|to)\s*" + DATE, t)
    eff = re.search(r"EFF\s*\|?\s*" + DATE + r".*?EXP\s*\|?\s*" + DATE, t, re.S)
    start = end = None
    if rng:
        start, end = rng.group(1), rng.group(2)
    elif eff:
        start, end = eff.group(1), eff.group(2)
    npi = first(r"NPI\s*[:#]?\s*(\d{10})", t)
    per = "month" if re.search(r"\bmonth\b", low) else "week" if re.search(r"/week|per week|weekly", low) else "period"
    lines = []
    seen = set()
    for ln in t.splitlines():
        hits = list(re.finditer(r"\b(9715[1-8])\b", ln))
        for i, m in enumerate(hits):
            if m.group(1) in seen:
                continue
            seen.add(m.group(1))
            seg = ln[m.end() : hits[i + 1].start() if i + 1 < len(hits) else len(ln)]
            nums = [int(x.replace(",", "")) for x in re.findall(r"(?<![\d-])(\d{1,3}(?:,\d{3})+|\d+)(?![\d/-])", seg)]
            denied = bool(re.search(r"denied|\bDN\b", seg, re.I))
            lines.append(
                {
                    "cpt": m.group(1),
                    "decision": "denied" if denied else "approved",
                    "amount": nums[-1] if nums else None,
                    "amount_unit": "units",
                    "per": per,
                }
            )
    if kind in ("pended", "denial"):
        lines = [dict(x, decision="denied") for x in lines] if kind == "denial" else []
    return {
        "kind": kind,
        "member_id": member,
        "auth_number": auth if kind not in ("pended", "denial") else None,
        "extends_auth_number": auth if kind == "extension" else None,
        "start_date_as_printed": start if kind in ("approval", "partial") else None,
        "end_date_as_printed": end
        if kind in ("approval", "partial")
        else (first(r"new end date is\s*" + DATE, t) if kind == "extension" else None),
        "duration_days": None,
        "servicing_provider_npi": npi if kind in ("approval", "partial", "denial") else None,
        "respond_by_as_printed": first(r"by\s+" + DATE, t) if kind == "pended" else None,
        "lines": lines,
        "confidence": "high",
        "evidence": {},
    }
