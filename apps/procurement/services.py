import os
import re
import csv
import io
import difflib
from decimal import Decimal, InvalidOperation
from typing import List, Dict, Any, Optional
from django.core.exceptions import ValidationError
import openpyxl


def normalize_item_name(name: str) -> str:
    """
    Deterministically normalizes an item name string for matching across vendor quotes.
    - Converts to lowercase
    - Normalizes multiple spaces and punctuation
    - Normalizes safe unit abbreviations (e.g. '5 L' -> '5l', '500 ml' -> '500ml', '10 pcs' -> '10pc')
    - Safely singularizes simple plural suffixes (e.g. 'Ball Pens' -> 'ball pen', 'Notebooks' -> 'notebook')
    - Preserves distinct brand/model specifications (e.g. 'Dell 65W' vs 'Dell 90W', 'Cat 6' vs 'Cat 6A')
    """
    if not name:
        return ""

    text = str(name).strip().lower()

    # Normalize safe unit abbreviations
    text = re.sub(r'(\d+)\s*(ltrs?|litres?|liters?|l)\b', r'\1l', text)
    text = re.sub(r'(\d+)\s*(millilitres?|milliliters?|mls?)\b', r'\1ml', text)
    text = re.sub(r'(\d+)\s*(kilograms?|kgs?)\b', r'\1kg', text)
    text = re.sub(r'(\d+)\s*(grams?|gms?|g)\b', r'\1g', text)
    text = re.sub(r'(\d+)\s*(watts?|w)\b', r'\1w', text)
    text = re.sub(r'(\d+)\s*(pieces?|pcs?|nos?|pkts?|packs?)\b', r'\1pc', text)

    # Standardize hyphens and slashes
    text = re.sub(r'[\s_]+', ' ', text)
    text = re.sub(r'\s*([/-])\s*', r'\1', text)

    # Remove extra special characters except letters, digits, spaces, hyphens, slashes, periods
    text = re.sub(r'[^\w\s\.\-\/]', '', text)

    # Final whitespace collapse
    text = re.sub(r'\s+', ' ', text).strip()

    # Safe singularization of common plural suffixes on words with length >= 4
    # e.g., 'pens' -> 'pen', 'notebooks' -> 'notebook', 'staplers' -> 'stapler', 'folders' -> 'folder', 'papers' -> 'paper'
    words = text.split(' ')
    norm_words = []
    stopwords_or_exceptions = {
        'class', 'glass', 'wireless', 'express', 'lens', 'series', 'status',
        'plus', 'cross', 'access', 'process', 'business', 'pass', 'boss',
        'mass', 'moss', 'asus', 'nexus', 'os', 'ms', 'is', 'as', 'us', 'vs',
    }
    for w in words:
        if w not in stopwords_or_exceptions and len(w) >= 4:
            if w.endswith('ies') and len(w) >= 5:
                w = w[:-3] + 'y'  # e.g., batteries -> battery
            elif w.endswith('s') and not w.endswith(('ss', 'us', 'is', 'as', 'os', 'sh', 'ch')):
                w = w[:-1]
        norm_words.append(w)

    return ' '.join(norm_words).strip()


def _clean_numeric_value(val: Any) -> Optional[Decimal]:
    """Helper to safely parse monetary or numeric values from various string formats."""
    if val is None:
        return None
    if isinstance(val, (int, float, Decimal)):
        return Decimal(str(val))

    s = str(val).strip()
    if not s:
        return None

    # Remove currency symbols (₹, $, €, Rs, etc.) and commas
    cleaned = re.sub(r'[₹$€£\s,]|(rs\.?)|(inr)', '', s, flags=re.IGNORECASE)
    if not cleaned:
        return None

    try:
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return None


KNOWN_UNIT_VALUES = {
    'can', 'cans', 'box', 'boxes', 'nos', 'no', 'no.', 'piece', 'pieces', 'pcs', 'pc',
    'bottle', 'bottles', 'pack', 'packs', 'packet', 'packets', 'pkt', 'pkts', 'set', 'sets',
    'pair', 'pairs', 'kg', 'kgs', 'kilogram', 'kilograms', 'gm', 'gms', 'gram', 'grams',
    'ltr', 'ltrs', 'litre', 'litres', 'liter', 'liters', 'ml', 'meter', 'meters', 'mtr', 'mtrs',
    'roll', 'rolls', 'drum', 'drums', 'gallon', 'gallons', 'bag', 'bags', 'carton', 'cartons',
    'jar', 'jars', 'tube', 'tubes', 'tin', 'tins', 'unit', 'units', 'each', 'ea',
    'bundle', 'bundles', 'strip', 'strips', 'vial', 'vials', 'case', 'cases', 'sqft', 'sqm'
}


