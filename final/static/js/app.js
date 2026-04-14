/* ============================================================
   app.js — ReconPro Frontend Logic
   ============================================================ */

// ── State ───────────────────────────────────────────────────────────────────
let _data = {};                // full response from /upload
let _chartBar = null;          // Chart.js bar chart reference
const PAGE_SIZE = 50;
const _pages = {};             // { tableId: currentPage }
const _sortState = {};         // { tableId: { col, asc } }
const _filtered = {};         // { tableId: [rows] }

// ── Drag & drop ─────────────────────────────────────────────────────────────
const dropZone = document.getElementById('dropZone');
const fileInput = document.getElementById('fileInput');
const uploadBtn = document.getElementById('uploadBtn');

dropZone.addEventListener('dragover', e => { e.preventDefault(); dropZone.classList.add('dragover'); });
dropZone.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
dropZone.addEventListener('drop', e => {
    e.preventDefault();
    dropZone.classList.remove('dragover');
    const file = e.dataTransfer.files[0];
    if (file) setFile(file);
});

fileInput.addEventListener('change', () => {
    if (fileInput.files[0]) setFile(fileInput.files[0]);
});

function setFile(file) {
    const allowed = ['.xlsx', '.xls', '.csv'];
    const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
    if (!allowed.includes(ext)) {
        showError('Please select an .xlsx, .xls, or .csv file.');
        return;
    }
    document.getElementById('dropTitle').textContent = `📎 ${file.name}`;
    uploadBtn.disabled = false;
    uploadBtn.dataset.file = '_ready_';
    window._pendingFile = file;
    hideError();
}

// ── Upload & process ─────────────────────────────────────────────────────────
function startUpload() {
    const file = window._pendingFile;
    if (!file) return;

    const fd = new FormData();
    fd.append('file', file);

    uploadBtn.disabled = true;
    showProgress(0, '📤 Uploading file…');

    const steps = [
        [20, '🔍 Parsing ledger rows…'],
        [40, '🧹 Normalising & categorising…'],
        [60, '🔗 Matching credits to invoices…'],
        [80, '📅 Calculating ageing buckets…'],
        [95, '📊 Assembling reports…'],
    ];
    let si = 0;
    const ticker = setInterval(() => {
        if (si < steps.length) {
            setProgress(steps[si][0], steps[si][1]);
            si++;
        }
    }, 600);

    fetch('/upload', { method: 'POST', body: fd })
        .then(r => r.json())
        .then(json => {
            clearInterval(ticker);
            if (json.error) {
                hideProgress();
                uploadBtn.disabled = false;
                showError(json.error);
                return;
            }
            setProgress(100, '✅ Reports ready!');
            setTimeout(() => {
                hideProgress();
                _data = json;
                renderDashboard(json);
            }, 600);
        })
        .catch(err => {
            clearInterval(ticker);
            hideProgress();
            uploadBtn.disabled = false;
            showError('Upload failed: ' + err.message);
        });
}

// ── Progress helpers ─────────────────────────────────────────────────────────
function showProgress(pct, label) {
    document.getElementById('progressWrap').style.display = 'block';
    document.getElementById('progressBar').style.width = pct + '%';
    document.getElementById('progressLabel').textContent = label;
}
function setProgress(pct, label) { showProgress(pct, label); }
function hideProgress() { document.getElementById('progressWrap').style.display = 'none'; }
function showError(msg) {
    const el = document.getElementById('errorBanner');
    el.textContent = '❌ ' + msg;
    el.style.display = 'block';
}
function hideError() { document.getElementById('errorBanner').style.display = 'none'; }

// ── Reset ─────────────────────────────────────────────────────────────────────
function resetToUpload() {
    document.getElementById('uploadPage').style.display = 'flex';
    document.getElementById('dashboard').style.display = 'none';
    document.getElementById('newUploadBtn').style.display = 'none';
    document.getElementById('dropTitle').textContent = 'Drag & drop your ledger file here';
    fileInput.value = '';
    uploadBtn.disabled = true;
    window._pendingFile = null;
    hideError();
}

