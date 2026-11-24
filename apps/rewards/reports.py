# backend/apps/rewards/reports.py
"""
Rewards and Recognition Reports and Document Export Engine for ARCO IT HUB.
Generates enterprise Excel (.xlsx) workbooks and Word (.docx) executive reports
for Employee Engagement Programs, Reward Distributions, and Stock Balances.
"""

import io
from datetime import date, timedelta
from decimal import Decimal
from django.utils import timezone
from django.db.models import Count, Sum, Q, F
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

from .models import (
    EngagementProgram,
    RewardItem,
    RewardDistribution,
    ProgramType,
    ProgramStatus,
    RewardCategory,
)
from apps.employees.models import Department, Employee


REPORT_TYPES = {
    'master_distribution': 'Master Reward Distribution Audit',
    'department_allocation': 'Reward Allocation by Department',
    'program_summary': 'Engagement Program Performance and Budget',
    'inventory_stock': 'Reward Stock and Inventory Balance',
    'category_analysis': 'Reward Category and Type Distribution',
    'recipient_audit': 'Employee Recipient Disbursement History',
}


def get_reward_report_queryset(params):
    """
    Builds a scoped queryset of RewardDistributions according to report type and filters.
    """
    report_type = params.get('report_type', 'master_distribution')

    qs = RewardDistribution.objects.select_related(
        'program',
        'item',
        'employee',
        'employee__department',
        'distributed_by',
    ).all()

    # Explicit filters
    program_id = params.get('program') or params.get('program_id')
    if program_id:
        qs = qs.filter(program_id=program_id)

    program_type = params.get('program_type')
    if program_type:
        qs = qs.filter(program__program_type=program_type)

    category = params.get('category')
    if category:
        qs = qs.filter(item__category=category)

    department_id = params.get('department') or params.get('department_id')
    if department_id:
        qs = qs.filter(employee__department_id=department_id)

    employee_id = params.get('employee') or params.get('employee_id')
    if employee_id:
        qs = qs.filter(employee_id=employee_id)

    date_from = params.get('date_from')
    if date_from:
        qs = qs.filter(distribution_date__gte=date_from)

    date_to = params.get('date_to')
    if date_to:
        qs = qs.filter(distribution_date__lte=date_to)

    search = params.get('search')
    if search:
        search = search.strip()
        qs = qs.filter(
            Q(distribution_id__icontains=search) |
            Q(item__reward_name__icontains=search) |
            Q(program__program_name__icontains=search) |
            Q(employee__full_name__icontains=search) |
            Q(employee__employee_id__icontains=search) |
            Q(employee__department__name__icontains=search)
        )

    return qs.order_by('-distribution_date', '-created_at')


