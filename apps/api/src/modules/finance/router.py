from typing import Any, Dict, Literal

from fastapi import APIRouter, Depends, Request, Response
from oguild.response import Ok

from src import Database, get_db
from src.core.access import VIEW, has_access, require_access
from src.core.middleware import get_current_user
from src.utils.serializer import serialize_request, serialize_response

from .analytics import OperationsAnalytics
from .analytics_export import analytics_download
from .export import to_pdf, to_xlsx
from .payouts import Payouts, payout_info, payout_sections
from .service import FinanceReport
from .export import render_pdf, render_xlsx, simple_info, simple_sections

finance = APIRouter()


def _options(request: Request) -> Dict[str, Any]:
    return dict(request.query_params)


@finance.get("/report/")
async def finance_report(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Financial report for start..end (club days). Filters: types, channels (comma separated), account."""
    require_access(serialize_request(current_user), "payments", VIEW)
    return Ok(data=serialize_response(await FinanceReport(db).build(_options(request))))


@finance.get("/analytics/")
async def finance_analytics(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    user = serialize_request(current_user)
    require_access(user, "payments", VIEW)
    include_flights = has_access(user, ["tee_times", "starter"], VIEW)
    report = await OperationsAnalytics(db).operations(_options(request), include_flights=include_flights)
    return Ok(data=serialize_response(report))


@finance.get("/analytics/export/")
async def finance_analytics_export(
    request: Request,
    format: Literal["xlsx", "pdf"] = "xlsx",
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    user = serialize_request(current_user)
    require_access(user, "payments", VIEW)
    report = await OperationsAnalytics(db).operations(
        _options(request), include_flights=has_access(user, ["tee_times", "starter"], VIEW),
    )
    mime = "application/pdf" if format == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    period = report["period"]
    name = f"golf-operations-{period['start']}_{period['end']}.{format}"
    return Response(
        analytics_download(report, format), media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "private, no-store"},
    )


@finance.get("/simple-report/")
async def finance_simple_report(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Annual subscriptions and tee times only, with totals. Filters: start, end."""
    require_access(serialize_request(current_user), "payments", VIEW)
    return Ok(data=serialize_response(await FinanceReport(db).simple(_options(request))))


@finance.get("/simple-report/export/")
async def finance_simple_report_export(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """The annual subscriptions and tee times report as Excel (format=xlsx) or PDF (format=pdf)."""
    require_access(serialize_request(current_user), "payments", VIEW)
    options = _options(request)
    fmt = str(options.get("format") or "xlsx").lower()
    report = await FinanceReport(db).simple(options)
    f = report["filters"]
    kind = str(options.get("kind") or "")
    label = {"annual_subscription": "annual-subscriptions", "tee_time": "tee-times"}.get(kind, "subscriptions-and-tee-times")
    title = {"annual_subscription": "Annual subscriptions", "tee_time": "Tee times"}.get(kind, "Annual subscriptions and tee times")
    totals = str(options.get("totals") or "").lower() in ("1", "true", "yes")
    name = f"{label}-{f['start']}_{f['end']}" + ("-with-total" if totals else "")
    sections = simple_sections(report, kind, totals)
    if fmt == "pdf":
        return Response(render_pdf(title, simple_info(report), sections), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    return Response(render_xlsx(title, simple_info(report), sections),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})


@finance.get("/report/export/")
async def finance_report_export(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """The same report as Excel (format=xlsx) or PDF (format=pdf), streamed, never stored."""
    require_access(serialize_request(current_user), "payments", VIEW)
    options = _options(request)
    fmt = str(options.get("format") or "xlsx").lower()
    report = await FinanceReport(db).build(options)
    f = report["filters"]
    name = f"financial-report-{f['start']}_{f['end']}"
    if fmt == "pdf":
        return Response(to_pdf(report), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    return Response(to_xlsx(report), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})


@finance.post("/daily-reports/{kind}/send-now/")
async def send_daily_report_now(
    kind: str,
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Settings: send yesterday's report (or `day`) to the configured recipients now."""
    from datetime import date, timedelta

    from oguild.response import Error

    from src.core.access import MANAGE
    from src.modules.membership.active import club_today
    from src.services.settings_service import settings_service

    from .daily import SENDERS

    require_access(serialize_request(current_user), "settings", MANAGE)
    if kind not in SENDERS:
        raise Error("Unknown report", 400)
    settings = await settings_service.get_reports_settings()
    recipients = settings[f"{kind}_recipients"]
    if not recipients:
        raise Error("Add at least one email address and save first", 400)
    try:
        day = date.fromisoformat(request.query_params.get("day") or "") if request.query_params.get("day") else club_today() - timedelta(days=1)
    except ValueError:
        raise Error("day must be YYYY-MM-DD", 400)
    sent = await SENDERS[kind](db, day, recipients)
    return Ok(message=f"Sent to {sent} of {len(recipients)}", data={"sent": sent, "recipients": len(recipients), "day": day.isoformat()})


@finance.get("/payouts/")
async def finance_payouts(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Paystack payouts to each split account and the main balance for start..end
    (account=all|main|<payment account id>), with a Paystack reconciliation."""
    require_access(serialize_request(current_user), "payments", VIEW)
    return Ok(data=serialize_response(await Payouts(db).build(_options(request))))


@finance.get("/payouts/{settlement_id}/transactions/")
async def finance_payout_transactions(
    settlement_id: str,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """The transactions one Paystack payout covered, matched to our records."""
    require_access(serialize_request(current_user), "payments", VIEW)
    return Ok(data=serialize_response(await Payouts(db).payout_transactions(settlement_id)))


@finance.get("/payouts/export/")
async def finance_payouts_export(
    request: Request,
    db: Database = Depends(get_db),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Payouts report (all accounts or one) as Excel or PDF, with each payout's transactions."""
    require_access(serialize_request(current_user), "payments", VIEW)
    options = {**_options(request), "details": "1"}
    fmt = str(options.get("format") or "xlsx").lower()
    report = await Payouts(db).build(options)
    f = report["filters"]
    name = f"payouts-{f['account'] if f['account'] != 'all' else 'all-accounts'}-{f['start']}_{f['end']}"
    sections = payout_sections(report)
    if fmt == "pdf":
        content = render_pdf("Payouts", payout_info(report), sections, page_breaks=("Payout transactions", "Differences"))
        return Response(content, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}.pdf"'})
    return Response(render_xlsx("Payouts", payout_info(report), sections),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})
