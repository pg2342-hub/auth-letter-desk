from datetime import date

import pytest

from ald import baseline, core


def test_parse_date_formats():
    want = date(2026, 12, 3)
    for s in ["12/03/2026", "12/03/26", "December 3, 2026", "Dec 3, 2026", "03-Dec-2026", "2026-12-03"]:
        assert core.parse_date(s) == want
    assert core.parse_date("not a date") is None
    assert core.parse_date(None) is None


def test_npi_check_digit():
    assert core.npi_ok("1234567893")  # the CMS worked example
    assert not core.npi_ok("1234567890")
    assert not core.npi_ok("12345")
    assert not core.npi_ok(None)


def test_hours_become_units():
    assert core.to_units(10, "hours") == 40
    assert core.to_units(40, "units") == 40
    assert core.to_units(None, "hours") is None


def test_end_date_from_duration():
    rec = core.to_record({"kind": "approval", "start_date_as_printed": "01/01/2027", "duration_days": 90, "lines": []})
    assert rec["end"] == "2027-03-31"


def test_denied_line_has_no_units():
    rec = core.to_record(
        {
            "kind": "partial",
            "lines": [{"cpt": "97156", "decision": "denied", "amount": 8, "amount_unit": "hours", "per": "week"}],
        }
    )
    assert rec["lines"][0]["units"] == 0


def truth_record(t):
    return {
        **t,
        "confidence": "high",
        "evidence": {},
        "dates_printed": [t["start"], t["end"]],
        "lines": [{**ln, "quote": ""} for ln in t["lines"]],
    }


@pytest.fixture(scope="module")
def ctx():
    return core.context()


def test_every_true_record_passes_its_checks(ctx):
    for doc_id, t in core.truth().items():
        assert core.checks(truth_record(t), doc_id, ctx) == [], doc_id


def test_true_record_scores_right():
    for t in core.truth().values():
        assert core.score(truth_record(t), t) == []


def test_units_above_the_request_are_held(ctx):
    doc_id, t = next((d, t) for d, t in core.truth().items() if t["kind"] == "approval")
    rec = truth_record(t)
    rec["lines"][0]["units"] = rec["lines"][0]["units"] * 3
    assert any(c[0] == "units" for c in core.checks(rec, doc_id, ctx))


def test_wrong_npi_is_held(ctx):
    doc_id, t = next((d, t) for d, t in core.truth().items() if t["kind"] == "approval")
    rec = truth_record(t)
    rec["provider_npi"] = "1234567893"
    assert any(c[0] == "npi" for c in core.checks(rec, doc_id, ctx))


def test_outcome():
    assert core.outcome([], []) == "right"
    assert core.outcome(["end"], []) == "silent"
    assert core.outcome(["end"], [("dates", "x")]) == "held"


def test_baseline_reads_a_simple_letter():
    text = "NOTICE OF APPROVAL\nMember ID: HPX123456\nAuthorization #: PA445566\nService Dates: 01/01/2027 - 06/30/2027\n97153 Adaptive behavior treatment 80 units per week"
    ans = baseline.read(text)
    assert ans["member_id"] == "HPX123456"
    assert ans["auth_number"] == "PA445566"


def test_extension_keeps_its_authorization_number():
    rec = core.to_record({"kind": "extension", "auth_number": None, "extends_auth_number": "RCA123", "lines": []})
    assert rec["auth_number"] == "RCA123"
