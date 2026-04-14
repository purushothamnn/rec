"""
ageing.py — Calculates outstanding amounts and assigns ageing buckets.
"""
from datetime import date


AGEING_BUCKETS = [
    ('0-30',   0,   30),
    ('31-60',  31,  60),
    ('61-90',  61,  90),
    ('91-180', 91,  180),
    ('180+',   181, 999999),
]


def _get_bucket(invoice_date, review_date: date) -> str:
    if invoice_date is None:
        return 'Unknown'
    days = (review_date - invoice_date).days
    if days < 0:
        return 'Future Dated'
    for label, lo, hi in AGEING_BUCKETS:
        if lo <= days <= hi:
            return label
    return '180+'


def prepare_ageing(invoice_adjustments: dict, review_date: date = None) -> list:
    """
    Build the ageing report rows.
    Returns list of dicts, one per invoice.
    """
    if review_date is None:
        review_date = date.today()

    ageing_rows = []
    for inv_key, adj in invoice_adjustments.items():
        inv = adj['invoice']
        outstanding = adj['outstanding']
        if outstanding <= 0:
            continue  # fully settled

        inv_date = inv.get('date')
        bucket = _get_bucket(inv_date, review_date)
        days_outstanding = (review_date - inv_date).days if inv_date else None

        ageing_rows.append({
            'invoice_ref': inv.get('voucher_ref_no') or inv_key,
            'voucher_no': inv.get('voucher_no', ''),
            'invoice_date': str(inv_date) if inv_date else '',
            'days_outstanding': days_outstanding,
            'ageing_bucket': bucket,
            'invoice_amount': inv['amount'],
            'total_credits': adj['total_credits'],
            'outstanding': outstanding,
            'narration': inv.get('narration', '')[:120],
            'buyer_supplier': inv.get('buyer_supplier', ''),
        })

    # Sort by days_outstanding descending (oldest first)
    ageing_rows.sort(key=lambda r: r['days_outstanding'] or 0, reverse=True)
    return ageing_rows


def get_bucket_summary(ageing_rows: list) -> dict:
    """Aggregate totals per ageing bucket."""
    summary = {label: 0.0 for label, _, _ in AGEING_BUCKETS}
    summary['Unknown'] = 0.0
    summary['Future Dated'] = 0.0
    for r in ageing_rows:
        bucket = r['ageing_bucket']
        summary[bucket] = summary.get(bucket, 0.0) + r['outstanding']
    return summary
