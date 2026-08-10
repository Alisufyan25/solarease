"""Quotation and contract PDFs (ReportLab).

Returns an in-memory buffer rather than writing to disk — nothing here
needs to persist, and a temp file per download is a cleanup problem
nobody remembers to solve.
"""
from io import BytesIO
from datetime import date

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer, Table,
                                TableStyle, KeepTogether)

NIGHT = colors.HexColor("#12172B")
DUSK = colors.HexColor("#2A3356")
SOLAR = colors.HexColor("#F5A524")
HAIRLINE = colors.HexColor("#E3E6EF")
SLATE = colors.HexColor("#5A6485")


def _styles():
    s = getSampleStyleSheet()
    s.add(ParagraphStyle("Brand", fontName="Helvetica-Bold", fontSize=20,
                         textColor=NIGHT, spaceAfter=2, leading=22))
    s.add(ParagraphStyle("Eyebrow", fontName="Courier", fontSize=7.5,
                         textColor=SLATE, spaceAfter=8, leading=10))
    s.add(ParagraphStyle("H", fontName="Helvetica-Bold", fontSize=10.5,
                         textColor=NIGHT, spaceBefore=12, spaceAfter=5))
    s.add(ParagraphStyle("Body", fontName="Helvetica", fontSize=8.8,
                         textColor=NIGHT, leading=12.5))
    s.add(ParagraphStyle("Small", fontName="Helvetica", fontSize=7.6,
                         textColor=SLATE, leading=10.5))
    return s


def money(v):
    return f"PKR {float(v or 0):,.0f}"


def quotation_pdf(q):
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"Quotation {q.quotation_number}",
        author="SolarEase",
    )
    S = _styles()
    story = []

    # --- header -------------------------------------------------------
    header = Table([[
        Paragraph("SolarEase", S["Brand"]),
        Paragraph(f"<b>QUOTATION</b><br/>{q.quotation_number}", S["Body"]),
    ]], colWidths=[105 * mm, 69 * mm])
    header.setStyle(TableStyle([
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, 0), 2, SOLAR),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
    ]))
    story += [header, Spacer(1, 5 * mm)]
    story.append(Paragraph(
        "Solar consultation, installation and maintenance", S["Eyebrow"]))

    # --- parties ------------------------------------------------------
    addr = q.property.address
    meta = Table([[
        Paragraph(
            f"<b>Prepared for</b><br/>{q.customer.full_name}<br/>"
            f"{q.customer.email}<br/>{q.customer.phone or ''}<br/>"
            f"{addr.street}, {addr.city}", S["Body"]),
        Paragraph(
            f"<b>Issued</b> {q.created_at:%d %b %Y}<br/>"
            f"<b>Valid until</b> {q.expiry_date:%d %b %Y}<br/>"
            f"<b>System</b> {q.system_capacity_kw} kW {q.system_type.label}<br/>"
            f"<b>Property</b> {q.property.property_type.label}", S["Body"]),
    ]], colWidths=[87 * mm, 87 * mm])
    meta.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FBFAF7")),
        ("BOX", (0, 0), (-1, -1), 0.5, HAIRLINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story += [meta, Spacer(1, 6 * mm)]

    # --- line items ---------------------------------------------------
    story.append(Paragraph("Equipment and materials", S["H"]))
    rows = [["#", "Item", "Qty", "Unit price", "Amount"]]
    for i, it in enumerate(q.items, 1):
        rows.append([
            str(i),
            Paragraph(it.item_name, S["Body"]),
            f"{float(it.quantity):g} {it.unit}",
            money(it.unit_price),
            money(it.line_total),
        ])
    if len(rows) == 1:
        rows.append(["", Paragraph("No items listed.", S["Small"]), "", "", ""])

    items = Table(rows, colWidths=[10 * mm, 84 * mm, 22 * mm, 29 * mm, 29 * mm],
                  repeatRows=1)
    items.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NIGHT),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.2),
        ("FONTNAME", (2, 1), (-1, -1), "Courier"),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, HAIRLINE),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story += [items, Spacer(1, 5 * mm)]

    # --- totals -------------------------------------------------------
    total_rows = [
        ["Equipment", money(q.equipment_cost)],
        ["Installation", money(q.installation_charges)],
        ["Transport", money(q.transportation_charges)],
        ["Subtotal", money(q.subtotal)],
        ["Tax", money(q.tax_amount)],
    ]
    if float(q.discount_amount or 0) > 0:
        total_rows.append(["Discount", f"- {money(q.discount_amount)}"])
    total_rows.append(["TOTAL", money(q.final_amount)])

    totals = Table(total_rows, colWidths=[45 * mm, 40 * mm], hAlign="RIGHT")
    totals.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -2), "Helvetica"),
        ("FONTNAME", (1, 0), (1, -1), "Courier"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, 3), (-1, 3), 0.4, HAIRLINE),
        ("BACKGROUND", (0, -1), (-1, -1), SOLAR),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, -1), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story += [totals, Spacer(1, 7 * mm)]

    # --- terms --------------------------------------------------------
    terms = []
    if q.payment_terms:
        terms += [Paragraph("Payment terms", S["H"]),
                  Paragraph(q.payment_terms, S["Body"])]
    if q.warranty_terms:
        terms += [Paragraph("Warranty", S["H"]),
                  Paragraph(q.warranty_terms, S["Body"])]
    if q.survey_report:
        r = q.survey_report
        terms += [Paragraph("Based on site survey", S["H"]),
                  Paragraph(
                      f"Usable roof area {r.usable_area_sqft} sq ft, facing "
                      f"{r.roof_direction}, {r.roof_material}. "
                      f"Engineer recommended {r.recommended_capacity_kw} kW.",
                      S["Body"])]
    if terms:
        story.append(KeepTogether(terms))

    story += [Spacer(1, 8 * mm), Paragraph(
        f"This quotation is valid until {q.expiry_date:%d %b %Y}. Prices are "
        f"subject to change after that date. Final scope is confirmed against "
        f"the site survey. Generated {date.today():%d %b %Y}.", S["Small"])]

    doc.build(story)
    buf.seek(0)
    return buf


def contract_pdf(contract):
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"Contract {contract.contract_number}",
    )
    S = _styles()
    q = contract.quotation
    story = [
        Paragraph("SolarEase", S["Brand"]),
        Paragraph("Installation agreement", S["Eyebrow"]),
        Spacer(1, 4 * mm),
        Paragraph(
            f"<b>Contract</b> {contract.contract_number} &nbsp;&nbsp; "
            f"<b>Quotation</b> {q.quotation_number}<br/>"
            f"<b>Customer</b> {contract.customer.full_name}<br/>"
            f"<b>Value</b> {money(contract.total_amount)}", S["Body"]),
        Spacer(1, 5 * mm),
    ]

    for title, body in [
        ("Scope of work", contract.project_scope),
        ("Timeline", contract.installation_timeline),
        ("Payment schedule", contract.payment_schedule),
        ("Warranty", contract.warranty_conditions),
        ("Cancellation", contract.cancellation_policy),
    ]:
        if body:
            story += [Paragraph(title, S["H"]), Paragraph(body, S["Body"])]

    if contract.is_accepted:
        story += [Spacer(1, 6 * mm), Paragraph(
            f"Accepted electronically by {contract.customer.full_name} on "
            f"{contract.accepted_at:%d %b %Y at %H:%M} UTC"
            + (f" from {contract.accepted_ip}." if contract.accepted_ip else "."),
            S["Small"])]

    doc.build(story)
    buf.seek(0)
    return buf