def get_reward_reports_summary():
    """
    Computes real-time executive summary statistics across all programs,
    items, and distributions for the reporting dashboard.
    """
    all_programs = EngagementProgram.objects.all()
    all_items = RewardItem.objects.all()
    all_distributions = RewardDistribution.objects.all()

    total_programs = all_programs.count()
    active_programs = all_programs.filter(
        status__in=[ProgramStatus.ACTIVE, ProgramStatus.PARTIALLY_DISTRIBUTED]
    ).count()
    completed_programs = all_programs.filter(status=ProgramStatus.COMPLETED).count()

    total_items_procured = all_items.aggregate(t=Coalesce(Sum('quantity_received'), 0))['t']
    total_units_distributed = all_distributions.aggregate(t=Coalesce(Sum('quantity'), 0))['t']
    total_units_remaining = max(0, total_items_procured - total_units_distributed)

    total_budget_res = all_programs.aggregate(t=Coalesce(Sum('budget'), Decimal('0.00')))
    total_budget = float(total_budget_res['t'] or 0.00)

    unique_recipients = all_distributions.values('employee').distinct().count()

    # Category breakdown
    category_data = []
    for cat_key, cat_label in RewardCategory.choices:
        cat_items = all_items.filter(category=cat_key)
        rec = cat_items.aggregate(t=Coalesce(Sum('quantity_received'), 0))['t']
        dist = all_distributions.filter(item__category=cat_key).aggregate(t=Coalesce(Sum('quantity'), 0))['t']
        if rec > 0 or dist > 0:
            category_data.append({
                'category': cat_key,
                'label': str(cat_label),
                'procured': rec,
                'distributed': dist,
                'remaining': max(0, rec - dist),
            })

    # Department breakdown
    department_data = []
    departments = Department.objects.annotate(
        distributed_count=Coalesce(Sum('employees__reward_distributions__quantity'), 0),
        recipients_count=Count('employees__reward_distributions__employee', distinct=True)
    ).filter(distributed_count__gt=0).order_by('-distributed_count')

    for dept in departments:
        department_data.append({
            'id': dept.id,
            'name': dept.name,
            'distributed_count': dept.distributed_count,
            'recipients_count': dept.recipients_count,
        })

    # Status breakdown
    status_counts = {
        'planned': all_programs.filter(status=ProgramStatus.PLANNED).count(),
        'active': all_programs.filter(status=ProgramStatus.ACTIVE).count(),
        'partially_distributed': all_programs.filter(status=ProgramStatus.PARTIALLY_DISTRIBUTED).count(),
        'completed': all_programs.filter(status=ProgramStatus.COMPLETED).count(),
        'cancelled': all_programs.filter(status=ProgramStatus.CANCELLED).count(),
    }

    # Program type breakdown
    type_counts = []
    for type_key, type_label in ProgramType.choices:
        cnt = all_programs.filter(program_type=type_key).count()
        if cnt > 0:
            type_counts.append({
                'type': type_key,
                'label': str(type_label),
                'count': cnt,
            })

    return {
        'total_programs': total_programs,
        'active_programs': active_programs,
        'completed_programs': completed_programs,
        'total_items_procured': total_items_procured,
        'total_units_distributed': total_units_distributed,
        'total_units_remaining': total_units_remaining,
        'total_budget': total_budget,
        'unique_recipients': unique_recipients,
        'by_category': category_data,
        'by_department': department_data,
        'by_status': status_counts,
        'by_program_type': type_counts,
    }