def _find_header_indices(headers: List[Any]) -> Optional[Dict[str, int]]:
    """
    Identifies column index mappings for item name, quantity, unit of measure (UOM), unit price, and line total.
    Safely distinguishes:
    1. Code / serial columns (S.No, Item Code, Part No, etc.)
    2. Item name / description columns
    3. Unit of Measure (Unit, UOM, Pack Unit) - NEVER confused with quantity
    4. Quantity (Qty, Quantity, Order Qty, Required Qty) - strictly numeric
    5. Unit Price / Rate
    6. Line Total / Amount
    7. Description / Remarks / Brand / Specs
    """
    code_aliases = [
        's.no', 's. no', 'sl no', 'sl.no', 'sr no', 'sr.no', 'serial no', 's no', 'sr. no',
        'item code', 'item id', 'item no', 'item number', 'item #', 'sku', 'part no',
        'part number', 'code', 'id', 'model no', 'product code', 'ref no'
    ]

    primary_item_aliases = [
        'item name', 'item_name', 'product name', 'product_name', 'item description',
        'particulars', 'product', 'material', 'item title', 'description of goods',
        'description of material', 'material description', 'item / description',
        'item/description', 'item details', 'product details', 'item specifications',
        'item spec', 'item particulars', 'particulars of items', 'items description',
        'goods description', 'material details'
    ]
    secondary_item_aliases = [
        'item', 'description', 'particular', 'particulars', 'material', 'product', 'title', 'goods'
    ]

    # UOM / Unit of Measure / Packaging
    unit_aliases = [
        'unit of measure', 'unit of measurement', 'pack unit', 'package unit',
        'packing unit', 'pack size', 'packing', 'uom / unit', 'uom/unit',
        'uom', 'u.o.m', 'unit', 'units', 'type of unit', 'measure', 'measurement'
    ]

    # Strictly Numeric Quantity (NEVER include generic 'unit', 'units', 'nos', 'pcs')
    qty_aliases = [
        'qty', 'quantity', 'order qty', 'order quantity', 'required qty', 'required quantity',
        'req qty', 'req. qty', 'quoted qty', 'item qty', 'item quantity', 'total qty',
        'total quantity', 'billing qty', 'billed qty', 'supply qty', 'number of items',
        'no of items', 'no. of items', 'units count', 'unit count', 'units required',
        'qty required', 'qty quoted', 'qty.', 'quantity (nos)', 'qty (nos)', 'qty (pcs)',
        'quantity (pcs)', 'count'
    ]

    # Price / Rate per unit
    price_aliases = [
        'unit_price', 'unit price', 'unit rate', 'unit_rate', 'basic rate', 'basic price',
        'rate', 'price', 'unit cost', 'unit_cost', 'cost per unit', 'rate per unit',
        'rate / unit', 'rate/unit', 'price / unit', 'price/unit', 'rate (inr)', 'price (inr)',
        'unit price (inr)', 'unit price (₹)', 'rate (₹)', 'price (₹)', 'rate/nos',
        'rate / nos', 'rate/pc', 'rate / pc', 'rate / unit (inr)', 'rate / unit (₹)',
        'unit price in inr', 'rate (rs)', 'price (rs)', 'unit price (rs)', 'rate/unit (rs)',
        'rate/unit (inr)'
    ]

    # Line Total / Amount
    total_aliases = [
        'line_total', 'line total', 'total', 'amount', 'total amount', 'line amount',
        'total price', 'net amount', 'total cost', 'total (inr)', 'total (₹)',
        'line total (inr)', 'line_amount', 'net total', 'gross amount', 'total value',
        'total (excl. vat)', 'total (incl. vat)', 'final amount', 'total (rs)', 'amount (rs)'
    ]

    # Description / Remarks / Brand
    desc_aliases = [
        'specs', 'specification', 'specifications', 'remarks', 'notes', 'comment',
        'comments', 'brand', 'make', 'model', 'warranty', 'brand / make', 'brand/make'
    ]

    mapping: Dict[str, int] = {}
    normalized_headers = [str(h).strip().lower() if h is not None else '' for h in headers]

    def clean_h(h: str) -> str:
        return re.sub(r'[\(\)\[\]\{\}\:\,\.]', ' ', h).strip()

    cleaned_headers = [clean_h(h) for h in normalized_headers]

    # Pass 1: Identify Price first (so "unit price", "unit rate" doesn't get consumed by "unit" or "qty")
    for idx, h in enumerate(normalized_headers):
        if not h or idx in mapping.values():
            continue
        c = cleaned_headers[idx]
        if any(h == alias or c == clean_h(alias) for alias in price_aliases):
            mapping['price'] = idx
            break

    # Pass 2: Identify Quantity (Strict match)
    for idx, h in enumerate(normalized_headers):
        if not h or idx in mapping.values():
            continue
        if h in code_aliases:
            continue
        c = cleaned_headers[idx]
        if any(h == alias or c == clean_h(alias) for alias in qty_aliases):
            mapping['qty'] = idx
            break

    # Pass 3: Identify Unit of Measure (UOM)
    for idx, h in enumerate(normalized_headers):
        if not h or idx in mapping.values():
            continue
        if h in code_aliases:
            continue
        c = cleaned_headers[idx]
        if any(h == alias or c == clean_h(alias) for alias in unit_aliases):
            mapping['unit'] = idx
            break

    # Pass 4: Identify Line Total / Amount
    for idx, h in enumerate(normalized_headers):
        if not h or idx in mapping.values():
            continue
        c = cleaned_headers[idx]
        if any(h == alias or c == clean_h(alias) for alias in total_aliases):
            mapping['total'] = idx
            break

    # Pass 5: Identify Primary Item Name
    for idx, h in enumerate(normalized_headers):
        if not h or idx in mapping.values():
            continue
        if h in code_aliases:
            continue
        c = cleaned_headers[idx]
        if any(h == alias or c == clean_h(alias) or alias in h or clean_h(alias) in c for alias in primary_item_aliases):
            mapping['item'] = idx
            break

    # Pass 6: If item still not found, check secondary item aliases (Description, Item, Particulars)
    if 'item' not in mapping:
        for idx, h in enumerate(normalized_headers):
            if not h or idx in mapping.values():
                continue
            if h in code_aliases:
                continue
            c = cleaned_headers[idx]
            if any(alias == h or alias in h.split() or alias in h for alias in secondary_item_aliases):
                mapping['item'] = idx
                break

    # Pass 7: Identify Description / Remarks / Brand
    for idx, h in enumerate(normalized_headers):
        if not h or idx in mapping.values():
            continue
        c = cleaned_headers[idx]
        if any(h == alias or c == clean_h(alias) for alias in desc_aliases):
            mapping['desc'] = idx
            break

    # Pass 8: Fallback for Price / Total / Qty if prefix match
    if 'price' not in mapping:
        for idx, h in enumerate(normalized_headers):
            if not h or idx in mapping.values():
                continue
            if any(alias in h for alias in ['price', 'rate', 'cost']):
                mapping['price'] = idx
                break

    if 'total' not in mapping:
        for idx, h in enumerate(normalized_headers):
            if not h or idx in mapping.values():
                continue
            if any(alias in h for alias in ['total', 'amount']):
                mapping['total'] = idx
                break

    if 'qty' not in mapping:
        for idx, h in enumerate(normalized_headers):
            if not h or idx in mapping.values():
                continue
            if h in code_aliases:
                continue
            if h.startswith('qty') or h.startswith('quant'):
                mapping['qty'] = idx
                break

    # Must find at least 'item' and ('price' or 'total')
    if 'item' in mapping and ('price' in mapping or 'total' in mapping):
        return mapping
    return None


