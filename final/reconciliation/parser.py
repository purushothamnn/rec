"""
parser.py — Reads any Excel/CSV ledger file.
Auto-detects header row, maps columns dynamically.
"""
import re
from datetime import datetime
import openpyxl
import pandas as pd


# Keywords that identify the header row
HEADER_KEYWORDS = ['date', 'particulars', 'voucher type', 'voucher no', 'narration', 'gross total']

# Canonical column name mapping (lower-cased keyword → standard key)
COLUMN_MAP = {
    'date': 'date',
    'particulars': 'particulars',
    'buyer': 'buyer_supplier',
    'buyer/supplier': 'buyer_supplier',
    'consignee': 'consignee_party',
    'consignee/party': 'consignee_party',
    'voucher type': 'voucher_type',
    'voucher no': 'voucher_no',
    'voucher no.': 'voucher_no',
    'voucher ref. no.': 'voucher_ref_no',
    'voucher ref. date': 'voucher_ref_date',
    'gstin': 'gstin',
    'gstin/uin': 'gstin',
    'pan no': 'pan_no',
    'pan no.': 'pan_no',
    'narration': 'narration',
    'quantity': 'quantity',
    'alt. units': 'alt_units',
    'rate': 'rate',
    'value': 'value',
    'gross total': 'gross_total',
}


def _find_header_row_and_columns(ws):
    """Scan rows to find the header row. Returns (header_row_index, col_map)."""
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        row_lower = [str(c).strip().lower() if c is not None else '' for c in row]
        matches = sum(1 for kw in HEADER_KEYWORDS if any(kw in cell for cell in row_lower))
        if matches >= 3:
            # Build column index → standard key mapping
            col_map = {}
            for j, cell in enumerate(row_lower):
                for keyword, std_key in COLUMN_MAP.items():
                    if keyword in cell and std_key not in col_map.values():
                        col_map[j] = std_key
                        break
            return i, col_map
    return None, {}


def _parse_date(value):
    """Try to parse various date formats."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    s = str(value).strip()
    if not s or s.lower() in ('none', 'educational', ''):
        return None
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%d-%b-%y', '%d-%b-%Y'):
        try:
            return datetime.strptime(s.split(' ')[0], fmt).date()
        except ValueError:
            pass
    return None


def _parse_number(value):
    """Safely convert to float."""
    if value is None:
        return 0.0
    try:
        return float(str(value).replace(',', '').strip())
    except (ValueError, TypeError):
        return 0.0


def parse_ledger(filepath):
    """
    Parse a ledger Excel or CSV file.
    Returns:
        dict with keys:
          - 'company_name': str
          - 'period': str
          - 'ledger_account': str
          - 'rows': list[dict]   ← cleaned transaction rows
          - 'header_found': bool
    """
    ext = str(filepath).lower()

    if ext.endswith('.csv'):
        df = pd.read_csv(filepath, header=None)
        wb_rows = [tuple(row) for row in df.values.tolist()]
        # Simulate openpyxl worksheet interface
        class FakeWS:
            def iter_rows(self, values_only=True):
                return iter(wb_rows)
        ws = FakeWS()
        company_name = ''
        period = ''
        ledger_account = ''
    else:
        wb = openpyxl.load_workbook(filepath, data_only=True)
        ws = wb.active
        # Extract company metadata from top rows
        all_rows = list(ws.iter_rows(values_only=True))
        company_name = ''
        period = ''
        ledger_account = ''
        for row in all_rows[:20]:
            vals = [str(c).strip() for c in row if c is not None and str(c).strip()]
            for v in vals:
                if not company_name and v and len(v) > 3 and 'educational' not in v.lower():
                    company_name = v
                if re.search(r'\d{1,2}-\w{3}-\d{2,4}\s+to\s+\d{1,2}-\w{3}-\d{2,4}', v, re.I):
                    period = v
                if 'ledger account' in v.lower():
                    ledger_account = v

    # Detect header
    header_row_idx, col_map = _find_header_row_and_columns(ws)
    if header_row_idx is None:
        return {
            'company_name': company_name,
            'period': period,
            'period_start': None,
            'period_end': None,
            'ledger_account': ledger_account,
            'rows': [],
            'header_found': False,
            'error': 'Could not detect header row. Please check the file format.'
        }

    # Parse period string to date objects
    period_start = None
    period_end = None
    if period:
        m = re.search(r'(\d{1,2}-\w{3}-\d{2,4})\s+to\s+(\d{1,2}-\w{3}-\d{2,4})', period, re.I)
        if m:
            period_start = _parse_date(m.group(1))
            period_end = _parse_date(m.group(2))

    # Parse data rows
    rows = []
    all_ws_rows = list(ws.iter_rows(values_only=True))
    for row_vals in all_ws_rows[header_row_idx + 1:]:
        # Skip completely empty rows
        if all(c is None or str(c).strip() == '' for c in row_vals):
            continue

        rec = {std: None for std in COLUMN_MAP.values()}
        for col_idx, std_key in col_map.items():
            if col_idx < len(row_vals):
                rec[std_key] = row_vals[col_idx]

        # Skip rows that are clearly metadata (no voucher_type and no gross_total)
        vt = str(rec.get('voucher_type') or '').strip()
        gt = rec.get('gross_total')
        if not vt and (gt is None or str(gt).strip() == ''):
            continue

        # Skip summary / total rows
        particulars = str(rec.get('particulars') or '').strip().lower()
        if any(kw in particulars for kw in ['closing balance', 'opening balance', 'total', 'grand total']):
            continue

        rows.append({
            'date': _parse_date(rec.get('date')),
            'particulars': str(rec.get('particulars') or '').strip(),
            'buyer_supplier': str(rec.get('buyer_supplier') or '').strip(),
            'consignee_party': str(rec.get('consignee_party') or '').strip(),
            'voucher_type': vt,
            'voucher_no': str(rec.get('voucher_no') or '').strip(),
            'voucher_ref_no': str(rec.get('voucher_ref_no') or '').strip(),
            'voucher_ref_date': _parse_date(rec.get('voucher_ref_date')),
            'gstin': str(rec.get('gstin') or '').strip(),
            'pan_no': str(rec.get('pan_no') or '').strip(),
            'narration': str(rec.get('narration') or '').strip(),
            'gross_total': _parse_number(rec.get('gross_total')),
            'original_gross_total': rec.get('gross_total'), # keep original to check sign later
        })

    return {
        'company_name': company_name,
        'period': period,
        'period_start': period_start,
        'period_end': period_end,
        'ledger_account': ledger_account,
        'rows': rows,
        'header_found': True,
    }
