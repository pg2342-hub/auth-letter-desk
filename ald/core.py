"""Everything after the read: turn an answer into an authorization record, check it in code, score it, and
build the reauthorization calendar. The same functions run on the rules baseline and on Claude's answers."""

import csv
import json
import math
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from rapidfuzz import fuzz

from . import config as C

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


# ------------------------------------------------------------------ inputs
def roster():
    return {r["member_id"]: r for r in csv.DictReader(open(DATA / "roster_SYNTHETIC.csv"))}


def requests():
    out = {}
    for r in csv.DictReader(open(DATA / "requests_SYNTHETIC.csv")):
        out.setdefault(r["patient_id"], {})[r["cpt"]] = {
            "requested": float(r["requested_hours_per_week"]),
            "scheduled": float(r["scheduled_hours_per_week"]),
        }
    return out


def existing_auths():
    return {r["auth_number"]: r for r in csv.DictReader(open(DATA / "existing_auths_SYNTHETIC.csv"))}


def truth():
    return {t["doc_id"]: t for t in map(json.loads, open(DATA / "truth.jsonl"))}


def practice_npis():
    p = json.load(open(DATA / "practice_SYNTHETIC.json"))
    return {p["practice"]["npi"], *p["bcba_npi"].values()}


def pages(doc_id):
    return sorted((DATA / "pages").glob(f"{doc_id}.p*.png"))


def ocr(doc_id):
    return [json.load(open(DATA / "ocr" / (p.stem + ".json"))) for p in pages(doc_id)]


def ocr_text(doc_id):
    return "\n".join(o["text"] for o in ocr(doc_id))


# ------------------------------------------------------------------ parsing helpers (code, not the model)
DATE_FORMATS = ["%m/%d/%Y", "%m/%d/%y", "%B %d, %Y", "%b %d, %Y", "%d-%b-%Y", "%Y-%m-%d", "%m-%d-%Y"]


def parse_date(s):
    if not s:
        return None
    s = re.sub(r"\s+", " ", s.strip().strip(".,")).replace("Sept", "Sep")
    for f in DATE_FORMATS:
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def npi_ok(n):
    if not n or not re.fullmatch(r"\d{10}", n):
        return False
    digits = "80840" + n[:9]
    total = 0
    for i, d in enumerate(reversed(digits)):
        x = int(d)
        if i % 2 == 0:
            x *= 2
            x = x - 9 if x > 9 else x
        total += x
    return (10 - total % 10) % 10 == int(n[9])


def clean_id(s):
    return re.sub(r"\s+", "", s or "") or None


def to_units(amount, unit):
    if amount is None:
        return None
    u = amount * C.UNITS_PER_HOUR if unit == "hours" else amount
    return int(round(u))


def requested_units(hours_per_week, per, start, end):
    """Units the treatment plan asked for, in the letter's own terms (per week, per month, or the whole period)."""
    if per == "week":
        return hours_per_week * 4
    if per == "month":
        return math.ceil(hours_per_week * 52 / 12 * 4)
    days = (end - start).days + 1 if start and end else 182
    return hours_per_week * 4 * math.ceil(days / 7)


# ------------------------------------------------------------------ answer -> record
def to_record(ans):
    """ans: the reader's answer (baseline or Claude), in the extraction schema. Code does every conversion."""
    start = parse_date(ans.get("start_date_as_printed"))
    end = parse_date(ans.get("end_date_as_printed"))
    if start and not end and ans.get("duration_days"):
        end = start + timedelta(days=int(ans["duration_days"]) - 1)
    lines = []
    for ln in ans.get("lines") or []:
        cpt = re.sub(r"\D", "", ln.get("cpt") or "")[:5]
        approved = ln.get("decision") == "approved"
        lines.append(
            {
                "cpt": cpt,
                "decision": ln.get("decision"),
                "units": to_units(ln.get("amount"), ln.get("amount_unit")) if approved else 0,
                "per": ln.get("per"),
                "quote": ln.get("quote", ""),
            }
        )
    auth = clean_id(ans.get("auth_number"))
    if ans.get("kind") == "extension" and not auth:
        auth = clean_id(ans.get("extends_auth_number"))  # an extension keeps its authorization number
    return {
        "kind": ans.get("kind"),
        "member_id": clean_id(ans.get("member_id")),
        "auth_number": auth,
        "extends_auth": clean_id(ans.get("extends_auth_number")),
        "start": start.isoformat() if start else None,
        "end": end.isoformat() if end else None,
        "provider_npi": clean_id(ans.get("servicing_provider_npi")),
        "respond_by": (parse_date(ans.get("respond_by_as_printed")) or None)
        and parse_date(ans.get("respond_by_as_printed")).isoformat(),
        "lines": lines,
        "confidence": ans.get("confidence", "high"),
        "evidence": ans.get("evidence") or {},
        "dates_printed": [ans.get("start_date_as_printed"), ans.get("end_date_as_printed")],
    }


