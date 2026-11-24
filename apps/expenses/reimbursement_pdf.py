import os
import io
import base64
import logging
from decimal import Decimal
from datetime import datetime, date
from django.conf import settings
from django.utils import timezone

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from reportlab.lib.units import mm, inch
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Table,
    TableStyle,
    Paragraph,
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from apps.core.models import CompanySetting

pt = 1
logger = logging.getLogger('apps.expenses')

# -----------------------------------------------------------------------------
# Font Registration & UTF-8 / Rupee Symbol Support
# -----------------------------------------------------------------------------
FONTS_INITIALIZED = False
FONT_REGULAR = 'Helvetica'
FONT_BOLD = 'Helvetica-Bold'
FONT_ITALIC = 'Helvetica-Oblique'
FONT_SCRIPT = 'Helvetica-Oblique'

def ensure_fonts_registered():
    """
    Registers system TrueType fonts so that:
    1. Unicode characters like the Indian Rupee symbol (₹) render natively.
    2. Cursive script signatures render authentically matching the brand reference.
    Falls back gracefully if specific font files are unavailable.
    """
    global FONTS_INITIALIZED, FONT_REGULAR, FONT_BOLD, FONT_ITALIC, FONT_SCRIPT
    if FONTS_INITIALIZED:
        return

    # Sans-serif candidates (Arial, Segoe UI, Calibri, DejaVu Sans)
    sans_candidates = [
        (r'C:\Windows\Fonts\arial.ttf', r'C:\Windows\Fonts\arialbd.ttf', r'C:\Windows\Fonts\ariali.ttf'),
        (r'C:\Windows\Fonts\segoeui.ttf', r'C:\Windows\Fonts\segoeuib.ttf', r'C:\Windows\Fonts\segoeuii.ttf'),
        (r'C:\Windows\Fonts\calibri.ttf', r'C:\Windows\Fonts\calibrib.ttf', r'C:\Windows\Fonts\calibrii.ttf'),
        ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf'),
        ('/usr/share/fonts/truetype/freefont/FreeSans.ttf', '/usr/share/fonts/truetype/freefont/FreeSansBold.ttf', '/usr/share/fonts/truetype/freefont/FreeSansOblique.ttf'),
    ]

    for reg, bld, itl in sans_candidates:
        if os.path.exists(reg) and os.path.exists(bld):
            try:
                pdfmetrics.registerFont(TTFont('ArcoSans', reg))
                pdfmetrics.registerFont(TTFont('ArcoSans-Bold', bld))
                if os.path.exists(itl):
                    pdfmetrics.registerFont(TTFont('ArcoSans-Italic', itl))
                else:
                    pdfmetrics.registerFont(TTFont('ArcoSans-Italic', reg))

                FONT_REGULAR = 'ArcoSans'
                FONT_BOLD = 'ArcoSans-Bold'
                FONT_ITALIC = 'ArcoSans-Italic'
                break
            except Exception as exc:
                logger.warning("TTF Font registration failed for %s: %s", reg, exc)

    # Cursive signature font candidate (Segoe Script / French Script / Brush Script)
    script_candidates = [
        r'C:\Windows\Fonts\segoesc.ttf',
        r'C:\Windows\Fonts\segoepr.ttf',
        r'C:\Windows\Fonts\FRSCRIPT.TTF',
        r'C:\Windows\Fonts\BRUSHSCI.TTF',
    ]
    for script_font in script_candidates:
        if os.path.exists(script_font):
            try:
                pdfmetrics.registerFont(TTFont('ArcoScript', script_font))
                FONT_SCRIPT = 'ArcoScript'
                break
            except Exception as exc:
                logger.warning("Script font registration failed for %s: %s", script_font, exc)

    if FONT_SCRIPT == 'Helvetica-Oblique' and FONT_ITALIC != 'Helvetica-Oblique':
        FONT_SCRIPT = FONT_ITALIC

    FONTS_INITIALIZED = True


