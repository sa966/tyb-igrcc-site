from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from oguild.response import Error

from src import Database, database
from src.utils.serializer import serialize_response
from .repository import DashboardRepository


class DashboardService:
    """
    Service layer for dashboard analytics. Orchestrates data fetching from repository.
    """

    _SECTION_ALIASES = {
        "overview": "overview",
        "summary": "overview",
        "memberships": "memberships",
        "membership": "memberships",
        "payments": "payments",
        "payment": "payments",
        "revenue": "revenue",
        "tee_time": "tee_time_utilization",
        "tee_times": "tee_time_utilization",
        "tee_time_utilization": "tee_time_utilization",
        "utilization": "tee_time_utilization",
        "player_performance": "player_performance",
        "performance": "player_performance",
        "handicap": "handicap_progression",
        "handicap_progression": "handicap_progression",
        "tournaments": "tournaments",
        "tournament": "tournaments",
        "rounds": "rounds",
        "round": "rounds",
        "round_scores": "round_scores",
        "round_score": "round_scores",
        "leaderboards": "leaderboards",
        "leaderboard": "leaderboards",
    }

    _ALL_SECTIONS: Set[str] = {
        "overview",
        "memberships",
        "payments",
        "revenue",
        "tee_time_utilization",
        "player_performance",
        "handicap_progression",
        "tournaments",
        "rounds",
        "round_scores",
        "leaderboards",
    }

    def __init__(self, db: Database = database):
        self.db = db
        self.repository = DashboardRepository(db)

    async def get_dashboard_data(
        self, options: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Fetch aggregated dashboard data across multiple analytics views.
        """
        options = options or {}
        sections = self._parse_filters(
            options.get("filter") or options.get("filters")
        )

        response: Dict[str, Any] = {}

        if "overview" in sections:
            response["overview"] = await self.repository.fetch_overview()
        if "memberships" in sections:
            limit = self._parse_positive_int(options.get("membership_limit"))
            response["memberships"] = await self.repository.fetch_membership_summary(limit)
        if "payments" in sections:
            days = self._parse_positive_int(options.get("payment_days"))
            limit = self._parse_positive_int(options.get("payment_limit"))
            response["payments"] = await self.repository.fetch_payment_summary(days, limit)
        if "revenue" in sections:
            months = self._parse_positive_int(options.get("revenue_months"))
            response["revenue"] = await self.repository.fetch_revenue_analytics(months)
        if "tee_time_utilization" in sections:
            limit = self._parse_positive_int(options.get("tee_time_limit"))
            response["tee_time_utilization"] = await self.repository.fetch_tee_time_utilization(limit)
        if "player_performance" in sections:
            limit = self._parse_positive_int(
                options.get("performance_limit"), default=25, minimum=1, maximum=200
            )
            response["player_performance"] = await self.repository.fetch_player_performance(limit)
        if "handicap_progression" in sections:
            limit = self._parse_positive_int(
                options.get("handicap_limit"), default=100, minimum=1, maximum=500
            )
            response["handicap_progression"] = await self.repository.fetch_handicap_progression(limit)
        if "tournaments" in sections:
            limit = self._parse_positive_int(
                options.get("tournament_limit"), default=25, minimum=1, maximum=500
            )
            include_status = options.get("include_status", True)
            response["tournaments"] = await self.repository.fetch_active_tournaments(limit, include_status)
        if "rounds" in sections:
            limit = self._parse_positive_int(
                options.get("round_limit"), default=40, minimum=1, maximum=500
            )
            include_status = options.get("include_status", True)
            response["rounds"] = await self.repository.fetch_active_rounds(limit, include_status)
        if "round_scores" in sections:
            response["round_scores"] = await self._fetch_round_scores(options)
        if "leaderboards" in sections:
            top = self._parse_positive_int(
                options.get("leaderboard_top"), default=10, minimum=1, maximum=50
            )
            limit = self._parse_positive_int(
                options.get("leaderboard_limit"), minimum=1, maximum=500
            )
            round_filter = options.get("leaderboard_round_id") or options.get("round_id")
            tournament_filter = options.get("leaderboard_tournament_id") or options.get("tournament_id")
            response["leaderboards"] = await self.repository.fetch_round_leaderboards(
                top, limit, round_filter, tournament_filter
            )

        return response

    async def _fetch_round_scores(
        self, options: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch detailed round scores for a specific round so dashboard clients
        can render live scorecards alongside other KPIs.
        """

        round_id = (
            options.get("round_scores_round_id")
            or options.get("round_id")
            or options.get("leaderboard_round_id")
        )

        if not round_id:
            return None

        from src.modules.round.manager import RoundManager

        round_manager = RoundManager(self.db)

        round_data = await round_manager.get_round_with_scores(str(round_id))
        if not round_data:
            return None

        return serialize_response(round_data, use_camel_case=False)

    async def get_round_scores(
        self, round_id: str, roles: Optional[list[str]] = None
    ) -> Dict[str, Any]:
        """
        Public helper to expose round standings in camelCase for API consumers.
        """
        from src.modules.round.manager import RoundManager

        round_manager = RoundManager(self.db)
        round_data = await round_manager.get_round_with_scores(
            str(round_id), roles=roles
        )

        if not round_data:
            return {}

        return serialize_response(round_data)

    async def get_app_usage(self, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """`start`/`end` (YYYY-MM-DD, club time) pick a day or range; otherwise
        the last `days` days (1-365, default 30) up to today."""
        from zoneinfo import ZoneInfo

        options = options or {}
        today = datetime.now(ZoneInfo("Africa/Lagos")).date()

        def as_date(value: Any) -> Optional[date]:
            try:
                return date.fromisoformat(str(value)) if value else None
            except ValueError:
                return None

        start, end = as_date(options.get("start")), as_date(options.get("end"))
        if start or end:
            start, end = start or end, min(end or start, today)
            if start > end:
                start, end = end, start
            if (end - start).days > 365:
                start = end - timedelta(days=365)
        else:
            days = self._parse_positive_int(options.get("days"), default=30, minimum=1, maximum=365) or 30
            end, start = today, today - timedelta(days=days - 1)
        return await self.repository.fetch_app_usage(start, end)

    async def export_app_usage(self, options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """App statistics report as Excel or PDF (`format`: xlsx | pdf): the
        period against the one before it, who uses the app, platforms,
        versions, then the day-by-day figures."""
        import io

        fmt = str((options or {}).get("format") or "xlsx").lower()
        if fmt not in {"xlsx", "pdf"}:
            raise Error("format must be xlsx or pdf", 400)
        data = await self.get_app_usage(options)
        start, end = date.fromisoformat(data["start"]), date.fromisoformat(data["end"])
        span = (end - start).days + 1
        previous = await self.repository.fetch_app_usage(start - timedelta(days=span), start - timedelta(days=1))
        group = "week" if str((options or {}).get("group") or "").lower() == "week" else "day"
        report = build_app_usage_report(data, previous, group=group)

        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        filename = f"app-statistics-{data['start']}_{data['end']}.{fmt}"
        if fmt == "xlsx":
            content = _app_usage_xlsx(report)
            content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            content = _app_usage_pdf(report, stamp)
            content_type = "application/pdf"
        return {"filename": filename, "content_type": content_type, "content": content}

    def _parse_filters(self, filters_value: Optional[Any]) -> Set[str]:
        if not filters_value:
            return set(self._ALL_SECTIONS)

        if isinstance(filters_value, (list, tuple, set)):
            raw_tokens = filters_value
        else:
            raw_tokens = str(filters_value).split(",")

        selected: Set[str] = set()
        for token in raw_tokens:
            key = str(token).strip().lower().replace("-", "_").replace(" ", "_")
            if not key:
                continue
            canonical = self._SECTION_ALIASES.get(key, key)
            if canonical in self._ALL_SECTIONS:
                selected.add(canonical)

        return selected or set(self._ALL_SECTIONS)

    def _parse_positive_int(
        self,
        value: Optional[Any],
        *,
        default: Optional[int] = None,
        minimum: int = 0,
        maximum: Optional[int] = None,
    ) -> Optional[int]:
        """
        Safely parse user-supplied integers to prevent SQL injection and enforce bounds.
        """

        if value is None or value == "":
            return default

        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return default

        if parsed < minimum:
            return default if default is not None else minimum

        if maximum is not None and parsed > maximum:
            return maximum

        return parsed

    def _parse_bool(self, value: Optional[Any], *, default: bool = False) -> bool:
        if value is None or value == "":
            return default
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}

    def _parse_datetime(
        self, value: Optional[Any], *, end_boundary: bool = False
    ) -> Optional[datetime]:
        if value is None or value == "":
            return None

        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, date):
            parsed = datetime.combine(value, time.min)
            if end_boundary:
                parsed += timedelta(days=1)
        else:
            raw = str(value).strip()
            if not raw:
                return None
            try:
                if len(raw) == 10:
                    parsed = datetime.combine(date.fromisoformat(raw), time.min)
                    if end_boundary:
                        parsed += timedelta(days=1)
                else:
                    parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            except ValueError:
                return None

        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)


