"""
reports.py — Assembles all 4 report datasets from processed data.
"""
from datetime import date


def build_reports(invoice_adjustments: dict,
                  unmatched_credits: list,
                  ageing_rows: list,
                  bucket_summary: dict,
                  quality_issues: list,
                  meta: dict) -> dict:
    """
    Returns a unified dict with all 4 report datasets.
    """
    # ── Report 1: Invoice Reconciliation ──────────────────────────────────────
    recon_rows = []
    total_invoice_amt = 0.0
    total_credits_applied = 0.0
    total_outstanding = 0.0

    for inv_key, adj in invoice_adjustments.items():
        inv = adj['invoice']
        inv_amount = inv['amount']
        total_credits = adj['total_credits']
        outstanding = adj['outstanding']

        total_invoice_amt += inv_amount
        total_credits_applied += total_credits
        total_outstanding += outstanding

        credit_breakdown = {}
        for c in adj['credits']:
            cat = c['category']
            credit_breakdown[cat] = credit_breakdown.get(cat, 0.0) + c['amount']

        recon_rows.append({
            'invoice_ref': inv.get('voucher_ref_no') or inv_key,
            'voucher_no': inv.get('voucher_no', ''),
            'invoice_date': str(inv.get('date')) if inv.get('date') else '',
            'buyer_supplier': inv.get('buyer_supplier', ''),
            'invoice_amount': round(inv_amount, 2),
            'bank_receipts': round(credit_breakdown.get('Bank Receipt/Payment', 0.0), 2),
            'credit_notes': round(credit_breakdown.get('Credit Note', 0.0), 2),
            'discounts': round(credit_breakdown.get('Discount', 0.0), 2),
            'bad_debts': round(credit_breakdown.get('Bad Debt', 0.0), 2),
            'journals': round(credit_breakdown.get('Journal', 0.0), 2),
            'other_credits': round(credit_breakdown.get('Other', 0.0), 2),
            'total_credits': round(total_credits, 2),
            'outstanding': round(outstanding, 2),
            'status': 'Fully Settled' if outstanding <= 0 else ('Partial' if total_credits > 0 else 'Open'),
        })

    recon_rows.sort(key=lambda r: r['outstanding'], reverse=True)

    # ── Report 2: Ageing ──────────────────────────────────────────────────────
    # ageing_rows already prepared by ageing.py

    # ── Report 3: Unadjusted Credits ─────────────────────────────────────────
    unmatched_rows = []
    total_unmatched = 0.0
    for c in unmatched_credits:
        total_unmatched += c['amount']
        unmatched_rows.append({
            'date': str(c.get('date')) if c.get('date') else '',
            'voucher_type': c.get('voucher_type', ''),
            'voucher_no': c.get('voucher_no', ''),
            'voucher_ref_no': c.get('voucher_ref_no', ''),
            'narration': c.get('narration', '')[:150],
            'amount': round(c['amount'], 2),
            'category': c.get('category', ''),
            'reason_not_matched': c.get('match_failure_reason', ''),
        })

    unmatched_rows.sort(key=lambda r: r['amount'], reverse=True)

    # ── Report 4: Data Quality ────────────────────────────────────────────────
    quality_rows = quality_issues  # already a list of dicts

    # ── KPIs / Summary ────────────────────────────────────────────────────────
    kpis = {
        'review_date': str(date.today()),
        'company_name': meta.get('company_name', ''),
        'ledger_account': meta.get('ledger_account', ''),
        'period': meta.get('period', ''),
        'total_transactions': meta.get('total_transactions', 0),
        'total_invoices': len(invoice_adjustments),
        'total_invoice_amount': round(total_invoice_amt, 2),
        'total_credits_applied': round(total_credits_applied, 2),
        'total_outstanding': round(total_outstanding, 2),
        'total_unmatched_credits': len(unmatched_credits),
        'total_unmatched_amount': round(total_unmatched, 2),
        'total_quality_issues': len(quality_issues),
        'bucket_summary': {k: round(v, 2) for k, v in bucket_summary.items()},
        'fully_settled': sum(1 for r in recon_rows if r['status'] == 'Fully Settled'),
        'partial': sum(1 for r in recon_rows if r['status'] == 'Partial'),
        'open_invoices': sum(1 for r in recon_rows if r['status'] == 'Open'),
    }

    return {
        'kpis': kpis,
        'invoice_reconciliation': recon_rows,
        'ageing_report': ageing_rows,
        'unadjusted_credits': unmatched_rows,
        'quality_issues': quality_rows,
    }
