# apps/assets/reports.py
"""
Asset Reports & Document Export Engine for ARCO IT HUB.
Generates enterprise Excel (.xlsx) workbooks, Word (.docx) executive reports,
and official Asset Handover & Custody slips (.docx).
"""

import io
from datetime import timedelta, date
from decimal import Decimal
from django.utils import timezone
from django.db.models import Count, Sum, Q
from django.db.models.functions import Coalesce

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

from .models import Asset, AssetType, AssetStatus, AssetCondition, get_asset_business_order_case
from apps.employees.models import Department, Employee


REPORT_TYPES = {
    'master_inventory': 'Master Hardware & Asset Inventory',
    'department_allocation': 'Asset Allocation by Department',
    'warranty_lifecycle': 'Warranty & Asset Lifecycle Audit',
    'available_pool': 'Available & In-Stock Device Pool',
    'maintenance_repair': 'Maintenance, In-Repair & Retired Assets',
    'custody_acknowledgment': 'Asset Custody & Employee Acknowledgments',
}


def get_asset_report_queryset(params):
    """
    Builds a scoped queryset of Assets according to report type and filter parameters.
    """
    qs = Asset.objects.select_related(
        'asset_type',
        'assigned_to',
        'assigned_to__department',
        'vendor_supplier',
    ).all()

    report_type = params.get('report_type', 'master_inventory')

    # Apply report-type specific base scoping
    if report_type == 'available_pool':
        qs = qs.filter(status=AssetStatus.AVAILABLE, assigned_to__isnull=True)
    elif report_type == 'maintenance_repair':
        qs = qs.filter(status__in=[
            AssetStatus.IN_REPAIR,
            AssetStatus.DAMAGED,
            AssetStatus.LOST,
            AssetStatus.RETIRED,
            AssetStatus.DISPOSED,
        ])
    elif report_type == 'custody_acknowledgment':
        qs = qs.filter(status=AssetStatus.ASSIGNED, assigned_to__isnull=False)
    elif report_type == 'warranty_lifecycle':
        qs = qs.exclude(warranty_end_date__isnull=True).order_by('warranty_end_date')

    # Explicit filters
    status = params.get('status')
    if status:
        qs = qs.filter(status=status)

    condition = params.get('condition')
    if condition:
        qs = qs.filter(condition=condition)

    asset_type = params.get('asset_type') or params.get('asset_type_id')
    if asset_type:
        qs = qs.filter(asset_type_id=asset_type)

    department = params.get('department_id') or params.get('department')
    if department:
        qs = qs.filter(assigned_to__department_id=department)

    assigned = params.get('assigned')
    if assigned is not None and str(assigned).strip():
        if str(assigned).lower() in ['true', '1']:
            qs = qs.filter(assigned_to__isnull=False)
        elif str(assigned).lower() in ['false', '0']:
            qs = qs.filter(assigned_to__isnull=True)

    is_acknowledged = params.get('is_acknowledged')
    if is_acknowledged is not None and str(is_acknowledged).strip():
        if str(is_acknowledged).lower() in ['true', '1']:
            qs = qs.filter(is_acknowledged=True)
        elif str(is_acknowledged).lower() in ['false', '0']:
            qs = qs.filter(is_acknowledged=False)

    warranty = params.get('warranty')
    if warranty:
        today = timezone.now().date()
        if warranty == 'expired':
            qs = qs.filter(warranty_end_date__lt=today)
        elif warranty == 'expiring_soon':
            qs = qs.filter(warranty_end_date__gte=today, warranty_end_date__lte=today + timedelta(days=30))
        elif warranty == 'expiring_60':
            qs = qs.filter(warranty_end_date__gte=today, warranty_end_date__lte=today + timedelta(days=60))
        elif warranty == 'expiring_90':
            qs = qs.filter(warranty_end_date__gte=today, warranty_end_date__lte=today + timedelta(days=90))
        elif warranty == 'active':
            qs = qs.filter(warranty_end_date__gt=today + timedelta(days=30))
        elif warranty == 'no_warranty':
            qs = qs.filter(warranty_end_date__isnull=True)

    search = params.get('search')
    if search:
        search = search.strip()
        qs = qs.filter(
            Q(asset_tag__icontains=search) |
            Q(name__icontains=search) |
            Q(manufacturer__icontains=search) |
            Q(model__icontains=search) |
            Q(serial_number__icontains=search) |
            Q(assigned_to__full_name__icontains=search) |
            Q(assigned_to__employee_id__icontains=search) |
            Q(location__icontains=search)
        )

    date_from = params.get('date_from')
    if date_from:
        qs = qs.filter(purchase_date__gte=date_from)

    date_to = params.get('date_to')
    if date_to:
        qs = qs.filter(purchase_date__lte=date_to)

    if report_type != 'warranty_lifecycle':
        qs = qs.annotate(_bo=get_asset_business_order_case()).order_by('_bo', 'asset_tag')

    return qs


