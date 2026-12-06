"""
Downloadable security report for administrators (PDF or CSV).

`collect(days)` gathers the numbers from the database; `render_pdf` / `render_csv` only format a
plain dict, so the layout is tested without a database.
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta

SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]


def collect(days: int, *, generated_by: str, viewer=None) -> dict:
    """Report numbers, limited to the viewer's organisation (platform operators: all organisations)."""
    from django.contrib.auth import get_user_model
    from django.db.models import Count
    from django.utils import timezone

    from activity.models import ActivityLog
    from alerts.models import Alert
    from common.choices import ActionTaken, ActivityAction, AlertStatus
    from files.models import ProtectedFile
    from notifications.models import EmailKind, EmailLog

    from common.tenancy import tenant_filter

    from .models import SecurityEvent
    from .risk import ranked_users

    def scoped(qs):
        return tenant_filter(qs, viewer) if viewer is not None else qs

    now = timezone.now()
    since = now - timedelta(days=days)
    User = get_user_model()
    events = scoped(SecurityEvent.objects.filter(timestamp__gte=since))
    alerts = scoped(Alert.objects.filter(created_at__gte=since))
    logs = scoped(ActivityLog.objects.filter(timestamp__gte=since))
    users = scoped(User.objects.all())
    org = getattr(viewer, "organization", None) if viewer is not None and getattr(viewer, "organization_id", None) else None
    by_severity = dict(alerts.values_list("severity").annotate(n=Count("id")))
    by_status = dict(alerts.values_list("status").annotate(n=Count("id")))
    by_rule = list(events.values("rule__code", "rule__name").annotate(events=Count("id")).order_by("-events")[:10])
    admins = users.filter(role="ADMIN", is_active=True)
    return {
        "title": f"Security Report - {org.name}" if org else "Security Report",
        "period_days": days,
        "period_start": since.isoformat(timespec="minutes"),
        "period_end": now.isoformat(timespec="minutes"),
        "generated_by": generated_by,
        "summary": [
            ("Security events", events.count()),
            ("Alerts raised", alerts.count()),
            ("High + critical alerts", alerts.filter(severity__in=["HIGH", "CRITICAL"]).count()),
            ("Open alerts (all time)", scoped(Alert.objects.exclude(status=AlertStatus.RESOLVED)).count()),
            ("Requests blocked by policy", events.filter(action_taken=ActionTaken.BLOCKED).count()),
            ("Accounts locked", events.filter(action_taken=ActionTaken.ACCOUNT_LOCKED).count()),
            ("Failed sign-ins", logs.filter(action=ActivityAction.LOGIN_FAILED).count()),
            ("Successful sign-ins", logs.filter(action=ActivityAction.LOGIN).count()),
            ("Files uploaded", logs.filter(action=ActivityAction.FILE_UPLOAD, status_code=201).count()),
            ("Files downloaded", logs.filter(action=ActivityAction.FILE_DOWNLOAD).count()),
            ("Encrypted files stored", scoped(ProtectedFile.objects.exclude(encryption="")).count()),
            ("Alert emails sent", scoped(EmailLog.objects.filter(kind=EmailKind.SECURITY_ALERT, created_at__gte=since, status="SENT")).count()),
        ],
        "alerts_by_severity": [(s, by_severity.get(s, 0)) for s in SEVERITIES],
        "alerts_by_status": [(s, by_status.get(s, 0)) for s in ("NEW", "ACKNOWLEDGED", "RESOLVED")],
        "events_by_rule": [(r["rule__name"] or r["rule__code"] or "Policy decision", r["events"]) for r in by_rule],
        "top_risk": [(r["user"]["username"], r["score"], r["band"], (r["factors"][0]["factor"] if r["factors"] else ""))
                     for r in ranked_users(10, viewer=viewer)],
        "recent_critical": [(timezone.localtime(a.created_at).strftime("%d %b %H:%M"), a.severity, a.title[:70], a.status)
                            for a in alerts.filter(severity__in=["HIGH", "CRITICAL"]).order_by("-created_at")[:15]],
        "hygiene": [
            ("Administrators without 2FA", admins.filter(mfa_enabled=False).count(), admins.count()),
            ("Users with 2FA", users.filter(is_active=True, mfa_enabled=True).count(), users.filter(is_active=True).count()),
            ("Unverified email addresses", users.filter(is_active=True, email_verified=False).count(), users.filter(is_active=True).count()),
        ],
    }


