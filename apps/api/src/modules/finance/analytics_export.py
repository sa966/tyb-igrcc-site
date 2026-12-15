"""Download the figures shown in Golf Operations Analytics."""

import io
from calendar import day_name
from datetime import timedelta
from decimal import Decimal

from .export import Section, render_pdf, render_xlsx

TITLE = "Golf operations analytics"
CHART_COLORS = ("#24533f", "#a96e23", "#597ca4")


def _trend_rows(report: dict) -> list:
    trend = report["trend"]
    monthly = trend["cadence"] == "month"
    start, end = report["period"]["start"], report["period"]["end"]
    current = start.replace(day=1) if monthly else start
    points = {point["date"]: point for point in trend["points"]}
    rows = []
    while current <= end:
        point = points.get(current, {})
        rows.append([current.isoformat(), point.get("revenue", 0), point.get("annual", 0), point.get("tee_times", 0)])
        current = (current + timedelta(days=32)).replace(day=1) if monthly else current + timedelta(days=1)
    return rows


def _occupancy(reserved, capacity):
    return f"{reserved * 100 / capacity:.0f}%" if capacity else "—"


def analytics_sections(report: dict) -> list[Section]:
    sales, previous, sheet, play = report["sales"], report["previous"], report["capacity"], report["play"]
    outcomes = [
        ["Confirmed bookings", sheet["confirmed"]],
        ["Awaiting payment", sheet["awaiting_payment"]],
        ["Expired before payment", sheet["expired_payment"]],
        ["Other cancellations", max(sheet["cancelled"] - sheet["expired_payment"], 0)],
    ]
    past_without_checkin = max(sheet["past_confirmed"] - sheet["past_checked_in"], 0)
    sections: list[Section] = [
        ("Overview", ["Measure", "Selected period", "Prior period"], [
            ["Net operations revenue (NGN)", sales["net_revenue"], previous["net_revenue"] if previous else None],
            ["Annual dues after refunds (NGN)", sales["annual"]["net"], previous["annual"]["net"] if previous else None],
            ["Members with annual payments", sales["annual_members"], previous["annual_members"] if previous else None],
            ["Tee-sheet fill", _occupancy(sheet["reserved"], sheet["capacity"]), None],
            ["Bookable seats", sheet["capacity"], None],
            ["Reserved seats", sheet["reserved"], None],
        ], set(), False),
        ("Revenue trend", ["Period", "Net sales (NGN)", "Annual dues (NGN)", "Tee times (NGN)"], _trend_rows(report), {1, 2, 3}, False),
        ("Revenue mix", ["Source", "Transactions", "Gross (NGN)", "Refunds (NGN)", "Net (NGN)"], [
            [row["label"], row["transactions"], row["gross"], row["refunded"], row["net"]]
            for row in sales["mix"]
        ], {2, 3, 4}, False),
        ("Tee-sheet demand", ["Weekday", "Band", "Slots", "Capacity", "Reserved", "Fill", "Booking value (NGN)"], [
            [day_name[row["weekday"] - 1], row["time_slot"].title(), row["slots"], row["capacity"],
             row["reserved"], _occupancy(row["reserved"], row["capacity"]), row["booked_value"]]
            for row in report["bands"] if row["capacity"]
        ], {6}, False),
        ("Booking outcomes", ["Outcome", "Bookings"], outcomes, set(), False),
        ("Golf engagement", ["Measure", "Value"], [
            ["Confirmed bookings without a recorded check-in", past_without_checkin],
            ["Golfers who made a confirmed booking", play["bookers"]],
            ["Golfers who booked more than one tee time", play["repeat_bookers"]],
            ["Non-tournament rounds", play["club_rounds"]],
            ["Completed non-tournament rounds", play["completed_rounds"]],
            ["Rounds linked to a booking", play["booking_linked_rounds"]],
            ["Tournaments", play["tournaments"]],
            ["Confirmed tournament player entries", play["confirmed_tournament_entries"]],
        ], set(), False),
    ]
    if report["flights"] is not None:
        sections.append(("Repeat flights", ["First golfer", "Second golfer", "Shared flights", "Distinct dates", "Latest date"], [
            [pair["first_name"], pair["second_name"], pair["shared_flights"], pair["shared_days"], pair["last_play_date"].isoformat()]
            for pair in report["flights"]
        ], set(), False))
    if report.get("recommendations"):
        sections.append(("Recommendations", ["Decision", "Evidence and next step"], [
            [item["title"], item["detail"]] for item in report["recommendations"]
        ], set(), False))
    return sections