class QuotationValidationError(ValidationError):
    """
    Structured validation error for quotation spreadsheet rows.
    Carries detailed row-level problem descriptions for atomic transaction safety.
    """
    def __init__(self, errors: List[Dict[str, Any]]):
        self.structured_errors = errors
        messages = [err.get('message', 'Quotation item error.') for err in errors]
        super().__init__(messages)


def parse_quotation_file(file_obj, filename: str) -> List[Dict[str, Any]]:
    """
    Parses vendor quotation line items from uploaded spreadsheet (.xlsx or .csv).
    Validates structure, types, non-empty items, positive quantities, and calculates line totals.
    Safely distinguishes Unit of Measure (Can, Box, Nos, Bottle) from Quantity.
    Safely ignores blank, category, subtotal, notes, and footer rows.
    Collects all validation errors across all rows atomically.
    """
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ['.xlsx', '.xls', '.csv']:
        raise ValidationError(f"Quotation line-item parsing requires an Excel (.xlsx/.xls) or CSV (.csv) file. Given: '{ext}'")

    rows_data: List[List[Any]] = []

    if ext == '.csv':
        try:
            content = file_obj.read()
            # Try decoding utf-8, then utf-8-sig, then latin-1
            text_stream = None
            for encoding in ['utf-8', 'utf-8-sig', 'latin-1', 'cp1252']:
                try:
                    text_stream = io.StringIO(content.decode(encoding))
                    break
                except UnicodeDecodeError:
                    continue

            if text_stream is None:
                raise ValidationError("Failed to decode CSV file. Please ensure it is saved in UTF-8 format.")

            reader = csv.reader(text_stream)
            rows_data = [row for row in reader]
        except Exception as e:
            if isinstance(e, ValidationError):
                raise
            raise ValidationError(f"Error reading CSV file: {str(e)}")

    elif ext in ['.xlsx', '.xls']:
        try:
            wb = openpyxl.load_workbook(file_obj, data_only=True)
            sheet = wb.active
            if sheet is None:
                raise ValidationError("The uploaded Excel workbook contains no active sheets.")

            for row in sheet.iter_rows(values_only=True):
                rows_data.append(list(row))
        except Exception as e:
            if isinstance(e, ValidationError):
                raise
            raise ValidationError(f"Error reading Excel workbook: {str(e)}")

    if not rows_data:
        raise ValidationError("The uploaded file is empty.")

    # Locate header row within first 25 rows
    header_idx = -1
    col_mapping = None

    for r_idx in range(min(25, len(rows_data))):
        row = rows_data[r_idx]
        if not any(row):
            continue
        mapping = _find_header_indices(row)
        if mapping and 'item' in mapping:
            header_idx = r_idx
            col_mapping = mapping
            break

    if col_mapping is None or header_idx == -1:
        raise ValidationError(
            "Could not identify required table columns (Item Name, Quantity, Unit Price). "
            "Please ensure headers contain 'Item', 'Qty', and 'Price' / 'Rate'."
        )

    parsed_items: List[Dict[str, Any]] = []
    validation_errors: List[Dict[str, Any]] = []

    item_col = col_mapping['item']
    qty_col = col_mapping.get('qty')
    unit_col = col_mapping.get('unit')
    price_col = col_mapping.get('price')
    total_col = col_mapping.get('total')
    desc_col = col_mapping.get('desc')

    summary_keywords = [
        'total', 'subtotal', 'sub total', 'sub-total', 'grand total', 'tax', 'vat',
        'gst', 'cgst', 'sgst', 'igst', 'discount', 'shipping', 'freight', 'handling',
        'net total', 'final amount', 'amount in words', 'total in words', 'round off',
        'round-off', 'terms and conditions', 'terms & conditions', 'terms:', 'notes:',
        'note:', 'remarks:', 'nb:', 'bank details:', 'account number', 'account no',
        'authorized signatory', 'authorised signatory', 'prepared by', 'thank you',
        'warranty:', 'payment terms:'
    ]

    header_aliases = ['item', 'item name', 'item description', 'product', 'product name', 'particulars', 'description', 'material']

    for r_idx in range(header_idx + 1, len(rows_data)):
        row = rows_data[r_idx]
        if not row or not any(x is not None and str(x).strip() != '' for x in row):
            continue

        item_raw = str(row[item_col]).strip() if item_col < len(row) and row[item_col] is not None else ""
        if not item_raw:
            continue

        item_lower = item_raw.lower()

        # 1. Ignore repeated headers
        if item_lower in header_aliases:
            continue

        # 2. Ignore summary / total / tax / notes / footer rows
        if any(item_lower == kw or item_lower.startswith(kw) for kw in summary_keywords):
            continue

        # 3. Check values in numeric columns
        qty_raw = row[qty_col] if qty_col is not None and qty_col < len(row) else None
        unit_raw = row[unit_col] if unit_col is not None and unit_col < len(row) else None
        price_raw = row[price_col] if price_col is not None and price_col < len(row) else None
        total_raw = row[total_col] if total_col is not None and total_col < len(row) else None

        qty_str = str(qty_raw).strip() if qty_raw is not None else ""
        unit_str = str(unit_raw).strip() if unit_raw is not None else ""
        price_str = str(price_raw).strip() if price_raw is not None else ""
        total_str = str(total_raw).strip() if total_raw is not None else ""

        # Check if row is purely a category/section header or informational row
        # (i.e. has item title, but quantity, unit price, and total amount are all completely blank)
        if not qty_str and not price_str and not total_str:
            continue

        row_num = r_idx + 1  # 1-indexed Excel/CSV row number

        # Guard: If qty_raw contains a unit string (e.g. "Can", "Box", "Nos", "Bottle"),
        # dynamic column self-correction: look for numeric quantity in other unmapped columns
        if qty_str and qty_str.lower() in KNOWN_UNIT_VALUES:
            if not unit_str:
                unit_str = qty_str
            # Search other columns for the real numeric quantity
            found_numeric_idx = None
            for c_idx, cell in enumerate(row):
                if c_idx in [item_col, price_col, total_col, desc_col]:
                    continue
                if cell is not None and str(cell).strip():
                    val = _clean_numeric_value(cell)
                    if val is not None and val > 0:
                        found_numeric_idx = c_idx
                        break
            if found_numeric_idx is not None:
                qty_raw = row[found_numeric_idx]
                qty_str = str(qty_raw).strip()
                qty_col = found_numeric_idx  # Auto-correct column mapping for subsequent rows
            else:
                # If no numeric column is found, report clear validation error for this row
                qty_raw = None
                qty_str = ""

        # Parse quantity
        quantity = None
        if qty_col is not None:
            if not qty_str:
                validation_errors.append({
                    'row': row_num,
                    'item': item_raw,
                    'field': 'quantity',
                    'problem': 'Quantity is missing for this item.',
                    'expected': 'Positive whole number greater than 0 (e.g. 1, 2, 5, 10)',
                    'message': f"Row {row_num} ('{item_raw}'): Quantity is required and must be a positive integer greater than 0.",
                })
            else:
                qty_val = _clean_numeric_value(qty_raw)
                if qty_val is None or qty_val <= 0:
                    validation_errors.append({
                        'row': row_num,
                        'item': item_raw,
                        'field': 'quantity',
                        'problem': f"Invalid quantity value '{qty_raw}'.",
                        'expected': 'Positive whole number greater than 0 (e.g. 1, 2, 5, 10)',
                        'message': f"Row {row_num} ('{item_raw}'): Quantity must be a positive integer greater than 0 (got '{qty_raw}').",
                    })
                elif float(qty_val).is_integer() or qty_val % 1 == 0:
                    quantity = int(qty_val)
                else:
                    quantity = int(qty_val)
        else:
            quantity = 1

        # Parse price and total
        price_val = _clean_numeric_value(price_raw) if price_str else None
        tot_val = _clean_numeric_value(total_raw) if total_str else None

        if price_str and price_val is None:
            validation_errors.append({
                'row': row_num,
                'item': item_raw,
                'field': 'unit_price',
                'problem': f"Invalid unit price '{price_raw}'.",
                'expected': 'Valid monetary amount (e.g. 500.00)',
                'message': f"Row {row_num} ('{item_raw}'): Unit price must be a valid positive number.",
            })
        elif price_val is not None and price_val < 0:
            validation_errors.append({
                'row': row_num,
                'item': item_raw,
                'field': 'unit_price',
                'problem': f"Unit price cannot be negative (got '{price_raw}').",
                'expected': 'Positive monetary amount',
                'message': f"Row {row_num} ('{item_raw}'): Unit price cannot be negative.",
            })

        if total_str and tot_val is None:
            validation_errors.append({
                'row': row_num,
                'item': item_raw,
                'field': 'line_total',
                'problem': f"Invalid line total '{total_raw}'.",
                'expected': 'Valid monetary amount',
                'message': f"Row {row_num} ('{item_raw}'): Line total must be a valid positive number.",
            })
        elif tot_val is not None and tot_val < 0:
            validation_errors.append({
                'row': row_num,
                'item': item_raw,
                'field': 'line_total',
                'problem': f"Line total cannot be negative (got '{total_raw}').",
                'expected': 'Positive monetary amount',
                'message': f"Row {row_num} ('{item_raw}'): Line total cannot be negative.",
            })

        if price_val is None and tot_val is None:
            validation_errors.append({
                'row': row_num,
                'item': item_raw,
                'field': 'unit_price',
                'problem': 'Price or line total amount is missing.',
                'expected': 'Unit price or line amount',
                'message': f"Row {row_num} ('{item_raw}'): Unit price or line total is required.",
            })

        # If this row is valid so far and has no errors
        row_has_error = any(err['row'] == row_num for err in validation_errors)
        if not row_has_error and quantity is not None:
            unit_price = (price_val if price_val is not None else Decimal('0.00')).quantize(Decimal('0.01'))
            line_total = (tot_val if tot_val is not None else Decimal('0.00')).quantize(Decimal('0.01'))

            if line_total == Decimal('0.00') and unit_price > 0:
                line_total = (unit_price * Decimal(str(quantity))).quantize(Decimal('0.01'))
            elif unit_price == Decimal('0.00') and line_total > 0 and quantity > 0:
                unit_price = (line_total / Decimal(str(quantity))).quantize(Decimal('0.01'))

            description = str(row[desc_col]).strip() if desc_col is not None and desc_col < len(row) and row[desc_col] is not None else ""
            if unit_str and unit_str not in description:
                description = f"Unit: {unit_str} | {description}".strip(' |') if description else f"Unit: {unit_str}"

            normalized = normalize_item_name(item_raw)

            parsed_items.append({
                'row_number': len(parsed_items) + 1,
                'source_row': row_num,
                'item_name': item_raw,
                'normalized_name': normalized,
                'unit': unit_str,
                'description': description,
                'quantity': quantity,
                'unit_price': unit_price,
                'line_total': line_total,
                'match_key': normalized,
            })

    if validation_errors:
        raise QuotationValidationError(validation_errors)

    if not parsed_items:
        raise ValidationError("The spreadsheet did not contain any valid quotation item rows.")

    return parsed_items


