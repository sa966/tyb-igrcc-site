"""Financial report as Excel (a sheet per section) and PDF. Both are built from
the same section list, so the two always show the same figures."""
import io
from html import escape
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Tuple
from zoneinfo import ZoneInfo

from .service import CHANNEL_LABELS, TZ

LOGO = Path(__file__).resolve().parents[3] / "client" / "images" / "logo.png"
CLUB = "TYB International Golf & Country Club"

# (title, header, rows, money column indexes, total row?)
Section = Tuple[str, List[str], List[List[Any]], set, bool]


def _when(value: Any) -> str:
    if isinstance(value, datetime):
        return value.astimezone(ZoneInfo(TZ)).strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    return str(value or "")


def _period(f: Dict[str, Any]) -> str:
    start, end = date.fromisoformat(f["start"]), date.fromisoformat(f["end"])
    if start == end:
        return start.strftime("%A %d %B %Y")
    return f"{start.strftime('%d %B %Y')} to {end.strftime('%d %B %Y')}"


def filter_lines(report: Dict[str, Any]) -> List[str]:
    f = report["filters"]
    lines = [f"Period: {_period(f)}"]
    if f["types"]:
        lines.append("Payment types: " + ", ".join(t.replace("_", " ") for t in f["types"]))
    if f["channels"]:
        lines.append("Paid by: " + ", ".join(CHANNEL_LABELS[c] for c in f["channels"]))
    if f["account_name"]:
        lines.append(f"Payment account: {f['account_name']}")
    if f.get("q"):
        lines.append(f"Search: {f['q']}")
    return lines


def summary_rows(report: Dict[str, Any]) -> List[List[Any]]:
    s, w = report["summary"], report["wallet"]
    cash = dict(s["cash_by_channel"])
    rows: List[List[Any]] = [["Money received", None]]
    rows += [[f"  {r['purpose']}", r["amount"]] for r in report["received_by_purpose"]]
    rows += [
        ["Total received", s["cash_total"]],
        ["  Through Paystack", cash.get(CHANNEL_LABELS["paystack"], Decimal("0"))],
        ["  Cash / transfer", cash.get(CHANNEL_LABELS["manual"], Decimal("0"))],
        ["Charged through Paystack (including fees)", s["paystack_charged"]],
        ["  Paystack fees paid by customers", s["fees_paid_by_customers"]],
        ["  Paystack fees paid by the club", s["fees_paid_by_club"]],
        ["Received after fees", s["net_cash_after_fees"]],
        ["", None],
        ["Revenue", None],
        ["  Paid directly", s["cash_for_sales"]],
        ["  Paid from wallets", s["paid_from_wallets"]],
        ["  Refunds", -s["refunds"] if s["refunds"] else Decimal("0")],
        ["Total revenue", s["revenue_net"]],
        ["", None],
        ["Wallets", None],
        ["  Brought forward", w["opening"]],
        ["  Top-ups through Paystack", w["topup_paystack"]["amount"]],
        ["  Top-ups / credits by staff", w["topup_staff"]["amount"]],
        ["  Refunds to wallets", w["refunds"]["amount"]],
        ["  Spent", -(w["spend"]["amount"] + w["debit_staff"]["amount"])],
        ["Closing balance", w["closing"]],
    ]
    return rows


def split_rows(report: Dict[str, Any]) -> List[List[Any]]:
    rows = [[r["account"], r["bank"], r["share"], r["fees"], r["net_share"], r["paid_out"], r["awaiting"]]
            for r in report["split_accounts"]]
    if len(rows) > 1:
        total = lambda i: sum((r[i] for r in rows if r[i] is not None), Decimal("0"))  # noqa: E731
        rows.append(["Total", "", *[total(i) for i in range(2, 7)]])
    return rows


