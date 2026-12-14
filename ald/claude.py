"""The Claude step: read the page images of one letter and return what is printed, field by field, with the
exact words each answer came from. Claude reads; code does the arithmetic (hours to units, days to an end
date) and every check in ald/core.py runs before a record reaches the calendar."""

import base64

from . import config as C

MODEL = "claude-opus-5-5"
EFFORT = "medium"

CODES = "\n".join(f"- {k}: {v}" for k, v in C.ABA_CODES.items())

SYSTEM = f"""You read letters that health plans send to an applied behavior analysis (ABA) practice about prior authorization requests. The pages are scans or faxes, so some text may be skewed, speckled or stamped over. You read one letter at a time (all of its pages) and report exactly what it says. You do not calculate, convert or fill in anything the letter does not print.

What kind of letter it is (kind):
- approval: the plan approved every service that was requested, as requested.
- partial: the plan approved the request but cut at least one service below what was asked, or denied at least one service while approving others. Words like "modified", "reduced", "approved part of", "in part", or a requested column larger than the approved column mean partial.
- denial: nothing was approved.
- pended: the plan has not decided and asks for more information by a date. A pended letter has no service lines even if it repeats what was requested.
- extension: the plan moves the end date of an authorization that already exists. It has no service lines; give the existing authorization number in extends_auth_number and the new end date in end_date_as_printed.

ABA service codes (all billed in 15-minute units). Some letters name the service without the code; map the name to its code:
{CODES}

Fields:
- member_id: the member, subscriber or participant ID exactly as printed (not the date of birth, not a phone or reference number).
- auth_number: the authorization or approval number this letter issues or refers to. Some forms also print a call reference number; that is not the authorization number. For a letter that "replaces" an older authorization, auth_number is the new one. Null when the letter prints none.
- start_date_as_printed / end_date_as_printed: the authorization period, copied character for character as printed (e.g. "01/04/2027", "January 4, 2027", "04-Jan-2027", "01/04/27"). Not the letter date, not a date of birth, not a respond-by date. If the letter gives a start date and a number of days instead of an end date, leave end_date_as_printed null and put the number in duration_days.
- servicing_provider_npi: the NPI of the provider the authorization is issued to. When a letter lists both a servicing provider and a requesting provider, take the servicing one. When it prints a single provider NPI, take that one. Null when none is printed.
- respond_by_as_printed: for a pended letter, the date the information is due, as printed.
- lines: one per service the letter decides on. decision approved or denied. amount: the APPROVED amount as a number exactly as printed (never the requested amount); null for a denied line. amount_unit: "units" or "hours", whichever the letter uses for that amount. per: "week" if the limit is per week, "month" if per month, "period" if it is a total for the whole authorization period. If a letter prints both units and hours for the same line, report the units. quote: the shortest exact text from the page that shows this line's decision and amount.
- evidence: for member_id, auth_number, dates and provider_npi, the shortest exact text from the page each answer was read from (e.g. "Member ID: HPX123456789"). Copy it as printed. Use an empty string when the field is null.
- confidence: high when every field was clearly legible; medium when you had to work to read something but are fairly sure; low when any field you returned might be misread (a smudged digit, a stamp over a number). Say what in notes.
"""

LINE = {
    "type": "object",
    "properties": {
        "cpt": {"type": "string"},
        "decision": {"type": "string", "enum": ["approved", "denied"]},
        "amount": {"type": ["number", "null"]},
        "amount_unit": {"type": "string", "enum": ["units", "hours"]},
        "per": {"type": "string", "enum": C.PER},
        "quote": {"type": "string"},
    },
    "required": ["cpt", "decision", "amount", "amount_unit", "per", "quote"],
    "additionalProperties": False,
}
SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": C.KINDS},
        "member_id": {"type": ["string", "null"]},
        "auth_number": {"type": ["string", "null"]},
        "extends_auth_number": {"type": ["string", "null"]},
        "start_date_as_printed": {"type": ["string", "null"]},
        "end_date_as_printed": {"type": ["string", "null"]},
        "duration_days": {"type": ["integer", "null"]},
        "servicing_provider_npi": {"type": ["string", "null"]},
        "respond_by_as_printed": {"type": ["string", "null"]},
        "lines": {"type": "array", "items": LINE},
        "evidence": {
            "type": "object",
            "properties": {k: {"type": "string"} for k in ("member_id", "auth_number", "dates", "provider_npi")},
            "required": ["member_id", "auth_number", "dates", "provider_npi"],
            "additionalProperties": False,
        },
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "notes": {"type": "string"},
    },
    "required": [
        "kind",
        "member_id",
        "auth_number",
        "extends_auth_number",
        "start_date_as_printed",
        "end_date_as_printed",
        "duration_days",
        "servicing_provider_npi",
        "respond_by_as_printed",
        "lines",
        "evidence",
        "confidence",
        "notes",
    ],
    "additionalProperties": False,
}


def content(page_paths):
    blocks = []
    for i, p in enumerate(page_paths, 1):
        blocks.append({"type": "text", "text": f"Page {i} of {len(page_paths)}:"})
        blocks.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/png",
                    "data": base64.standard_b64encode(p.read_bytes()).decode(),
                },
            }
        )
    blocks.append({"type": "text", "text": "Read this letter and return the fields."})
    return blocks
