"""Lay out each letter the way its (invented) payer would. Six layouts, so no single template fits them all.

python scripts/letters.py   -> data/letters_html/<doc_id>.p<page>.html
"""

import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ald import config as C  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "letters_html"
PR = json.load(open(ROOT / "data" / "practice_SYNTHETIC.json"))["practice"]
BCBA_NPI = json.load(open(ROOT / "data" / "practice_SYNTHETIC.json"))["bcba_npi"]

BASE = """<!doctype html><html><head><meta charset="utf-8"><style>
@page{size:816px 1056px;margin:0}
html,body{margin:0;width:816px;height:1056px;background:#fff;color:#111}
body{font:13px/1.45 %s;padding:56px 64px;box-sizing:border-box;position:relative}
table{border-collapse:collapse;width:100%%}
td,th{text-align:left;vertical-align:top}
.small{font-size:11px;color:#333}
%s
</style></head><body>%s</body></html>"""


def d(iso, style):
    x = date.fromisoformat(iso)
    if style == "mdy":
        return x.strftime("%m/%d/%Y")
    if style == "long":
        return x.strftime("%B %-d, %Y")
    if style == "dmy":
        return x.strftime("%d-%b-%Y")
    if style == "mdy2":
        return x.strftime("%m/%d/%y")
    return iso


def name(code):
    return C.ABA_CODES[code]


def hrs(h):
    return f"{h:g} hour" + ("" if h == 1 else "s")


# ------------------------------------------------------------------ Harbor Point: table with requested and approved
def harbor(t, p):
    rows = ""
    for ln in t["lines"]:
        app = "0" if ln["decision"] == "denied" else f"{ln['units']:,}"
        if t["twist"] == "hours_in_parens" and ln["decision"] != "denied":
            app += f" ({ln['app_hours'] * 26:g} hrs)"
        status = (
            "Denied" if ln["decision"] == "denied" else ("Approved" if ln["units"] == ln["req_units"] else "Modified")
        )
        rows += f"<tr><td>{ln['cpt']}</td><td>{name(ln['cpt'])}</td><td>{ln['req_units']:,}</td><td>{app}</td><td>{status}</td></tr>"
    deny = ""
    if any(ln["decision"] == "denied" for ln in t["lines"]):
        deny = "<p><b>Reason for denial (97156):</b> The submitted treatment plan does not document caregiver goals or a caregiver training schedule. You may submit additional information or request a peer-to-peer review within 30 days.</p>"
    mod = ""
    if t["kind"] == "partial" and not deny:
        mod = "<p>Some services were approved at fewer units than requested, based on the clinical information submitted and the member's documented availability for treatment.</p>"
    body = f"""
<div style="display:flex;justify-content:space-between;border-bottom:3px solid #1d3b5c;padding-bottom:10px">
<div><div style="font:700 22px Georgia;color:#1d3b5c">Harbor Point Health Plan</div><div class="small">Utilization Management Department &middot; PO Box 4410, Albany, NY 12204</div></div>
<div class="small" style="text-align:right">Phone 1-800-555-0142<br>Fax 1-800-555-0177</div></div>
<p style="margin-top:22px">{d(t["letter_date"], "mdy")}</p>
<p>{PR["name"]}<br>{PR["addr"]}</p>
<p style="font-weight:700;font-size:15px">NOTICE OF PRIOR AUTHORIZATION DETERMINATION</p>
<table style="width:auto"><tr><td style="padding-right:24px">Member:</td><td>{p["first"]} {p["last"]}</td></tr>
<tr><td>Member ID:</td><td>{t["member_id"]}</td></tr><tr><td>Date of Birth:</td><td>{d(t["dob"], "mdy")}</td></tr>
<tr><td>Authorization #:</td><td>{t["auth_number"]}</td></tr>
<tr><td>Servicing Provider:</td><td>{PR["name"]} (NPI {PR["npi"]})</td></tr>
<tr><td>Requesting Provider:</td><td>{t["requesting"]} (NPI {BCBA_NPI[t["requesting"]]})</td></tr>
<tr><td>Service Dates:</td><td>{d(t["start"], "mdy")} - {d(t["end"], "mdy")}</td></tr></table>
<p>We have reviewed the request for Applied Behavior Analysis services. Units are 15 minutes each and are approved for the full service period shown above.</p>
<table style="border:1px solid #444"><tr style="background:#e5e9ee"><th style="padding:5px">Code</th><th>Description</th><th>Requested Units</th><th>Approved Units</th><th>Status</th></tr>{rows.replace("<td>", '<td style="padding:5px;border-top:1px solid #999">')}</table>
{mod}{deny}
<p>This approval is not a guarantee of payment. Benefits are subject to the member's eligibility and plan terms on the date of service.</p>
<p>Sincerely,<br><br>Utilization Management, Behavioral Health Services</p>"""
    return [BASE % ("Arial, Helvetica, sans-serif", "", body)]