// ── Render dashboard ──────────────────────────────────────────────────────────
function fmt(n) {
    if (n === null || n === undefined || n === '') return '—';
    return Number(n).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function renderDashboard(json) {
    const kpis = json.kpis || {};
    document.getElementById('uploadPage').style.display = 'none';
    document.getElementById('dashboard').style.display = 'block';
    document.getElementById('newUploadBtn').style.display = 'inline-flex';

    // Meta
    document.getElementById('dashTitle').textContent =
        (kpis.company_name || 'Ledger') + ' — Reconciliation';
    document.getElementById('dashMeta').textContent =
        `Period: ${kpis.period || '—'}  |  Review Date: ${kpis.review_date || '—'}  |  Transactions: ${kpis.total_transactions || 0}`;

    // KPIs
    document.getElementById('kTotal').textContent = kpis.total_invoices || 0;
    document.getElementById('kAmt').textContent = '₹ ' + fmt(kpis.total_invoice_amount);
    document.getElementById('kOutstanding').textContent = '₹ ' + fmt(kpis.total_outstanding);
    document.getElementById('kCredits').textContent = '₹ ' + fmt(kpis.total_credits_applied);
    document.getElementById('kUnmatched').textContent = kpis.total_unmatched_credits || 0;
    document.getElementById('kUnmatchedAmt').textContent = '₹ ' + fmt(kpis.total_unmatched_amount);
    document.getElementById('kQuality').textContent = kpis.total_quality_issues || 0;

    // Tab counts
    document.getElementById('tcRecon').textContent = json.invoice_reconciliation?.length || 0;
    document.getElementById('tcAgeing').textContent = json.ageing_report?.length || 0;
    document.getElementById('tcUnmatched').textContent = json.unadjusted_credits?.length || 0;
    document.getElementById('tcQuality').textContent = json.quality_issues?.length || 0;

    // Tables
    renderReconTable(json.invoice_reconciliation || []);
    renderAgeingTable(json.ageing_report || []);
    renderUnmatchedTable(json.unadjusted_credits || []);
    renderQualityTable(json.quality_issues || []);

    // Charts
    renderAgeingChart(kpis.bucket_summary || {});

    window.scrollTo({ top: 0, behavior: 'smooth' });
}

// ── Status badge helpers ──────────────────────────────────────────────────────
function statusBadge(s) {
    const map = { 'Fully Settled': 'settled', 'Partial': 'partial', 'Open': 'open' };
    const cls = map[s] || 'other';
    return `<span class="badge badge-${cls}">${s}</span>`;
}

const BUCKET_CLASS = {
    '0-30': 'current', '31-60': '3160', '61-90': '6190',
    '91-180': '91180', '180+': '180plus',
};
function bucketBadge(b) {
    const cls = BUCKET_CLASS[b] || 'other';
    return `<span class="badge badge-${cls}">${b}</span>`;
}

// ── Recon table ───────────────────────────────────────────────────────────────
function renderReconTable(rows) {
    _filtered['reconTable'] = rows;
    _pages['reconTable'] = 1;
    renderPage('reconTable', rows, renderReconRows, 'reconInfo', 'reconPager');
}

function renderReconRows(rows) {
    return rows.map(r => `<tr>
    <td>${r.invoice_ref || '—'}</td>
    <td class="muted">${r.voucher_no || '—'}</td>
    <td class="muted">${r.invoice_date || '—'}</td>
    <td>${r.buyer_supplier || '—'}</td>
    <td class="num">${fmt(r.invoice_amount)}</td>
    <td class="num">${fmt(r.bank_receipts)}</td>
    <td class="num">${fmt(r.credit_notes)}</td>
    <td class="num">${fmt(r.discounts)}</td>
    <td class="num">${fmt(r.total_credits)}</td>
    <td class="num" style="font-weight:600;color:${r.outstanding > 0 ? '#f4a226' : '#2ec4b6'}">${fmt(r.outstanding)}</td>
    <td>${statusBadge(r.status)}</td>
  </tr>`).join('');
}

// ── Ageing table ──────────────────────────────────────────────────────────────
function renderAgeingTable(rows) {
    _filtered['ageingTable'] = rows;
    _pages['ageingTable'] = 1;
    renderPage('ageingTable', rows, renderAgeingRows, 'ageingInfo', 'ageingPager');
}

function renderAgeingRows(rows) {
    return rows.map(r => `<tr>
    <td>${r.invoice_ref || '—'}</td>
    <td class="muted">${r.voucher_no || '—'}</td>
    <td class="muted">${r.invoice_date || '—'}</td>
    <td>${r.buyer_supplier || '—'}</td>
    <td class="num" style="color:${r.days_outstanding > 90 ? '#e63946' : 'inherit'}">${r.days_outstanding ?? '—'}</td>
    <td>${bucketBadge(r.ageing_bucket)}</td>
    <td class="num">${fmt(r.invoice_amount)}</td>
    <td class="num">${fmt(r.total_credits)}</td>
    <td class="num" style="font-weight:700;color:#f4a226">${fmt(r.outstanding)}</td>
  </tr>`).join('');
}

// ── Unadjusted credits table ──────────────────────────────────────────────────
function renderUnmatchedTable(rows) {
    _filtered['unmatchedTable'] = rows;
    _pages['unmatchedTable'] = 1;
    renderPage('unmatchedTable', rows, renderUnmatchedRows, 'unmatchedInfo', 'unmatchedPager');
}

function renderUnmatchedRows(rows) {
    return rows.map(r => `<tr>
    <td class="muted">${r.date || '—'}</td>
    <td>${r.voucher_type || '—'}</td>
    <td class="muted">${r.voucher_no || '—'}</td>
    <td class="muted">${r.voucher_ref_no || '—'}</td>
    <td style="max-width:280px;white-space:normal;font-size:.78rem;">${r.narration || '—'}</td>
    <td class="num" style="font-weight:600;color:#f4a226">${fmt(r.amount)}</td>
    <td><span class="badge badge-other">${r.category || '—'}</span></td>
    <td style="color:#e63946;font-size:.78rem">${r.reason_not_matched || '—'}</td>
  </tr>`).join('');
}

// ── Quality issues table ──────────────────────────────────────────────────────
function renderQualityTable(rows) {
    _filtered['qualityTable'] = rows;
    _pages['qualityTable'] = 1;
    renderPage('qualityTable', rows, renderQualityRows, 'qualityInfo', 'qualityPager');
}

function renderQualityRows(rows) {
    return rows.map(r => `<tr>
    <td class="muted">${r.row || '—'}</td>
    <td class="muted">${r.date || '—'}</td>
    <td>${r.voucher_type || '—'}</td>
    <td class="muted">${r.voucher_ref_no || '—'}</td>
    <td style="max-width:260px;white-space:normal;font-size:.78rem;">${r.narration || '—'}</td>
    <td class="num">${fmt(r.amount)}</td>
    <td><span class="badge badge-other">${r.category || '—'}</span></td>
    <td style="color:#e63946;font-size:.78rem">${r.issues || '—'}</td>
  </tr>`).join('');
}

// ── Generic pagination ────────────────────────────────────────────────────────
function renderPage(tableId, rows, rowRenderer, infoId, pagerId) {
    const page = _pages[tableId] || 1;
    const total = rows.length;
    const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    const start = (page - 1) * PAGE_SIZE;
    const slice = rows.slice(start, start + PAGE_SIZE);

    const tbody = document.getElementById(tableId).querySelector('tbody');
    tbody.innerHTML = slice.length
        ? rowRenderer(slice)
        : `<tr><td colspan="20"><div class="empty-state"><div class="empty-icon">🎉</div><p>No records</p></div></td></tr>`;

    document.getElementById(infoId).textContent =
        total > 0
            ? `Showing ${start + 1}–${Math.min(start + PAGE_SIZE, total)} of ${total} records`
            : '0 records';

    // Pager buttons
    const pager = document.getElementById(pagerId);
    pager.innerHTML = '';
    const maxBtns = 7;
    let lo = Math.max(1, page - 3), hi = Math.min(totalPages, lo + maxBtns - 1);
    lo = Math.max(1, hi - maxBtns + 1);
    for (let p = lo; p <= hi; p++) {
        const btn = document.createElement('button');
        btn.className = 'page-btn' + (p === page ? ' active' : '');
        btn.textContent = p;
        btn.addEventListener('click', () => {
            _pages[tableId] = p;
            renderPage(tableId, _filtered[tableId], rowRenderer, infoId, pagerId);
        });
        pager.appendChild(btn);
    }
}

// ── Filter / search ────────────────────────────────────────────────────────────
const _rendererMap = {
    reconTable: { fn: renderReconRows, info: 'reconInfo', pager: 'reconPager' },
    ageingTable: { fn: renderAgeingRows, info: 'ageingInfo', pager: 'ageingPager' },
    unmatchedTable: { fn: renderUnmatchedRows, info: 'unmatchedInfo', pager: 'unmatchedPager' },
    qualityTable: { fn: renderQualityRows, info: 'qualityInfo', pager: 'qualityPager' },
};

const _rawData = {};  // tableId → original full rows

function filterTable(tableId, query) {
    if (!_rawData[tableId]) {
        // save original on first filter
        const src = {
            reconTable: _data.invoice_reconciliation,
            ageingTable: _data.ageing_report,
            unmatchedTable: _data.unadjusted_credits,
            qualityTable: _data.quality_issues,
        };
        _rawData[tableId] = src[tableId] || [];
    }
    const q = query.trim().toLowerCase();
    const filtered = q
        ? _rawData[tableId].filter(r => JSON.stringify(r).toLowerCase().includes(q))
        : _rawData[tableId];
    _filtered[tableId] = filtered;
    _pages[tableId] = 1;
    const m = _rendererMap[tableId];
    renderPage(tableId, filtered, m.fn, m.info, m.pager);
}

// ── Sort ─────────────────────────────────────────────────────────────────────
function sortTable(tableId, colIdx) {
    const rows = _filtered[tableId] || [];
    const key = Object.keys(rows[0] || {})[colIdx];
    if (!key) return;
    const st = _sortState[tableId] || { col: null, asc: true };
    const asc = (st.col === key) ? !st.asc : true;
    _sortState[tableId] = { col: key, asc };
    rows.sort((a, b) => {
        const av = a[key], bv = b[key];
        if (av === null || av === undefined) return 1;
        if (bv === null || bv === undefined) return -1;
        return (typeof av === 'number' && typeof bv === 'number')
            ? (asc ? av - bv : bv - av)
            : (asc
                ? String(av).localeCompare(String(bv))
                : String(bv).localeCompare(String(av)));
    });
    _filtered[tableId] = rows;
    _pages[tableId] = 1;
    const m = _rendererMap[tableId];
    renderPage(tableId, rows, m.fn, m.info, m.pager);
}

// ── Tab switching ─────────────────────────────────────────────────────────────
function switchTab(tabId, btn) {
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.getElementById(tabId).classList.add('active');
    btn.classList.add('active');
}

// ── Ageing Chart ──────────────────────────────────────────────────────────────
function renderAgeingChart(buckets) {
    const labels = Object.keys(buckets);
    const values = Object.values(buckets);

    // Bar chart
    const ctx = document.getElementById('ageingBarChart').getContext('2d');
    if (_chartBar) _chartBar.destroy();
    _chartBar = new Chart(ctx, {
        type: 'bar',
        data: {
            labels,
            datasets: [{
                label: 'Outstanding (₹)',
                data: values,
                backgroundColor: [
                    'rgba(46,196,182,.75)',
                    'rgba(106,153,85,.75)',
                    'rgba(244,162,38,.75)',
                    'rgba(204,120,50,.75)',
                    'rgba(230,57,70,.75)',
                ],
                borderRadius: 6,
                borderSkipped: false,
            }]
        },
        options: {
            responsive: true, maintainAspectRatio: true,
            plugins: {
                legend: { display: false },
                tooltip: {
                    callbacks: {
                        label: ctx => '₹ ' + ctx.raw.toLocaleString('en-IN', { maximumFractionDigits: 2 })
                    }
                }
            },
            scales: {
                x: { grid: { color: 'rgba(255,255,255,.06)' }, ticks: { color: '#90a4b7' } },
                y: {
                    grid: { color: 'rgba(255,255,255,.06)' },
                    ticks: {
                        color: '#90a4b7',
                        callback: v => '₹' + (v >= 1e6 ? (v / 1e6).toFixed(1) + 'M' : (v >= 1e3 ? (v / 1e3).toFixed(0) + 'K' : v))
                    }
                }
            }
        }
    });

    // Bucket bars (mini)
    const maxVal = Math.max(...values, 1);
    const BUCKET_COLORS = { '0-30': '#2ec4b6', '31-60': '#6a9955', '61-90': '#f4a226', '91-180': '#cc7832', '180+': '#e63946' };
    const container = document.getElementById('bucketBars');
    container.innerHTML = '';
    labels.forEach((lbl, i) => {
        const pct = (values[i] / maxVal * 100).toFixed(1);
        const color = BUCKET_COLORS[lbl] || '#90a4b7';
        container.innerHTML += `
      <div class="bucket-row">
        <span class="bucket-label">${lbl}</span>
        <div class="bucket-bar-wrap">
          <div class="bucket-bar-fill" style="width:${pct}%;background:${color}"></div>
        </div>
        <span class="bucket-amt" style="color:${color}">₹${values[i] >= 1e6 ? (values[i] / 1e6).toFixed(2) + 'M' : (values[i] / 1e3).toFixed(1) + 'K'}</span>
      </div>`;
    });
}

// ── Toast helper ──────────────────────────────────────────────────────────────
function showToast(msg, type = 'success') {
    const t = document.getElementById('toast');
    t.textContent = msg;
    t.className = `toast ${type}`;
    t.style.display = 'block';
    setTimeout(() => { t.style.display = 'none'; }, 3500);
}
