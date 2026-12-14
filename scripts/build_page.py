"""Build docs/index.html and docs/data/desk.json from out/results.json and out/calendar.json.

python scripts/build_page.py && python scripts/demo_chrome.py docs/index.html --repo auth-letter-desk
"""

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ald import boxes, core  # noqa: E402
from ald import config as C  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"


def main():
    res = json.load(open(ROOT / "out" / "results.json"))
    cal = json.load(open(ROOT / "out" / "calendar.json"))
    spend = json.load(open(ROOT / "out" / "spend.json")) if (ROOT / "out" / "spend.json").exists() else {"total": 0}
    play = json.load(open(ROOT / "out" / "playbook.json")) if (ROOT / "out" / "playbook.json").exists() else []
    T = core.truth()
    roster = {r["member_id"]: r for r in core.roster().values()}
    levels = json.load(open(ROOT / "data" / "pages" / "scan_levels.json"))
    claude_runs = sorted(k for k in res if k.startswith("run"))
    main_reader = claude_runs[0] if claude_runs else "baseline"
    (DOCS / "pages").mkdir(parents=True, exist_ok=True)
    letters = []
    for d, t in sorted(T.items()):
        pgs = core.pages(d)
        for p in pgs:
            shutil.copyfile(p, DOCS / "pages" / p.name)
        o = core.ocr(d)
        L = res[main_reader]["letters"][d]
        rec = L["record"] or {}
        marks = []
        ev = (rec.get("evidence") or {}) if rec else {}
        for field, q in ev.items():
            loc = boxes.locate(q, o) if q else None
            if loc:
                marks.append({"field": field, "page": loc[0], "box": loc[1]})
        for ln in rec.get("lines", []) if rec else []:
            loc = boxes.locate(ln.get("quote", ""), o) if ln.get("quote") else None
            if loc:
                marks.append({"field": ln["cpt"], "page": loc[0], "box": loc[1]})
        pt = roster.get(t["member_id"])
        letters.append(
            {
                "id": d,
                "payer": t["payer"],
                "scan": levels[d],
                "child": f"{pt['first']} {pt['last']}",
                "site": pt["site"],
                "pages": [p.name for p in pgs],
                "truth_kind": t["kind"],
                "readers": {
                    k: {
                        "outcome": res[k]["letters"][d]["outcome"],
                        "wrong": res[k]["letters"][d]["wrong"],
                        "checks": res[k]["letters"][d]["checks"],
                    }
                    for k in res
                },
                "record": {
                    kk: rec.get(kk)
                    for kk in (
                        "kind",
                        "member_id",
                        "auth_number",
                        "extends_auth",
                        "start",
                        "end",
                        "provider_npi",
                        "respond_by",
                        "lines",
                        "confidence",
                    )
                }
                if rec
                else None,
                "marks": marks,
            }
        )
    data = {
        "as_of": C.AS_OF,
        "readers": {k: res[k]["summary"] for k in res},
        "main": main_reader,
        "runs": claude_runs,
        "letters": letters,
        "calendar": cal,
        "spend": spend.get("total", 0),
        "playbook": play,
        "lead_days": {p: v["reauth_lead_days"] for p, v in C.PAYERS.items()},
    }
    (DOCS / "data").mkdir(exist_ok=True)
    (DOCS / "data" / "desk.json").write_text(json.dumps(data, separators=(",", ":")))
    tpl = (ROOT / "web" / "template.html").read_text()
    (DOCS / "index.html").write_text(tpl.replace("/*DATA*/null", json.dumps(data, separators=(",", ":"))))
    (DOCS / ".nojekyll").write_text("")
    print("page built from", main_reader)


if __name__ == "__main__":
    main()
