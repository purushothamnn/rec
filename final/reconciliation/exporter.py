"""
exporter.py — Exports all 4 reports to a styled Excel workbook.
"""
import io
from datetime import date
import openpyxl
from openpyxl.styles import (Font, PatternFill, Alignment, Border, Side,
                              numbers)
from openpyxl.utils import get_column_letter


# ── Theme colours ──────────────────────────────────────────────────────────────
HDR_BG   = '1A2B4A'   # dark navy
HDR_FG   = 'FFFFFF'
ACC_BG   = '00B4D8'   # teal accent header
SUB_BG   = 'E8F4F8'   # light blue row
ALT_BG   = 'F7FBFD'
WARN_BG  = 'FFF3CD'
ERR_BG   = 'FDECEA'
GREEN_BG = 'D4EDDA'
TOTAL_BG = '2EC4B6'   # mint total row


def _style_header(cell, bg=HDR_BG, fg=HDR_FG, bold=True, size=10):
    cell.font = Font(bold=bold, color=fg, size=size, name='Calibri')
    cell.fill = PatternFill('solid', fgColor=bg)
    cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)


def _thin_border():
    s = Side(style='thin', color='CCCCCC')
    return Border(left=s, right=s, top=s, bottom=s)


def _write_sheet(ws, title_text, columns, rows,
                 header_bg=HDR_BG, freeze='A3',
                 number_cols=None, total_row=True):
    """Generic sheet writer."""
    number_cols = number_cols or []

    # Title row
    ws.merge_cells(start_row=1, start_column=1,
                   end_row=1, end_column=len(columns))
    tc = ws.cell(row=1, column=1, value=title_text)
    tc.font = Font(bold=True, size=12, color='FFFFFF', name='Calibri')
    tc.fill = PatternFill('solid', fgColor=header_bg)
    tc.alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 22

    # Column headers
    for ci, col in enumerate(columns, 1):
        c = ws.cell(row=2, column=ci, value=col)
        _style_header(c, bg=header_bg)
        ws.column_dimensions[get_column_letter(ci)].width = max(14, len(col) + 4)

    ws.row_dimensions[2].height = 18
    ws.freeze_panes = freeze

    border = _thin_border()

    # Data rows
    totals = {ci: 0.0 for ci in number_cols}
    for ri, row_dict in enumerate(rows, 3):
        bg = SUB_BG if ri % 2 == 0 else ALT_BG
        for ci, col in enumerate(columns, 1):
            val = row_dict.get(col, '')
            cell = ws.cell(row=ri, column=ci, value=val)
            cell.fill = PatternFill('solid', fgColor=bg)
            cell.border = border
            cell.font = Font(name='Calibri', size=9)
            cell.alignment = Alignment(vertical='center', wrap_text=(ci == len(columns)))
            if ci in number_cols and isinstance(val, (int, float)):
                cell.number_format = '#,##0.00'
                totals[ci] += val

    # Total row
    if total_row and rows:
        tr = len(rows) + 3
        for ci, col in enumerate(columns, 1):
            cell = ws.cell(row=tr, column=ci)
            _style_header(cell, bg=TOTAL_BG, fg='FFFFFF')
            if ci == 1:
                cell.value = 'TOTAL'
            elif ci in number_cols:
                cell.value = round(totals[ci], 2)
                cell.number_format = '#,##0.00'