# ------------------------------------------------------------------ checks: anything that fails goes to a person
def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def quote_found(q, text):
    q = norm(q)
    if len(q) < 4:
        return True
    return fuzz.partial_ratio(q, norm(text)) >= 80


def checks(rec, doc_id, ctx):
    """Returns a list of (check_id, message). Empty list = the record goes straight to the calendar."""
    out = []
    pt = ctx["roster"].get(rec["member_id"] or "")
    kind = rec["kind"]
    if not pt:
        out.append(
            (
                "member",
                f"Member ID {rec['member_id']} is not on the practice roster"
                if rec.get("member_id")
                else "No member ID found",
            )
        )
    if rec["confidence"] == "low":
        out.append(("confidence", "The reader marked its own answer low confidence"))
    text = ctx["ocr_text"](doc_id)
    for field, q in (rec["evidence"] or {}).items():
        if q and not quote_found(q, text):
            out.append(("quote", f"Quoted text for {field} not found on the page: “{q[:60]}”"))
    for ln in rec["lines"]:
        if ln.get("quote") and not quote_found(ln["quote"], text):
            out.append(("quote", f"Quoted text for {ln['cpt']} not found on the page: \u201c{ln['quote'][:60]}\u201d"))
    if kind in ("approval", "partial"):
        if not rec["auth_number"]:
            out.append(("auth", "An approval with no authorization number"))
        s, e = (date.fromisoformat(x) if x else None for x in (rec["start"], rec["end"]))
        if not s or not e:
            out.append(
                (
                    "dates",
                    "No authorization period found"
                    if not any(rec["dates_printed"])
                    else f"Dates did not parse: {', '.join(str(x) for x in rec['dates_printed'] if x)}",
                )
            )
        elif e < s or (e - s).days > 366 or not (date(2026, 1, 1) <= s <= date(2028, 12, 31)):
            out.append(("dates", f"Implausible period {rec['start']} to {rec['end']}"))
        approved = [ln for ln in rec["lines"] if ln["decision"] == "approved"]
        if not approved:
            out.append(("lines", "An approval with no approved service"))
        seen = set()
        for ln in rec["lines"]:
            if ln["cpt"] not in C.ABA_CODES:
                out.append(("code", f"{ln['cpt'] or 'blank'} is not an ABA code"))
            if ln["cpt"] in seen:
                out.append(("code", f"{ln['cpt']} appears twice"))
            seen.add(ln["cpt"])
            if ln["per"] not in C.PER:
                out.append(("per", f"{ln['cpt']}: no limit period"))
            if ln["decision"] == "approved":
                if not ln["units"] or ln["units"] <= 0:
                    out.append(("units", f"{ln['cpt']}: no approved amount"))
                elif ln["per"] == "week" and ln["units"] > 160:
                    out.append(("units", f"{ln['cpt']}: {ln['units']} units a week is more than 40 hours"))
                elif pt and s and e and ln["per"] in C.PER:
                    req = ctx["requests"].get(pt["patient_id"], {}).get(ln["cpt"])
                    if req and ln["units"] > requested_units(req["requested"], ln["per"], s, e):
                        out.append(
                            (
                                "units",
                                f"{ln['cpt']}: {ln['units']} units per {ln['per']} is more than the treatment plan asked for",
                            )
                        )
        if not npi_ok(rec["provider_npi"]):
            out.append(
                (
                    "npi",
                    f"Provider NPI {rec['provider_npi']} fails the NPI check digit"
                    if rec.get("provider_npi")
                    else "No provider NPI found",
                )
            )
        elif rec["provider_npi"] not in ctx["npis"]:
            out.append(("npi", f"Provider NPI {rec['provider_npi']} is not this practice or one of its BCBAs"))
    elif kind == "extension":
        old = ctx["existing"].get(rec["extends_auth"] or "")
        if not old:
            out.append(("extension", f"Extends {rec['extends_auth']}, which is not on file"))
        elif not rec["end"] or rec["end"] <= old["end"]:
            out.append(("extension", "The new end date is missing or not later than the current one"))
    elif kind == "pended":
        if any(ln["decision"] == "approved" for ln in rec["lines"]):
            out.append(("pended", "A request for information should not carry approved services"))
        if not rec["respond_by"]:
            out.append(("pended", "No respond-by date"))
    elif kind != "denial":
        out.append(("kind", f"Unknown letter type {kind}"))
    return out