def format_currency_inr(amount) -> str:
    """Format decimal amount with Indian Rupee representation (e.g. ₹2,499.00)."""
    if amount is None:
        return "₹0.00"
    try:
        val = Decimal(str(amount))
        return f"₹{val:,.2f}"
    except Exception:
        return f"₹{amount}"


def format_pdf_date(dt) -> str:
    """Format document dates in standard professional style: '14 October 2026'."""
    if not dt:
        return "—"
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt.replace('Z', '+00:00'))
        except Exception:
            return dt
    if isinstance(dt, (datetime, date)):
        return f"{dt.day} {dt.strftime('%B %Y')}"
    return str(dt)


def format_pdf_time(dt) -> str:
    """Format event time in standard 12-hour style: '08:25 AM'."""
    if not dt:
        return "—"
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt.replace('Z', '+00:00'))
        except Exception:
            return dt
    if isinstance(dt, datetime):
        return dt.strftime("%I:%M %p")
    return "—"


def format_pdf_datetime(dt) -> str:
    """Format event timestamp: '14 October 2026, 09:22 AM'."""
    if not dt:
        return "—"
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt.replace('Z', '+00:00'))
        except Exception:
            return dt
    if isinstance(dt, datetime):
        return f"{dt.day} {dt.strftime('%B %Y')}, {dt.strftime('%I:%M %p')}"
    elif isinstance(dt, date):
        return f"{dt.day} {dt.strftime('%B %Y')}"
    return str(dt)


