"""
app.py — Flask server for the Customer Ledger Reconciliation Tool.
"""
import os
import json
import tempfile
from datetime import date
from flask import Flask, request, jsonify, render_template, send_file
import io

from reconciliation.parser import parse_ledger
from reconciliation.normalizer import normalize
from reconciliation.matcher import match_credits
from reconciliation.ageing import prepare_ageing, get_bucket_summary
from reconciliation.reports import build_reports
from reconciliation.exporter import export_to_excel

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024  # 50 MB

# In-memory store for last processed report (single-user tool)
_last_report = {}


def run_pipeline(filepath):
    """Run the full 7-step reconciliation pipeline."""
    # Step 1–2: Parse + normalize
    parsed = parse_ledger(filepath)
    if not parsed.get('header_found'):
        return None, parsed.get('error', 'Header row not found in file.')

    normalized = normalize(parsed)
    transactions = normalized['transactions']
    quality_issues = normalized['quality_issues']

    # Step 3–4: Invoice identification + credit matching
    invoice_adjustments, unmatched_credits = match_credits(transactions)

    # Step 5: Ageing
    review_date = date.today()
    ageing_rows = prepare_ageing(invoice_adjustments, review_date)
    bucket_summary = get_bucket_summary(ageing_rows)

    # Step 6–7: Reports
    meta = {
        'company_name': parsed.get('company_name', ''),
        'period': parsed.get('period', ''),
        'ledger_account': parsed.get('ledger_account', ''),
        'total_transactions': len(transactions),
    }
    reports = build_reports(invoice_adjustments, unmatched_credits,
                            ageing_rows, bucket_summary, quality_issues, meta)
    return reports, None


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload():
    global _last_report
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400

    f = request.files['file']
    if f.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in ('.xlsx', '.xls', '.csv'):
        return jsonify({'error': 'Unsupported file type. Please upload .xlsx, .xls or .csv'}), 400

    # Save to temp file
    suffix = ext
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        f.save(tmp.name)
        tmp_path = tmp.name

    try:
        reports, err = run_pipeline(tmp_path)
        if err:
            return jsonify({'error': err}), 422
        _last_report = reports

        # Return JSON-serialisable version
        return jsonify({
            'success': True,
            'kpis': reports['kpis'],
            'invoice_reconciliation': reports['invoice_reconciliation'][:500],
            'ageing_report': reports['ageing_report'][:500],
            'unadjusted_credits': reports['unadjusted_credits'][:500],
            'quality_issues': reports['quality_issues'][:500],
        })
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Processing error: {str(e)}'}), 500
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass


@app.route('/download')
def download():
    global _last_report
    if not _last_report:
        return 'No report available. Please upload a file first.', 404
    data = export_to_excel(_last_report)
    company = _last_report.get('kpis', {}).get('company_name', 'Ledger').replace(' ', '_')[:30]
    filename = f'Reconciliation_{company}_{date.today()}.xlsx'
    return send_file(
        io.BytesIO(data),
        as_attachment=True,
        download_name=filename,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )


if __name__ == '__main__':
    app.run(debug=True, port=5000)