def export_to_excel(reports: dict) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)  # remove default sheet

    kpis = reports['kpis']

    # ── Sheet 1: Summary ──────────────────────────────────────────────────────
    ws0 = wb.create_sheet('Summary')
    ws0.sheet_view.showGridLines = False
    ws0.column_dimensions['A'].width = 35
    ws0.column_dimensions['B'].width = 22

    ws0.merge_cells('A1:B1')
    t = ws0.cell(row=1, column=1, value='Ledger Reconciliation Summary')
    t.font = Font(bold=True, size=14, color='FFFFFF', name='Calibri')
    t.fill = PatternFill('solid', fgColor=HDR_BG)
    t.alignment = Alignment(horizontal='center', vertical='center')
    ws0.row_dimensions[1].height = 28

    summary_data = [
        ('Company', kpis.get('company_name', '')),
        ('Period', kpis.get('period', '')),
        ('Review Date', kpis.get('review_date', '')),
        ('Total Transactions', kpis.get('total_transactions', 0)),
        ('Total Invoices', kpis.get('total_invoices', 0)),
        ('Total Invoice Amount', kpis.get('total_invoice_amount', 0)),
        ('Total Credits Applied', kpis.get('total_credits_applied', 0)),
        ('Total Outstanding', kpis.get('total_outstanding', 0)),
        ('Fully Settled', kpis.get('fully_settled', 0)),
        ('Partial Settlements', kpis.get('partial', 0)),
        ('Open Invoices', kpis.get('open_invoices', 0)),
        ('Unadjusted Credits', kpis.get('total_unmatched_credits', 0)),
        ('Unadjusted Credit Amount', kpis.get('total_unmatched_amount', 0)),
        ('Data Quality Issues', kpis.get('total_quality_issues', 0)),
    ]
    border = _thin_border()
    for ri, (label, val) in enumerate(summary_data, 2):
        ca = ws0.cell(row=ri, column=1, value=label)
        ca.font = Font(bold=True, name='Calibri', size=10)
        ca.fill = PatternFill('solid', fgColor=SUB_BG if ri % 2 == 0 else ALT_BG)
        ca.border = border
        cb = ws0.cell(row=ri, column=2, value=val)
        cb.font = Font(name='Calibri', size=10)
        cb.fill = PatternFill('solid', fgColor=SUB_BG if ri % 2 == 0 else ALT_BG)
        cb.border = border
        cb.alignment = Alignment(horizontal='right')
        if isinstance(val, float):
            cb.number_format = '#,##0.00'

    # Bucket summary
    bs_start = len(summary_data) + 4
    ws0.cell(row=bs_start - 1, column=1, value='Ageing Bucket Summary').font = Font(bold=True, size=11, name='Calibri')
    for i, (bucket, amt) in enumerate(kpis.get('bucket_summary', {}).items()):
        r = bs_start + i
        ca = ws0.cell(row=r, column=1, value=bucket)
        ca.border = border
        cb = ws0.cell(row=r, column=2, value=amt)
        cb.number_format = '#,##0.00'
        cb.border = border
        ca.fill = PatternFill('solid', fgColor=SUB_BG)
        cb.fill = PatternFill('solid', fgColor=SUB_BG)

    # ── Sheet 2: Invoice Reconciliation ──────────────────────────────────────
    ws1 = wb.create_sheet('Invoice Reconciliation')
    ws1.sheet_view.showGridLines = False
    cols = ['invoice_ref', 'voucher_no', 'invoice_date', 'buyer_supplier',
            'invoice_amount', 'bank_receipts', 'credit_notes', 'discounts',
            'bad_debts', 'journals', 'other_credits', 'total_credits',
            'outstanding', 'status']
    headers = ['Invoice Ref', 'Voucher No', 'Invoice Date', 'Buyer/Supplier',
               'Invoice Amt', 'Bank Receipts', 'Credit Notes', 'Discounts',
               'Bad Debts', 'Journals', 'Other Credits', 'Total Credits',
               'Outstanding', 'Status']
    rows2 = [{h: r[c] for h, c in zip(headers, cols)} for r in reports['invoice_reconciliation']]
    num_cols = {i+1 for i, h in enumerate(headers)
                if h in ('Invoice Amt','Bank Receipts','Credit Notes','Discounts',
                         'Bad Debts','Journals','Other Credits','Total Credits','Outstanding')}
    _write_sheet(ws1, 'Invoice Reconciliation Report', headers, rows2,
                 number_cols=num_cols, freeze='A3')
    # Colour status column
    status_col = headers.index('Status') + 1
    for ri, row_dict in enumerate(rows2, 3):
        cell = ws1.cell(row=ri, column=status_col)
        if cell.value == 'Fully Settled':
            cell.fill = PatternFill('solid', fgColor=GREEN_BG)
        elif cell.value == 'Open':
            cell.fill = PatternFill('solid', fgColor=ERR_BG)
        elif cell.value == 'Partial':
            cell.fill = PatternFill('solid', fgColor=WARN_BG)

    # ── Sheet 3: Ageing Report ────────────────────────────────────────────────
    ws2 = wb.create_sheet('Ageing Report')
    ws2.sheet_view.showGridLines = False
    a_cols = ['invoice_ref', 'voucher_no', 'invoice_date', 'buyer_supplier',
              'days_outstanding', 'ageing_bucket', 'invoice_amount',
              'total_credits', 'outstanding']
    a_headers = ['Invoice Ref', 'Voucher No', 'Invoice Date', 'Buyer/Supplier',
                 'Days', 'Ageing Bucket', 'Invoice Amt', 'Credits Applied', 'Outstanding']
    rows3 = [{h: r[c] for h, c in zip(a_headers, a_cols)} for r in reports['ageing_report']]
    num_a = {i+1 for i, h in enumerate(a_headers)
             if h in ('Invoice Amt','Credits Applied','Outstanding')}
    _write_sheet(ws2, 'Customer Ageing Report', a_headers, rows3,
                 header_bg='1B4F72', number_cols=num_a, freeze='A3')

    # ── Sheet 4: Unadjusted Credits ───────────────────────────────────────────
    ws3 = wb.create_sheet('Unadjusted Credits')
    ws3.sheet_view.showGridLines = False
    u_cols = ['date', 'voucher_type', 'voucher_no', 'voucher_ref_no',
              'narration', 'amount', 'category', 'reason_not_matched']
    u_headers = ['Date', 'Voucher Type', 'Voucher No', 'Ref No',
                 'Narration', 'Amount', 'Category', 'Reason Not Matched']
    rows4 = [{h: r[c] for h, c in zip(u_headers, u_cols)} for r in reports['unadjusted_credits']]
    _write_sheet(ws3, 'Unadjusted Credits Report', u_headers, rows4,
                 header_bg='8B2635', number_cols={6}, freeze='A3')

    # ── Sheet 5: Data Quality ─────────────────────────────────────────────────
    ws4 = wb.create_sheet('Data Quality')
    ws4.sheet_view.showGridLines = False
    q_cols = ['row', 'date', 'voucher_type', 'voucher_ref_no',
              'narration', 'amount', 'category', 'issues']
    q_headers = ['Row#', 'Date', 'Voucher Type', 'Voucher Ref',
                 'Narration', 'Amount', 'Category', 'Issues']
    rows5 = [{h: r[c] for h, c in zip(q_headers, q_cols)} for r in reports['quality_issues']]
    _write_sheet(ws4, 'Data Quality Exceptions', q_headers, rows5,
                 header_bg='6D4C41', number_cols={6}, total_row=False)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()