# ------------------------------------------------------------------ Lantern: prose letter, hours per week
def lantern(t, p):
    named = t["twist"] == "names_only"
    sentences = []
    for ln in t["lines"]:
        label = name(ln["cpt"]).lower() if named else f"{name(ln['cpt']).lower()} ({ln['cpt']})"
        if ln["decision"] == "denied":
            sentences.append(f"We denied {label}.")
            continue
        if ln["per"] == "month":
            sentences.append(f"{hrs(ln['app_hours'])} per month of {label}")
        elif t["twist"] == "requested_sentence" and ln["app_hours"] != ln["req_hours"]:
            sentences.append(
                f"{hrs(ln['app_hours'])} per week of {label} (your provider asked for {ln['req_hours']:g} hours per week; we approved fewer hours because the treatment plan shows school attendance on weekdays until 3 p.m.)"
            )
        else:
            sentences.append(f"{hrs(ln['app_hours'])} per week of {label}")
    if t["kind"] == "denial":
        decision = f"""<p>We reviewed your provider's request for applied behavior analysis (ABA) services. <b>We denied this request.</b> The records sent to us do not include a current diagnostic evaluation by a qualified professional, which your plan requires before ABA treatment can start.</p>
<p>The services we denied are: {", ".join(name(ln["cpt"]).lower() + " (" + ln["cpt"] + ")" for ln in t["lines"])}.</p>
<p>You or your provider can ask for an appeal within 60 days of the date of this letter.</p>"""
    else:
        word = "approved part of" if t["kind"] == "partial" else "approved"
        decision = f"""<p>We reviewed your provider's request for applied behavior analysis (ABA) services and we <b>{word}</b> the request. Your authorization number is <b>{t["auth_number"]}</b>.</p>
<p>The approval starts on {d(t["start"], "long")} and ends on {d(t["end"], "long")}. We approved: {"; ".join(sentences)}.</p>
<p>These services are approved for {t["requesting"].split(",")[0]} and the team at {PR["name"]}.</p>"""
    body = f"""
<div style="text-align:center;margin-bottom:18px"><div style="font:600 24px 'Trebuchet MS',sans-serif;color:#7a4b00">Lantern Family Health</div>
<div class="small">A Medicaid Managed Care Plan &middot; 88 Water Street, New York, NY 10004 &middot; Member Services 1-855-555-0190</div></div>
<p>{d(t["letter_date"], "long")}</p>
<p>To the parent or guardian of<br>{p["first"]} {p["last"]}<br>Member ID: {t["member_id"]}<br>Date of birth: {d(t["dob"], "long")}</p>
<p style="font-weight:700">Notice of Action: Your request for ABA services</p>
<p>Dear Parent or Guardian,</p>
{decision}
<p>Provider: {t["requesting"].split(",")[0]}, NPI {t["provider_npi"]}</p>
<p>If you have questions about this letter, please call Member Services. You have the right to ask for a fair hearing. Help is available in other languages at no cost.</p>
<p>Sincerely,<br>Lantern Family Health Utilization Review</p>"""
    return [BASE % ("'Times New Roman', serif", "", body)]