# ---- App statistics report -------------------------------------------------

def _version_key(version: str) -> Tuple[int, ...]:
    parts = []
    for piece in str(version).split("."):
        parts.append(int(piece) if piece.isdigit() else -1)
    return tuple(parts)


def _pct(part: Any, whole: Any) -> str:
    return f"{round(100 * (part or 0) / whole)}%" if whole else "–"


def _change(now: int, before: int) -> str:
    if not before:
        return "new" if now else "–"
    delta = round(100 * (now - before) / before)
    return f"{'+' if delta > 0 else ''}{delta}%"


def _period_label(start: str, end: str) -> str:
    fmt = lambda d: date.fromisoformat(d).strftime("%-d %b %Y")
    return fmt(start) if start == end else f"{fmt(start)} – {fmt(end)}"


def build_app_usage_report(data: Dict[str, Any], previous: Dict[str, Any], group: str = "day") -> Dict[str, Any]:
    """Everything the export shows, worked out once for both formats.
    `group` "week" rolls the daily table up into Monday-start weeks, matching the page's chart."""
    t = data.get("totals") or {}
    daily = data.get("daily") or []
    span = max(1, len(daily))

    def sums(rows: List[Dict[str, Any]]) -> Dict[str, int]:
        return {k: sum(int(r.get(k) or 0) for r in rows) for k in ("new_app_users", "signups", "activations")}

    now, before = sums(daily), sums(previous.get("daily") or [])
    growth = [
        ["New app users (first time in the app)", now["new_app_users"], before["new_app_users"], _change(now["new_app_users"], before["new_app_users"])],
        ["New sign-ups", now["signups"], before["signups"], _change(now["signups"], before["signups"])],
        ["Members who activated their account", now["activations"], before["activations"], _change(now["activations"], before["activations"])],
        ["New app users per day (average)", round(now["new_app_users"] / span, 1), round(before["new_app_users"] / span, 1), _change(now["new_app_users"], before["new_app_users"])],
    ]

    app_users, active_30 = t.get("app_users", 0), t.get("active_30d", 0)
    members, on_app = t.get("members", 0), t.get("members_on_app", 0)
    audience = [
        ["People who have used the app", app_users, ""],
        ["Active in the last 7 days", t.get("active_7d", 0), _pct(t.get("active_7d"), app_users)],
        ["Active in the last 30 days", active_30, _pct(active_30, app_users)],
        ["Not seen in 30 days (dormant)", max(0, app_users - active_30), _pct(app_users - active_30, app_users)],
        ["Members using the app", on_app, f"{_pct(on_app, members)} of {members:,} members"],
        ["Members not on the app yet", max(0, members - on_app), _pct(members - on_app, members)],
        ["Reachable by push notification", t.get("push_reachable", 0), _pct(t.get("push_reachable"), app_users)],
    ]

    platform_names = {"android": "Android", "ios": "iPhone", "unknown": "Unknown"}
    platforms = [[platform_names.get(p.get("platform"), p.get("platform")), p.get("users", 0), _pct(p.get("users"), active_30)] for p in data.get("platforms") or []]
    known = sorted((v for v in data.get("versions") or [] if v.get("version") != "unknown"), key=lambda v: _version_key(v["version"]), reverse=True)
    latest = known[0]["version"] if known else None
    versions = [
        [f"v{v['version']}" + (" (latest)" if v["version"] == latest else ""), v.get("users", 0), _pct(v.get("users"), active_30)]
        for v in known
    ] + [["Unknown", v.get("users", 0), _pct(v.get("users"), active_30)] for v in data.get("versions") or [] if v.get("version") == "unknown"]

    highlights = []
    if now["new_app_users"] or before["new_app_users"]:
        highlights.append(f"{now['new_app_users']:,} people used the app for the first time ({_change(now['new_app_users'], before['new_app_users'])} on the previous period).")
    busiest = max(daily, key=lambda r: int(r.get("new_app_users") or 0), default=None)
    if busiest and int(busiest.get("new_app_users") or 0) > 0 and span > 1:
        highlights.append(f"Busiest day for new app users: {date.fromisoformat(str(busiest['day'])).strftime('%a %-d %b')} ({busiest['new_app_users']}).")
    if members:
        highlights.append(f"{_pct(on_app, members)} of members use the app; {max(0, members - on_app):,} members haven't started yet.")
    if app_users:
        highlights.append(f"{_pct(active_30, app_users)} of app users were active in the last 30 days; {max(0, app_users - active_30):,} have gone quiet.")
    if platforms and active_30:
        highlights.append("Active users by platform: " + ", ".join(f"{p[0]} {p[2]}" for p in platforms) + ".")
    if latest and active_30:
        on_latest = next((v.get("users", 0) for v in known if v["version"] == latest), 0)
        highlights.append(f"{_pct(on_latest, active_30)} of active users are on the latest version (v{latest}).")

    return {
        "period": _period_label(data["start"], data["end"]),
        "previous": _period_label(previous.get("start") or data["start"], previous.get("end") or data["start"]),
        "highlights": highlights,
        "growth": growth,
        "audience": audience,
        "platforms": platforms,
        "versions": versions,
        "group": group,
        "daily": _group_daily(daily, group),
        "daily_total": ["Total", now["new_app_users"], now["signups"], now["activations"]],
    }