def generate_reward_excel_report(queryset, report_type='master_distribution', filters_meta='', generated_by='System Admin'):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Reward Distributions"
    ws.views.sheetView[0].showGridLines = True

    NAVY_HEX = "071A3B"
    BLUE_HEX = "3A7BE0"
    BORDER_HEX = "CBD5E1"
    ZEBRA_HEX = "F1F5F9"

    title_font = Font(name="Segoe UI", size=15, bold=True, color="FFFFFF")
    subtitle_font = Font(name="Segoe UI", size=10, italic=True, color="E2E8F0")
    header_font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
    data_font = Font(name="Segoe UI", size=9, color="0F172A")
    meta_font = Font(name="Segoe UI", size=9, color="475569")
    meta_bold = Font(name="Segoe UI", size=9, bold=True, color="0F172A")

    title_fill = PatternFill(start_color=NAVY_HEX, end_color=NAVY_HEX, fill_type="solid")
    header_fill = PatternFill(start_color=BLUE_HEX, end_color=BLUE_HEX, fill_type="solid")
    zebra_fill = PatternFill(start_color=ZEBRA_HEX, end_color=ZEBRA_HEX, fill_type="solid")
    white_fill = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")

    thin_border_side = Side(border_style="thin", color=BORDER_HEX)
    cell_border = Border(
        left=thin_border_side,
        right=thin_border_side,
        top=thin_border_side,
        bottom=thin_border_side,
    )

    align_left = Alignment(horizontal="left", vertical="center")
    align_center = Alignment(horizontal="center", vertical="center")
    align_right = Alignment(horizontal="right", vertical="center")

    report_title = REPORT_TYPES.get(report_type, "Reward and Recognition Distribution Audit")
    ws.merge_cells("A1:J1")
    title_cell = ws["A1"]
    title_cell.value = f"ARCO IT HUB  —  {report_title.upper()}"
    title_cell.font = title_font
    title_cell.fill = title_fill
    title_cell.alignment = align_center

    ws.merge_cells("A2:J2")
    sub_cell = ws["A2"]
    sub_cell.value = f"Generated on {timezone.now().strftime('%d %b %Y at %H:%M UTC')} | Exported by: {generated_by}"
    sub_cell.font = subtitle_font
    sub_cell.fill = title_fill
    sub_cell.alignment = align_center

    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 20

    ws.cell(row=4, column=1, value="Report Scope:").font = meta_bold
    ws.cell(row=4, column=2, value=report_title).font = meta_font
    ws.cell(row=4, column=4, value="Total Records:").font = meta_bold
    ws.cell(row=4, column=5, value=queryset.count()).font = meta_font
    ws.cell(row=4, column=7, value="Filters Applied:").font = meta_bold
    ws.cell(row=4, column=8, value=filters_meta or "None (Full Audit)").font = meta_font

    ws.row_dimensions[4].height = 20

    headers = [
        "Distribution ID",
        "Program Name",
        "Program Type",
        "Reward Item / Title",
        "Category",
        "Recipient Employee",
        "Department",
        "Qty",
        "Disbursed Date",
        "Distributed By",
    ]

    header_row = 6
    ws.row_dimensions[header_row].height = 26
    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=header_row, column=col_idx, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = align_center if col_idx in [1, 3, 5, 8, 9] else align_left
        cell.border = cell_border

    current_row = 7
    total_qty = 0

    for d in queryset:
        ws.row_dimensions[current_row].height = 22
        is_even = (current_row % 2 == 0)
        row_fill = zebra_fill if is_even else white_fill

        emp_str = f"{d.employee.full_name} ({d.employee.employee_id})" if d.employee else "—"
        dept_str = d.employee.department.name if d.employee and d.employee.department else "—"
        dist_by_str = d.distributed_by.full_name if d.distributed_by else "System"

        row_data = [
            (d.distribution_id, align_center),
            (d.program.program_name if d.program else "—", align_left),
            (d.program.get_program_type_display() if d.program else "—", align_center),
            (d.item.reward_name if d.item else "—", align_left),
            (d.item.get_category_display() if d.item else "—", align_center),
            (emp_str, align_left),
            (dept_str, align_left),
            (d.quantity, align_right),
            (d.distribution_date.strftime("%d %b %Y") if d.distribution_date else "—", align_center),
            (dist_by_str, align_left),
        ]

        total_qty += d.quantity

        for col_idx, (val, alignment) in enumerate(row_data, 1):
            cell = ws.cell(row=current_row, column=col_idx, value=val)
            cell.font = data_font
            cell.fill = row_fill
            cell.alignment = alignment
            cell.border = cell_border

        current_row += 1

    ws.row_dimensions[current_row].height = 24
    summary_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
    summary_font = Font(name="Segoe UI", size=9, bold=True, color="0F172A")

    ws.merge_cells(start_row=current_row, start_column=1, end_row=current_row, end_column=7)
    tot_label_cell = ws.cell(row=current_row, column=1, value="TOTAL UNITS DISTRIBUTED:")
    tot_label_cell.font = summary_font
    tot_label_cell.alignment = align_right
    tot_label_cell.fill = summary_fill
    tot_label_cell.border = cell_border

    for c in range(2, 8):
        ws.cell(row=current_row, column=c).border = cell_border
        ws.cell(row=current_row, column=c).fill = summary_fill

    qty_cell = ws.cell(row=current_row, column=8, value=total_qty)
    qty_cell.font = summary_font
    qty_cell.alignment = align_right
    qty_cell.fill = summary_fill
    qty_cell.border = cell_border

    for c in [9, 10]:
        ws.cell(row=current_row, column=c).border = cell_border
        ws.cell(row=current_row, column=c).fill = summary_fill

    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            if cell.row > 2 and cell.value:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    return output