# ------------------------------------------------------------------ Keystone: two pages, services on page 2
def keystone(t, p):
    rep = (
        f"<p>This authorization replaces authorization {t['replaces']}, which ends the day before the new period begins.</p>"
        if t.get("replaces")
        else ""
    )
    p1 = f"""
<div style="font:700 20px Verdana;letter-spacing:.04em">KEYSTONE MUTUAL BENEFITS</div><div class="small">Care Review Services &middot; 1200 Market St, Philadelphia, PA 19107</div>
<hr><p>Date: {d(t["letter_date"], "dmy")}</p>
<p>Provider: {t["requesting"]}<br>NPI: {t["provider_npi"]}<br>c/o {PR["name"]}</p>
<p>RE: Authorization {t["auth_number"]}<br>Patient: {p["last"].upper()}, {p["first"].upper()} &nbsp; DOB {d(t["dob"], "dmy")}<br>Subscriber ID: {t["member_id"]}</p>
<p>Keystone Mutual Benefits has completed its review of the request for behavioral health treatment. The determination for each requested service is listed on page 2 of this letter.</p>
<p>Authorized period: {d(t["start"], "dmy")} through {d(t["end"], "dmy")}.</p>{rep}
<p>Units are 15 minutes. Weekly units may not be carried over to a later week. Claims for units above the weekly limit will be denied.</p>
<p class="small" style="position:absolute;bottom:40px">Page 1 of 2</p>"""
    rows = "".join(
        f"<tr><td style='padding:6px;border:1px solid #555'>{ln['cpt']}</td><td style='padding:6px;border:1px solid #555'>{name(ln['cpt'])}</td><td style='padding:6px;border:1px solid #555'>{ln['req_hours'] * 4}</td><td style='padding:6px;border:1px solid #555'>{'-' if ln['decision'] == 'denied' else ln['units']}</td><td style='padding:6px;border:1px solid #555'>{'DENIED' if ln['decision'] == 'denied' else 'AUTHORIZED'}</td></tr>"
        for ln in t["lines"]
    )
    p2 = f"""<div class="small">Authorization {t["auth_number"]} &middot; {p["last"].upper()}, {p["first"].upper()}</div>
<p style="font-weight:700;margin-top:20px">SERVICE DETERMINATION</p>
<table><tr style="background:#ddd"><th style="padding:6px;border:1px solid #555">CPT</th><th style="padding:6px;border:1px solid #555">Service</th><th style="padding:6px;border:1px solid #555">Units/Week Requested</th><th style="padding:6px;border:1px solid #555">Units/Week Authorized</th><th style="padding:6px;border:1px solid #555">Determination</th></tr>{rows}</table>
<p>{"Units for one or more services were reduced after clinical review." if t["kind"] == "partial" else "All requested services were authorized as submitted."}</p>
<p>Questions: Care Review Services, 1-888-555-0123, option 4.</p>
<p class="small" style="position:absolute;bottom:40px">Page 2 of 2</p>"""
    return [BASE % ("Verdana, sans-serif", "", p1), BASE % ("Verdana, sans-serif", "", p2)]