# ----------------------------------------------------------------------------- rendering
def render_csv(data: dict) -> bytes:
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow([data["title"], f"last {data['period_days']} days", data["period_start"], data["period_end"]])
    sections = [("Summary", ["Metric", "Value"], data["summary"]),
                ("Alerts by severity", ["Severity", "Alerts"], data["alerts_by_severity"]),
                ("Alerts by status", ["Status", "Alerts"], data["alerts_by_status"]),
                ("Events by rule", ["Rule", "Events"], data["events_by_rule"]),
                ("Highest-risk users", ["User", "Score", "Band", "Main factor"], data["top_risk"]),
                ("Recent high and critical alerts", ["Time", "Severity", "Title", "Status"], data["recent_critical"]),
                ("Security hygiene", ["Check", "Count", "Out of"], data["hygiene"])]
    for title, header, rows in sections:
        w.writerow([])
        w.writerow([title])
        w.writerow(header)
        for row in rows:
            # Neutralise spreadsheet formulas in text cells (same protection as the CSV exports).
            w.writerow([f"'{c}" if isinstance(c, str) and c[:1] in "=+-@" else c for c in row])
    return out.getvalue().encode("utf-8-sig")


def render_pdf(data: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    navy, blue, line = colors.HexColor("#0F172A"), colors.HexColor("#2563EB"), colors.HexColor("#E2E8F0")
    sev_color = {"CRITICAL": "#991B1B", "HIGH": "#DC2626", "MEDIUM": "#D97706", "LOW": "#16A34A"}
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], textColor=navy, fontSize=20, alignment=0, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=navy, fontSize=12.5, spaceBefore=10, spaceAfter=5)
    small = ParagraphStyle("small", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#64748B"))
    cell = ParagraphStyle("cell", parent=styles["Normal"], fontSize=8.5, leading=10.5)

    def table(header, rows, widths, align_right=()):
        body = [[Paragraph(f"<b>{h}</b>", cell) for h in header]]
        for row in rows or [["No data for this period."] + [""] * (len(header) - 1)]:
            # Numbers stay plain strings so the column alignment below applies to them.
            body.append([Paragraph(_esc(c), cell) if isinstance(c, str) else str(c) for c in row])
        t = Table(body, colWidths=widths, repeatRows=1)
        style = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFF6FF")), ("LINEBELOW", (0, 0), (-1, -1), 0.4, line),
                 ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("FONTSIZE", (0, 1), (-1, -1), 8.5), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
        for col in align_right:
            style.append(("ALIGN", (col, 1), (col, -1), "RIGHT"))
        t.setStyle(TableStyle(style))
        return t

    def sev(rows, idx):
        return [tuple(f'<font color="{sev_color.get(c, "#0F172A")}"><b>{c}</b></font>' if i == idx else c
                      for i, c in enumerate(r)) for r in rows]

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                            title=data["title"], author="Secure Persona Prediction and DLP System")
    width = A4[0] - 32 * mm
    start = _fmt(data["period_start"])
    end = _fmt(data["period_end"])
    story = [
        Paragraph(data["title"], h1),
        Paragraph(f"Secure Persona Prediction and Data Leakage Prevention System &middot; last {data['period_days']} days "
                  f"({start} &ndash; {end}) &middot; generated by {_esc(data['generated_by'])}", small),
        Spacer(1, 8),
    ]
    kpis = data["summary"]
    grid = []
    for i in range(0, len(kpis), 4):
        chunk = kpis[i:i + 4]
        grid.append([Paragraph(f'<font size="15" color="#2563EB"><b>{v}</b></font><br/><font size="7.5" color="#64748B">{_esc(k)}</font>', cell)
                     for k, v in chunk] + [""] * (4 - len(chunk)))
    kpi_table = Table(grid, colWidths=[width / 4] * 4)
    kpi_table.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.4, line), ("INNERGRID", (0, 0), (-1, -1), 0.4, line),
                                   ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
    story += [kpi_table,
              Paragraph("Alerts by severity", h2), table(["Severity", "Alerts"], sev(data["alerts_by_severity"], 0), [width * .7, width * .3], (1,)),
              Paragraph("Alerts by status", h2), table(["Status", "Alerts"], data["alerts_by_status"], [width * .7, width * .3], (1,)),
              Paragraph("Detection rules that fired", h2), table(["Rule", "Events"], data["events_by_rule"], [width * .7, width * .3], (1,)),
              Paragraph("Highest-risk users", h2),
              table(["User", "Score", "Band", "Main factor"], data["top_risk"], [width * .25, width * .12, width * .16, width * .47], (1,)),
              Paragraph("Recent high and critical alerts", h2),
              table(["Time", "Severity", "Alert", "Status"], sev(data["recent_critical"], 1), [width * .14, width * .13, width * .55, width * .18]),
              Paragraph("Security hygiene", h2),
              table(["Check", "Count", "Out of"], data["hygiene"], [width * .6, width * .2, width * .2], (1, 2)),
              Spacer(1, 10),
              Paragraph("Risk scores combine recent security events (recent ones weigh more), open alerts, lockouts, failed "
                        "sign-ins and two-factor status. Confidential: for administrators only.", small)]
    doc.build(story)
    return buffer.getvalue()


def _esc(value) -> str:
    text = str(value)
    if text.startswith("<font"):
        return text  # already-formatted severity cell
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _fmt(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d %b %Y")
    except ValueError:
        return iso
