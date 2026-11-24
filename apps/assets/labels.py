import io
import re
import qrcode
from PIL import Image
from reportlab.lib.pagesizes import A4, mm
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, PageBreak

LABEL_WIDTH_MM = 54.0
LABEL_HEIGHT_MM = 27.0
LABEL_WIDTH = LABEL_WIDTH_MM * mm
LABEL_HEIGHT = LABEL_HEIGHT_MM * mm

# Color definitions matching the reference image exactly
IT_PRIMARY = colors.HexColor('#0052CC')
IT_SLOGAN = colors.HexColor('#4B8FE2')
ADMIN_PRIMARY = colors.HexColor('#007A3D')
ADMIN_SLOGAN = colors.HexColor('#34A853')
DARK_TEXT = colors.HexColor('#0F172A')
MUTED_TEXT = colors.HexColor('#64748B')
LIGHT_BORDER = colors.HexColor('#E2E8F0')


import os
from django.conf import settings
from reportlab.lib.utils import ImageReader

def _get_brand_icon_reader():
    """
    Locates and returns an ImageReader for the authentic ARCO brand icon (arco-icon.png)
    from the application static/public assets directory.
    """
    candidates = [
        os.path.join(os.path.dirname(__file__), 'static', 'arco-icon.png'),
        os.path.join(os.path.dirname(__file__), '..', 'accounts', 'static', 'arco-icon.png'),
    ]
    if settings.configured and hasattr(settings, 'BASE_DIR'):
        candidates.extend([
            os.path.join(settings.BASE_DIR, 'apps', 'assets', 'static', 'arco-icon.png'),
            os.path.join(settings.BASE_DIR, 'apps', 'accounts', 'static', 'arco-icon.png'),
            os.path.join(settings.BASE_DIR, '..', 'frontend', 'public', 'arco-icon.png'),
        ])
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageReader(p)
            except Exception:
                pass
    return None