def _group_daily(daily: List[Dict[str, Any]], group: str) -> List[List[Any]]:
    rows: Dict[date, List[int]] = {}
    for r in daily:
        day = date.fromisoformat(str(r.get("day"))[:10])
        key = day - timedelta(days=day.weekday()) if group == "week" else day
        bucket = rows.setdefault(key, [0, 0, 0])
        for i, field in enumerate(("new_app_users", "signups", "activations")):
            bucket[i] += int(r.get(field) or 0)
    label = (lambda d: f"Week of {d.strftime('%-d %b %Y')}") if group == "week" else (lambda d: d.strftime("%a %-d %b %Y"))
    return [[label(k), *v] for k, v in sorted(rows.items())]


# The club logo ships with the API image (client/images/logo.png).
_LOGO_PATH = __import__("pathlib").Path(__file__).resolve().parents[3] / "client" / "images" / "logo.png"


_GROWTH_HEADER = ["Measure", "This period", "Previous period", "Change"]
_DAILY_HEADER = ["Date", "New app users", "New sign-ups", "Members activated"]


def _app_usage_xlsx(report: Dict[str, Any]) -> bytes:
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    bold, fill = Font(bold=True), PatternFill("solid", fgColor="EEF2EF")
    wb = Workbook()
    ws = wb.active
    ws.title = "Overview"
    ws.append(["TYB Golf app statistics"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([report["period"], f"compared with {report['previous']}"])
    if _LOGO_PATH.exists():
        from openpyxl.drawing.image import Image as XlImage

        logo = XlImage(str(_LOGO_PATH))
        logo.width = logo.height = 56
        ws.add_image(logo, "D1")
        ws.row_dimensions[1].height = 24
        ws.row_dimensions[2].height = 24
    for title, header, rows in (
        ("Highlights", None, [[h] for h in report["highlights"]]),
        ("Growth", _GROWTH_HEADER, report["growth"]),
        ("Who uses the app", ["Measure", "People", "Share"], report["audience"]),
    ):
        ws.append([])
        ws.append([title])
        ws.cell(ws.max_row, 1).font = Font(bold=True, size=12)
        if header:
            ws.append(header)
            for cell in ws[ws.max_row]:
                cell.font, cell.fill = bold, fill
        for row in rows:
            ws.append(row)

    for title, header, rows in (
        ("Weekly" if report["group"] == "week" else "Daily", [("Week" if report["group"] == "week" else "Date")] + _DAILY_HEADER[1:], report["daily"] + [report["daily_total"]]),
        ("Platforms (active 30 days)", ["Platform", "Active users", "Share"], report["platforms"]),
        ("App versions (active 30 days)", ["Version", "Active users", "Share"], report["versions"]),
    ):
        sheet = wb.create_sheet(title)
        sheet.append(header)
        for cell in sheet[1]:
            cell.font, cell.fill = bold, fill
        for row in rows:
            sheet.append(row)
        sheet.freeze_panes = "A2"

    for sheet in wb.worksheets:
        for column in sheet.columns:
            longest = max(len(str(c.value or "")) for c in column)
            sheet.column_dimensions[column[0].column_letter].width = min(70, max(12, longest + 2))
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _app_usage_pdf(report: Dict[str, Any], stamp: str) -> bytes:
    import io
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], alignment=0, fontSize=18, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=styles["Heading3"], spaceBefore=10, spaceAfter=4, textColor=colors.HexColor("#14532d"))
    body = ParagraphStyle("body", parent=styles["Normal"], fontSize=9, leading=12)
    muted = ParagraphStyle("muted", parent=body, textColor=colors.HexColor("#6b7280"))

    def table(header: List[Any], rows: List[List[Any]], widths: List[float], total: bool = False) -> Table:
        tbl = Table([header] + rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
        commands = [
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2ef")),
            ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#dfe4e1")),
            ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        if total:
            commands.append(("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"))
        tbl.setStyle(TableStyle(commands))
        return tbl

    width = A4[0] - 36 * mm
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm, title="App statistics")
    from reportlab.platypus import Image as PdfImage

    heading = [Paragraph("App statistics", h1), Paragraph(f"{report['period']} · compared with {report['previous']} · generated {stamp}", muted)]
    if _LOGO_PATH.exists():
        header = Table([[PdfImage(str(_LOGO_PATH), width=16 * mm, height=16 * mm), heading]], colWidths=[20 * mm, width - 20 * mm], hAlign="LEFT")
        header.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        heading = [header]
    story = [
        *heading,
        Paragraph("Highlights", h2),
        ListFlowable([ListItem(Paragraph(h, body), leftIndent=10) for h in report["highlights"]] or [ListItem(Paragraph("No app activity in this period.", body))], bulletType="bullet", start="•", leftIndent=10),
        Paragraph("Growth", h2),
        table(_GROWTH_HEADER, report["growth"], [width * 0.46, width * 0.18, width * 0.2, width * 0.16]),
        Paragraph("Who uses the app", h2),
        table(["Measure", "People", "Share"], report["audience"], [width * 0.5, width * 0.2, width * 0.3]),
    ]
    if report["platforms"]:
        story += [Paragraph("Platforms (active in the last 30 days)", h2), table(["Platform", "Active users", "Share"], report["platforms"], [width * 0.5, width * 0.25, width * 0.25])]
    if report["versions"]:
        story += [Paragraph("App versions (active in the last 30 days)", h2), table(["Version", "Active users", "Share"], report["versions"], [width * 0.5, width * 0.25, width * 0.25])]
    story += [
        Paragraph("Week by week" if report["group"] == "week" else "Day by day", h2),
        table([("Week" if report["group"] == "week" else "Date")] + _DAILY_HEADER[1:], report["daily"] + [report["daily_total"]], [width * 0.31, width * 0.23, width * 0.23, width * 0.23], total=True),
        Spacer(1, 8),
        Paragraph("New app users = people using the app for the first time. Store download counts come from App Store Connect and Google Play Console.", muted),
    ]
    doc.build(story)
    return out.getvalue()
