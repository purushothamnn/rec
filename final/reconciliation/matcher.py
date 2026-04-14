"""
matcher.py — Matches credit transactions against invoices using 3-priority logic.
"""
import re


def _extract_inv_refs(text: str) -> list:
    """Extract all possible invoice reference strings from narration text."""
    patterns = [
        r'(?:inv(?:oice)?\s*(?:no\.?|#)?\s*:?\s*)([A-Z0-9/\-]{4,30})',
        r'(?:bill\s*(?:no\.?|#)?\s*:?\s*)([A-Z0-9/\-]{4,30})',
        r'(?:against\s+(?:inv|invoice|bill)?\s*:?\s*)([A-Z0-9/\-]{4,30})',
        r'\b([A-Z]{2,6}/\d{4}/\d{2,6})\b',   # e.g. USC/2425/0008
        r'\b([A-Z]{2,6}/\d{4,6}/\d{2,6})\b',
    ]
    found = set()
    text_upper = text.upper()
    for pat in patterns:
        for m in re.finditer(pat, text_upper, re.IGNORECASE):
            ref = m.group(1).strip().upper()
            if len(ref) >= 4:
                found.add(ref)
    return list(found)


def match_credits(transactions: list) -> dict:
    """
    Match credits to invoices.

    Returns:
        invoice_adjustments: dict[invoice_key → {
            'invoice': row,
            'credits': [matched credit rows],
            'total_credits': float,
            'outstanding': float,
        }]
        unmatched_credits: list[row]
    """
    invoices = {tx['voucher_ref_no'] or f'__inv_{tx["_row_idx"]}': tx
                for tx in transactions if tx['is_debit']}
    credits = [tx for tx in transactions if not tx['is_debit'] and tx['category'] != 'Invoice']

    # Build lookup indexes
    # 1. voucher_ref_no index
    inv_by_ref = {k.upper(): k for k in invoices if k and not k.startswith('__inv_')}
    # 2. narration-extracted refs
    inv_narration_index = {}
    for inv_key, inv in invoices.items():
        refs = _extract_inv_refs(inv.get('narration', '') + ' ' + inv.get('voucher_ref_no', ''))
        for r in refs:
            inv_narration_index.setdefault(r, []).append(inv_key)

    invoice_adjustments = {k: {'invoice': v, 'credits': [], 'total_credits': 0.0} for k, v in invoices.items()}
    unmatched_credits = []

    for credit in credits:
        matched_keys = set()

        # Priority 1: credit's voucher_ref_no matches an invoice key exactly
        cref = (credit.get('voucher_ref_no') or '').upper()
        if cref and cref in inv_by_ref:
            matched_keys.add(inv_by_ref[cref])

        # Priority 2: extract refs from credit narration and voucher_ref_no
        credit_refs = _extract_inv_refs(
            (credit.get('narration') or '') + ' ' + (credit.get('voucher_ref_no') or '')
        )
        for cr in credit_refs:
            if cr in inv_by_ref:
                matched_keys.add(inv_by_ref[cr])
            if cr in inv_narration_index:
                for inv_k in inv_narration_index[cr]:
                    matched_keys.add(inv_k)

        # Priority 3: fuzzy match on voucher_no substring inside narration
        narration = (credit.get('narration') or '').upper()
        for inv_key, inv in invoices.items():
            inv_vno = (inv.get('voucher_no') or '').upper()
            if inv_vno and len(inv_vno) >= 4 and inv_vno in narration:
                matched_keys.add(inv_key)

        if len(matched_keys) == 1:
            matched_key = matched_keys.pop()
            invoice_adjustments[matched_key]['credits'].append(credit)
            invoice_adjustments[matched_key]['total_credits'] += credit['amount']
        elif len(matched_keys) > 1:
            credit['match_failure_reason'] = 'Multiple possible invoices matching references'
            unmatched_credits.append(credit)
        else:
            credit['match_failure_reason'] = _match_failure_reason(credit)
            unmatched_credits.append(credit)

    # Calculate outstanding
    for adj in invoice_adjustments.values():
        inv_amount = adj['invoice']['amount']
        adj['outstanding'] = max(0.0, inv_amount - adj['total_credits'])

    return invoice_adjustments, unmatched_credits


def _match_failure_reason(credit: dict) -> str:
    narration = credit.get('narration', '')
    ref_list = _extract_inv_refs((credit.get('narration') or '') + ' ' + (credit.get('voucher_ref_no') or ''))
    
    if not narration and not credit.get('voucher_ref_no'):
        return 'No invoice number available'
        
    if credit.get('voucher_ref_no') or len(ref_list) > 0:
        return 'Incorrect reference'
        
    return 'Narration unclear'