def get_asset_reports_summary():
    """
    Computes real-time executive summary statistics across the asset portfolio.
    """
    total_assets = Asset.objects.count()
    valuation_res = Asset.objects.aggregate(total=Coalesce(Sum('purchase_price'), Decimal('0.00')))
    total_valuation = float(valuation_res['total'] or 0.00)

    # Status distribution
    status_counts = dict(Asset.objects.values('status').annotate(count=Count('id')).values_list('status', 'count'))
    available_count = status_counts.get(AssetStatus.AVAILABLE, 0)
    assigned_count = status_counts.get(AssetStatus.ASSIGNED, 0)
    in_repair_count = status_counts.get(AssetStatus.IN_REPAIR, 0)
    damaged_count = status_counts.get(AssetStatus.DAMAGED, 0)
    lost_count = status_counts.get(AssetStatus.LOST, 0)
    retired_count = status_counts.get(AssetStatus.RETIRED, 0)
    disposed_count = status_counts.get(AssetStatus.DISPOSED, 0)

    # Condition distribution
    condition_counts = dict(Asset.objects.values('condition').annotate(count=Count('id')).values_list('condition', 'count'))

    # Type distribution
    by_type = list(
        AssetType.objects.filter(is_active=True)
        .annotate(count=Count('assets'))
        .values('id', 'name', 'count')
        .order_by('-count')
    )

    # Department breakdown
    by_department = list(
        Department.objects.annotate(
            count=Count('employees__assigned_assets'),
            total_value=Coalesce(Sum('employees__assigned_assets__purchase_price'), Decimal('0.00'))
        ).values('id', 'name', 'count', 'total_value').order_by('-count')
    )
    # Include unassigned count
    unassigned_count = Asset.objects.filter(assigned_to__isnull=True).count()
    unassigned_val = float(Asset.objects.filter(assigned_to__isnull=True).aggregate(
        total=Coalesce(Sum('purchase_price'), Decimal('0.00'))
    )['total'] or 0.00)

    by_department.append({
        'id': 0,
        'name': 'Unassigned / In Stock',
        'count': unassigned_count,
        'total_value': unassigned_val,
    })

    # Warranty statistics
    today = timezone.now().date()
    expired_w = Asset.objects.filter(warranty_end_date__lt=today).count()
    expiring_30 = Asset.objects.filter(warranty_end_date__gte=today, warranty_end_date__lte=today + timedelta(days=30)).count()
    expiring_60 = Asset.objects.filter(warranty_end_date__gte=today, warranty_end_date__lte=today + timedelta(days=60)).count()
    active_w = Asset.objects.filter(warranty_end_date__gt=today + timedelta(days=30)).count()
    no_w = Asset.objects.filter(warranty_end_date__isnull=True).count()

    # Custody & Acknowledgement
    assigned_assets = Asset.objects.filter(status=AssetStatus.ASSIGNED, assigned_to__isnull=False)
    total_assigned = assigned_assets.count()
    acknowledged = assigned_assets.filter(is_acknowledged=True).count()
    pending_acknowledgment = total_assigned - acknowledged

    return {
        'total_assets': total_assets,
        'total_valuation': total_valuation,
        'by_status': {
            'available': available_count,
            'assigned': assigned_count,
            'in_repair': in_repair_count,
            'damaged': damaged_count,
            'lost': lost_count,
            'retired': retired_count,
            'disposed': disposed_count,
        },
        'by_condition': condition_counts,
        'by_type': by_type,
        'by_department': by_department,
        'warranty': {
            'expired': expired_w,
            'expiring_30': expiring_30,
            'expiring_60': expiring_60,
            'active': active_w,
            'no_warranty': no_w,
        },
        'custody': {
            'total_assigned': total_assigned,
            'acknowledged': acknowledged,
            'pending_acknowledgment': pending_acknowledgment,
            'compliance_rate': round((acknowledged / total_assigned * 100) if total_assigned > 0 else 100, 1),
        },
    }


# ── Excel Export Generator ────────────────────────────────────────────────────