def build_quotation_comparison(procurement) -> Dict[str, Any]:
    """
    Builds the multi-vendor item-by-item quotation comparison matrix for a procurement request.
    Computes:
    - Item match status (MATCHED, POSSIBLE_MATCH, VENDOR_SPECIFIC, NOT_QUOTED)
    - Quoted totals vs Comparable totals (common items only) vs Extra items totals
    - Lowest price per item and overall comparative savings
    """
    quotations = list(procurement.quotations.select_related('vendor', 'selected_by').prefetch_related('items').all())

    vendor_headers = []
    for q in quotations:
        vendor_headers.append({
            'quotation_id': q.id,
            'quotation_number': q.quotation_number,
            'vendor_id': q.vendor_id,
            'vendor_name': q.vendor_name or q.vendor.name,
            'quotation_date': q.quotation_date.isoformat() if q.quotation_date else None,
            'delivery_timeline': q.delivery_timeline,
            'payment_terms': q.payment_terms,
            'warranty_terms': q.warranty_terms,
            'valid_until': q.valid_until.isoformat() if q.valid_until else None,
            'attachment_url': q.attachment.url if q.attachment else None,
            'is_selected': q.is_selected or procurement.selected_quotation_id == q.id,
            'notes': q.notes,
            'total_amount': str(q.total_amount),
            'items_count': q.items.count(),
        })

    if len(quotations) < 2:
        return {
            'procurement_id': procurement.id,
            'request_id': procurement.request_id,
            'item_name': procurement.item_name,
            'requested_quantity': procurement.quantity,
            'estimated_total_cost': str(procurement.estimated_total_cost),
            'status': procurement.status,
            'vendors_count': len(quotations),
            'vendors': vendor_headers,
            'items': [],
            'vendor_summaries': [],
            'is_comparable': False,
            'message': 'Add at least one more vendor quotation to compare.',
        }

    # Aggregate item rows across all quotations
    # Key: match_key / normalized_name -> dict of vendor items
    item_groups: Dict[str, Dict[str, Any]] = {}

    for q in quotations:
        for item in q.items.all():
            m_key = item.match_key or item.normalized_name or normalize_item_name(item.item_name)
            if m_key not in item_groups:
                item_groups[m_key] = {
                    'match_key': m_key,
                    'display_name': item.item_name,
                    'vendor_items': {},  # q.id -> item
                }
            # If current item name is longer or clearer, update display_name
            if len(item.item_name) > len(item_groups[m_key]['display_name']):
                item_groups[m_key]['display_name'] = item.item_name
            item_groups[m_key]['vendor_items'][q.id] = item

    total_vendor_count = len(quotations)
    comparison_rows = []

    # Track comparable totals per quotation (items quoted by at least 2 vendors)
    comparable_totals: Dict[int, Decimal] = {q.id: Decimal('0.00') for q in quotations}
    extra_totals: Dict[int, Decimal] = {q.id: Decimal('0.00') for q in quotations}
    full_quoted_totals: Dict[int, Decimal] = {q.id: Decimal('0.00') for q in quotations}

    common_item_keys = set()
    for m_key, group in item_groups.items():
        quoted_by_count = len(group['vendor_items'])
        if quoted_by_count >= 2:
            common_item_keys.add(m_key)

    # Build comparison item rows
    for m_key, group in item_groups.items():
        v_items = group['vendor_items']
        quoted_by_count = len(v_items)

        # Match status
        if quoted_by_count == total_vendor_count:
            match_status = 'MATCHED'
        elif quoted_by_count >= 2:
            match_status = 'MATCHED'
        else:
            # Quoted by only 1 vendor
            single_qid = list(v_items.keys())[0]
            single_vendor_name = next((v['vendor_name'] for v in vendor_headers if v['quotation_id'] == single_qid), 'Vendor')
            match_status = 'VENDOR_SPECIFIC'

        # Find lowest and highest unit price among quoting vendors for this item
        quoted_unit_prices = [it.unit_price for it in v_items.values()]
        lowest_unit_price: Optional[Decimal] = min(quoted_unit_prices) if quoted_unit_prices else None
        highest_unit_price: Optional[Decimal] = max(quoted_unit_prices) if quoted_unit_prices else None
        price_difference = (highest_unit_price - lowest_unit_price) if (highest_unit_price is not None and lowest_unit_price is not None and len(quoted_unit_prices) > 1) else Decimal('0.00')

        # Find lowest line total
        quoted_line_totals = [it.line_total for it in v_items.values()]
        lowest_line_total: Optional[Decimal] = min(quoted_line_totals) if quoted_line_totals else None
        highest_line_total: Optional[Decimal] = max(quoted_line_totals) if quoted_line_totals else None
        total_difference = (highest_line_total - lowest_line_total) if (highest_line_total is not None and lowest_line_total is not None and len(quoted_line_totals) > 1) else Decimal('0.00')

        vendor_offers = {}
        for q in quotations:
            if q.id in v_items:
                it = v_items[q.id]
                is_lowest = (it.unit_price == lowest_unit_price) and quoted_by_count > 1
                is_highest = (it.unit_price == highest_unit_price) and (highest_unit_price > lowest_unit_price) and quoted_by_count > 1
                delta_from_lowest = (it.unit_price - lowest_unit_price) if lowest_unit_price is not None else Decimal('0.00')

                qty_status = 'full'
                if it.quantity < procurement.quantity:
                    qty_status = 'partial'
                elif it.quantity > procurement.quantity:
                    qty_status = 'extra'

                offer_status = 'MATCHED' if quoted_by_count >= 2 else 'EXTRA_ITEM'
                if is_lowest:
                    remark = "Lowest Price"
                elif quoted_by_count >= 2 and delta_from_lowest > 0:
                    remark = f"+₹{delta_from_lowest:.2f} / unit"
                elif quoted_by_count == 1:
                    remark = "Extra Item"
                else:
                    remark = "Quoted"

                vendor_offers[str(q.id)] = {
                    'is_quoted': True,
                    'item_id': it.id,
                    'item_name': it.item_name,
                    'quantity': it.quantity,
                    'qty_status': qty_status,
                    'unit_price': str(it.unit_price),
                    'line_total': str(it.line_total),
                    'is_lowest_price': is_lowest,
                    'is_highest_price': is_highest,
                    'price_delta_from_lowest': str(delta_from_lowest.quantize(Decimal('0.01'))),
                    'description': it.description,
                    'status': offer_status,
                    'remark': remark,
                }

                # Totals accumulation
                full_quoted_totals[q.id] += it.line_total
                if m_key in common_item_keys:
                    comparable_totals[q.id] += it.line_total
                else:
                    extra_totals[q.id] += it.line_total
            else:
                vendor_offers[str(q.id)] = {
                    'is_quoted': False,
                    'item_id': None,
                    'item_name': None,
                    'quantity': None,
                    'qty_status': None,
                    'unit_price': None,
                    'line_total': None,
                    'is_lowest_price': False,
                    'is_highest_price': False,
                    'price_delta_from_lowest': None,
                    'description': None,
                    'status': 'NOT_QUOTED',
                    'label': 'Not Quoted',
                    'remark': 'Not Quoted',
                }

        # Build human-readable comparison summary remark
        if quoted_by_count == total_vendor_count:
            if price_difference == Decimal('0.00'):
                comp_remark = "All vendors quoted same price"
            elif total_vendor_count == 2:
                cheapest_qid = next((qid for qid, it in v_items.items() if it.unit_price == lowest_unit_price), None)
                cheapest_vname = next((v['vendor_name'] for v in vendor_headers if v['quotation_id'] == cheapest_qid), 'Vendor')
                comp_remark = f"{cheapest_vname} cheaper by ₹{price_difference:.2f} / unit"
            else:
                cheapest_qid = next((qid for qid, it in v_items.items() if it.unit_price == lowest_unit_price), None)
                cheapest_vname = next((v['vendor_name'] for v in vendor_headers if v['quotation_id'] == cheapest_qid), 'Vendor')
                comp_remark = f"Lowest: {cheapest_vname} (Diff: ₹{price_difference:.2f})"
        elif quoted_by_count >= 2:
            unquoted_vendors = [v['vendor_name'] for v in vendor_headers if str(v['quotation_id']) not in [str(k) for k in v_items.keys()]]
            unquoted_names = ", ".join(unquoted_vendors[:2])
            cheapest_qid = next((qid for qid, it in v_items.items() if it.unit_price == lowest_unit_price), None)
            cheapest_vname = next((v['vendor_name'] for v in vendor_headers if v['quotation_id'] == cheapest_qid), 'Vendor')
            comp_remark = f"Lowest: {cheapest_vname} (Diff: ₹{price_difference:.2f}, not quoted by {unquoted_names})"
        else:
            single_qid = list(v_items.keys())[0]
            single_vendor_name = next((v['vendor_name'] for v in vendor_headers if v['quotation_id'] == single_qid), 'Vendor')
            comp_remark = f"Quoted only by {single_vendor_name}"

        comparison_rows.append({
            'match_key': m_key,
            'item_name': group['display_name'],
            'match_status': match_status,
            'quoted_vendors_count': quoted_by_count,
            'lowest_unit_price': str(lowest_unit_price) if lowest_unit_price is not None else None,
            'highest_unit_price': str(highest_unit_price) if highest_unit_price is not None else None,
            'price_difference': str(price_difference.quantize(Decimal('0.01'))),
            'total_difference': str(total_difference.quantize(Decimal('0.01'))),
            'comparison_remark': comp_remark,
            'vendor_offers': vendor_offers,
        })

    # Sort items: MATCHED first, then VENDOR_SPECIFIC
    comparison_rows.sort(key=lambda x: (0 if x['match_status'] == 'MATCHED' else 1, x['item_name']))

    # Summaries per vendor
    # Find lowest comparable total
    valid_comparable = [tot for tot in comparable_totals.values() if tot > 0]
    lowest_comparable_val = min(valid_comparable) if valid_comparable else Decimal('0.00')

    # Find lowest full quoted total
    valid_full = [tot for tot in full_quoted_totals.values() if tot > 0]
    lowest_full_val = min(valid_full) if valid_full else Decimal('0.00')

    vendor_summaries = []
    for q in quotations:
        c_tot = comparable_totals[q.id]
        e_tot = extra_totals[q.id]
        f_tot = full_quoted_totals[q.id] or q.total_amount

        # Delta compared to lowest comparable
        diff_from_lowest_comp = c_tot - lowest_comparable_val if lowest_comparable_val > 0 else Decimal('0.00')

        vendor_summaries.append({
            'quotation_id': q.id,
            'quotation_number': q.quotation_number,
            'vendor_id': q.vendor_id,
            'vendor_name': q.vendor_name or q.vendor.name,
            'is_selected': q.is_selected or procurement.selected_quotation_id == q.id,
            'selection_notes': q.selection_notes if q.is_selected else '',
            'comparable_total': str(c_tot.quantize(Decimal('0.01'))),
            'extra_items_total': str(e_tot.quantize(Decimal('0.01'))),
            'full_quoted_total': str(f_tot.quantize(Decimal('0.01'))),
            'is_lowest_comparable': (c_tot == lowest_comparable_val and len(quotations) > 1),
            'is_lowest_full_quote': (f_tot == lowest_full_val and len(quotations) > 1),
            'price_variance_from_lowest': str(diff_from_lowest_comp.quantize(Decimal('0.01'))),
            'delivery_timeline': q.delivery_timeline,
            'payment_terms': q.payment_terms,
            'warranty_terms': q.warranty_terms,
        })

    # Global KPI summary
    max_comparable_val = max(valid_comparable) if valid_comparable else Decimal('0.00')
    max_savings = max_comparable_val - lowest_comparable_val

    return {
        'procurement_id': procurement.id,
        'request_id': procurement.request_id,
        'item_name': procurement.item_name,
        'requested_quantity': procurement.quantity,
        'estimated_total_cost': str(procurement.estimated_total_cost),
        'status': procurement.status,
        'vendors_count': len(quotations),
        'total_items_quoted': len(item_groups),
        'common_items_count': len(common_item_keys),
        'is_comparable': True,
        'max_savings': str(max_savings.quantize(Decimal('0.01'))),
        'vendors': vendor_headers,
        'items': comparison_rows,
        'vendor_summaries': vendor_summaries,
    }
