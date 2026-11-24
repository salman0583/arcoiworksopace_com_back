import os
import sys
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def set_cell_background(cell, fill_hex):
    """Sets the background color of a table cell."""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    """Sets internal padding for a table cell in dxa (1 pt = 20 dxa)."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{top}" w:type="dxa"/>'
        f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
        f'<w:left w:w="{left}" w:type="dxa"/>'
        f'<w:right w:w="{right}" w:type="dxa"/>'
        f'</w:tcMar>'
    )
    tcPr.append(tcMar)

def add_callout(doc, text_paragraphs, title="IMPORTANT NOTICE", callout_type="info"):
    """Creates a stylized callout box with a colored left accent border."""
    border_color = "3A7BE0" if callout_type == "info" else ("10B981" if callout_type == "success" else "F59E0B")
    bg_color = "F0F7FF" if callout_type == "info" else ("F0FDF4" if callout_type == "success" else "FFFBEB")
    
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    
    cell = table.rows[0].cells[0]
    cell.width = Inches(6.5)
    set_cell_background(cell, bg_color)
    set_cell_margins(cell, top=140, bottom=140, left=180, right=180)
    
    # Left border only
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="none"/>'
        f'<w:left w:val="single" w:sz="36" w:space="0" w:color="{border_color}"/>'
        f'<w:bottom w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'</w:tcBorders>'
    )
    tcPr.append(tcBorders)
    
    # Title
    p_title = cell.paragraphs[0]
    p_title.paragraph_format.space_before = Pt(2)
    p_title.paragraph_format.space_after = Pt(4)
    run_title = p_title.add_run(f"📌 {title.upper()}")
    run_title.bold = True
    run_title.font.size = Pt(10)
    run_title.font.color.rgb = RGBColor(7, 26, 59)
    
    # Content
    if isinstance(text_paragraphs, str):
        text_paragraphs = [text_paragraphs]
    for text in text_paragraphs:
        p_body = cell.add_paragraph()
        p_body.paragraph_format.space_before = Pt(2)
        p_body.paragraph_format.space_after = Pt(4)
        p_body.paragraph_format.line_spacing = 1.15
        run_body = p_body.add_run(text)
        run_body.font.size = Pt(9.5)
        run_body.font.color.rgb = RGBColor(30, 41, 59)
        
    doc.add_paragraph().paragraph_format.space_after = Pt(4)

def format_table(table, col_widths, headers, data):
    """Formats a full data table with brand styling and padding."""
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    
    # Header Row
    hdr_cells = table.rows[0].cells
    for i, title in enumerate(headers):
        hdr_cells[i].text = title
        hdr_cells[i].width = Inches(col_widths[i])
        set_cell_background(hdr_cells[i], "071A3B")
        set_cell_margins(hdr_cells[i], top=120, bottom=120, left=140, right=140)
        p = hdr_cells[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        for run in p.runs:
            run.bold = True
            run.font.color.rgb = RGBColor(255, 255, 255)
            run.font.size = Pt(9.5)
            
    # Data Rows
    for r_idx, row_data in enumerate(data):
        row = table.add_row()
        bg = "FFFFFF" if r_idx % 2 == 0 else "F8FAFC"
        for c_idx, val in enumerate(row_data):
            cell = row.cells[c_idx]
            cell.text = str(val)
            cell.width = Inches(col_widths[c_idx])
            set_cell_background(cell, bg)
            set_cell_margins(cell, top=100, bottom=100, left=140, right=140)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            for run in p.runs:
                run.font.size = Pt(9)
                run.font.color.rgb = RGBColor(15, 23, 42)

def generate_manual(output_path):
    doc = Document()
    
    # Page setup - 1 inch margins
    sections = doc.sections
    for s in sections:
        s.top_margin = Inches(1.0)
        s.bottom_margin = Inches(1.0)
        s.left_margin = Inches(1.0)
        s.right_margin = Inches(1.0)
        
    # Styles definition
    styles = doc.styles
    normal_style = styles['Normal']
    normal_style.font.name = 'Calibri'
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(15, 23, 42)
    normal_style.paragraph_format.line_spacing = 1.2
    normal_style.paragraph_format.space_after = Pt(6)
    
    # ── COVER / TITLE SECTION ────────────────────────────────────────────────
    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_before = Pt(20)
    title_p.paragraph_format.space_after = Pt(6)
    title_run = title_p.add_run("ARCO WORKPLACE")
    title_run.bold = True
    title_run.font.size = Pt(28)
    title_run.font.color.rgb = RGBColor(7, 26, 59)
    
    sub_p = doc.add_paragraph()
    sub_p.paragraph_format.space_before = Pt(0)
    sub_p.paragraph_format.space_after = Pt(14)
    sub_run = sub_p.add_run("End-User Onboarding & Operations Manual")
    sub_run.bold = True
    sub_run.font.size = Pt(16)
    sub_run.font.color.rgb = RGBColor(58, 123, 224)
    
    desc_p = doc.add_paragraph()
    desc_p.paragraph_format.space_after = Pt(20)
    desc_run = desc_p.add_run(
        "A complete role-based guide for Employees, IT Support Specialists, IT Administrators, "
        "HR Managers, and Finance Operations across Arcofintech."
    )
    desc_run.italic = True
    desc_run.font.size = Pt(11)
    desc_run.font.color.rgb = RGBColor(100, 116, 139)
    
    # Metadata Table
    meta_table = doc.add_table(rows=1, cols=4)
    meta_headers = ["Platform Version", "Published Date", "Target Organization", "Security Tier"]
    meta_data = [["v2.0 (Production)", "September 2026", "Arcofintech Operations", "Confidential / Internal"]]
    format_table(meta_table, [1.6, 1.6, 1.8, 1.5], meta_headers, meta_data)
    doc.add_paragraph().paragraph_format.space_after = Pt(16)
    
    # ── ROLE MATRIX ──────────────────────────────────────────────────────────
    h1 = doc.add_heading("1. Role Navigation & Quick Reference Matrix", level=1)
    h1.paragraph_format.space_before = Pt(16)
    h1.paragraph_format.space_after = Pt(8)
    for run in h1.runs:
        run.font.color.rgb = RGBColor(7, 26, 59)
        run.font.size = Pt(16)
        run.bold = True
        
    doc.add_paragraph(
        "ARCO Workplace tailors your navigation and available actions based on your organizational role. "
        "Use the matrix below to find the specific guide relevant to your daily workflow:"
    )
    
    role_table = doc.add_table(rows=1, cols=3)
    role_headers = ["Your Role", "Primary Responsibilities", "Relevant Chapter"]
    role_data = [
        [
            "All Employees\n(General Staff)",
            "• Digital Asset Acknowledgement (Laptops/Monitors)\n• Submitting IT Service Desk Requests\n• Tracking Ticket Status & Adding Comments\n• Viewing Allocated Software & Licenses\n• Receiving Rewards & Recognition",
            "Chapter 2: Employee Self-Service Guide"
        ],
        [
            "IT Support Specialists",
            "• Service Desk Triage & Queue Assignment\n• Ticket Status Lifecycle & Resolution Summaries\n• Public Customer Replies vs Private Internal Notes\n• Hardware Asset Handover & Return Processing",
            "Chapter 3: IT Support Specialist Guide"
        ],
        [
            "IT Administrators &\nSuper Admins",
            "• Complete Hardware Asset Registry & QR Tagging\n• Software License Seat Allocation & Renewals\n• Procurement Purchase Requests (PRs) & Multi-Quote Matrix\n• 1-Click Auto-Provisioning to Asset Registry\n• User Account Management & Immutable Audit Logs",
            "Chapter 4: IT Admin & Master System Guide"
        ],
        [
            "Human Resources\n(HR)",
            "• Employee Directory & Profile Maintenance\n• Onboarding & Offboarding Account Management\n• Employee Engagement Programs & Spot Awards\n• Reward Merchandise Inventory & Export Reports",
            "Chapter 5: Human Resources (HR) Guide"
        ],
        [
            "Finance & Office\nAdministration",
            "• Petty Cash Double-Entry Ledger (Top-Ups vs Expenses)\n• Real-Time Float Balance Monitoring\n• Physical Cash Drawer Reconciliation Audits\n• Procurement Quotation Review & Expense Exporting",
            "Chapter 6: Finance & Office Administration"
        ]
    ]
    format_table(role_table, [1.8, 3.2, 1.5], role_headers, role_data)
    doc.add_paragraph().paragraph_format.space_after = Pt(16)
    
    # ── CHAPTER 1: GETTING STARTED & AUTHENTICATION ──────────────────────────
    h1 = doc.add_heading("2. Getting Started & Secure 2-Step Sign-In", level=1)
    for run in h1.runs:
        run.font.color.rgb = RGBColor(7, 26, 59)
        run.font.size = Pt(16)
        run.bold = True
        
    doc.add_paragraph(
        "ARCO Workplace uses an enterprise-grade Two-Step Hashed OTP authentication mechanism. "
        "You do not need an external authenticator app; your security verification code is dispatched "
        "directly to your official corporate email address."
    )
    
    p = doc.add_paragraph()
    p.add_run("Step-by-Step Sign-In Procedure:").bold = True
    
    steps = [
        ("Step 1: Access Platform", "Open your web browser (Chrome, Edge, or Firefox) and navigate to the ARCO Workplace portal URL provided by your IT department (e.g., http://localhost:5173)."),
        ("Step 2: Enter Credentials", "Enter your corporate email address (e.g., yourname@arcofintech.com) and your account password, then click 'Sign In'."),
        ("Step 3: Email OTP Dispatch", "The system will verify your credentials and automatically send a single-use 6-digit verification code to your email inbox with the subject 'Your ARCO Workplace verification code'."),
        ("Step 4: Enter Verification Code", "Enter the 6 digits into the OTP verification screen within 5 minutes. If you did not receive it, click 'Resend Code' after the 45-second cooldown timer expires."),
        ("Step 5: Access Granted", "Upon verification, you are securely logged into ARCO Workplace with an authorized 60-minute JWT session that automatically refreshes during active use.")
    ]
    for s_title, s_desc in steps:
        p_step = doc.add_paragraph()
        p_step.paragraph_format.left_indent = Inches(0.25)
        p_step.paragraph_format.space_after = Pt(4)
        r1 = p_step.add_run(f"• {s_title}: ")
        r1.bold = True
        r1.font.color.rgb = RGBColor(58, 123, 224)
        p_step.add_run(s_desc)
        
    add_callout(
        doc,
        "Never share your OTP verification code with anyone, including IT support personnel. "
        "Codes expire strictly in 5 minutes and allow a maximum of 5 validation attempts before invalidating.",
        title="Security Best Practice",
        callout_type="info"
    )
    
    # ── CHAPTER 2: EMPLOYEE SELF-SERVICE GUIDE ───────────────────────────────
    h1 = doc.add_heading("3. Employee Self-Service Guide (Every Employee)", level=1)
    for run in h1.runs:
        run.font.color.rgb = RGBColor(7, 26, 59)
        run.font.size = Pt(16)
        run.bold = True
        
    doc.add_paragraph(
        "As an Arcofintech team member, ARCO Workplace provides a centralized self-service hub "
        "to manage your assigned hardware, submit IT service requests, and track software allocations."
    )
    
    # 3.1 Digital Asset Acknowledgement
    h2 = doc.add_heading("3.1. Digital Asset Acknowledgement & Inventory", level=2)
    for run in h2.runs:
        run.font.color.rgb = RGBColor(58, 123, 224)
        run.font.size = Pt(13)
        run.bold = True
        
    doc.add_paragraph(
        "When company hardware (such as a laptop, monitor, or headset) is assigned to you by IT, "
        "company policy requires a digital condition acknowledgement."
    )
    
    ack_steps = [
        "Navigate to 'Assets' in the sidebar menu.",
        "Locate your assigned device (marked with status 'Assigned' and an 'Acknowledge Pending' badge).",
        "Click on the asset row to open the Asset Detail Drawer.",
        "Review the device specifications, serial number, and issued accessories (e.g. Charger, USB-C Hub, Laptop Bag).",
        "Select your verified physical condition (Excellent, Good, Fair).",
        "Click 'Sign & Acknowledge Receipt'. This action creates an immutable audit record establishing custody."
    ]
    for step in ack_steps:
        p_s = doc.add_paragraph()
        p_s.paragraph_format.left_indent = Inches(0.25)
        p_s.paragraph_format.space_after = Pt(3)
        p_s.add_run(f"✔ {step}")
        
    # 3.2 IT Service Desk
    h2 = doc.add_heading("3.2. Submitting IT Service Desk Requests & Tickets", level=2)
    for run in h2.runs:
        run.font.color.rgb = RGBColor(58, 123, 224)
        run.font.size = Pt(13)
        run.bold = True
        
    doc.add_paragraph(
        "If you encounter technical issues, require software installations, or need replacement peripherals, "
        "submit a request through the IT Service Desk:"
    )
    
    ticket_steps = [
        ("1. Open Service Desk", "Click 'IT Service Desk' in the sidebar and click the '[+] New Request' button in the top right."),
        ("2. Fill Request Details", "Provide a clear Subject (e.g., 'External monitor flickering on USB-C') and Detailed Description."),
        ("3. Select Category & Priority", "Choose the category (Hardware, Software, Access/Permissions, Network) and set urgency (Low, Medium, High, Critical)."),
        ("4. Track Progress", "View your ticket in real-time. Status badges indicate progress: 'New' → 'In Progress' → 'Waiting for User' → 'Resolved'."),
        ("5. Collaborate with IT", "Click any ticket to open the discussion thread. You can post replies, provide clarification, or view resolution notes.")
    ]
    for t_step, t_desc in ticket_steps:
        p_t = doc.add_paragraph()
        p_t.paragraph_format.left_indent = Inches(0.25)
        p_t.paragraph_format.space_after = Pt(3)
        r = p_t.add_run(f"{t_step}: ")
        r.bold = True
        p_t.add_run(t_desc)
        
    # ── CHAPTER 3: IT SUPPORT SPECIALIST GUIDE ───────────────────────────────
    h1 = doc.add_heading("4. IT Support Specialist Operations Guide", level=1)
    for run in h1.runs:
        run.font.color.rgb = RGBColor(7, 26, 59)
        run.font.size = Pt(16)
        run.bold = True
        
    doc.add_paragraph(
        "IT Support Specialists are responsible for daily ticket resolution, hardware handover logistics, "
        "and user communications."
    )
    
    doc.add_paragraph().add_run("Key Daily Responsibilities:").bold = True
    it_tasks = [
        ("Triage & Queue Management", "Monitor the Service Desk queue. Filter by 'New' status and assign unassigned tickets to yourself or available team members."),
        ("Updating Ticket Status", "Keep users informed by updating statuses promptly (e.g. Set to 'Waiting for User' when awaiting logs, or 'Waiting for Vendor' when awaiting replacement parts)."),
        ("Public Replies vs Internal Notes", "Use 'Public Reply' to message the employee directly. Use 'Internal Note' (highlighted in yellow with a lock icon) for IT-only diagnostic notes, vendor ticket IDs, and technical remarks invisible to regular users."),
        ("Resolving Tickets", "When an issue is fixed, click 'Resolve Ticket', input a clear Resolution Summary, and submit. The user receives an automated notification."),
        ("Asset Handover & Returns", "When issuing hardware, assign the asset to the employee in the Assets drawer and log all included accessories. When receiving returned hardware, record return condition and inspect for damages.")
    ]
    for i_title, i_desc in it_tasks:
        p_i = doc.add_paragraph()
        p_i.paragraph_format.left_indent = Inches(0.25)
        p_i.paragraph_format.space_after = Pt(4)
        r = p_i.add_run(f"• {i_title}: ")
        r.bold = True
        r.font.color.rgb = RGBColor(7, 26, 59)
        p_i.add_run(i_desc)
        
    # ── CHAPTER 4: IT ADMIN & MASTER SYSTEM GUIDE ────────────────────────────
    h1 = doc.add_heading("5. IT Administrator & Super Admin Master Guide", level=1)
    for run in h1.runs:
        run.font.color.rgb = RGBColor(7, 26, 59)
        run.font.size = Pt(16)
        run.bold = True
        
    doc.add_paragraph(
        "IT Administrators and Super Admins manage system governance, complete asset registries, software licensing, "
        "procurement pipelines, and audit compliance."
    )
    
    # 5.1 Asset Registry
    h2 = doc.add_heading("5.1. Enterprise Asset Registry & QR Tagging", level=2)
    for run in h2.runs:
        run.font.color.rgb = RGBColor(58, 123, 224)
        run.font.size = Pt(13)
        run.bold = True
        
    doc.add_paragraph(
        "The Assets module manages 180+ enterprise devices across their entire lifecycle:"
    )
    doc.add_paragraph(
        "• Creating New Assets: Click '[+] Add Asset', enter Asset Tag (e.g. ARCO-LAP-025), Model, Serial Number, Purchase Date, Cost, and Category.\n"
        "• Reassigning Assets: Open the Asset Drawer, click 'Reassign', select the new employee, provide an audit reason, and submit. The previous employee is unassigned automatically.\n"
        "• QR Code Asset Labels: Open any asset drawer to view and print its scannable QR Code tag for physical labeling.\n"
        "• PDF Handover Slips: Export formal, printable asset handover documentation directly from the asset action bar."
    )
    
    # 5.2 Purchasing & Procurement
    h2 = doc.add_heading("5.2. Purchasing, Vendor Quotations & 1-Click Provisioning", level=2)
    for run in h2.runs:
        run.font.color.rgb = RGBColor(58, 123, 224)
        run.font.size = Pt(13)
        run.bold = True
        
    doc.add_paragraph(
        "The Purchasing module handles corporate hardware and software requisitions through a structured, multi-quote workflow:"
    )
    
    procure_steps = [
        ("1. Create Purchase Request (PR)", "Click '[+] Create Purchase Request', specify requested items, estimated budget, urgency, and requesting department."),
        ("2. Add Vendor Quotations", "Under Quotations tab, add quotes received from multiple vendors with line-item pricing, tax breakdowns, delivery timelines, and warranty terms."),
        ("3. Quotation Comparison Matrix", "Launch the interactive comparison matrix to compare vendor unit pricing, total costs, and delivery speed side-by-side."),
        ("4. Management Approval", "Submit the PR for approval. Approved requests advance to 'PO Issued' and 'Delivered'."),
        ("5. 1-Click Auto-Provisioning", "When a purchase request is marked 'Completed', click 'Convert to Asset' or 'Update Software Licenses' to automatically inject the new hardware or license seats into the system without manual re-entry.")
    ]
    for p_title, p_desc in procure_steps:
        p_p = doc.add_paragraph()
        p_p.paragraph_format.left_indent = Inches(0.25)
        p_p.paragraph_format.space_after = Pt(4)
        r = p_p.add_run(f"• {p_title}: ")
        r.bold = True
        p_p.add_run(p_desc)
        
    # ── CHAPTER 5: HR OPERATIONS GUIDE ───────────────────────────────────────
    h1 = doc.add_heading("6. Human Resources (HR) Operations Guide", level=1)
    for run in h1.runs:
        run.font.color.rgb = RGBColor(7, 26, 59)
        run.font.size = Pt(16)
        run.bold = True
        
    doc.add_paragraph(
        "Human Resources personnel manage the organizational directory, employee lifecycle, "
        "and employee rewards & recognition programs."
    )
    
    hr_features = [
        ("Employee Onboarding", "In 'Employees', click '[+] Add Employee' to create employee records with Employee ID, Department, Job Title, Manager, and Joining Date. Click 'Create Login Account' to generate their ARCO Workplace sign-in."),
        ("Employee Offboarding", "When an employee departs, update their status to 'Exited'. This automatically deactivates their login credentials while preserving historical audit logs and prompting IT to recover assigned hardware."),
        ("Rewards & Engagement Programs", "Under 'Rewards & Recognition', create engagement programs (e.g. 'Tech Fest 2026', 'Quarterly Spot Awards')."),
        ("Reward Inventory Management", "Track gift items, gadgets, trophies, and vouchers with stock levels and unit valuations."),
        ("Exporting Distribution Reports", "Generate formal Word (.docx) and Excel (.xlsx) distribution reports for executive and compliance audits with a single click.")
    ]
    for h_title, h_desc in hr_features:
        p_h = doc.add_paragraph()
        p_h.paragraph_format.left_indent = Inches(0.25)
        p_h.paragraph_format.space_after = Pt(4)
        r = p_h.add_run(f"• {h_title}: ")
        r.bold = True
        r.font.color.rgb = RGBColor(7, 26, 59)
        p_h.add_run(h_desc)
        
    # ── CHAPTER 6: FINANCE & OFFICE EXPENSES GUIDE ────────────────────────────
    h1 = doc.add_heading("7. Finance & Office Administration (Petty Cash Ledger)", level=1)
    for run in h1.runs:
        run.font.color.rgb = RGBColor(7, 26, 59)
        run.font.size = Pt(16)
        run.bold = True
        
    doc.add_paragraph(
        "The Office Expenses module provides a strict double-entry petty cash ledger ensuring full accountability "
        "over physical cash drawer operations."
    )
    
    doc.add_paragraph().add_run("Core Financial Workflows:").bold = True
    fin_steps = [
        ("Cash Top-Up Vouchers (VCH-IN)", "When cash is withdrawn from the bank or injected into the petty cash box, click '[+] Add Top-Up', enter the amount, date, source, and receipt reference to credit the float."),
        ("Expense Vouchers (VCH-EXP)", "When cash is disbursed for office operations, click '[+] Record Expense', select category (Pantry, Courier, Maintenance, Travel, Utilities), attach receipt/bill, and record the debit."),
        ("Live Balance Computation", "The top summary cards display real-time Total Float In, Total Expenses Out, and Available Cash in Hand."),
        ("Physical Cash Reconciliation", "Regularly conduct physical cash audits by clicking 'Reconcile Cash'. Enter the physical cash counted in the drawer. The system compares physical cash with system ledger balance and records any surplus or deficit discrepancy with mandatory audit remarks."),
        ("Excel & PDF Financial Exports", "Export full date-range financial vouchers to formatted Excel sheets or signed PDF summaries for monthly accounts reconciliation.")
    ]
    for f_title, f_desc in fin_steps:
        p_f = doc.add_paragraph()
        p_f.paragraph_format.left_indent = Inches(0.25)
        p_f.paragraph_format.space_after = Pt(4)
        r = p_f.add_run(f"• {f_title}: ")
        r.bold = True
        r.font.color.rgb = RGBColor(7, 26, 59)
        p_f.add_run(f_desc)
        
    # ── CHAPTER 7: FREQUENTLY ASKED QUESTIONS ────────────────────────────────
    h1 = doc.add_heading("8. Frequently Asked Questions & Troubleshooting", level=1)
    for run in h1.runs:
        run.font.color.rgb = RGBColor(7, 26, 59)
        run.font.size = Pt(16)
        run.bold = True
        
    faq_table = doc.add_table(rows=1, cols=2)
    faq_headers = ["Question / Scenario", "Resolution / Action"]
    faq_data = [
        [
            "I did not receive my OTP verification code in my email.",
            "1. Check your spam/junk folder.\n2. Ensure you are logging in with your registered corporate email.\n3. Wait 45 seconds and click 'Resend Code'.\n4. If the issue persists, contact IT Support to check mail server connectivity."
        ],
        [
            "My hardware asset shows incorrect specifications or missing accessories.",
            "Do not sign the digital acknowledgement immediately. Submit an IT Service Desk request under 'Hardware' describing the discrepancy. IT Support will update the asset record."
        ],
        [
            "How do I request a new software application (e.g. Figma, JetBrains)?",
            "Go to 'IT Service Desk' → click '[+] New Request' → Select category 'Software' → Provide business justification. IT Admin will assign an available seat or initiate procurement."
        ],
        [
            "Can regular employees see internal IT discussion notes?",
            "No. Internal notes are strictly restricted to IT Support and IT Admin roles. Regular employees only see public comments."
        ],
        [
            "How do I export my department's expense or asset reports?",
            "Navigate to the relevant module (Assets, Expenses, or Rewards) and click the 'Export to Excel' or 'Export to PDF' button located above the data table."
        ]
    ]
    format_table(faq_table, [2.5, 4.0], faq_headers, faq_data)
    
    # Save document
    doc.save(output_path)
    print(f"Successfully generated Word Document at: {output_path}")

if __name__ == '__main__':
    target = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else 'ARCO_Workplace_User_Guide_and_Operations_Manual.docx')
    generate_manual(target)