def generate_asset_excel_report(queryset, report_type='master_inventory', filters_meta=None, generated_by='IT Staff'):
    """
    Generates a professionally styled Microsoft Excel (.xlsx) workbook using openpyxl.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    report_title = REPORT_TYPES.get(report_type, 'Asset Inventory Report')
    ws.title = report_title[:31]  # Excel tab name max 31 chars

    # Palette
    NAVY = '071A3B'
    ACCENT_BLUE = '3A7BE0'
    LIGHT_BG = 'F4F6F9'
    BORDER_GREY = 'CBD5E1'
    WHITE = 'FFFFFF'
    ZEBRA_FILL = 'F8FAFC'

    font_title = Font(name='Calibri', size=16, bold=True, color=WHITE)
    font_sub = Font(name='Calibri', size=11, italic=True, color=WHITE)
    font_meta = Font(name='Calibri', size=10, bold=False, color='334155')
    font_header = Font(name='Calibri', size=11, bold=True, color=WHITE)
    font_data = Font(name='Calibri', size=10, color='0F172A')
    font_bold = Font(name='Calibri', size=10, bold=True, color='0F172A')

    fill_title = PatternFill(start_color=NAVY, end_color=NAVY, fill_type='solid')
    fill_header = PatternFill(start_color=NAVY, end_color=NAVY, fill_type='solid')
    fill_zebra = PatternFill(start_color=ZEBRA_FILL, end_color=ZEBRA_FILL, fill_type='solid')
    fill_white = PatternFill(start_color=WHITE, end_color=WHITE, fill_type='solid')
    fill_summary = PatternFill(start_color='E2E8F0', end_color='E2E8F0', fill_type='solid')

    thin_border = Border(
        left=Side(style='thin', color=BORDER_GREY),
        right=Side(style='thin', color=BORDER_GREY),
        top=Side(style='thin', color=BORDER_GREY),
        bottom=Side(style='thin', color=BORDER_GREY),
    )
    double_bottom_border = Border(
        top=Side(style='thin', color=NAVY),
        bottom=Side(style='double', color=NAVY),
        left=Side(style='thin', color=BORDER_GREY),
        right=Side(style='thin', color=BORDER_GREY),
    )

    # 1. Company Banner Header (Rows 1-2)
    ws.merge_cells('A1:P1')
    cell_a1 = ws['A1']
    cell_a1.value = 'ARCO FINTECH  |  IT INFRASTRUCTURE & ASSET MANAGEMENT'
    cell_a1.font = font_title
    cell_a1.fill = fill_title
    cell_a1.alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 32

    ws.merge_cells('A2:P2')
    cell_a2 = ws['A2']
    cell_a2.value = f'{report_title.upper()} — GENERATED ON {timezone.now().strftime("%d-%b-%Y %H:%M UTC")}'
    cell_a2.font = font_sub
    cell_a2.fill = PatternFill(start_color=ACCENT_BLUE, end_color=ACCENT_BLUE, fill_type='solid')
    cell_a2.alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[2].height = 22

    # 2. Metadata Block (Rows 4-5)
    total_records = queryset.count()
    total_val = float(queryset.aggregate(val=Coalesce(Sum('purchase_price'), Decimal('0.00')))['val'] or 0)

    ws['A4'] = 'Report Scope:'
    ws['B4'] = report_title
    ws['D4'] = 'Generated By:'
    ws['E4'] = generated_by
    ws['G4'] = 'Total Assets:'
    ws['H4'] = total_records
    ws['J4'] = 'Total Valuation:'
    ws['K4'] = total_val
    ws['K4'].number_format = '₹#,##0.00'

    for col in ['A4', 'D4', 'G4', 'J4']:
        ws[col].font = font_bold
    for col in ['B4', 'E4', 'H4', 'K4']:
        ws[col].font = font_meta

    if filters_meta:
        ws['A5'] = 'Filters Applied:'
        ws['B5'] = filters_meta
        ws['A5'].font = font_bold
        ws['B5'].font = font_meta
        ws.row_dimensions[5].height = 18

    ws.row_dimensions[4].height = 20
    ws.row_dimensions[6].height = 8

    # 3. Table Headers (Row 7)
    headers = [
        'Asset Tag',
        'Device Name',
        'Type',
        'Manufacturer',
        'Model',
        'Serial Number',
        'Status',
        'Condition',
        'Assigned To',
        'Employee ID',
        'Department',
        'Location',
        'Purchase Date',
        'Purchase Price',
        'Warranty End',
        'Warranty Status',
    ]

    header_row_idx = 7
    ws.row_dimensions[header_row_idx].height = 26

    for col_num, header_title in enumerate(headers, 1):
        cell = ws.cell(row=header_row_idx, column=col_num)
        cell.value = header_title
        cell.font = font_header
        cell.fill = fill_header
        cell.border = thin_border
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

    # 4. Data Rows
    current_row = 8
    for asset in queryset:
        dept_name = asset.assigned_to.department.name if (asset.assigned_to and asset.assigned_to.department) else '—'
        emp_name = asset.assigned_to.full_name if asset.assigned_to else 'Unassigned'
        emp_code = asset.assigned_to.employee_id if asset.assigned_to else '—'
        price = float(asset.purchase_price) if asset.purchase_price else 0.0

        row_data = [
            asset.asset_tag,
            asset.name,
            asset.asset_type.name if asset.asset_type else '—',
            asset.manufacturer or '—',
            asset.model or '—',
            asset.serial_number or '—',
            asset.get_status_display(),
            asset.get_condition_display(),
            emp_name,
            emp_code,
            dept_name,
            asset.location or '—',
            asset.purchase_date.strftime('%Y-%m-%d') if asset.purchase_date else '—',
            price,
            asset.warranty_end_date.strftime('%Y-%m-%d') if asset.warranty_end_date else '—',
            asset.warranty_status.replace('_', ' ').title(),
        ]

        ws.row_dimensions[current_row].height = 20
        fill_to_use = fill_zebra if current_row % 2 == 0 else fill_white

        for col_num, val in enumerate(row_data, 1):
            c = ws.cell(row=current_row, column=col_num)
            c.value = val
            c.font = font_data
            c.fill = fill_to_use
            c.border = thin_border

            # Specific alignments & formatting
            if col_num in [1, 6, 10, 13, 15]:  # Tag, serial, emp_id, dates
                c.alignment = Alignment(horizontal='center', vertical='center')
            elif col_num == 14:  # Purchase Price
                c.number_format = '₹#,##0.00'
                c.alignment = Alignment(horizontal='right', vertical='center')
            elif col_num in [7, 8, 16]:  # Status, condition, warranty
                c.alignment = Alignment(horizontal='center', vertical='center')
            else:
                c.alignment = Alignment(horizontal='left', vertical='center')

        current_row += 1

    # 5. Summary Row
    ws.row_dimensions[current_row].height = 24
    summary_cell = ws.cell(row=current_row, column=1)
    summary_cell.value = f'TOTAL ASSETS: {total_records}'
    summary_cell.font = font_bold
    summary_cell.fill = fill_summary
    summary_cell.border = double_bottom_border

    for col in range(2, 14):
        c = ws.cell(row=current_row, column=col)
        c.fill = fill_summary
        c.border = double_bottom_border

    val_cell = ws.cell(row=current_row, column=14)
    val_cell.value = total_val
    val_cell.number_format = '₹#,##0.00'
    val_cell.font = font_bold
    val_cell.fill = fill_summary
    val_cell.border = double_bottom_border
    val_cell.alignment = Alignment(horizontal='right', vertical='center')

    for col in range(15, 17):
        c = ws.cell(row=current_row, column=col)
        c.fill = fill_summary
        c.border = double_bottom_border

    # 6. Auto-fit column widths
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        max_len = 0
        for cell in col:
            # Skip title banner rows
            if cell.row in [1, 2, 4, 5]:
                continue
            val_str = str(cell.value or '')
            if len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 13)

    # Freeze panes below table header
    ws.freeze_panes = 'A8'

    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)
    return stream


# ── Word Export Generator ─────────────────────────────────────────────────────

def set_cell_background(cell, fill_hex):
    """Utility to set XML background shading on a docx table cell."""
    tc_pr = cell._element.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tc_pr.append(shd)


def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    """Utility to set cell padding in twips."""
    tc_pr = cell._element.get_or_add_tcPr()
    tc_mar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tc_pr.append(tc_mar)


def generate_asset_word_report(queryset, report_type='master_inventory', summary_data=None, filters_meta=None, generated_by='IT Staff'):
    """
    Generates a polished Microsoft Word (.docx) executive report using python-docx.
    """
    doc = docx.Document()

    # Configure Margins (0.75 in)
    sections = doc.sections
    for s in sections:
        s.top_margin = Inches(0.75)
        s.bottom_margin = Inches(0.75)
        s.left_margin = Inches(0.75)
        s.right_margin = Inches(0.75)

    report_title = REPORT_TYPES.get(report_type, 'Asset Inventory Report')

    # Brand Colors
    RGB_NAVY = RGBColor(7, 26, 59)
    RGB_BLUE = RGBColor(58, 123, 224)
    RGB_TEXT = RGBColor(15, 23, 42)
    RGB_MUTED = RGBColor(100, 116, 139)

    # Document Header Title
    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_before = Pt(0)
    title_p.paragraph_format.space_after = Pt(2)
    run_org = title_p.add_run('ARCO FINTECH  |  ARCO IT HUB\n')
    run_org.font.size = Pt(11)
    run_org.font.bold = True
    run_org.font.color.rgb = RGB_BLUE

    run_title = title_p.add_run(report_title.upper())
    run_title.font.size = Pt(18)
    run_title.font.bold = True
    run_title.font.color.rgb = RGB_NAVY

    # Metadata Line
    meta_p = doc.add_paragraph()
    meta_p.paragraph_format.space_after = Pt(14)
    r_meta = meta_p.add_run(
        f'Generated: {timezone.now().strftime("%B %d, %Y at %H:%M UTC")}  |  '
        f'Generated By: {generated_by}  |  '
        f'Scope: {report_title}'
    )
    r_meta.font.size = Pt(9.5)
    r_meta.font.color.rgb = RGB_MUTED

    if filters_meta:
        f_p = doc.add_paragraph()
        f_p.paragraph_format.space_after = Pt(12)
        r_f = f_p.add_run(f'Active Filters: {filters_meta}')
        r_f.font.size = Pt(9.5)
        r_f.font.italic = True
        r_f.font.color.rgb = RGB_MUTED

    # Divider line
    div_p = doc.add_paragraph()
    div_p.paragraph_format.space_after = Pt(12)
    r_div = div_p.add_run('—' * 60)
    r_div.font.color.rgb = RGBColor(226, 232, 240)

    # Executive Summary Cards (2x2 Table)
    total_count = queryset.count()
    total_val = float(queryset.aggregate(val=Coalesce(Sum('purchase_price'), Decimal('0.00')))['val'] or 0)
    assigned_count = queryset.filter(status=AssetStatus.ASSIGNED).count()
    assigned_pct = round((assigned_count / total_count * 100), 1) if total_count > 0 else 0
    in_repair = queryset.filter(status=AssetStatus.IN_REPAIR).count()

    h2 = doc.add_heading('1. Executive Portfolio Summary', level=2)
    h2.paragraph_format.space_before = Pt(8)
    h2.paragraph_format.space_after = Pt(6)

    kpi_table = doc.add_table(rows=2, cols=2)
    kpi_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    kpi_table.autofit = False

    kpis = [
        ('TOTAL ASSET INVENTORY', f'{total_count} Devices', 'Across all locations and branches'),
        ('PORTFOLIO VALUATION', f'₹{total_val:,.2f}', 'Total capital hardware expenditure'),
        ('ALLOCATION RATE', f'{assigned_pct}%', f'{assigned_count} of {total_count} actively deployed'),
        ('MAINTENANCE / IN REPAIR', f'{in_repair} Devices', 'Under servicing or technical check'),
    ]

    for idx, (lbl, val, sub) in enumerate(kpis):
        r = idx // 2
        c = idx % 2
        cell = kpi_table.cell(r, c)
        cell.width = Inches(3.3)
        set_cell_background(cell, 'F8FAFC')
        set_cell_margins(cell, top=140, bottom=140, left=180, right=180)

        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(2)
        r1 = p.add_run(f'{lbl}\n')
        r1.font.size = Pt(8.5)
        r1.font.bold = True
        r1.font.color.rgb = RGB_MUTED

        r2 = p.add_run(f'{val}\n')
        r2.font.size = Pt(16)
        r2.font.bold = True
        r2.font.color.rgb = RGB_NAVY

        r3 = p.add_run(sub)
        r3.font.size = Pt(8.5)
        r3.font.color.rgb = RGB_MUTED

    doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # Detailed Asset Inventory Table
    h2_detail = doc.add_heading('2. Detailed Hardware Inventory', level=2)
    h2_detail.paragraph_format.space_before = Pt(12)
    h2_detail.paragraph_format.space_after = Pt(6)

    col_headers = [
        'Tag', 'Device Name', 'Make / Model', 'Serial No', 'Status', 'Custodian', 'Department', 'Valuation'
    ]
    detail_table = doc.add_table(rows=1, cols=len(col_headers))
    detail_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    detail_table.autofit = False

    # Format Header Row
    hdr_cells = detail_table.rows[0].cells
    widths = [Inches(0.9), Inches(1.3), Inches(1.1), Inches(1.0), Inches(0.8), Inches(1.0), Inches(0.9), Inches(0.8)]

    for idx, (c, title) in enumerate(zip(hdr_cells, col_headers)):
        c.width = widths[idx]
        set_cell_background(c, '071A3B')
        set_cell_margins(c, top=120, bottom=120, left=100, right=100)
        p = c.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if idx in [0, 3, 4, 7] else WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(title)
        run.font.size = Pt(8.5)
        run.font.bold = True
        run.font.color.rgb = RGBColor(255, 255, 255)

    # Populate Data
    for row_idx, asset in enumerate(queryset, start=1):
        row = detail_table.add_row()
        cells = row.cells
        bg_hex = 'F8FAFC' if row_idx % 2 == 0 else 'FFFFFF'

        dept = asset.assigned_to.department.name if (asset.assigned_to and asset.assigned_to.department) else '—'
        emp = asset.assigned_to.full_name if asset.assigned_to else 'Unassigned'
        price_str = f'₹{float(asset.purchase_price):,.2f}' if asset.purchase_price else '—'

        values = [
            asset.asset_tag,
            asset.name,
            f'{asset.manufacturer} {asset.model}',
            asset.serial_number or '—',
            asset.get_status_display(),
            emp,
            dept,
            price_str,
        ]

        for col_idx, (cell, val) in enumerate(zip(cells, values)):
            cell.width = widths[col_idx]
            set_cell_background(cell, bg_hex)
            set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if col_idx == 7 else (
                WD_ALIGN_PARAGRAPH.CENTER if col_idx in [0, 3, 4] else WD_ALIGN_PARAGRAPH.LEFT
            )
            r = p.add_run(str(val))
            r.font.size = Pt(8)
            r.font.color.rgb = RGB_TEXT
            if col_idx == 0:
                r.font.bold = True
                r.font.color.rgb = RGB_BLUE

    # Sign-off / Document Control Block
    doc.add_paragraph().paragraph_format.space_after = Pt(14)
    h2_sign = doc.add_heading('3. Document Authorization & Verification', level=2)
    h2_sign.paragraph_format.space_before = Pt(8)
    h2_sign.paragraph_format.space_after = Pt(6)

    sign_table = doc.add_table(rows=2, cols=2)
    sign_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for r in range(2):
        for c in range(2):
            cell = sign_table.cell(r, c)
            cell.width = Inches(3.3)
            set_cell_margins(cell, top=120, bottom=120, left=120, right=120)

    # Prepared By
    p_prep = sign_table.cell(0, 0).paragraphs[0]
    r = p_prep.add_run('Report Prepared By:\n\n___________________________________\nIT Operations Specialist\nDate: ________________________')
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGB_TEXT

    # Approved By
    p_app = sign_table.cell(0, 1).paragraphs[0]
    r = p_app.add_run('Report Verified & Approved By:\n\n___________________________________\nHead of IT / Infrastructure Director\nDate: ________________________')
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGB_TEXT

    # Disclaimer Note
    p_disc = sign_table.cell(1, 0).paragraphs[0]
    p_disc.paragraph_format.space_before = Pt(8)
    r = p_disc.add_run('Confidential — For Internal IT Operations only.')
    r.font.size = Pt(8)
    r.font.italic = True
    r.font.color.rgb = RGB_MUTED

    stream = io.BytesIO()
    doc.save(stream)
    stream.seek(0)
    return stream


# ── Individual Asset Handover Slip Generator ──────────────────────────────────

def generate_asset_handover_slip(asset, generated_by='IT Operations'):
    """
    Generates an official IT Asset Custody & Handover Slip (.docx) for an individual asset.
    Used during equipment issuance, assignment, or employee offboarding.
    """
    doc = docx.Document()

    for s in doc.sections:
        s.top_margin = Inches(0.75)
        s.bottom_margin = Inches(0.75)
        s.left_margin = Inches(0.8)
        s.right_margin = Inches(0.8)

    RGB_NAVY = RGBColor(7, 26, 59)
    RGB_BLUE = RGBColor(58, 123, 224)
    RGB_TEXT = RGBColor(15, 23, 42)
    RGB_MUTED = RGBColor(100, 116, 139)

    # Header
    hdr = doc.add_paragraph()
    hdr.paragraph_format.space_before = Pt(0)
    hdr.paragraph_format.space_after = Pt(2)
    r1 = hdr.add_run('ARCO FINTECH  |  IT INFRASTRUCTURE\n')
    r1.font.size = Pt(11)
    r1.font.bold = True
    r1.font.color.rgb = RGB_BLUE

    r2 = hdr.add_run('IT EQUIPMENT HANDOVER & CUSTODY AGREEMENT')
    r2.font.size = Pt(16)
    r2.font.bold = True
    r2.font.color.rgb = RGB_NAVY

    sub = doc.add_paragraph()
    sub.paragraph_format.space_after = Pt(14)
    r_sub = sub.add_run(
        f'Form Reference: HND-{asset.asset_tag}-{timezone.now().strftime("%Y%m%d")}  |  '
        f'Issued Date: {timezone.now().strftime("%B %d, %Y")}'
    )
    r_sub.font.size = Pt(9.5)
    r_sub.font.color.rgb = RGB_MUTED

    # Section 1: Equipment Details
    h2_eq = doc.add_heading('1. Assigned Hardware / Equipment Details', level=2)
    h2_eq.paragraph_format.space_before = Pt(6)
    h2_eq.paragraph_format.space_after = Pt(4)

    t_eq = doc.add_table(rows=5, cols=4)
    t_eq.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_eq.autofit = False

    eq_fields = [
        ('Asset Tag / Barcode', asset.asset_tag, 'Asset Type', asset.asset_type.name if asset.asset_type else '—'),
        ('Device Name', asset.name, 'Manufacturer', asset.manufacturer or '—'),
        ('Model Number', asset.model or '—', 'Serial Number', asset.serial_number or '—'),
        ('Physical Condition', asset.get_condition_display(), 'Deployment Location', asset.location or 'Hyderabad, Telangana, India'),
        ('Warranty Status', asset.warranty_status.replace('_', ' ').title(), 'End Date', str(asset.warranty_end_date or 'No warranty date')),
    ]

    for row_idx, (f1_lbl, f1_val, f2_lbl, f2_val) in enumerate(eq_fields):
        row = t_eq.rows[row_idx]
        cells = row.cells
        cells[0].width = Inches(1.5)
        cells[1].width = Inches(1.8)
        cells[2].width = Inches(1.5)
        cells[3].width = Inches(1.8)

        # Label 1
        set_cell_background(cells[0], 'F1F5F9')
        set_cell_margins(cells[0], top=60, bottom=60, left=80, right=80)
        p = cells[0].paragraphs[0]
        r = p.add_run(f1_lbl)
        r.font.size = Pt(8.5)
        r.font.bold = True
        r.font.color.rgb = RGB_TEXT

        # Value 1
        set_cell_margins(cells[1], top=60, bottom=60, left=80, right=80)
        p = cells[1].paragraphs[0]
        r = p.add_run(str(f1_val))
        r.font.size = Pt(8.5)
        r.font.color.rgb = RGB_TEXT
        if row_idx == 0:
            r.font.bold = True
            r.font.color.rgb = RGB_BLUE

        # Label 2
        set_cell_background(cells[2], 'F1F5F9')
        set_cell_margins(cells[2], top=60, bottom=60, left=80, right=80)
        p = cells[2].paragraphs[0]
        r = p.add_run(f2_lbl)
        r.font.size = Pt(8.5)
        r.font.bold = True
        r.font.color.rgb = RGB_TEXT

        # Value 2
        set_cell_margins(cells[3], top=60, bottom=60, left=80, right=80)
        p = cells[3].paragraphs[0]
        r = p.add_run(str(f2_val))
        r.font.size = Pt(8.5)
        r.font.color.rgb = RGB_TEXT

    # Section 2: Custodian Information
    doc.add_paragraph().paragraph_format.space_after = Pt(4)
    h2_cust = doc.add_heading('2. Employee Custodian Information', level=2)
    h2_cust.paragraph_format.space_before = Pt(6)
    h2_cust.paragraph_format.space_after = Pt(4)

    t_cust = doc.add_table(rows=3, cols=4)
    t_cust.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_cust.autofit = False

    emp = asset.assigned_to
    cust_fields = [
        ('Employee Name', emp.full_name if emp else 'Unassigned', 'Employee ID', emp.employee_id if emp else '—'),
        ('Department', emp.department.name if (emp and emp.department) else '—', 'Job Title', emp.job_title if emp else '—'),
        ('Email Address', emp.email if emp else '—', 'Assignment Date', str(asset.assigned_date or timezone.now().date())),
    ]

    for row_idx, (f1_lbl, f1_val, f2_lbl, f2_val) in enumerate(cust_fields):
        row = t_cust.rows[row_idx]
        cells = row.cells
        cells[0].width = Inches(1.5)
        cells[1].width = Inches(1.8)
        cells[2].width = Inches(1.5)
        cells[3].width = Inches(1.8)

        # Label 1
        set_cell_background(cells[0], 'F1F5F9')
        set_cell_margins(cells[0], top=60, bottom=60, left=80, right=80)
        p = cells[0].paragraphs[0]
        r = p.add_run(f1_lbl)
        r.font.size = Pt(8.5)
        r.font.bold = True
        r.font.color.rgb = RGB_TEXT

        # Value 1
        set_cell_margins(cells[1], top=60, bottom=60, left=80, right=80)
        p = cells[1].paragraphs[0]
        r = p.add_run(str(f1_val))
        r.font.size = Pt(8.5)
        r.font.color.rgb = RGB_TEXT

        # Label 2
        set_cell_background(cells[2], 'F1F5F9')
        set_cell_margins(cells[2], top=60, bottom=60, left=80, right=80)
        p = cells[2].paragraphs[0]
        r = p.add_run(f2_lbl)
        r.font.size = Pt(8.5)
        r.font.bold = True
        r.font.color.rgb = RGB_TEXT

        # Value 2
        set_cell_margins(cells[3], top=60, bottom=60, left=80, right=80)
        p = cells[3].paragraphs[0]
        r = p.add_run(str(f2_val))
        r.font.size = Pt(8.5)
        r.font.color.rgb = RGB_TEXT

    # Section 3: Terms of Custody & Acceptable Use
    doc.add_paragraph().paragraph_format.space_after = Pt(4)
    h2_terms = doc.add_heading('3. Custody Terms & Conditions', level=2)
    h2_terms.paragraph_format.space_before = Pt(6)
    h2_terms.paragraph_format.space_after = Pt(4)

    terms_text = (
        "1. Ownership: The above equipment remains the exclusive property of the organization at all times.\n"
        "2. Custody & Care: The assigned employee agrees to exercise due care and maintain the device in good working order.\n"
        "3. Incident Reporting: Any damage, operational defect, loss, or theft must be reported to the IT Help Desk within 24 hours.\n"
        "4. Equipment Return: The employee must surrender the equipment upon request, role change, or departure from the company.\n"
        "5. Policy Compliance: The employee agrees to adhere to company Information Security and Acceptable Use policies."
    )
    p_terms = doc.add_paragraph()
    p_terms.paragraph_format.space_after = Pt(8)
    r_terms = p_terms.add_run(terms_text)
    r_terms.font.size = Pt(8.5)
    r_terms.font.color.rgb = RGB_TEXT

    # Section 4: Electronic Acknowledgment Status
    p_ack = doc.add_paragraph()
    p_ack.paragraph_format.space_after = Pt(12)
    if asset.is_acknowledged:
        ack_status_str = f"ELECTRONICALLY ACKNOWLEDGED on {asset.acknowledged_at.strftime('%B %d, %Y at %H:%M UTC') if asset.acknowledged_at else 'Verified'}"
        r_ack = p_ack.add_run(f'STATUS: [✓] {ack_status_str}')
        r_ack.font.bold = True
        r_ack.font.size = Pt(9)
        r_ack.font.color.rgb = RGBColor(5, 150, 105)  # Green
    else:
        r_ack = p_ack.add_run('STATUS: [ ! ] PENDING EMPLOYEE ACKNOWLEDGMENT — Physical signature required below')
        r_ack.font.bold = True
        r_ack.font.size = Pt(9)
        r_ack.font.color.rgb = RGBColor(220, 38, 38)  # Red

    # Section 5: Signature Blocks
    t_sign = doc.add_table(rows=1, cols=2)
    t_sign.alignment = WD_TABLE_ALIGNMENT.CENTER
    t_sign.autofit = False

    c_it = t_sign.cell(0, 0)
    c_it.width = Inches(3.3)
    set_cell_margins(c_it, top=80, bottom=80, left=80, right=80)
    p_it = c_it.paragraphs[0]
    r = p_it.add_run(
        'ISSUED BY (IT REPRESENTATIVE):\n\n\n'
        'Signature: ___________________________\n'
        f'Name: {generated_by}\n'
        f'Date: {timezone.now().strftime("%Y-%m-%d")}'
    )
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGB_TEXT

    c_emp = t_sign.cell(0, 1)
    c_emp.width = Inches(3.3)
    set_cell_margins(c_emp, top=80, bottom=80, left=80, right=80)
    p_emp = c_emp.paragraphs[0]
    emp_display = emp.full_name if emp else 'Employee Custodian'
    r = p_emp.add_run(
        'RECEIVED & ACCEPTED BY (CUSTODIAN):\n\n\n'
        'Signature: ___________________________\n'
        f'Name: {emp_display}\n'
        f'Date: ___________________________'
    )
    r.font.size = Pt(8.5)
    r.font.color.rgb = RGB_TEXT

    stream = io.BytesIO()
    doc.save(stream)
    stream.seek(0)
    return stream

