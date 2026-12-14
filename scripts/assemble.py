"""Score every reader against the answer key and build the outputs the page and the plan use.

    python scripts/assemble.py   -> out/results.json, out/calendar.json

Readers: the rules baseline (always), and each recorded Claude run in runs/run<N>.json (if present).
A letter is "right" when every field is right and the checks let it through, "held" when a check sends it
to a person, and "silent" when a wrong record passes every check and would land on the calendar.
"""

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ald import baseline, core  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def evaluate(answers, ctx, T):
    per = {}
    for doc_id, t in T.items():
        ans = answers.get(doc_id)
        if not ans or "error" in ans:
            per[doc_id] = {
                "outcome": "held",
                "wrong": ["no answer"],
                "checks": [["error", "No answer from the reader"]],
                "record": None,
            }
            continue
        rec = core.to_record(ans)
        held = core.checks(rec, doc_id, ctx)
        wrong = core.score(rec, t)
        per[doc_id] = {
            "outcome": core.outcome(wrong, held),
            "wrong": wrong,
            "checks": held,
            "record": rec,
            "fields_right": len(core.FIELDS) - len(wrong),
        }
    c = Counter(v["outcome"] for v in per.values())
    fields = sum(v.get("fields_right", 0) for v in per.values())
    exact = sum(1 for v in per.values() if v["record"] and not v["wrong"])
    return {
        "letters": per,
        "summary": {
            "right": c["right"],
            "held": c["held"],
            "silent": c["silent"],
            "exact_before_checks": exact,
            "held_but_right": sum(1 for v in per.values() if v["outcome"] == "held" and v["record"] and not v["wrong"]),
            "fields_right": fields,
            "fields_total": len(core.FIELDS) * len(T),
        },
    }


if __name__ == "__main__":
    ctx, T = core.context(), core.truth()
    readers = {"baseline": {d: baseline.read(core.ocr_text(d)) for d in T}}
    for f in sorted((ROOT / "runs").glob("run*.json")):
        rec = json.load(open(f))
        readers[f.stem] = rec["answers"]
    results = {name: evaluate(a, ctx, T) for name, a in readers.items()}
    (ROOT / "out").mkdir(exist_ok=True)
    json.dump(results, open(ROOT / "out" / "results.json", "w"), indent=1, sort_keys=True)
    for name, r in results.items():
        print(name, r["summary"])
    # the calendar is drawn from the first Claude run if there is one, else from the baseline
    best = "run1" if "run1" in results else "baseline"
    released = {d: v["record"] for d, v in results[best]["letters"].items() if v["outcome"] != "held" and v["record"]}
    held = {d: v["checks"] for d, v in results[best]["letters"].items() if v["outcome"] == "held"}
    cal = core.calendar(released, ctx)
    json.dump(
        {"source": best, "as_of": core.C.AS_OF, "rows": cal, "held": held},
        open(ROOT / "out" / "calendar.json", "w"),
        indent=1,
        sort_keys=True,
    )