# ------------------------------------------------------------------ Sentinel: dense form, monthly units, two auth-like numbers
def sentinel(t, p):
    mods = {"97153": "HM", "97155": "HO", "97156": "HO"}
    rows = "".join(
        f"<tr><td>{ln['cpt']}-{mods[ln['cpt']]}</td><td>{'0' if ln['decision'] == 'denied' else ln['units']}</td><td>MONTH</td><td>{'DN' if ln['decision'] == 'denied' else 'AP'}</td></tr>"
        for ln in t["lines"]
    )
    ref = "".join(str((int(c) * 7) % 10) for c in t["auth_number"][:9])
    deny = (
        "<p>DN REASON 97156: CAREGIVER PARTICIPATION NOT DOCUMENTED. RECONSIDERATION AVAILABLE WITHIN 30 DAYS.</p>"
        if any(ln["decision"] == "denied" for ln in t["lines"])
        else ""
    )
    body = f"""
<div style="border:2px solid #000;padding:8px 12px;display:flex;justify-content:space-between"><b style="font-size:16px">SENTINEL BEHAVIORAL HEALTH</b><span>AUTHORIZATION CONFIRMATION</span></div>
<table style="margin-top:14px;font-size:12px" class="f">
<tr><td>PRINT DATE</td><td>{d(t["letter_date"], "mdy2")}</td><td>CALL REF #</td><td>{ref}</td></tr>
<tr><td>MEMBER</td><td>{p["last"].upper()}, {p["first"].upper()}</td><td>MBR ID</td><td>{t["member_id"]}</td></tr>
<tr><td>DOB</td><td>{d(t["dob"], "mdy2")}</td><td>PLAN</td><td>COMMERCIAL BH CARVE-OUT</td></tr>
<tr><td>AUTH #</td><td><b>{t["auth_number"]}</b></td><td>STATUS</td><td>{"PARTIAL" if t["kind"] == "partial" else "APPROVED"}</td></tr>
<tr><td>EFF</td><td>{d(t["start"], "mdy2")}</td><td>EXP</td><td>{d(t["end"], "mdy2")}</td></tr>
<tr><td>SVC PROV</td><td>{PR["name"].upper()}</td><td>SVC NPI</td><td>{PR["npi"]}</td></tr>
<tr><td>REQ PROV</td><td>{t["requesting"].upper()}</td><td>REQ NPI</td><td>{BCBA_NPI[t["requesting"]]}</td></tr></table>
<p style="margin-top:16px">SERVICE LINES (UNITS = 15 MIN; LIMIT APPLIES PER CALENDAR MONTH)</p>
<table class="f" style="width:60%"><tr><th>PROC-MOD</th><th>UNITS</th><th>PER</th><th>DEC</th></tr>{rows}</table>
{deny}
<p>REAUTH REQUESTS MUST BE RECEIVED NO LATER THAN 21 DAYS BEFORE EXP DATE. UNUSED UNITS EXPIRE AT MONTH END.</p>
<p>THIS IS NOT A GUARANTEE OF PAYMENT.</p>"""
    css = ".f td,.f th{border:1px solid #000;padding:4px 6px;font-family:'Courier New',monospace}"
    return [BASE % ("'Courier New', monospace", css, body)]


# ------------------------------------------------------------------ Riverbend: pends, extensions, approvals
def riverbend(t, p):
    head = f"""<div style="font:600 21px Georgia;color:#14532d">Riverbend Care Alliance</div><div class="small">Behavioral Health Utilization Review &middot; 500 Riverside Drive, Yonkers, NY 10701</div><hr>
<p>{d(t["letter_date"], "long")}</p><p>{PR["name"]}<br>Attn: {t["requesting"]}<br>{PR["addr"]}</p>
<p>Member: {p["first"]} {p["last"]} &nbsp;&nbsp; ID: {t["member_id"]} &nbsp;&nbsp; DOB: {d(t["dob"], "mdy")}</p>"""
    if t["kind"] == "pended":
        req = t["requested"]
        body = (
            head
            + f"""<p style="font-weight:700">REQUEST FOR ADDITIONAL INFORMATION</p>
<p>We received your request for ABA services for the member above: {req["97153"]} hours per week of 97153, {req["97155"]} hours per week of 97155 and {req["97156"]} hour{"s" if req["97156"] > 1 else ""} per week of 97156. We cannot make a decision yet.</p>
<p>Please send the following by {d(t["respond_by"], "long")}: (1) the most recent standardized assessment scores, and (2) a signed parent participation agreement.</p>
<p>If we do not receive this information by that date, the request will be reviewed with the information on file, which may result in a denial. No authorization has been issued for this request.</p>
<p>Fax documents to 1-866-555-0150 and include reference number {t["doc_id"]}-{t["member_id"][-4:]}.</p>"""
        )
    elif t["kind"] == "extension":
        body = (
            head
            + f"""<p style="font-weight:700">AUTHORIZATION EXTENSION</p>
<p>Authorization {t["extends_auth"]}, which was set to end on {d(t["old_end"], "mdy")}, has been extended. The new end date is {d(t["end"], "mdy")}. All services and unit limits on the authorization stay the same.</p>
<p>This extension gives time to complete the updated assessment. A reauthorization request with the new treatment plan is still required before the new end date.</p>"""
        )
    else:
        rows = "".join(
            f"<li>{ln['cpt']} {name(ln['cpt'])}: {ln['units']} units per week ({hrs(ln['app_hours'])})</li>"
            for ln in t["lines"]
        )
        body = (
            head
            + f"""<p style="font-weight:700">AUTHORIZATION APPROVED</p>
<p>Authorization number {t["auth_number"]} is approved from {d(t["start"], "mdy")} to {d(t["end"], "mdy")} for servicing provider {PR["name"]} (NPI {PR["npi"]}).</p>
<ul>{rows}</ul><p>Units are 15 minutes. Weekly limits apply.</p>"""
        )
    body += "<p>Riverbend Care Alliance, Utilization Review</p>"
    return [BASE % ("Georgia, serif", "", body)]


