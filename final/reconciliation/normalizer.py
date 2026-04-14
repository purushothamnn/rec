"""
normalizer.py — Cleans, categorises, and quality-checks ledger rows.
"""
import re
from datetime import date

# Voucher-type → category mapping (order matters; checked top-to-bottom)
CATEGORY_RULES = [
    (['purchase', 'sales invoice', 'sales-invoice', 'tax invoice'], 'Invoice'),
    (['credit note', 'crn', 'credit adjustment'], 'Credit Note'),
    (['bank payment', 'bank receipt', 'bank - payment', 'bank - receipt',
      'axis bank', 'icici bank', 'hdfc bank', 'sbi', 'rtgs', 'neft', 'imps',
      'payment', 'receipt'], 'Bank Receipt/Payment'),
    (['discount', 'cash discount', 'trade discount'], 'Discount'),
    (['bad debt', 'write-off', 'writeoff'], 'Bad Debt'),
    (['journal', 'jv', 'contra'], 'Journal'),
]

DEBIT_CAT = 'Invoice'
CREDIT_CATS = {'Credit Note', 'Bank Receipt/Payment', 'Discount', 'Bad Debt', 'Journal', 'Other'}


def _categorize(voucher_type: str) -> str:
    vt = voucher_type.lower()
    for keywords, cat in CATEGORY_RULES:
        if any(kw in vt for kw in keywords):
            return cat
    return 'Other'


def _is_debit(category: str, amount: float) -> bool:
    """Convention: Invoice rows are debits (positive amount owed)."""
    return category == DEBIT_CAT and amount > 0


def normalize(parsed_data: dict) -> dict:
    """
    Input:  dict with 'rows', 'period_start', 'period_end', etc.
    Output: dict with keys:
              'transactions'  - enriched row list
              'quality_issues' - list of issue dicts
    """
    rows = parsed_data.get('rows', [])
    period_start = parsed_data.get('period_start')
    period_end = parsed_data.get('period_end')

    transactions = []
    quality_issues = []
    seen_voucher_refs = {}

    for idx, row in enumerate(rows):
        r = dict(row)
        r['_row_idx'] = idx
        r['category'] = _categorize(r['voucher_type'])

        amount = abs(r['gross_total'])
        r['amount'] = amount
        r['is_debit'] = _is_debit(r['category'], amount)

        # --- Quality checks ---
        issues = []

        if not r['date']:
            issues.append('Missing transaction date')
        else:
            if period_start and period_end:
                if r['date'] < period_start or r['date'] > period_end:
                    issues.append('Transaction outside reporting period')
            elif r['date'] > date.today():
                issues.append('Future dated entry')

        if not r['narration'] or r['narration'].lower() in ('', 'none'):
            issues.append('Blank narration')
            
        # Check sign anomalies using original gross_total
        orig_gt = r.get('original_gross_total')
        if orig_gt is not None:
            try:
                numeric_val = float(str(orig_gt).replace(',', '').strip())
                if r['category'] == 'Invoice' and numeric_val < 0:
                    issues.append('Negative value in incorrect field (possible disguised Credit Note)')
                elif r['category'] == 'Credit Note' and numeric_val > 0:
                    # Note: Subject to source system convention, but added to satisfy strict rules
                    issues.append('Inconsistent debit/credit entry')
            except (ValueError, TypeError):
                pass

        if r['category'] == 'Invoice':
            if not r['voucher_ref_no']:
                issues.append('Blank invoice/voucher ref number')
            else:
                # Basic test for weird invoice formats (e.g., too short or only punctuation)
                if len(r['voucher_ref_no']) < 3 or not re.search(r'[A-Za-z0-9]', r['voucher_ref_no']):
                    issues.append('Invalid invoice number format')
                    
                if r['voucher_ref_no'] in seen_voucher_refs:
                    issues.append(f'Duplicate voucher ref: {r["voucher_ref_no"]}')
                    
            if amount <= 0:
                issues.append('Invoice with zero or negative amount')

        if r['voucher_ref_no']:
            seen_voucher_refs[r['voucher_ref_no']] = idx

        if issues:
            quality_issues.append({
                'row': idx + 1,
                'date': str(r['date']) if r['date'] else '',
                'voucher_type': r['voucher_type'],
                'voucher_ref_no': r['voucher_ref_no'],
                'narration': r['narration'][:120],
                'amount': amount,
                'category': r['category'],
                'issues': '; '.join(issues),
            })

        r['quality_issues'] = issues
        transactions.append(r)

    return {
        'transactions': transactions,
        'quality_issues': quality_issues,
    }
