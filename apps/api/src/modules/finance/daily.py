"""
Daily report emails (System Settings -> Reports): yesterday's financial report
and app statistics, each sent once per club day at its configured time to its
recipients, with the Excel (and PDF) attached.
"""
import base64
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from src import logger
from src.modules.membership.active import claim_daily_job
from src.services.email import sender as email_sender
from src.services.settings_service import settings_service

from .export import summary_rows, to_pdf, to_xlsx
from .service import TZ, FinanceReport

KINDS = ("financial", "app_stats")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _naira(value: Any) -> str:
    return f"NGN {float(value or 0):,.2f}"


def _attachment(name: str, mime: str, content: bytes) -> Dict[str, str]:
    return {"name": name, "mime_type": mime, "content": base64.b64encode(content).decode()}


def financial_summary(report: Dict[str, Any]) -> str:
    """The report's summary and split accounts as plain lines; the email
    layout turns blank-line-separated blocks into paragraphs."""
    blocks: List[List[str]] = [[]]
    for label, amount in summary_rows(report):
        if not label:
            blocks.append([])
        elif amount is None:
            blocks[-1].append(label)
        else:
            blocks[-1].append(f"{label.strip()}: {_naira(amount)}")
    split = [f"{r['account']}: share after fees {_naira(r['net_share'])}, paid out {_naira(r['paid_out'])}"
             for r in report["split_accounts"]]
    if split:
        blocks.append(["Split accounts", *split])
    return "\n\n".join("\n".join(b) for b in blocks if b)


async def send_financial(db, day: date, recipients: List[str]) -> int:
    report = await FinanceReport(db).build({"start": day.isoformat(), "end": day.isoformat()})
    stamp = day.isoformat()
    attachments = [
        _attachment(f"financial-report-{stamp}.xlsx", XLSX, to_xlsx(report)),
        _attachment(f"financial-report-{stamp}.pdf", "application/pdf", to_pdf(report)),
    ]
    subject = f"Daily financial report: {day.strftime('%A %d %B %Y')}"
    message = financial_summary(report)
    return await _send(recipients, subject, message, attachments)


async def send_app_stats(db, day: date, recipients: List[str]) -> int:
    from src.modules.dashboard.service import DashboardService, build_app_usage_report

    service = DashboardService(db)
    options = {"start": day.isoformat(), "end": day.isoformat()}
    data = await service.get_app_usage(options)
    previous = await service.repository.fetch_app_usage(day - timedelta(days=1), day - timedelta(days=1))
    report = build_app_usage_report(data, previous)
    xlsx = await service.export_app_usage({**options, "format": "xlsx"})
    subject = f"Daily app statistics: {day.strftime('%A %d %B %Y')}"
    highlights = "\n".join(report["highlights"]) or "No app activity on this day."
    message = highlights
    return await _send(recipients, subject, message, [_attachment(xlsx["filename"], XLSX, xlsx["content"])])


async def _send(recipients: List[str], subject: str, message: str, attachments: List[Dict[str, str]]) -> int:
    sent = 0
    for email in recipients:
        ok = await email_sender.send_notification_email(
            recipient_email=email, recipient_name="", subject=subject, message=message, attachments=attachments
        )
        sent += 1 if ok else 0
    return sent


SENDERS = {"financial": send_financial, "app_stats": send_app_stats}


async def run_daily_reports(db, now: Optional[datetime] = None) -> Dict[str, Any]:
    """Send each enabled report once per club day, at or after its time, for yesterday."""
    settings = await settings_service.get_reports_settings()
    now = (now or datetime.now(ZoneInfo(TZ))).astimezone(ZoneInfo(TZ))
    today, results = now.date(), {}
    for kind in KINDS:
        recipients = settings[f"{kind}_recipients"]
        if not settings[f"{kind}_enabled"] or not recipients or now.strftime("%H:%M") < settings[f"{kind}_time"]:
            continue
        job = f"daily_{kind}_report"
        if not await claim_daily_job(db, job, today):
            continue
        try:
            results[kind] = await SENDERS[kind](db, today - timedelta(days=1), recipients)
        except Exception as exc:
            logger.error("Daily %s report failed: %s", kind, exc)
            # Give the claim back so the next run tries again today.
            await db.commit("DELETE FROM scheduled_job_runs WHERE job_name = $1 AND run_date = $2", (job, today))
    return results
