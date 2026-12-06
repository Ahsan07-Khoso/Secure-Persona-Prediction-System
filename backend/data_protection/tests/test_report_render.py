"""Security report rendering (PDF/CSV) from a plain dict. No database needed."""
from data_protection.report import render_csv, render_pdf

SAMPLE = {
    "title": "Security Report", "period_days": 30, "period_start": "2026-09-01T00:00+05:00",
    "period_end": "2026-10-01T00:00+05:00", "generated_by": "admin <root>",
    "summary": [("Security events", 12), ("Alerts raised", 9), ("High + critical alerts", 4), ("Open alerts (all time)", 3),
                ("Requests blocked by policy", 5), ("Accounts locked", 1), ("Failed sign-ins", 17), ("Successful sign-ins", 80),
                ("Files uploaded", 14), ("Files downloaded", 40), ("Encrypted files stored", 14), ("Alert emails sent", 4)],
    "alerts_by_severity": [("CRITICAL", 1), ("HIGH", 3), ("MEDIUM", 4), ("LOW", 1)],
    "alerts_by_status": [("NEW", 3), ("ACKNOWLEDGED", 1), ("RESOLVED", 5)],
    "events_by_rule": [("Repeated failed sign-ins", 4), ("Highly confidential access denied", 1)],
    "top_risk": [("hamza", 100, "HIGH", "Recent security events"), ("sana", 32, "GUARDED", "Account locked")],
    "recent_critical": [("01 Oct 10:15", "CRITICAL", "Unauthorised access attempt: bilal", "NEW")],
    "hygiene": [("Administrators without 2FA", 1, 2), ("Users with 2FA", 3, 9), ("Unverified email addresses", 1, 9)],
}


def test_pdf_is_a_valid_document():
    pdf = render_pdf(SAMPLE)
    assert pdf.startswith(b"%PDF-") and pdf.rstrip().endswith(b"%%EOF") and len(pdf) > 3000


def test_pdf_handles_empty_sections():
    empty = {**SAMPLE, "events_by_rule": [], "top_risk": [], "recent_critical": []}
    assert render_pdf(empty).startswith(b"%PDF-")


def test_csv_has_all_sections_and_neutralises_formulas():
    data = {**SAMPLE, "top_risk": [("=HYPERLINK(evil)", 50, "ELEVATED", "+cmd")]}
    text = render_csv(data).decode("utf-8-sig")
    for section in ("Summary", "Alerts by severity", "Events by rule", "Highest-risk users", "Security hygiene"):
        assert section in text
    assert "'=HYPERLINK(evil)" in text and "'+cmd" in text