def sections(report: Dict[str, Any]) -> List[Section]:
    daily = [[d["day"].isoformat(), d["cash_total"], d["into_wallets"], d["from_wallets"], d["revenue"] - d["refunds"]]
             for d in report["daily"]]
    if daily:
        daily.append(["Total", *[sum((r[i] for r in daily), Decimal("0")) for i in range(1, 5)]])
    return [
        ("Summary", ["Item", "Amount (NGN)"], summary_rows(report), {1}, False),
        ("Split accounts", ["Account", "Bank", "Share of payments", "Paystack fees", "Share after fees", "Paid out", "Awaiting payout"],
         split_rows(report), {2, 3, 4, 5, 6}, len(report["split_accounts"]) > 1),
        ("Daily", ["Date", "Received", "Into wallets", "Paid from wallets", "Revenue"], daily, {1, 2, 3, 4}, True),
        ("Payments", ["Date", "Reference", "Member", "Purpose", "Paid by", "Status", "Amount (NGN)", "Paystack fee"],
         [[_when(p["date"]), p["reference"], p["payer"], p["type"], p["channel"], p["status"], p["amount"], p["fee"]]
          for p in report["payments"]], {6, 7}, False),
        ("Payouts", ["Date", "Account", "Status", "Amount paid (NGN)"],
         [[_when(p["date"]), p["account"], p["status"], p["net"]] for p in report.get("payout_list") or []], {3}, False),
        ("Wallet ledger", ["Date", "Member", "Movement", "Amount (NGN)", "Balance after"],
         [[_when(r["date"]), r["member"], r["movement"], r["amount"], r["balance_after"]] for r in report["wallet_ledger"]],
         {3, 4}, False),
    ]


def simple_sections(report: Dict[str, Any], kind: str = "", totals: bool = False) -> List[Section]:
    """Annual subscriptions and tee times only: a short summary, then one table each.
    With `kind` ("annual_subscription" or "tee_time") just that one table; with
    `totals` each table ends with its total (and refunds, when there were any)."""
    annual, tee, total = report["annual_subscription"], report["tee_time"], report["total"]
    # "Paid for by" names the member who paid, when one member paid another's
    # subscription; it's blank for a member paying their own.
    header = ["Date", "Member", "Membership no.", "Paid by", "Amount (NGN)", "Paid for by"]

    def rows(section: Dict[str, Any]) -> List[List[Any]]:
        out = [[r["date"].isoformat() if isinstance(r["date"], date) else str(r["date"]), r["member"], r["membership_number"],
                r["channel"], r["amount"], r.get("paid_by_member", "")] for r in section["rows"]]
        # The renderers only bold the last row: the total has to be one of the rows.
        if out and totals:
            out.append([f"Total ({section['count']} payments)", "", "", "", section["amount"], ""])
            if section["refunded"]:
                out.append(["Less refunds", "", "", "", -section["refunded"], ""])
                out.append(["Total after refunds", "", "", "", section["net"], ""])
        return out

    if kind == "annual_subscription":
        return [("Annual subscriptions", header, rows(annual), {4}, totals)]
    if kind == "tee_time":
        return [("Tee times", header, rows(tee), {4}, totals)]
    return [
        ("Summary", ["Item", "Payments", "Amount (NGN)"],
         [["Annual subscriptions", annual["count"], annual["net"]], ["Tee times", tee["count"], tee["net"]],
          ["Total (after refunds)", annual["count"] + tee["count"], total["net"]]], {2}, False),
        ("Annual subscriptions", header, rows(annual), {4}, totals),
        ("Tee times", header, rows(tee), {4}, totals),
    ]


def simple_info(report: Dict[str, Any]) -> List[str]:
    return [f"Period: {_period(report['filters'])}"]


def to_xlsx(report: Dict[str, Any]) -> bytes:
    return render_xlsx("Financial report", filter_lines(report), sections(report))