def set_cell_background(cell, fill_hex):
    tc_pr = cell._element.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tc_pr.append(shd)


def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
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


def generate_reward_word_report(queryset, report_type='master_distribution', filters_meta='', generated_by='System Admin'):
    doc = docx.Document()

    for section in doc.sections:
        section.top_margin = Inches(0.75)
        section.bottom_margin = Inches(0.75)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)

    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_before = Pt(0)
    title_p.paragraph_format.space_after = Pt(2)
    run_brand = title_p.add_run("ARCO IT HUB  |  ")
    run_brand.font.name = "Arial"
    run_brand.font.size = Pt(14)
    run_brand.font.bold = True
    run_brand.font.color.rgb = RGBColor(7, 26, 59)

    report_title = REPORT_TYPES.get(report_type, "Reward and Recognition Distribution Audit")
    run_title = title_p.add_run(report_title.upper())
    run_title.font.name = "Arial"
    run_title.font.size = Pt(14)
    run_title.font.bold = True
    run_title.font.color.rgb = RGBColor(58, 123, 224)

    sub_p = doc.add_paragraph()
    sub_p.paragraph_format.space_after = Pt(14)
    sub_run = sub_p.add_run(
        f"Generated: {timezone.now().strftime('%d %B %Y at %H:%M UTC')}  •  "
        f"Prepared by: {generated_by}  •  "
        f"Records: {queryset.count()}"
    )
    sub_run.font.name = "Arial"
    sub_run.font.size = Pt(9.5)
    sub_run.font.color.rgb = RGBColor(100, 116, 139)

    summary = get_reward_reports_summary()

    kpi_table = doc.add_table(rows=1, cols=4)
    kpi_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    kpi_table.autofit = False

    kpis = [
        ("TOTAL PROGRAMS", str(summary['total_programs']), "#2563EB", "Active initiatives"),
        ("UNITS PROCURED", str(summary['total_items_procured']), "#7C3AED", "All items inventory"),
        ("UNITS DISTRIBUTED", str(summary['total_units_distributed']), "#D97706", "Disbursed to staff"),
        ("REMAINING STOCK", str(summary['total_units_remaining']), "#059669", "Available in stock"),
    ]

    for idx, (label, val, col_hex, subtext) in enumerate(kpis):
        cell = kpi_table.cell(0, idx)
        cell.width = Inches(1.75)
        set_cell_background(cell, "F8FAFC")
        set_cell_margins(cell, top=120, bottom=120, left=120, right=120)

        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(2)
        r_lbl = p.add_run(label)
        r_lbl.font.name = "Arial"
        r_lbl.font.size = Pt(7.5)
        r_lbl.font.bold = True
        r_lbl.font.color.rgb = RGBColor(100, 116, 139)

        p_val = cell.add_paragraph()
        p_val.paragraph_format.space_after = Pt(2)
        r_val = p_val.add_run(val)
        r_val.font.name = "Arial"
        r_val.font.size = Pt(16)
        r_val.font.bold = True
        r = int(col_hex[1:3], 16)
        g = int(col_hex[3:5], 16)
        b = int(col_hex[5:7], 16)
        r_val.font.color.rgb = RGBColor(r, g, b)

        p_sub = cell.add_paragraph()
        p_sub.paragraph_format.space_after = Pt(0)
        r_sub = p_sub.add_run(subtext)
        r_sub.font.name = "Arial"
        r_sub.font.size = Pt(7.5)
        r_sub.font.color.rgb = RGBColor(148, 163, 184)

    doc.add_paragraph().paragraph_format.space_after = Pt(12)

    heading_p = doc.add_paragraph()
    heading_p.paragraph_format.space_after = Pt(6)
    h_run = heading_p.add_run("Distribution Records and Beneficiary Log")
    h_run.font.name = "Arial"
    h_run.font.size = Pt(11)
    h_run.font.bold = True
    h_run.font.color.rgb = RGBColor(7, 26, 59)

    table = doc.add_table(rows=1, cols=7)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False

    headers = [
        ("ID", Inches(1.1)),
        ("Program", Inches(1.6)),
        ("Reward Item", Inches(1.5)),
        ("Recipient", Inches(1.3)),
        ("Department", Inches(1.0)),
        ("Qty", Inches(0.5)),
        ("Date", Inches(0.9)),
    ]

    hdr_cells = table.rows[0].cells
    for i, (title, width) in enumerate(headers):
        hdr_cells[i].width = width
        set_cell_background(hdr_cells[i], "071A3B")
        set_cell_margins(hdr_cells[i], top=100, bottom=100, left=100, right=100)
        p = hdr_cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i in [0, 5, 6] else WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(title)
        r.font.name = "Arial"
        r.font.size = Pt(8.5)
        r.font.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    for idx, d in enumerate(queryset[:100]):
        row_cells = table.add_row().cells
        bg_hex = "F8FAFC" if idx % 2 == 1 else "FFFFFF"

        emp_str = d.employee.full_name if d.employee else "—"
        dept_str = d.employee.department.name if d.employee and d.employee.department else "—"
        date_str = d.distribution_date.strftime("%d %b %Y") if d.distribution_date else "—"

        row_data = [
            (d.distribution_id, WD_ALIGN_PARAGRAPH.CENTER),
            (d.program.program_name if d.program else "—", WD_ALIGN_PARAGRAPH.LEFT),
            (d.item.reward_name if d.item else "—", WD_ALIGN_PARAGRAPH.LEFT),
            (emp_str, WD_ALIGN_PARAGRAPH.LEFT),
            (dept_str, WD_ALIGN_PARAGRAPH.LEFT),
            (str(d.quantity), WD_ALIGN_PARAGRAPH.RIGHT),
            (date_str, WD_ALIGN_PARAGRAPH.CENTER),
        ]

        for i, (text, align) in enumerate(row_data):
            row_cells[i].width = headers[i][1]
            set_cell_background(row_cells[i], bg_hex)
            set_cell_margins(row_cells[i], top=80, bottom=80, left=80, right=80)
            p = row_cells[i].paragraphs[0]
            p.alignment = align
            r = p.add_run(text)
            r.font.name = "Arial"
            r.font.size = Pt(8)
            r.font.color.rgb = RGBColor(15, 23, 42)

    doc.add_paragraph().paragraph_format.space_after = Pt(20)
    sign_p = doc.add_paragraph()
    sign_p.paragraph_format.space_after = Pt(4)
    s_run = sign_p.add_run("Executive Sign-off and Audit Verification")
    s_run.font.name = "Arial"
    s_run.font.size = Pt(10)
    s_run.font.bold = True
    s_run.font.color.rgb = RGBColor(7, 26, 59)

    sign_table = doc.add_table(rows=2, cols=2)
    sign_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    sign_table.autofit = False

    sign_table.cell(0, 0).width = Inches(3.5)
    sign_table.cell(0, 1).width = Inches(3.5)
    sign_table.cell(1, 0).width = Inches(3.5)
    sign_table.cell(1, 1).width = Inches(3.5)

    sign_table.cell(0, 0).paragraphs[0].add_run("Prepared By: _____________________________").font.size = Pt(8.5)
    sign_table.cell(0, 1).paragraphs[0].add_run("Approved By (HR / IT Admin): _______________").font.size = Pt(8.5)
    sign_table.cell(1, 0).paragraphs[0].add_run("Date: ___________________________________").font.size = Pt(8.5)
    sign_table.cell(1, 1).paragraphs[0].add_run("Signature: _______________________________").font.size = Pt(8.5)

    output = io.BytesIO()
    doc.save(output)
    output.seek(0)
    return output
