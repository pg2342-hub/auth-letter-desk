"""Make the synthetic practice and its 40 payer letters.

Writes data/roster.csv (the practice's patients), data/requests.csv (what each treatment plan asked for),
data/existing_auths.csv (authorizations already on file), data/truth.jsonl (the right answer for every letter)
and data/letters_html/<id>.html (each letter as the payer would lay it out). scripts/render.py turns the HTML
into scanned-looking page images. Everything is invented and seeded, so a rerun gives the same files.
"""

import csv
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ald import config as C  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
R = random.Random(20261214)

FIRST = "Mason Ava Liam Sofia Noah Isla Ethan Maya Lucas Zoe Owen Leah Caleb Nora Elijah Ruby Mateo Ivy Julian Hazel Aiden Clara Levi Eden".split()
LAST = "Okafor Brennan Castillo Weiss Nakamura Doyle Haddad Lindqvist Moreau Petrov Achebe Quinlan Ferreira Kowalczyk Abernathy Tanaka Delgado Osei Halloran Rios Varga Lund Mbeki Sorensen".split()
SITES = ["Brooklyn", "Queens", "Yonkers"]
PRACTICE = {
    "name": "Northbrook Behavioral Partners",
    "npi": None,
    "addr": "410 Atlantic Avenue, Suite 3, Brooklyn, NY 11217",
}
BCBAS = ["Dana Whitfield, BCBA", "Marcus Ilunga, BCBA", "Priya Raman, BCBA-D", "Tom Alvarez, BCBA", "Grace Holm, BCBA"]


def npi(seed):
    """A 10-digit number that passes the NPI check digit (Luhn with the 80840 prefix). Invented, not a real NPI."""
    base = str(random.Random(seed).randint(100000000, 199999999))
    digits = "80840" + base
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d)
        if i % 2 == 0:
            n *= 2
            n = n - 9 if n > 9 else n
        total += n
    return base + str((10 - total % 10) % 10)


PRACTICE["npi"] = npi("group")
BCBA_NPI = {b: npi(b) for b in BCBAS}


def member_id(payer):
    s = C.PAYERS[payer]["short"]
    if s == "HPHP":
        return "HPX" + "".join(R.choice("0123456789") for _ in range(9))
    if s == "LFH":
        return (
            "".join(R.choice("ABCDEFGHJKLMNPRSTUVWXYZ") for _ in range(2))
            + "".join(R.choice("0123456789") for _ in range(5))
            + R.choice("ABCDEFGHJKLMNPRSTUVWXYZ")
        )
    if s == "KMB":
        return "KMB" + "".join(R.choice("0123456789") for _ in range(10))
    if s == "SBH":
        return "".join(R.choice("0123456789") for _ in range(11))
    if s == "RCA":
        return "R" + "".join(R.choice("0123456789") for _ in range(8))
    return "UT-" + "".join(R.choice("0123456789") for _ in range(6)) + "-01"


def auth_no(payer):
    s = C.PAYERS[payer]["short"]
    d = "".join(R.choice("0123456789") for _ in range(8))
    return {
        "HPHP": f"PA{d}",
        "LFH": f"LF-2027-{d[:6]}",
        "KMB": f"KMB-A{d[:7]}",
        "SBH": f"{d}{R.randint(10, 99)}",
        "RCA": f"RCA{d[:7]}",
        "UTHF": f"UT{d[:6]}",
    }[s]