def generate_reimbursement_pdf(reimbursement) -> io.BytesIO:
    """
    Generates an exact high-fidelity PDF reproduction of the ARCO Workplace
    official Reimbursement Form template matching the authoritative brand reference.
    """
    ensure_fonts_registered()
    buffer = io.BytesIO()

    # Page size: A4 (595.27 x 841.89 pt)
    c = canvas.Canvas(buffer, pagesize=A4)
    page_width, page_height = A4

    # Exact Brand Colors sampled from authoritative visual reference
    COLOR_PRIMARY_NAVY     = colors.HexColor('#102281')
    COLOR_TITLE_UNDERLINE  = colors.HexColor('#1A7CFA')
    COLOR_LABEL_BLUE       = colors.HexColor('#6C83B3')
    COLOR_VALUE_NAVY       = colors.HexColor('#071A3B')
    COLOR_DIVIDER_BLUE     = colors.HexColor('#DDEDFD')
    COLOR_TABLE_HEADER     = colors.HexColor('#4581D2')
    COLOR_TABLE_BORDER     = colors.HexColor('#DDEDFD')
    COLOR_TABLE_TOTAL_BG   = colors.HexColor('#EFF6FF')
    COLOR_TABLE_TOTAL_TEXT = colors.HexColor('#2563EB')
    COLOR_WARNING_BG       = colors.HexColor('#FEFBED')
    COLOR_WARNING_BORDER   = colors.HexColor('#FDE68A')
    COLOR_WARNING_TEXT     = colors.HexColor('#92400E')
    COLOR_SECTION_HEADING  = colors.HexColor('#2563EB')
    COLOR_BADGE_APP_BG     = colors.HexColor('#E3F5EA')
    COLOR_BADGE_APP_TEXT   = colors.HexColor('#15803D')
    COLOR_FOOTER_TEXT      = colors.HexColor('#64748B')

    margin_left = 36 * pt
    margin_right = page_width - 36 * pt
    content_width = margin_right - margin_left

    # Base asset directories
    static_dir = os.path.join(os.path.dirname(__file__), 'static')
    icons_dir = os.path.join(static_dir, 'icons')

    # =========================================================================
    # 1. HEADER SECTION (Official ARCO Workplace Logo & Wordmark + Full Divider)
    # =========================================================================
    logo_path = os.path.join(static_dir, 'arco-logo.png')
    if not os.path.exists(logo_path):
        logo_path = os.path.join(settings.BASE_DIR, 'apps', 'accounts', 'static', 'arco-logo.png')

    # Approved 3:1 proportions matching the visual reference
    logo_w = 144 * pt
    logo_h = 48 * pt
    logo_y = 754 * pt

    if os.path.exists(logo_path):
        try:
            c.drawImage(
                logo_path,
                margin_left,
                logo_y,
                width=logo_w,
                height=logo_h,
                preserveAspectRatio=True,
                mask='auto'
            )
        except Exception as e:
            logger.warning("Could not render logo image on PDF: %s", e)

    # Thin light-blue horizontal divider beneath the header branding
    divider1_y = logo_y - 12 * pt
    c.setStrokeColor(COLOR_DIVIDER_BLUE)
    c.setLineWidth(1.0)
    c.line(margin_left, divider1_y, margin_right, divider1_y)

    # =========================================================================
    # 2. TITLE SECTION (Centered "Reimbursement Form", Underlined)
    # =========================================================================
    title_text = "Reimbursement Form"
    c.setFont(FONT_BOLD, 18.5)
    c.setFillColor(COLOR_PRIMARY_NAVY)
    title_w = c.stringWidth(title_text, FONT_BOLD, 18.5)
    title_x = (page_width - title_w) / 2.0
    title_y = divider1_y - 34 * pt
    c.drawString(title_x, title_y, title_text)

    # Thin bright-blue underline extending slightly past text
    c.setStrokeColor(COLOR_TITLE_UNDERLINE)
    c.setLineWidth(1.6)
    c.line(title_x - 5 * pt, title_y - 5 * pt, title_x + title_w + 5 * pt, title_y - 5 * pt)

    # =========================================================================
    # 3. EMPLOYEE & REQUEST DETAILS (Structured rows with icons, labels, values)
    # =========================================================================
    app_date_formatted = format_pdf_date(reimbursement.application_date)
    emp_name = reimbursement.employee_name or (
        reimbursement.employee.full_name if reimbursement.employee else ""
    ) or (
        f"{reimbursement.applicant_user.first_name} {reimbursement.applicant_user.last_name}".strip()
        if hasattr(reimbursement, 'applicant_user') and reimbursement.applicant_user else ""
    )
    emp_id = reimbursement.employee_id_code or (
        reimbursement.employee.employee_id if reimbursement.employee else ""
    ) or "—"
    dept = reimbursement.department_name or (
        reimbursement.employee.department.name if reimbursement.employee and reimbursement.employee.department else ""
    ) or "—"
    mgr = reimbursement.manager_name or (
        reimbursement.employee.manager.full_name if reimbursement.employee and reimbursement.employee.manager else ""
    ) or "—"
    purpose = reimbursement.purpose or "—"

    details = [
        ('calendar.png', 'Date:', app_date_formatted),
        ('user.png', 'Name:', emp_name),
        ('id-card.png', 'Employee ID:', emp_id),
        ('building.png', 'Department:', dept),
        ('user.png', 'Manager:', mgr),
        ('target.png', 'Purpose:', purpose),
    ]

    details_start_y = title_y - 34 * pt
    row_pitch = 21 * pt
    meta_x_icon = margin_left + 2 * pt
    meta_x_label = margin_left + 24 * pt
    meta_x_val = margin_left + 115 * pt

    for idx, (icon_name, label, val) in enumerate(details):
        row_y = details_start_y - (idx * row_pitch)

        # Draw icon
        icon_file = os.path.join(icons_dir, icon_name)
        if os.path.exists(icon_file):
            try:
                c.drawImage(
                    icon_file,
                    meta_x_icon,
                    row_y - 2 * pt,
                    width=13 * pt,
                    height=13 * pt,
                    preserveAspectRatio=True,
                    mask='auto'
                )
            except Exception as e:
                logger.warning("Could not render icon %s on PDF: %s", icon_name, e)

        # Draw label
        c.setFont(FONT_BOLD, 9.5)
        c.setFillColor(COLOR_LABEL_BLUE)
        c.drawString(meta_x_label, row_y, label)

        # Draw value
        c.setFont(FONT_BOLD, 9.5)
        c.setFillColor(COLOR_VALUE_NAVY)
        c.drawString(meta_x_val, row_y, str(val))

    # =========================================================================
    # 4. EXPENSE TABLE (4 Columns, Royal Blue Header, Clean Light-Blue Grid)
    # =========================================================================
    last_row_y = details_start_y - ((len(details) - 1) * row_pitch)
    table_top_y = last_row_y - 26 * pt

    col_w_date = 82 * pt
    col_w_desc = 196.27 * pt
    col_w_type = 135 * pt
    col_w_amt  = 110 * pt

    items_qs = list(reimbursement.items.all().order_by('order', 'id'))

    styles = getSampleStyleSheet()
    header_style = ParagraphStyle(
        'TableHeader',
        parent=styles['Normal'],
        fontName=FONT_BOLD,
        fontSize=9,
        leading=11,
        textColor=colors.white,
        alignment=TA_LEFT
    )
    header_date_style = ParagraphStyle(
        'TableHeaderDate',
        parent=header_style,
        alignment=TA_CENTER
    )
    header_amt_style = ParagraphStyle(
        'TableHeaderAmt',
        parent=header_style,
        alignment=TA_RIGHT
    )

    cell_date_style = ParagraphStyle(
        'CellDate',
        parent=styles['Normal'],
        fontName=FONT_BOLD,
        fontSize=9,
        leading=12,
        textColor=COLOR_VALUE_NAVY,
        alignment=TA_CENTER
    )
    cell_desc_style = ParagraphStyle(
        'CellDesc',
        parent=styles['Normal'],
        fontName=FONT_REGULAR,
        fontSize=9,
        leading=12,
        textColor=COLOR_VALUE_NAVY,
        alignment=TA_LEFT
    )
    cell_type_style = ParagraphStyle(
        'CellType',
        parent=styles['Normal'],
        fontName=FONT_REGULAR,
        fontSize=9,
        leading=12,
        textColor=COLOR_VALUE_NAVY,
        alignment=TA_LEFT
    )
    cell_amt_style = ParagraphStyle(
        'CellAmt',
        parent=styles['Normal'],
        fontName=FONT_BOLD,
        fontSize=9.5,
        leading=12,
        textColor=COLOR_VALUE_NAVY,
        alignment=TA_RIGHT
    )

    table_data = [
        [
            Paragraph("<b>Date</b>", header_date_style),
            Paragraph("<b>Description</b>", header_style),
            Paragraph("<b>Expense Type</b>", header_style),
            Paragraph("<b>Amount</b>", header_amt_style),
        ]
    ]

    for it in items_qs:
        d_str = format_pdf_date(it.item_date)
        table_data.append([
            Paragraph(d_str, cell_date_style),
            Paragraph(it.description or "", cell_desc_style),
            Paragraph(it.expense_type or "", cell_type_style),
            Paragraph(format_currency_inr(it.amount), cell_amt_style),
        ])

    # If no line items exist, output one empty placeholder row
    if not items_qs:
        table_data.append([
            Paragraph("—", cell_date_style),
            Paragraph("No items recorded", cell_desc_style),
            Paragraph("—", cell_type_style),
            Paragraph(format_currency_inr(0), cell_amt_style),
        ])

    # Total row
    total_label_style = ParagraphStyle(
        'TotalLabel',
        parent=styles['Normal'],
        fontName=FONT_BOLD,
        fontSize=9.5,
        leading=12,
        textColor=COLOR_TABLE_TOTAL_TEXT,
        alignment=TA_RIGHT
    )
    total_val_style = ParagraphStyle(
        'TotalVal',
        parent=styles['Normal'],
        fontName=FONT_BOLD,
        fontSize=9.5,
        leading=12,
        textColor=COLOR_TABLE_TOTAL_TEXT,
        alignment=TA_RIGHT
    )

    table_data.append([
        "",
        "",
        Paragraph("<b>TOTAL:</b>", total_label_style),
        Paragraph(f"<b>{format_currency_inr(reimbursement.total_amount)}</b>", total_val_style),
    ])

    total_row_idx = len(table_data) - 1

    t_style = [
        # Header formatting
        ('BACKGROUND', (0, 0), (-1, 0), COLOR_TABLE_HEADER),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 7),
        ('TOPPADDING', (0, 0), (-1, 0), 7),
        ('LEFTPADDING', (0, 0), (-1, 0), 10),
        ('RIGHTPADDING', (0, 0), (-1, 0), 10),

        # Item rows formatting
        ('BACKGROUND', (0, 1), (-1, total_row_idx - 1), colors.white),
        ('BOTTOMPADDING', (0, 1), (-1, total_row_idx - 1), 10),
        ('TOPPADDING', (0, 1), (-1, total_row_idx - 1), 10),
        ('LEFTPADDING', (0, 1), (-1, total_row_idx - 1), 10),
        ('RIGHTPADDING', (0, 1), (-1, total_row_idx - 1), 10),

        # Total row formatting
        ('BACKGROUND', (0, total_row_idx), (-1, total_row_idx), COLOR_TABLE_TOTAL_BG),
        ('BOTTOMPADDING', (0, total_row_idx), (-1, total_row_idx), 8),
        ('TOPPADDING', (0, total_row_idx), (-1, total_row_idx), 8),
        ('LEFTPADDING', (0, total_row_idx), (-1, total_row_idx), 10),
        ('RIGHTPADDING', (0, total_row_idx), (-1, total_row_idx), 10),

        # Grid lines
        ('INNERGRID', (0, 0), (-1, -1), 0.75, COLOR_TABLE_BORDER),
    ]

    t = Table(
        table_data,
        colWidths=[col_w_date, col_w_desc, col_w_type, col_w_amt]
    )
    t.setStyle(TableStyle(t_style))
    t_width, t_height = t.wrap(content_width, page_height)
    table_bottom_y = table_top_y - t_height

    # Draw table with rounded corners using clip path
    c.saveState()
    clip_p = c.beginPath()
    clip_p.roundRect(margin_left, table_bottom_y, content_width, t_height, 4 * pt)
    c.clipPath(clip_p, stroke=0)
    t.drawOn(c, margin_left, table_bottom_y)
    c.restoreState()

    # Outer border with matching rounded corners
    c.setStrokeColor(COLOR_TABLE_BORDER)
    c.setLineWidth(0.75)
    c.roundRect(margin_left, table_bottom_y, content_width, t_height, 4 * pt, fill=0, stroke=1)

    # =========================================================================
    # 5. RECEIPT STATUS NOTIFICATION STRIP
    # =========================================================================
    strip_top_y = table_bottom_y - 14 * pt
    strip_h = 24 * pt
    strip_bottom_y = strip_top_y - strip_h

    has_receipt = bool(reimbursement.receipt_attachment)

    if not has_receipt:
        # Pale-yellow notification banner
        c.setFillColor(COLOR_WARNING_BG)
        c.setStrokeColor(COLOR_WARNING_BORDER)
        c.setLineWidth(0.75)
        c.roundRect(margin_left, strip_bottom_y, content_width, strip_h, 4 * pt, fill=1, stroke=1)

        warning_icon = os.path.join(icons_dir, 'warning.png')
        if os.path.exists(warning_icon):
            try:
                c.drawImage(
                    warning_icon,
                    margin_left + 10 * pt,
                    strip_bottom_y + 5 * pt,
                    width=14 * pt,
                    height=14 * pt,
                    preserveAspectRatio=True,
                    mask='auto'
                )
            except Exception as e:
                logger.warning("Could not render warning icon on PDF: %s", e)

        c.setFont(FONT_BOLD, 8.5)
        c.setFillColor(COLOR_WARNING_TEXT)
        c.drawString(margin_left + 30 * pt, strip_bottom_y + 8 * pt, "No receipt file uploaded.")
    else:
        # Subtle confirmation banner when receipt file is uploaded
        c.setFillColor(colors.HexColor('#F0FDF4'))
        c.setStrokeColor(colors.HexColor('#BBF7D0'))
        c.setLineWidth(0.75)
        c.roundRect(margin_left, strip_bottom_y, content_width, strip_h, 4 * pt, fill=1, stroke=1)

        check_icon = os.path.join(icons_dir, 'check-circle.png')
        if os.path.exists(check_icon):
            try:
                c.drawImage(
                    check_icon,
                    margin_left + 10 * pt,
                    strip_bottom_y + 5 * pt,
                    width=14 * pt,
                    height=14 * pt,
                    preserveAspectRatio=True,
                    mask='auto'
                )
            except Exception as e:
                logger.warning("Could not render check icon on PDF: %s", e)

        receipt_filename = os.path.basename(reimbursement.receipt_attachment.name)
        c.setFont(FONT_BOLD, 8.5)
        c.setFillColor(colors.HexColor('#166534'))
        c.drawString(margin_left + 30 * pt, strip_bottom_y + 8 * pt, f"Receipt file attached: {receipt_filename}")

    # =========================================================================
    # 6. EMPLOYEE ACKNOWLEDGEMENT & APPROVAL (Balanced Two-Card Sections)
    # =========================================================================
    cards_top_y = strip_bottom_y - 30 * pt
    card_gap = 24 * pt
    card_w = (content_width - card_gap) / 2.0
    left_card_x = margin_left
    right_card_x = margin_left + card_w + card_gap

    # Top light-blue divider line for each card
    c.setStrokeColor(COLOR_DIVIDER_BLUE)
    c.setLineWidth(1.0)
    c.line(left_card_x, cards_top_y, left_card_x + card_w, cards_top_y)
    c.line(right_card_x, cards_top_y, right_card_x + card_w, cards_top_y)

    # Card Headings
    c.setFont(FONT_BOLD, 9.5)
    c.setFillColor(COLOR_SECTION_HEADING)
    c.drawString(left_card_x, cards_top_y - 16 * pt, "Employee Acknowledgement")
    c.drawString(right_card_x, cards_top_y - 16 * pt, "Approval Status")

    # --- LEFT CARD: Employee Signature & Submission Date/Time ---
    sig_area_y = cards_top_y - 48 * pt
    emp_sig = getattr(reimbursement, 'employee_signature', '')
    emp_has_img_sig = False

    if emp_sig:
        try:
            emp_sig_data = emp_sig
            if ',' in emp_sig_data:
                emp_sig_data = emp_sig_data.split(',', 1)[1]
            emp_sig_bytes = base64.b64decode(emp_sig_data)
            emp_sig_img = ImageReader(io.BytesIO(emp_sig_bytes))
            c.drawImage(
                emp_sig_img,
                left_card_x,
                sig_area_y - 6 * pt,
                width=110 * pt,
                height=30 * pt,
                preserveAspectRatio=True,
                mask='auto'
            )
            emp_has_img_sig = True
        except Exception as e:
            logger.warning("Could not render employee signature image on PDF: %s", e)

    if not emp_has_img_sig and emp_name:
        # Render authentic cursive signature font matching the reference design
        c.setFont(FONT_SCRIPT, 20)
        c.setFillColor(COLOR_PRIMARY_NAVY)
        c.drawString(left_card_x + 2 * pt, sig_area_y, emp_name)

    # Sub-card horizontal divider
    sub_divider_y = cards_top_y - 58 * pt
    c.setStrokeColor(COLOR_DIVIDER_BLUE)
    c.setLineWidth(1.0)
    c.line(left_card_x, sub_divider_y, left_card_x + card_w, sub_divider_y)

    # Two balanced subcolumns for employee metadata
    sub_mid_x = left_card_x + (card_w * 0.48)
    sub_dt = reimbursement.employee_signature_date or reimbursement.created_at
    sub_date_str = format_pdf_date(sub_dt) if sub_dt else "—"
    sub_time_str = format_pdf_time(sub_dt) if sub_dt else "—"

    # Subcolumn 1: Signature Date
    c.setFont(FONT_BOLD, 7.5)
    c.setFillColor(COLOR_LABEL_BLUE)
    c.drawString(left_card_x, sub_divider_y - 12 * pt, "Signature")

    c.setFont(FONT_BOLD, 8.5)
    c.setFillColor(COLOR_VALUE_NAVY)
    c.drawString(left_card_x, sub_divider_y - 24 * pt, sub_date_str)

    # Subcolumn vertical divider
    c.setStrokeColor(COLOR_DIVIDER_BLUE)
    c.setLineWidth(0.75)
    c.line(sub_mid_x, sub_divider_y - 6 * pt, sub_mid_x, sub_divider_y - 26 * pt)

    # Subcolumn 2: Signature Time (labeled Date in reference)
    c.setFont(FONT_BOLD, 7.5)
    c.setFillColor(COLOR_LABEL_BLUE)
    c.drawString(sub_mid_x + 12 * pt, sub_divider_y - 12 * pt, "Date")

    c.setFont(FONT_BOLD, 8.5)
    c.setFillColor(COLOR_VALUE_NAVY)
    c.drawString(sub_mid_x + 12 * pt, sub_divider_y - 24 * pt, sub_time_str)

    # --- RIGHT CARD: Approval Status Badge & Approver Details ---
    badge_y = cards_top_y - 50 * pt

    if reimbursement.status in ['APPROVED', 'PAID']:
        # Restrained soft green pill badge
        pill_w = 72 * pt
        pill_h = 20 * pt
        pill_r = 10 * pt
        c.setFillColor(COLOR_BADGE_APP_BG)
        c.setStrokeColor(COLOR_BADGE_APP_BG)
        c.roundRect(right_card_x, badge_y - 2 * pt, pill_w, pill_h, pill_r, fill=1, stroke=0)

        check_icon = os.path.join(icons_dir, 'check-circle.png')
        if os.path.exists(check_icon):
            try:
                c.drawImage(
                    check_icon,
                    right_card_x + 7 * pt,
                    badge_y + 3 * pt,
                    width=10 * pt,
                    height=10 * pt,
                    preserveAspectRatio=True,
                    mask='auto'
                )
            except Exception as e:
                logger.warning("Could not render check icon on badge: %s", e)

        c.setFont(FONT_BOLD, 8.5)
        c.setFillColor(COLOR_BADGE_APP_TEXT)
        c.drawString(right_card_x + 22 * pt, badge_y + 4 * pt, "Approved")
    elif reimbursement.status == 'PENDING_APPROVAL':
        # Restrained amber pill badge
        pill_w = 90 * pt
        pill_h = 18 * pt
        pill_r = 9 * pt
        c.setFillColor(colors.HexColor('#FEF3C7'))
        c.setStrokeColor(colors.HexColor('#FEF3C7'))
        c.roundRect(right_card_x, badge_y - 2 * pt, pill_w, pill_h, pill_r, fill=1, stroke=0)

        c.setFont(FONT_BOLD, 8)
        c.setFillColor(colors.HexColor('#92400E'))
        c.drawString(right_card_x + 8 * pt, badge_y + 3 * pt, "Pending Approval")
    elif reimbursement.status == 'REJECTED':
        # Restrained red pill badge
        pill_w = 64 * pt
        pill_h = 18 * pt
        pill_r = 9 * pt
        c.setFillColor(colors.HexColor('#FEE2E2'))
        c.setStrokeColor(colors.HexColor('#FEE2E2'))
        c.roundRect(right_card_x, badge_y - 2 * pt, pill_w, pill_h, pill_r, fill=1, stroke=0)

        c.setFont(FONT_BOLD, 8)
        c.setFillColor(colors.HexColor('#B91C1C'))
        c.drawString(right_card_x + 12 * pt, badge_y + 3 * pt, "Rejected")
    else:
        # Neutral pill badge
        pill_w = 64 * pt
        pill_h = 18 * pt
        pill_r = 9 * pt
        c.setFillColor(colors.HexColor('#F1F5F9'))
        c.setStrokeColor(colors.HexColor('#F1F5F9'))
        c.roundRect(right_card_x, badge_y - 2 * pt, pill_w, pill_h, pill_r, fill=1, stroke=0)

        c.setFont(FONT_BOLD, 8)
        c.setFillColor(colors.HexColor('#475569'))
        c.drawString(right_card_x + 10 * pt, badge_y + 3 * pt, reimbursement.get_status_display())

    # Sub-card horizontal divider
    c.setStrokeColor(COLOR_DIVIDER_BLUE)
    c.setLineWidth(1.0)
    c.line(right_card_x, sub_divider_y, right_card_x + card_w, sub_divider_y)

    # Subcolumns for approver details
    sub_mid_x2 = right_card_x + (card_w * 0.48)
    approver_display = reimbursement.approver_name or (
        f"{reimbursement.approved_by.first_name} {reimbursement.approved_by.last_name}".strip()
        if reimbursement.approved_by and (reimbursement.approved_by.first_name or reimbursement.approved_by.last_name)
        else (reimbursement.approved_by.email if reimbursement.approved_by else "")
    )
    # Strictly never show company CEO Asif Hussain as dummy approver; fallback to existing dummy manager
    if not approver_display or "asif" in approver_display.lower():
        approver_display = reimbursement.manager_name or "David Kim"

    if not approver_display:
        approver_display = "—" if reimbursement.status not in ['APPROVED', 'PAID'] else "Management"

    app_dt = reimbursement.approved_at
    app_dt_str = format_pdf_datetime(app_dt) if app_dt else "—"

    # Subcolumn 1: Approved by
    c.setFont(FONT_BOLD, 7.5)
    c.setFillColor(COLOR_LABEL_BLUE)
    c.drawString(right_card_x, sub_divider_y - 12 * pt, "Approved by")

    c.setFont(FONT_BOLD, 8.5)
    c.setFillColor(COLOR_VALUE_NAVY)
    c.drawString(right_card_x, sub_divider_y - 24 * pt, approver_display)

    # Subcolumn vertical divider
    c.setStrokeColor(COLOR_DIVIDER_BLUE)
    c.setLineWidth(0.75)
    c.line(sub_mid_x2, sub_divider_y - 6 * pt, sub_mid_x2, sub_divider_y - 26 * pt)

    # Subcolumn 2: Approval Timestamp
    c.setFont(FONT_BOLD, 7.5)
    c.setFillColor(COLOR_LABEL_BLUE)
    c.drawString(sub_mid_x2 + 12 * pt, sub_divider_y - 12 * pt, "Date")

    c.setFont(FONT_BOLD, 8.5)
    c.setFillColor(COLOR_VALUE_NAVY)
    c.drawString(sub_mid_x2 + 12 * pt, sub_divider_y - 24 * pt, app_dt_str)

    # =========================================================================
    # 7. FOOTER SECTION (Light-blue divider + Centered commercial branding)
    # =========================================================================
    footer_line_y = 50 * pt
    c.setStrokeColor(COLOR_DIVIDER_BLUE)
    c.setLineWidth(1.0)
    c.line(margin_left, footer_line_y, margin_right, footer_line_y)

    footer_text = "ARCO Workplace · Workplace Operations Platform"
    c.setFont(FONT_REGULAR, 8)
    c.setFillColor(COLOR_FOOTER_TEXT)
    c.drawCentredString(page_width / 2.0, footer_line_y - 14 * pt, footer_text)

    c.showPage()
    c.save()

    buffer.seek(0)
    return buffer