def _create_qr_image_reader(content: str, box_size: int = 4):
    """Generates a high-resolution PIL QR code in memory."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=0,
    )
    qr.add_data(content)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    
    img_buffer = io.BytesIO()
    img.save(img_buffer, format='PNG')
    img_buffer.seek(0)
    return img_buffer


def _is_it_asset(asset, theme: str = 'auto') -> bool:
    """
    Determines if an asset belongs to IT (Blue) or Admin (Green).
    Respects explicit theme override ('it' or 'admin').
    """
    if theme in ['it', 'IT']:
        return True
    if theme in ['admin', 'ADMIN', 'ad', 'AD', 'admin_facilities']:
        return False
    
    # Check asset_tag prefix or indicator
    tag = (getattr(asset, 'asset_tag', '') or '').upper()
    if '-AD-' in tag or tag.startswith('AD-') or '-ADMIN-' in tag:
        return False
    if '-IT-' in tag or tag.startswith('IT-'):
        return True
        
    # Check category
    cat = (getattr(asset, 'category', '') or '').lower()
    if cat in ['admin', 'admin_facilities', 'facilities', 'furniture', 'office']:
        return False
    if cat in ['it', 'hardware', 'laptop', 'desktop', 'network', 'accessories']:
        return True
        
    # Check asset_type default category
    asset_type = getattr(asset, 'asset_type', None)
    if asset_type:
        type_cat = (getattr(asset_type, 'default_category', '') or '').lower()
        if type_cat in ['admin', 'admin_facilities', 'facilities']:
            return False
            
    return True


def draw_asset_label(
    c: canvas.Canvas,
    x: float,
    y: float,
    asset,
    index: int = 0,
    base_url: str = "",
    draw_border: bool = True,
    theme: str = "auto",
    tag_format: str = "short",
):
    """
    Renders a single 54mm x 27mm ARCO Workplace Asset Tag with precision geometry:
    - Single unified rounded outer container (radius 1.6mm)
    - Clean narrow left vertical accent stripe (2.2mm wide) clipped to outer radius
    - Expansive white content region
    - Authentic ARCO Workplace brand icon + wordmark
    - Category header ('IT ASSET' / 'ADMIN ASSET')
    - Horizontal accent divider line
    - Large bold Asset Tag ('IT-01' / 'AD-01')
    - Right-aligned high-density QR code
    """
    w = LABEL_WIDTH
    h = LABEL_HEIGHT
    
    # Inset card slightly from cell/canvas boundary so stroke and antialiased corners never clip
    card_pad = 0.35 * mm
    card_x = x + card_pad
    card_y = y + card_pad
    card_w = w - (2 * card_pad)
    card_h = h - (2 * card_pad)
    radius = 1.6 * mm
    border_width = 0.75
    accent_w = 2.2 * mm
    
    is_it = _is_it_asset(asset, theme=theme)
    theme_color = IT_PRIMARY if is_it else ADMIN_PRIMARY
    cat_label = "IT ASSET" if is_it else "ADMIN ASSET"
    tag_prefix = "IT" if is_it else "AD"
    
    tag = getattr(asset, 'asset_tag', None)
    if not tag:
        tag = f'ARCO-{tag_prefix}-{str(index + 1).zfill(2)}'
        
    qr_payload = f"{base_url.rstrip('/')}/assets/{tag}" if base_url else f"/assets/{tag}"
    
    # 1. Unified Outer Rounded Container & Left Accent Stripe
    c.saveState()
    
    # Base white rounded card
    c.setFillColor(colors.white)
    c.roundRect(card_x, card_y, card_w, card_h, radius, stroke=0, fill=1)
    
    # Clip all child fills strictly to the outer container's rounded path
    p = c.beginPath()
    p.roundRect(card_x, card_y, card_w, card_h, radius)
    c.clipPath(p, stroke=0, fill=0)
    
    # Narrow Left Accent Stripe (2.2mm wide, mathematically follows corner radius)
    c.setFillColor(theme_color)
    c.rect(card_x, card_y, accent_w, card_h, stroke=0, fill=1)
    
    # Outer Border Stroke (drawn on top for a continuous, seamless perimeter)
    if draw_border:
        c.setStrokeColor(theme_color)
        c.setLineWidth(border_width)
        c.roundRect(card_x, card_y, card_w, card_h, radius, stroke=1, fill=0)
        
    c.restoreState()
    
    # 2. Right Column: High-Density QR Code
    qr_size = 17.2 * mm
    qr_x = card_x + card_w - qr_size - 1.6 * mm
    qr_y = card_y + (card_h - qr_size) / 2.0
    
    try:
        qr_buf = _create_qr_image_reader(qr_payload, box_size=4)
        from reportlab.lib.utils import ImageReader
        qr_img = ImageReader(qr_buf)
        c.drawImage(qr_img, qr_x, qr_y, width=qr_size, height=qr_size)
    except Exception:
        c.setFont("Helvetica", 5.0)
        c.drawString(qr_x + 2.0 * mm, qr_y + 8.0 * mm, "[QR]")

    # 3. Middle Content Area (Expanded space between accent stripe and QR code)
    content_x = card_x + accent_w + 1.8 * mm
    content_w = qr_x - content_x - 1.5 * mm
    
    c.saveState()
    
    # Row 1: Authentic Company Brand Logo + company wordmark
    brand_icon = _get_brand_icon_reader()
    icon_size = 3.2 * mm
    if brand_icon:
        c.drawImage(
            brand_icon,
            content_x,
            card_y + card_h - 4.6 * mm,
            width=icon_size,
            height=icon_size,
            mask='auto',
            preserveAspectRatio=True,
        )
        c.setFont("Helvetica-Bold", 6.8)
        c.setFillColor(DARK_TEXT)
        c.drawString(content_x + icon_size + 1.0 * mm, card_y + card_h - 4.3 * mm, "ARCO")
    else:
        c.setFont("Helvetica-Bold", 6.8)
        c.setFillColor(DARK_TEXT)
        c.drawString(content_x, card_y + card_h - 4.3 * mm, "ARCO")
    
    # Row 2: Category Header (IT ASSET / ADMIN ASSET)
    c.setFont("Helvetica-Bold", 5.6)
    c.setFillColor(theme_color)
    c.drawString(content_x, card_y + card_h - 7.8 * mm, cat_label)
    
    # Row 3: Horizontal Accent Divider Line
    c.setStrokeColor(theme_color)
    c.setLineWidth(0.75)
    line_y = card_y + card_h - 9.4 * mm
    c.line(content_x, line_y, content_x + content_w, line_y)
    
    # Row 4: Large Bold Asset Tag Identifier (e.g. IT-01, AD-01)
    display_tag = tag
    if tag_format == 'short':
        digits = re.findall(r'\d+', tag)
        if digits:
            num = int(digits[-1])
            display_tag = f"{tag_prefix}-{str(num).zfill(2)}"
        else:
            display_tag = f"{tag_prefix}-{str(index + 1).zfill(2)}"
    
    c.setFont("Helvetica-Bold", 14.0 if len(display_tag) <= 6 else 10.5)
    c.setFillColor(DARK_TEXT)
    c.drawString(content_x, card_y + 3.8 * mm, display_tag)
    
    c.restoreState()


def generate_single_label_pdf(asset, base_url: str = "", theme: str = "auto", tag_format: str = "short") -> bytes:
    """
    Generates a standalone single PDF with 54mm x 27mm dimensions (thermal sticker size).
    """
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=(LABEL_WIDTH, LABEL_HEIGHT))
    draw_asset_label(c, 0, 0, asset, index=0, base_url=base_url, draw_border=True, theme=theme, tag_format=tag_format)
    c.showPage()
    c.save()
    buffer.seek(0)
    return buffer.getvalue()


def _draw_sheet_section(
    c: canvas.Canvas,
    section_x: float,
    section_y: float,
    assets_list,
    is_it: bool,
    base_url: str = "",
    start_num: int = 1,
    tag_format: str = "short",
):
    """
    Renders one full 4 cols x 5 rows section (20 tags) with header, slogans, and tags.
    """
    cols = 4
    rows = 5
    labels_per_section = cols * rows
    card_w = LABEL_WIDTH
    card_h = LABEL_HEIGHT
    col_gap = 4.0 * mm
    row_gap = 3.5 * mm
    
    grid_total_w = cols * card_w + (cols - 1) * col_gap
    grid_total_h = rows * card_h + (rows - 1) * row_gap
    
    theme_color = IT_PRIMARY if is_it else ADMIN_PRIMARY
    sheet_title = "IT ASSET TAGS (01 - 20)" if is_it else "ADMIN ASSET TAGS (01 - 20)"
    slogans = ["TECHNOLOGY", "PEOPLE", "PROGRESS"] if is_it else ["PEOPLE", "SPACES", "POSSIBILITIES"]
    slogan_color = IT_SLOGAN if is_it else ADMIN_SLOGAN
    
    # 1. Section Header
    header_y = section_y + grid_total_h + 10.0 * mm
    c.saveState()
    
    # Authentic Brand Logo + Header Title
    brand_icon = _get_brand_icon_reader()
    if brand_icon:
        c.drawImage(brand_icon, section_x, header_y - 1.2 * mm, width=6.5 * mm, height=6.5 * mm, mask='auto', preserveAspectRatio=True)
        c.setFont("Helvetica-Bold", 13.0)
        c.setFillColor(DARK_TEXT)
        c.drawString(section_x + 8.5 * mm, header_y, "ARCO Workplace")
    else:
        c.setFont("Helvetica-Bold", 13.0)
        c.setFillColor(DARK_TEXT)
        c.drawString(section_x, header_y, "ARCO Workplace")
    
    brand_w = c.stringWidth("ARCO Workplace", "Helvetica-Bold", 13.0)
    brand_offset = (section_x + 8.5 * mm + brand_w) if brand_icon else (section_x + brand_w)

    c.setFont("Helvetica", 14.0)
    c.setFillColor(colors.HexColor('#94A3B8'))
    c.drawString(brand_offset + 3.0 * mm, header_y, "|")
    
    c.setFont("Helvetica-Bold", 10.5)
    c.setFillColor(theme_color)
    c.drawString(brand_offset + 6.5 * mm, header_y + 0.5 * mm, sheet_title)
    
    # Slogans on right
    c.setFont("Helvetica-Bold", 5.5)
    c.setFillColor(slogan_color)
    c.drawRightString(section_x + grid_total_w, header_y + 3.5 * mm, slogans[0])
    c.drawRightString(section_x + grid_total_w, header_y + 1.2 * mm, slogans[1])
    c.drawRightString(section_x + grid_total_w, header_y - 1.1 * mm, slogans[2])
    
    c.restoreState()
    
    # 2. Draw 4x5 Grid of 20 Labels
    for idx in range(labels_per_section):
        col = idx % cols
        row = idx // cols
        
        x = section_x + col * (card_w + col_gap)
        y = section_y + (rows - 1 - row) * (card_h + row_gap)
        
        if idx < len(assets_list):
            asset_obj = assets_list[idx]
        else:
            class PlaceholderAsset:
                pass
            asset_obj = PlaceholderAsset()
            tag_prefix = "IT" if is_it else "AD"
            asset_obj.asset_tag = f"ARCO-{tag_prefix}-{str(start_num + idx).zfill(2)}"
            asset_obj.category = 'it' if is_it else 'admin'
            asset_obj.name = f"Asset {start_num + idx}"
            
        theme_override = 'it' if is_it else 'admin'
        draw_asset_label(
            c,
            x,
            y,
            asset_obj,
            index=idx,
            base_url=base_url,
            draw_border=True,
            theme=theme_override,
            tag_format=tag_format,
        )


def generate_sheet_labels_pdf(
    assets,
    base_url: str = "",
    theme: str = "auto",
    layout: str = "sheet",
    tag_format: str = "short",
) -> bytes:
    """
    Generates an A4 Landscape printable sheet (20 labels per page: 4 cols x 5 rows)
    or a multi-page PDF if assets exceed 20 items or contain both IT and Admin categories.
    Or if layout == 'dual_sheet', renders a side-by-side Dual Master Sheet (IT left, Admin right).
    """
    buffer = io.BytesIO()
    
    # 1. Dual Master Sheet Layout
    if layout == 'dual_sheet':
        page_w, page_h = 560 * mm, 210 * mm
        c = canvas.Canvas(buffer, pagesize=(page_w, page_h))
        
        cols = 4
        rows = 5
        card_w = LABEL_WIDTH
        card_h = LABEL_HEIGHT
        col_gap = 3.5 * mm
        row_gap = 3.0 * mm
        grid_w = cols * card_w + (cols - 1) * col_gap
        grid_h = rows * card_h + (rows - 1) * row_gap
        
        section_gap = 14.0 * mm
        total_w = 2 * grid_w + section_gap
        margin_left = (page_w - total_w) / 2.0
        margin_bottom = 14.0 * mm
        
        it_sec_x = margin_left
        admin_sec_x = margin_left + grid_w + section_gap
        
        it_list = [a for a in assets if _is_it_asset(a, theme='auto')][:20]
        admin_list = [a for a in assets if not _is_it_asset(a, theme='auto')][:20]
        
        _draw_sheet_section(c, it_sec_x, margin_bottom, it_list, is_it=True, base_url=base_url, start_num=1, tag_format=tag_format)
        _draw_sheet_section(c, admin_sec_x, margin_bottom, admin_list, is_it=False, base_url=base_url, start_num=1, tag_format=tag_format)
        
        # Dual sheet footer
        c.saveState()
        footer_y = margin_bottom - 7.0 * mm
        c.setFont("Helvetica-Bold", 6.0)
        c.setFillColor(MUTED_TEXT)
        c.drawRightString(admin_sec_x + grid_w, footer_y + 2.5 * mm, "ARCO WORKPLACE")
        
        c.setFont("Helvetica", 5.0)
        c.setFillColor(colors.HexColor('#94A3B8'))
        c.drawRightString(admin_sec_x + grid_w - 12.0 * mm, footer_y, "ASSETS TODAY. A BRIGHTER TOMORROW.")
        
        c.setStrokeColor(colors.HexColor('#CBD5E1'))
        c.setLineWidth(0.6)
        c.line(admin_sec_x + grid_w - 10.0 * mm, footer_y + 1.2 * mm, admin_sec_x + grid_w, footer_y + 1.2 * mm)
        c.restoreState()
        
        c.showPage()
        c.save()
        buffer.seek(0)
        return buffer.getvalue()

    # 2. Standard A4 Landscape: 297mm x 210mm
    page_w, page_h = 297 * mm, 210 * mm
    c = canvas.Canvas(buffer, pagesize=(page_w, page_h))
    
    pages_to_render = []
    
    if theme in ['admin', 'ADMIN', 'ad', 'AD', 'admin_facilities']:
        # User explicitly requested Admin Green sheet
        for i in range(0, max(len(assets), 20), 20):
            pages_to_render.append(('admin', assets[i:i+20], i + 1))
    elif theme in ['it', 'IT']:
        # User explicitly requested IT Blue sheet
        for i in range(0, max(len(assets), 20), 20):
            pages_to_render.append(('it', assets[i:i+20], i + 1))
    else:
        # Auto mode: partition assets by IT vs Admin
        it_assets = [a for a in assets if _is_it_asset(a, theme='auto')]
        admin_assets = [a for a in assets if not _is_it_asset(a, theme='auto')]
        
        if it_assets:
            for i in range(0, max(len(it_assets), 20), 20):
                pages_to_render.append(('it', it_assets[i:i+20], i + 1))
        
        if admin_assets:
            for i in range(0, max(len(admin_assets), 20), 20):
                pages_to_render.append(('admin', admin_assets[i:i+20], i + 1))
                
        if not pages_to_render:
            pages_to_render.append(('it', [], 1))
            
    cols = 4
    rows = 5
    card_w = LABEL_WIDTH
    card_h = LABEL_HEIGHT
    col_gap = 4.0 * mm
    row_gap = 3.5 * mm
    grid_total_w = cols * card_w + (cols - 1) * col_gap
    grid_total_h = rows * card_h + (rows - 1) * row_gap
    
    margin_left = (page_w - grid_total_w) / 2.0
    margin_bottom = 14.0 * mm
    
    for cat_type, page_assets, start_num in pages_to_render:
        is_it = (cat_type == 'it')
        _draw_sheet_section(
            c,
            margin_left,
            margin_bottom,
            page_assets,
            is_it=is_it,
            base_url=base_url,
            start_num=start_num,
            tag_format=tag_format,
        )
        
        # Sheet Footer (Bottom Right)
        c.saveState()
        footer_y = margin_bottom - 7.0 * mm
        c.setFont("Helvetica-Bold", 6.0)
        c.setFillColor(MUTED_TEXT)
        c.drawRightString(margin_left + grid_total_w, footer_y + 2.5 * mm, "ARCO WORKPLACE")
        
        c.setFont("Helvetica", 5.0)
        c.setFillColor(colors.HexColor('#94A3B8'))
        c.drawRightString(margin_left + grid_total_w - 12.0 * mm, footer_y, "ASSETS TODAY. A BRIGHTER TOMORROW.")
        
        c.setStrokeColor(colors.HexColor('#CBD5E1'))
        c.setLineWidth(0.6)
        c.line(margin_left + grid_total_w - 10.0 * mm, footer_y + 1.2 * mm, margin_left + grid_total_w, footer_y + 1.2 * mm)
        c.restoreState()
        
        c.showPage()
        
    c.save()
    buffer.seek(0)
    return buffer.getvalue()