# ---------------------------------------------------------------- letter plan
# Each payer's letters: (kind, twist). Twists are the things that trip a reader up.
PLAN = {
    "Harbor Point Health Plan": [
        ("approval", ""),
        ("partial", "cut_rbt"),
        ("approval", "add_assess"),
        ("partial", "cut_rbt_deny_fam"),
        ("approval", ""),
        ("partial", "cut_bcba"),
        ("approval", "hours_in_parens"),
        ("approval", ""),
    ],
    "Lantern Family Health": [
        ("approval", "names_only"),
        ("partial", "requested_sentence"),
        ("approval", "fam_monthly"),
        ("partial", "names_only"),
        ("approval", ""),
        ("denial", ""),
    ],
    "Keystone Mutual Benefits": [
        ("approval", "replaces"),
        ("partial", "cut_rbt"),
        ("approval", ""),
        ("approval", "replaces"),
        ("partial", "cut_rbt"),
        ("approval", ""),
        ("partial", "cut_bcba"),
    ],
    "Sentinel Behavioral Health": [
        ("approval", ""),
        ("partial", "cut_rbt"),
        ("approval", ""),
        ("approval", ""),
        ("partial", "deny_fam"),
        ("approval", ""),
        ("approval", ""),
    ],
    "Riverbend Care Alliance": [
        ("pended", ""),
        ("approval", ""),
        ("extension", ""),
        ("pended", ""),
        ("extension", ""),
        ("approval", ""),
    ],
    "Union Trades Health Fund": [
        ("approval", "duration_only"),
        ("partial", "duration_only"),
        ("approval", ""),
        ("approval", "duration_only"),
        ("approval", ""),
        ("partial", "cut_rbt"),
    ],
}
# ---------------------------------------------------------------- the practice
# One child per letter: 40 children across three sites, each with the payer whose letter they get.
payers = list(C.PAYERS)
patients = []
i = 0
for payer, plan in PLAN.items():
    for _ in plan:
        p = {
            "patient_id": f"P{101 + i}",
            "first": FIRST[i % 24],
            "last": LAST[(i * 7 + i // 24) % 24],
            "dob": date(2016 + R.randint(0, 7), R.randint(1, 12), R.randint(1, 28)).isoformat(),
            "payer": payer,
            "member_id": member_id(payer),
            "site": SITES[i % 3],
            "bcba": BCBAS[i % 5],
        }
        patients.append(p)
        i += 1

requests = {}
for p in patients:
    rbt = R.choice([10, 12, 15, 18, 20, 20, 25, 25, 30, 30, 35])
    bcba = R.choice([2, 3, 3, 4, 5, 6])
    fam = R.choice([1, 1, 2])
    requests[p["patient_id"]] = {"97153": rbt, "97155": bcba, "97156": fam}

by_payer = {pa: [p for p in patients if p["payer"] == pa] for pa in payers}
existing = []  # authorizations already on file (for extensions and for "replaces" letters)
letters = []
n = 0
for payer, plan in PLAN.items():
    pts = by_payer[payer]
    for k, (kind, twist) in enumerate(plan):
        n += 1
        p = pts[k]
        req = requests[p["patient_id"]]
        start = date(2026, 12, 1) + timedelta(days=R.randint(0, 75))
        length = 182 if C.PAYERS[payer]["short"] != "UTHF" else 180
        end = start + timedelta(days=length - 1)
        letter_date = start - timedelta(days=R.randint(3, 12))
        servicing = "group" if C.PAYERS[payer]["short"] in ("HPHP", "SBH", "RCA") else "bcba"
        t = {
            "doc_id": f"L{n:02d}",
            "payer": payer,
            "kind": kind,
            "twist": twist,
            "patient_id": p["patient_id"],
            "member_id": p["member_id"],
            "member_name": f"{p['first']} {p['last']}",
            "dob": p["dob"],
            "letter_date": letter_date.isoformat(),
            "auth_number": None,
            "extends_auth": None,
            "start": None,
            "end": None,
            "provider_npi": PRACTICE["npi"] if servicing == "group" else BCBA_NPI[p["bcba"]],
            "lines": [],
            "respond_by": None,
            "requesting": p["bcba"],
        }
        if kind == "pended":
            t["respond_by"] = (letter_date + timedelta(days=14)).isoformat()
            t["requested"] = req
        elif kind == "extension":
            old = auth_no(payer)
            old_start = date(2026, 6, 1) + timedelta(days=R.randint(0, 30))
            old_end = old_start + timedelta(days=181)
            existing.append(
                {
                    "auth_number": old,
                    "patient_id": p["patient_id"],
                    "payer": payer,
                    "start": old_start.isoformat(),
                    "end": old_end.isoformat(),
                }
            )
            t["extends_auth"] = old
            t["auth_number"] = old
            t["start"] = old_start.isoformat()
            t["end"] = (old_end + timedelta(days=R.choice([30, 45, 60]))).isoformat()
            t["old_end"] = old_end.isoformat()
        else:
            t["auth_number"] = auth_no(payer)
            t["start"], t["end"] = start.isoformat(), end.isoformat()
            per = {"HPHP": "period", "LFH": "week", "KMB": "week", "SBH": "month", "RCA": "week", "UTHF": "period"}[
                C.PAYERS[payer]["short"]
            ]
            weeks = 26
            lines = []
            for code, hrs in req.items():
                req_h, app_h, decision = hrs, hrs, "approved"
                if kind == "denial":
                    decision = "denied"
                if code == "97153" and twist.startswith("cut_rbt"):
                    app_h = max(8, hrs - R.choice([5, 10]))
                if code == "97155" and twist == "cut_bcba":
                    app_h = max(1, hrs - 2)
                if code == "97156" and twist in ("cut_rbt_deny_fam", "deny_fam"):
                    decision = "denied"
                if (
                    kind == "partial"
                    and twist in ("requested_sentence", "names_only", "duration_only")
                    and code == "97153"
                ):
                    app_h = max(8, hrs - 5)
                line_per = per
                if code == "97156" and twist == "fam_monthly":
                    line_per = "month"
                    app_h = req_h = hrs * 4  # hours per month

                def units(h, pp, code=code):
                    if pp == "week":
                        return h * 4
                    if pp == "month":
                        # Sentinel writes monthly units from weekly hours (52 weeks / 12 months); Lantern's family line is already hours per month
                        return h * 4 if (code == "97156" and twist == "fam_monthly") else round(h * 52 / 12 * 4)
                    return h * 4 * weeks

                lines.append(
                    {
                        "cpt": code,
                        "decision": decision,
                        "units": 0 if decision == "denied" else units(app_h, line_per),
                        "per": line_per,
                        "req_units": units(req_h, line_per),
                        "app_hours": app_h,
                        "req_hours": req_h,
                    }
                )
            if twist == "add_assess":
                lines.insert(
                    0,
                    {
                        "cpt": "97151",
                        "decision": "approved",
                        "units": 32,
                        "per": "period",
                        "req_units": 32,
                        "app_hours": 8,
                        "req_hours": 8,
                    },
                )
            t["lines"] = lines
            if twist == "replaces":
                old = auth_no(payer)
                existing.append(
                    {
                        "auth_number": old,
                        "patient_id": p["patient_id"],
                        "payer": payer,
                        "start": (start - timedelta(days=182)).isoformat(),
                        "end": (start - timedelta(days=1)).isoformat(),
                    }
                )
                t["replaces"] = old
        if kind == "denial":  # a denial letter prints no authorization number or dates
            t["auth_number"], t["start"], t["end"] = None, None, None
        if kind in ("pended", "extension"):  # neither letter prints a provider NPI or service lines
            t["provider_npi"] = None
        if (
            kind == "extension"
        ):  # the letter gives the new end date only; the start is on the authorization already on file
            t["start"] = None
        letters.append(t)

# ---------------------------------------------------------------- write data
(ROOT / "data").mkdir(exist_ok=True)
with open(ROOT / "data" / "roster_SYNTHETIC.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(patients[0]))
    w.writeheader()
    w.writerows(patients)
with open(ROOT / "data" / "requests_SYNTHETIC.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["patient_id", "cpt", "requested_hours_per_week", "scheduled_hours_per_week"])
    for pid, req in requests.items():
        for code, h in req.items():
            # the invented schedule books exactly what the treatment plan requested, so any cut shows up as hours above approval
            w.writerow([pid, code, h, h])
with open(ROOT / "data" / "existing_auths_SYNTHETIC.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["auth_number", "patient_id", "payer", "start", "end"])
    w.writeheader()
    w.writerows(existing)
with open(ROOT / "data" / "truth.jsonl", "w") as f:
    for t in letters:
        f.write(json.dumps(t) + "\n")
json.dump({"practice": PRACTICE, "bcba_npi": BCBA_NPI}, open(ROOT / "data" / "practice_SYNTHETIC.json", "w"), indent=1)
print(len(letters), "letters,", len(patients), "patients,", len(existing), "existing auths")
