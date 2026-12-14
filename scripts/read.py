"""Send each letter's page images to Claude (Message Batches) and record the answers in runs/run<N>.json.
An answer is reused, never paid for twice, when the model, effort, prompt, schema and page images are unchanged.

    ANTHROPIC_API_KEY=... python scripts/read.py --runs 3 [--only L04,L17] [--label note]
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ald import claude as K  # noqa: E402
from ald import core  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def h(b):
    return hashlib.sha256(b).hexdigest()[:16]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--only", default="")
    ap.add_argument("--label", default="")
    args = ap.parse_args()
    import anthropic

    from ald.llm import params, run_batch

    client = anthropic.Anthropic()
    sys_h = h((K.MODEL + K.EFFORT + K.SYSTEM + json.dumps(K.SCHEMA, sort_keys=True)).encode())
    docs = sorted(core.truth())
    only = {x.strip() for x in args.only.split(",") if x.strip()}
    spend_f = ROOT / "out" / "spend.json"
    spend = json.loads(spend_f.read_text()) if spend_f.exists() else {"batches": [], "total": 0.0}
    for n in range(1, args.runs + 1):
        f = ROOT / "runs" / f"run{n}.json"
        rec = (
            json.loads(f.read_text())
            if f.exists()
            else {"model": K.MODEL, "effort": K.EFFORT, "answers": {}, "prompt_hash": {}}
        )
        send = []
        for d in docs:
            if only and d not in only:
                continue
            pages = core.pages(d)
            ph = h((sys_h + "".join(h(p.read_bytes()) for p in pages)).encode())
            if not only and rec["prompt_hash"].get(d) == ph and "error" not in rec["answers"].get(d, {"error": 1}):
                continue
            send.append((d, ph, params(K.MODEL, K.EFFORT, K.SYSTEM, K.SCHEMA, K.content(pages))))
        if not send:
            print(f"run{n}: nothing to send")
            continue
        out, usage, cost = run_batch(client, [(d, p) for d, _, p in send])
        for d, ph, _ in send:
            rec["answers"][d] = out.get(d, {"error": "missing"})
            rec["prompt_hash"][d] = ph
        f.parent.mkdir(exist_ok=True)
        f.write_text(json.dumps(rec, indent=1, sort_keys=True))
        spend["batches"].append({"run": n, "letters": len(send), "usage": usage, "cost": cost, "label": args.label})
        spend["total"] = round(sum(b["cost"] for b in spend["batches"]), 4)
        spend_f.parent.mkdir(exist_ok=True)
        spend_f.write_text(json.dumps(spend, indent=1))
        print(f"run{n}: {len(send)} letters, ${cost}")


if __name__ == "__main__":
    main()