def render_xlsx(title_text: str, info: List[str], all_sections: List[Section]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    bold, head_fill = Font(bold=True), PatternFill("solid", fgColor="EEF2EF")
    money = "#,##0.00;[Red]-#,##0.00"
    wb = Workbook()
    wb.remove(wb.active)
    for index, (title, header, rows, money_cols, total) in enumerate(all_sections):
        ws = wb.create_sheet(title[:31])
        top = 1
        if index == 0:
            ws.append([f"{CLUB} — {title_text}"])
            ws["A1"].font = Font(bold=True, size=14)
            for line in info:
                ws.append([line])
            ws.append([f"Generated {datetime.now(ZoneInfo(TZ)).strftime('%d %B %Y %H:%M')}"])
            ws.append([])
            top = ws.max_row + 1
        ws.append(header)
        for cell in ws[top]:
            cell.font, cell.fill = bold, head_fill
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        for row in rows:
            ws.append([float(v) if isinstance(v, Decimal) else v for v in row])
            for cell in ws[ws.max_row]:
                if cell.data_type == "f":
                    cell.data_type = "s"
            if title in SUMMARY_SECTIONS and row[0] and not str(row[0]).startswith("  "):
                for cell in ws[ws.max_row]:
                    cell.font = bold
        if total and rows:
            for cell in ws[ws.max_row]:
                cell.font = bold
        for col in money_cols:
            for r in range(top + 1, ws.max_row + 1):
                ws.cell(r, col + 1).number_format = money
        ws.freeze_panes = ws.cell(top + 1, 1)
        if not rows:
            ws.append(["Nothing in this period."])
        for column in ws.columns:
            longest = max(len(str(c.value or "")) for c in column[top - 1:])
            ws.column_dimensions[column[0].column_letter].width = min(48, max(12, longest + 2))
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _fmt(value: Any, is_money: bool) -> str:
    if value is None or value == "":
        return ""
    if is_money or isinstance(value, Decimal):
        n = Decimal(str(value))
        return f"-{abs(n):,.2f}" if n < 0 else f"{n:,.2f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


# Laid out as item / amount with bold headings.
SUMMARY_SECTIONS = ("Summary",)


def to_pdf(report: Dict[str, Any]) -> bytes:
    return render_pdf("Financial report", filter_lines(report), sections(report), page_breaks=("Payments", "Wallet ledger"))


def render_pdf(title_text: str, info: List[str], all_sections: List[Section], note: str = "",
               page_breaks: Tuple[str, ...] = (), figures: Dict[str, Any] | None = None,
               keep_together: Tuple[str, ...] = ()) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], alignment=0, fontSize=16, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=styles["Heading3"], spaceBefore=10, spaceAfter=4, textColor=colors.HexColor("#14532d"))
    cell = ParagraphStyle("cell", parent=styles["Normal"], fontSize=7.5, leading=9)
    muted = ParagraphStyle("muted", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#4b5563"))
    page = landscape(A4)
    width = page[0] - 24 * mm

    def table(header: List[str], rows: List[List[Any]], money_cols: set, total: bool, summary: bool = False) -> Table:
        # Long text (names, notes) wraps instead of pushing the table off the page.
        body = [[Paragraph(escape(text), cell) if len(text) > 28 and i not in money_cols else text
                 for i, text in ((i, _fmt(v, i in money_cols)) for i, v in enumerate(r))] for r in rows]
        tbl = Table([header] + body, repeatRows=1, hAlign="LEFT",
                    colWidths=[width * 0.45, width * 0.2] if summary else None)
        commands = [
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2ef")),
            ("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.HexColor("#dfe4e1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 2.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ]
        for col in money_cols | ({1} if len(header) > 1 else set()):
            commands.append(("ALIGN", (col, 0), (col, -1), "RIGHT"))
        if total and rows:
            commands.append(("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"))
        if summary:
            for i, r in enumerate(rows, start=1):
                if r[0] and not str(r[0]).startswith("  "):
                    commands.append(("FONTNAME", (0, i), (-1, i), "Helvetica-Bold"))
        tbl.setStyle(TableStyle(commands))
        return tbl

    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=page, leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm,
                            bottomMargin=12 * mm, title=title_text)
    heading = [Paragraph(f"{CLUB}", muted), Paragraph(title_text, h1)]
    heading += [Paragraph(line, muted) for line in info]
    heading.append(Paragraph(f"Generated {datetime.now(ZoneInfo(TZ)).strftime('%d %B %Y %H:%M')}", muted))
    if LOGO.exists():
        head = Table([[Image(str(LOGO), width=18 * mm, height=18 * mm), heading]], colWidths=[22 * mm, width - 22 * mm], hAlign="LEFT")
        head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
        story: List[Any] = [head]
    else:
        story = heading
    for title, header, rows, money_cols, total in all_sections:
        if title in page_breaks:
            story.append(PageBreak())
        section = [Paragraph(title, h2)]
        if figures and figures.get(title) is not None:
            section.append(figures[title])
        if rows:
            section.append(table(header, rows, money_cols, total, summary=title in SUMMARY_SECTIONS))
        else:
            section.append(Paragraph("Nothing in this period.", muted))
        if title in keep_together:
            story.append(KeepTogether(section))
        else:
            story.extend(section)
        story.append(Spacer(1, 4))
    if note:
        story.append(Spacer(1, 8))
        story.append(Paragraph(note, muted))
    doc.build(story)
    return out.getvalue()