def _info(report: dict) -> list[str]:
    period, previous = report["period"], report["previous"]
    info = [f"Period: {period['start']} to {period['end']} (WAT)"]
    if previous:
        info.append(f"Comparison: {previous['start']} to {previous['end']}")
    if period.get("history_capped"):
        info.append("All-time analytics covers up to 10 years.")
    info.append("Revenue excludes wallet deposits and staff credits. Tee-sheet metrics use tee dates.")
    return info


def _excel(report: dict, sections: list[Section]) -> bytes:
    from openpyxl import load_workbook
    from openpyxl.chart import BarChart, LineChart, Reference
    from openpyxl.utils.cell import coordinate_from_string, get_column_letter

    workbook = load_workbook(io.BytesIO(render_xlsx(TITLE, _info(report), sections)))
    for name, header, rows, _, _ in sections:
        if not rows or name not in ("Revenue trend", "Revenue mix", "Booking outcomes"):
            continue
        sheet = workbook[name]
        first_row = coordinate_from_string(sheet.freeze_panes)[1]
        last_row = first_row + len(rows) - 1
        chart = LineChart() if name == "Revenue trend" else BarChart()
        chart.title = name
        chart.height = 8
        chart.width = 17
        if name == "Revenue trend":
            first_col, last_col = 2, 4
        else:
            first_col = last_col = 5 if name == "Revenue mix" else 2
            chart.type = "bar"
        chart.add_data(Reference(sheet, min_col=first_col, max_col=last_col, min_row=first_row - 1, max_row=last_row), titles_from_data=True)
        chart.set_categories(Reference(sheet, min_col=1, min_row=first_row, max_row=last_row))
        sheet.add_chart(chart, f"{get_column_letter(len(header) + 2)}2")
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def _pdf_chart(rows, columns):
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.shapes import Drawing, Rect, String
    from reportlab.lib.colors import HexColor

    if not rows:
        return None
    data = [[float(row[column] or Decimal(0)) for row in rows] for column in columns]
    values = [value for series in data for value in series]
    if not any(values):
        return None
    drawing = Drawing(710, 146 if len(columns) > 1 else 128)
    chart = VerticalBarChart()
    chart.x, chart.y, chart.width, chart.height = 62, 25, 630, 94
    chart.data = data
    chart.valueAxis.valueMin = min(0, min(values)) * 1.1
    chart.valueAxis.valueMax = max(0, max(values)) * 1.1
    chart.valueAxis.labels.fontSize = 7
    chart.categoryAxis.labels.fontSize = 7
    stride = max(1, (len(rows) + 7) // 8)
    chart.categoryAxis.categoryNames = [
        str(row[0])[:24] if index % stride == 0 else "" for index, row in enumerate(rows)
    ]
    chart.barSpacing = 1
    for index, color in enumerate(CHART_COLORS[:len(columns)]):
        chart.bars[index].fillColor = HexColor(color)
    drawing.add(chart)
    if len(columns) > 1:
        for index, (label, color) in enumerate(zip(("Net revenue", "Annual subscriptions", "Tee times"), CHART_COLORS)):
            left = 62 + index * 140
            drawing.add(Rect(left, 132, 10, 5, fillColor=HexColor(color), strokeColor=None))
            drawing.add(String(left + 15, 131, label, fontSize=8, fillColor=HexColor("#24342a")))
    return drawing


def analytics_download(report: dict, format: str) -> bytes:
    sections = analytics_sections(report)
    if format == "xlsx":
        return _excel(report, sections)
    section_rows = {name: rows for name, _, rows, _, _ in sections}
    columns = {"Revenue trend": (1, 2, 3), "Revenue mix": (4,), "Booking outcomes": (1,)}
    figures = {name: _pdf_chart(section_rows[name], indexes) for name, indexes in columns.items()}
    return render_pdf(TITLE, _info(report), sections, figures=figures, keep_together=("Recommendations",))