# ------------------------------------------------------------------ Union Trades: fax cover + letter, duration in days
def union(t, p):
    cover = f"""<div style="border:3px double #000;padding:18px"><div style="font:700 30px Arial">FAX</div>
<table style="margin-top:12px;font-size:15px"><tr><td style="width:120px">To:</td><td>{PR["name"]}</td></tr><tr><td>From:</td><td>Union Trades Health Fund, Medical Management</td></tr>
<tr><td>Date:</td><td>{d(t["letter_date"], "mdy")}</td></tr><tr><td>Pages:</td><td>2 (including cover)</td></tr><tr><td>Re:</td><td>ABA determination, {p["first"]} {p["last"]}</td></tr></table></div>
<p style="margin-top:24px">CONFIDENTIALITY NOTICE: This fax contains protected health information. If you received it in error, call 1-877-555-0166 and destroy all copies.</p>"""
    dur = t["twist"] == "duration_only"
    days = (date.fromisoformat(t["end"]) - date.fromisoformat(t["start"])).days + 1
    period = (
        f"for {days} days beginning {d(t['start'], 'mdy')}"
        if dur
        else f"from {d(t['start'], 'mdy')} through {d(t['end'], 'mdy')}"
    )
    rows = "".join(
        f"<tr><td style='padding:4px 8px'>{ln['cpt']}</td><td style='padding:4px 8px'>{ln['units']:,} units total</td><td style='padding:4px 8px'>(about {ln['app_hours']:g} hrs/wk)</td></tr>"
        for ln in t["lines"]
    )
    letter = f"""<div style="font:700 18px Arial">UNION TRADES HEALTH FUND</div><div class="small">Medical Management &middot; 25 Union Square West, New York, NY 10003</div><hr>
<p>{d(t["letter_date"], "mdy")}</p><p>Re: {p["first"]} {p["last"]}, Participant ID {t["member_id"]}</p>
<p>The Fund has {"approved in part" if t["kind"] == "partial" else "approved"} the request for applied behavior analysis submitted by {t["requesting"]} (NPI {t["provider_npi"]}).</p>
<p>Approval number {t["auth_number"]} is valid {period}.</p>
<table>{rows}</table>
{"<p>The Fund approved fewer hours of 97153 than requested. The plan document limits combined ABA services to the hours shown.</p>" if t["kind"] == "partial" else ""}
<p>Total units may be used at any pace during the approval period.</p><p>Medical Management Department</p>"""
    return [BASE % ("Arial, sans-serif", "", cover), BASE % ("Arial, sans-serif", "", letter)]


LAYOUT = {"HPHP": harbor, "LFH": lantern, "KMB": keystone, "SBH": sentinel, "RCA": riverbend, "UTHF": union}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    roster = {r["patient_id"]: r for r in csv.DictReader(open(ROOT / "data" / "roster_SYNTHETIC.csv"))}
    n = 0
    for line in open(ROOT / "data" / "truth.jsonl"):
        t = json.loads(line)
        pages = LAYOUT[C.PAYERS[t["payer"]]["short"]](t, roster[t["patient_id"]])
        for i, h in enumerate(pages, 1):
            (OUT / f"{t['doc_id']}.p{i}.html").write_text(h)
            n += 1
    print(n, "pages")
    _ = timedelta