# ------------------------------------------------------------------ scoring against the answer key
FIELDS = ["kind", "member_id", "auth_number", "extends_auth", "start", "end", "provider_npi", "respond_by", "lines"]


def line_key(lines):
    return sorted(
        (
            str(ln["cpt"]),
            str(ln["decision"]),
            (ln["units"] or 0) if ln["decision"] == "approved" else 0,
            str(ln["per"]) if ln["decision"] == "approved" else "",
        )
        for ln in lines
    )


def score(rec, t):
    want = {
        "kind": t["kind"],
        "member_id": t["member_id"],
        "auth_number": t["auth_number"],
        "extends_auth": t["extends_auth"],
        "start": t["start"],
        "end": t["end"],
        "provider_npi": t["provider_npi"],
        "respond_by": t["respond_by"],
        "lines": line_key(t["lines"]),
    }
    got = dict(rec)
    got["lines"] = line_key(rec["lines"])
    wrong = [f for f in FIELDS if got.get(f) != want[f]]
    return wrong


def outcome(wrong, held):
    """right: every field right and released; held: a person checks it (right or wrong); silent: wrong and released."""
    if held:
        return "held"
    return "right" if not wrong else "silent"


# ------------------------------------------------------------------ the calendar
def calendar(records, ctx):
    """One row per child with an authorization: the period, the reauth-due date, and any service the schedule
    books above the approved limit. records: {doc_id: record} for released records only."""
    rows = []
    for doc_id, rec in records.items():
        pt = ctx["roster"].get(rec["member_id"] or "")
        if not pt:
            continue
        payer = pt["payer"]
        lead = C.PAYERS[payer]["reauth_lead_days"]
        if rec["kind"] in ("approval", "partial"):
            start, end = rec["start"], rec["end"]
        elif rec["kind"] == "extension":
            old = ctx["existing"].get(rec["extends_auth"])
            start, end = old["start"], rec["end"]
        else:
            over = []
            if rec["kind"] == "denial":
                reqs = ctx["requests"].get(pt["patient_id"], {})
                over = [
                    {"cpt": c, "scheduled_h_wk": r["scheduled"], "approved_h_wk": 0.0} for c, r in sorted(reqs.items())
                ]
            rows.append(
                {
                    "doc_id": doc_id,
                    "patient_id": pt["patient_id"],
                    "name": f"{pt['first']} {pt['last']}",
                    "site": pt["site"],
                    "payer": payer,
                    "kind": rec["kind"],
                    "respond_by": rec.get("respond_by"),
                    "over_schedule": over,
                }
            )
            continue
        due = (date.fromisoformat(end) - timedelta(days=lead)).isoformat()
        over = []
        s, e = date.fromisoformat(start), date.fromisoformat(end)
        for ln in rec["lines"]:
            req = ctx["requests"].get(pt["patient_id"], {}).get(ln["cpt"])
            if not req or ln["decision"] != "approved":
                if req and ln["decision"] == "denied":
                    over.append({"cpt": ln["cpt"], "scheduled_h_wk": req["scheduled"], "approved_h_wk": 0.0})
                continue
            weeks = math.ceil(((e - s).days + 1) / 7)
            per_week = {"week": ln["units"] / 4, "month": ln["units"] / 4 * 12 / 52, "period": ln["units"] / 4 / weeks}[
                ln["per"]
            ]
            if req["scheduled"] > per_week + 0.25:  # a month is 52/12 weeks; ignore that rounding
                over.append({"cpt": ln["cpt"], "scheduled_h_wk": req["scheduled"], "approved_h_wk": round(per_week, 2)})
        rows.append(
            {
                "doc_id": doc_id,
                "patient_id": pt["patient_id"],
                "name": f"{pt['first']} {pt['last']}",
                "site": pt["site"],
                "payer": payer,
                "kind": rec["kind"],
                "auth_number": rec["auth_number"],
                "start": start,
                "end": end,
                "reauth_due": due,
                "over_schedule": over,
            }
        )
    return rows


def context():
    return {
        "roster": roster(),
        "requests": requests(),
        "existing": existing_auths(),
        "npis": practice_npis(),
        "ocr_text": ocr_text,
    }
