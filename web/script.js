'use strict';

// DATA LAYER — single integration point
const API = {
  baseUrl: 'https://expense-auditor-api.onrender.com',
  async fetchAudit() {
    if (!this.baseUrl) return structuredClone(DEMO_DATA);
    const r = await fetch(`${this.baseUrl}/api/audit`);
    if (!r.ok) throw new Error('Audit fetch failed: ' + r.status);
    return r.json();
  }
};

const DEMO_DATA = {
  demo: true,
  summary: { total_expenses: 0, total_transactions: 0, suspicious_transactions: 0,
    duplicate_transactions: 0, high_risk_expenses: 0, potential_exposure: 0,
    deltas: {} },
  detectors: [], risk_distribution: { Low: 0, Medium: 0, High: 0, Critical: 0 },
  monthly: [], departments: [], employees: [], categories: [], budget: [],
  duplicates: [], transactions: []
};

const state = {
  data: null, charts: {}, dateRange: 'all',
  highRiskSort: { key: 'risk_score', dir: 'desc' }, highRiskPage: 1, highRiskPageSize: 10,
  auditSearch: '', auditDepartment: 'all', auditRisk: 'all',
  auditSort: { key: 'risk_score', dir: 'desc' }, auditPage: 1, auditPageSize: 25,
  expandedDuplicateIds: new Set()
};

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: 2 });
const inrWhole = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });
const intFmt = new Intl.NumberFormat('en-IN');
const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];

const fmtINR = v => inr.format(Number(v) || 0);
const fmtINRWhole = v => inrWhole.format(Number(v) || 0);
const fmtInt = v => intFmt.format(Number(v) || 0);
const fmtDate = s => { if (!s) return '—'; const p = String(s).split('-'); if (p.length !== 3) return s; const m = parseInt(p[1],10)-1; if (m<0||m>11) return s; return `${p[2].padStart(2,'0')} ${MONTHS[m]} ${p[0]}`; };
const fmtMonth = ym => { const p = String(ym).split('-'); if (p.length !== 2) return ym; const m = parseInt(p[1],10)-1; return m>=0&&m<12 ? `${MONTHS[m]} ${p[0].slice(2)}` : ym; };
const esc = s => String(s ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');
const riskClass = l => { const n = String(l||'').toLowerCase(); return n==='critical'?'risk-critical':n==='high'?'risk-high':n==='medium'?'risk-medium':'risk-low'; };

function latestDate(txns) {
  let latest = null;
  for (const t of txns || []) { if (!t.expense_date) continue; const d = new Date(t.expense_date+'T00:00:00'); if (!isNaN(d) && (!latest || d > latest)) latest = d; }
  return latest;
}
function filterByDate(txns, range) {
  if (!range || range === 'all' || !txns) return (txns||[]).slice();
  const anchor = latestDate(txns); if (!anchor) return txns.slice();
  const days = ({'30d':30,'90d':90,'12m':365})[range]; if (!days) return txns.slice();
  const cutoff = new Date(anchor.getTime() - days*86400000);
  return txns.filter(t => t.expense_date && new Date(t.expense_date+'T00:00:00') >= cutoff);
}
function sortRows(rows, s) {
  const f = s.dir === 'asc' ? 1 : -1;
  return rows.slice().sort((a,b) => {
    const va = a[s.key], vb = b[s.key];
    if (typeof va === 'number' && typeof vb === 'number') return (va-vb)*f;
    return String(va ?? '').localeCompare(String(vb ?? ''), undefined, { numeric: true })*f;
  });
}
function destroyChart(k) { if (state.charts[k]) { state.charts[k].destroy(); delete state.charts[k]; } }

window.replaceData = function(newData) {
  if (!newData || typeof newData !== 'object') return;
  state.data = newData; state.highRiskPage = 1;
  populateDeptDropdown(); renderAll();
};

function populateDeptDropdown() {
  const sel = document.getElementById('auditDeptFilter'); if (!sel || !state.data) return;
  const s = new Set();
  (state.data.departments||[]).forEach(d => s.add(d.department));
  (state.data.transactions||[]).forEach(t => t.department && s.add(t.department));
  sel.innerHTML = '<option value="all">All Departments</option>' + Array.from(s).sort().map(d => `<option>${esc(d)}</option>`).join('');
  sel.value = s.has(state.auditDepartment) ? state.auditDepartment : 'all';
}

function renderDemoBanner() {
  const b = document.getElementById('demoBanner'); if (b) b.hidden = !(state.data && state.data.demo === true);
}
function renderKPIs() {
  const c = document.getElementById('kpiGrid'); if (!c || !state.data) return;
  const s = state.data.summary || {}; const d = s.deltas || {};
  const m = (state.data.monthly||[]).map(x => Number(x.expenses)||0); const base = m.length ? m : [0,0,0,0,0,0];
  const cards = [
    { id:'sparkTotal', label:'Total Expenses', value:fmtINR(s.total_expenses), delta:d.total_expenses, invert:false, color:'#14B8A6', series:base },
    { id:'sparkTx', label:'Total Transactions', value:fmtInt(s.total_transactions), delta:d.total_transactions, invert:false, color:'#0F172A', series:base.map(v => v||1) },
    { id:'sparkSusp', label:'Suspicious Transactions', value:fmtInt(s.suspicious_transactions), delta:d.suspicious_transactions, invert:true, color:'#F59E0B', series:base.map((_,i) => Math.max(1, (s.suspicious_transactions||10)*(0.85+(i%4)*0.08))) },
    { id:'sparkDup', label:'Duplicate Transactions', value:fmtInt(s.duplicate_transactions), delta:d.duplicate_transactions, invert:true, color:'#22D3EE', series:base.map((_,i) => Math.max(1,(s.duplicate_transactions||4)*(0.75+(i%3)*0.15))) },
    { id:'sparkHigh', label:'High-Risk Expenses', value:fmtInt(s.high_risk_expenses), delta:d.high_risk_expenses, invert:true, color:'#F97316', series:base.map((_,i) => Math.max(1,(s.high_risk_expenses||5)*(0.8+(i%4)*0.1))) },
    { id:'sparkExp', label:'Potential Exposure', value:fmtINR(s.potential_exposure), delta:d.potential_exposure, invert:true, color:'#DC2626', series:base.map(v => v*0.1) }
  ];
  c.innerHTML = cards.map(k => {
    const has = typeof k.delta === 'number' && !isNaN(k.delta);
    const txt = has ? `${k.delta>0?'+':''}${k.delta.toFixed(1)}%` : '—';
    let cls = 'neutral';
    if (has) cls = k.invert ? (k.delta<=0?'down-good':'up-warn') : (k.delta>=0?'up-good':'up-warn');
    return `<article class="kpi-card"><div class="kpi-top"><span class="kpi-label">${esc(k.label)}</span><span class="kpi-delta ${cls}">${txt}</span></div><div class="kpi-value">${esc(k.value)}</div><div class="kpi-sparkline-wrap"><canvas id="${k.id}"></canvas></div></article>`;
  }).join('');
  if (typeof Chart === 'undefined') return;
  cards.forEach(k => {
    destroyChart(k.id); const cv = document.getElementById(k.id); if (!cv) return;
    state.charts[k.id] = new Chart(cv.getContext('2d'), {
      type:'line', data:{ labels:k.series.map((_,i)=>String(i+1)), datasets:[{ data:k.series, borderColor:k.color, borderWidth:2, pointRadius:0, tension:0.35, fill:false }] },
      options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false},tooltip:{enabled:false}}, scales:{x:{display:false},y:{display:false}}, animation:false }
    });
  });
}
function renderMonthly() {
  if (typeof Chart === 'undefined' || !state.data) return;
  const m = state.data.monthly || []; const labels = m.map(x => fmtMonth(x.month));
  const exp = m.map(x => Number(x.expenses)||0); const chg = m.map(x => Number(x.change_pct)||0);
  destroyChart('monthlyExpensesChart'); const c1 = document.getElementById('monthlyExpensesChart');
  if (c1) state.charts.monthlyExpensesChart = new Chart(c1.getContext('2d'), {
    type:'line', data:{ labels, datasets:[{ label:'Total Expenses', data:exp, borderColor:'#14B8A6', backgroundColor:'rgba(20,184,166,.12)', borderWidth:2.5, pointRadius:3, pointBackgroundColor:'#0F172A', fill:true, tension:.3 }] },
    options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>fmtINR(c.parsed.y)}}}, scales:{x:{grid:{display:false},ticks:{color:'#64748B'}},y:{grid:{color:'#E2E8F0'},ticks:{color:'#64748B',callback:v=>fmtINRWhole(v)}}} }
  });
  destroyChart('momChangeChart'); const c2 = document.getElementById('momChangeChart');
  if (c2) state.charts.momChangeChart = new Chart(c2.getContext('2d'), {
    type:'bar', data:{ labels, datasets:[{ label:'MoM %', data:chg, backgroundColor:chg.map(v=>v>=0?'#14B8A6':'#F97316'), borderRadius:5 }] },
    options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>`${c.parsed.y>0?'+':''}${c.parsed.y.toFixed(1)}%`}}}, scales:{x:{grid:{display:false},ticks:{color:'#64748B'}},y:{grid:{color:'#E2E8F0'},ticks:{color:'#64748B',callback:v=>`${v}%`}}} }
  });
}
function renderDetectors() {
  if (!state.data) return;
  const d = state.data.detectors || []; const m = document.getElementById('detectorMetrics');
  if (m) m.innerHTML = d.map(x => `<div class="detector-chip"><span class="detector-name">${esc(x.name)}</span><span class="detector-stats">${fmtInt(x.flagged)} (${Number(x.pct||0).toFixed(2)}%)</span></div>`).join('');
  if (typeof Chart === 'undefined') return;
  destroyChart('detectorChart'); const cv = document.getElementById('detectorChart'); if (!cv) return;
  state.charts.detectorChart = new Chart(cv.getContext('2d'), {
    type:'bar', data:{ labels:d.map(x=>x.name), datasets:[{ data:d.map(x=>Number(x.flagged)||0), backgroundColor:['#0F172A','#14B8A6','#22D3EE','#334155'], borderRadius:6, barThickness:22 }] },
    options:{ indexAxis:'y', responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>`${fmtInt(c.parsed.x)} flagged`}}}, scales:{x:{grid:{color:'#E2E8F0'},ticks:{color:'#64748B',precision:0}},y:{grid:{display:false},ticks:{color:'#0F172A',font:{weight:'600'}}}} }
  });
}
function renderRisk() {
  if (!state.data) return;
  const r = state.data.risk_distribution || {}; const tiers = [
    { key:'Low', color:'#22C55E', count:Number(r.Low)||0 },
    { key:'Medium', color:'#F59E0B', count:Number(r.Medium)||0 },
    { key:'High', color:'#F97316', count:Number(r.High)||0 },
    { key:'Critical', color:'#DC2626', count:Number(r.Critical)||0 }
  ];
  const total = tiers.reduce((a,t)=>a+t.count,0)||1;
  const leg = document.getElementById('riskLegend');
  if (leg) leg.innerHTML = tiers.map(t => `<div class="risk-legend-row"><span class="risk-legend-left"><span class="risk-dot" style="background:${t.color}"></span><span>${t.key}</span></span><span class="risk-legend-count">${fmtInt(t.count)} (${(t.count/total*100).toFixed(1)}%)</span></div>`).join('');
  const strip = document.getElementById('highRiskTierSummary');
  if (strip) strip.innerHTML = tiers.map(t => `<span class="tier-chip tier-chip-${t.key.toLowerCase()}"><span class="risk-dot" style="background:${t.color}"></span>${t.key}: <strong>${fmtInt(t.count)}</strong> (${(t.count/total*100).toFixed(1)}%)</span>`).join('');
  if (typeof Chart === 'undefined') return;
  destroyChart('riskDoughnutChart'); const cv = document.getElementById('riskDoughnutChart'); if (!cv) return;
  state.charts.riskDoughnutChart = new Chart(cv.getContext('2d'), {
    type:'doughnut', data:{ labels:tiers.map(t=>t.key), datasets:[{ data:tiers.map(t=>t.count), backgroundColor:tiers.map(t=>t.color), borderWidth:2, borderColor:'#FFFFFF' }] },
    options:{ responsive:true, maintainAspectRatio:false, cutout:'66%', plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>`${c.label}: ${fmtInt(c.parsed)}`}}} }
  });
}
function updateSortHeaders(id, s) {
  document.querySelectorAll(`#${id} th.sortable`).forEach(th => {
    th.classList.remove('sorted-asc','sorted-desc');
    if (th.dataset.sort === s.key) th.classList.add(s.dir === 'asc' ? 'sorted-asc' : 'sorted-desc');
  });
}
function renderHighRisk() {
  if (!state.data) return;
  const tb = document.getElementById('highRiskTbody'), emp = document.getElementById('highRiskEmpty'),
        pill = document.getElementById('highRiskCountPill'), pi = document.getElementById('highRiskPageInfo'),
        prev = document.getElementById('highRiskPrev'), next = document.getElementById('highRiskNext');
  if (!tb) return;
  const rows = filterByDate(state.data.transactions||[], state.dateRange).filter(t => t.risk_level === 'High' || t.risk_level === 'Critical');
  const sorted = sortRows(rows, state.highRiskSort);
  const total = sorted.length; const pages = Math.max(1, Math.ceil(total/state.highRiskPageSize));
  state.highRiskPage = Math.min(Math.max(1, state.highRiskPage), pages);
  const start = (state.highRiskPage-1)*state.highRiskPageSize; const page = sorted.slice(start, start+state.highRiskPageSize);
  pill.textContent = `${fmtInt(total)}`;
  updateSortHeaders('highRiskTable', state.highRiskSort);
  if (page.length === 0) { tb.innerHTML = ''; emp.hidden = false; }
  else {
    emp.hidden = true;
    tb.innerHTML = page.map(t => `<tr><td class="mono-id">${esc(t.expense_id)}</td><td>${esc(t.employee_id)}</td><td>${esc(t.department)}</td><td>${esc(t.category)}</td><td class="num">${fmtINR(t.amount)}</td><td class="num">${(Number(t.risk_score)||0).toFixed(1)}</td><td><span class="risk-pill ${riskClass(t.risk_level)}">${esc(t.risk_level)}</span></td><td>${esc(t.detected_by)}</td><td><button class="btn btn-secondary btn-sm view-tx" data-id="${esc(t.expense_id)}">View</button></td></tr>`).join('');
  }
  pi.textContent = total ? `Showing ${fmtInt(start+1)}–${fmtInt(Math.min(start+state.highRiskPageSize,total))} of ${fmtInt(total)} (Page ${state.highRiskPage} of ${pages})` : 'No high-risk rows';
  prev.disabled = state.highRiskPage <= 1; next.disabled = state.highRiskPage >= pages;
}
function renderDuplicates() {
  if (!state.data) return;
  const c = document.getElementById('duplicatesList'), pill = document.getElementById('duplicateGroupCount');
  if (!c) return;
  const g = state.data.duplicates || []; pill.textContent = fmtInt(g.length);
  if (g.length === 0) { c.innerHTML = '<div class="card empty-state"><p>No duplicates detected.</p></div>'; return; }
  c.innerHTML = g.map(grp => {
    const open = state.expandedDuplicateIds.has(grp.group_id); const mem = grp.members || [];
    return `<article class="dup-card"><button class="dup-header" data-dup="${esc(grp.group_id)}"><div class="dup-header-left"><span class="dup-group-id">${esc(grp.group_id)}</span><span class="count-pill">${fmtInt(grp.size)}</span><span class="dup-meta">${esc(mem[0]?.vendor||'')}</span></div><div class="dup-header-right"><span class="dup-total">${fmtINR(grp.total_amount)}</span></div></button><div class="dup-members" ${open?'':'hidden'}><div class="table-wrap"><table class="data-table"><thead><tr><th>Expense ID</th><th>Employee</th><th>Vendor</th><th>Date</th><th class="num">Amount</th></tr></thead><tbody>${mem.map(m=>`<tr><td class="mono-id">${esc(m.expense_id)}</td><td>${esc(m.employee_id)}</td><td>${esc(m.vendor)}</td><td>${fmtDate(m.expense_date)}</td><td class="num">${fmtINR(m.amount)}</td></tr>`).join('')}</tbody></table></div></div></article>`;
  }).join('');
}
function renderDepartments() {
  if (!state.data) return;
  const d = state.data.departments || []; const tb = document.getElementById('departmentTbody');
  if (tb) tb.innerHTML = d.map(x => `<tr><td class="mono-id">${esc(x.department)}</td><td class="num">${fmtInt(x.transactions)}</td><td class="num">${fmtINR(x.total_spend)}</td><td class="num">${fmtINR(x.avg_expense)}</td><td class="num">${fmtInt(x.flagged)}</td></tr>`).join('');
  if (typeof Chart === 'undefined') return;
  destroyChart('departmentChart'); const cv = document.getElementById('departmentChart'); if (!cv) return;
  state.charts.departmentChart = new Chart(cv.getContext('2d'), {
    type:'bar', data:{ labels:d.map(x=>x.department), datasets:[{ data:d.map(x=>Number(x.total_spend)||0), backgroundColor:'#0F172A', borderRadius:6, barThickness:20 }] },
    options:{ indexAxis:'y', responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>fmtINR(c.parsed.x)}}}, scales:{x:{grid:{color:'#E2E8F0'},ticks:{color:'#64748B',callback:v=>fmtINRWhole(v)}},y:{grid:{display:false},ticks:{color:'#0F172A',font:{weight:'600'}}}} }
  });
}
function renderEmployees() {
  if (!state.data) return;
  const tb = document.getElementById('employeeTbody'); if (!tb) return;
  tb.innerHTML = (state.data.employees||[]).slice(0,20).map(e => `<tr><td class="mono-id">${esc(e.employee_id)}</td><td class="num">${fmtInt(e.transactions)}</td><td class="num">${fmtINR(e.total_spend)}</td><td class="num">${fmtINR(e.avg_expense)}</td><td class="num">${(Number(e.max_risk)||0).toFixed(1)}</td></tr>`).join('');
}
function renderCategories() {
  if (!state.data) return;
  const c = state.data.categories || []; const tb = document.getElementById('categoryTbody');
  if (tb) tb.innerHTML = c.map(x => `<tr><td class="mono-id">${esc(x.category)}</td><td class="num">${fmtInt(x.transactions)}</td><td class="num">${fmtINR(x.total_spend)}</td><td class="num">${fmtInt(x.flagged)}</td></tr>`).join('');
  if (typeof Chart === 'undefined') return;
  destroyChart('categoryChart'); const cv = document.getElementById('categoryChart'); if (!cv) return;
  state.charts.categoryChart = new Chart(cv.getContext('2d'), {
    type:'bar', data:{ labels:c.map(x=>x.category), datasets:[{ data:c.map(x=>Number(x.total_spend)||0), backgroundColor:'#14B8A6', borderRadius:6 }] },
    options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false},tooltip:{callbacks:{label:ctx=>fmtINR(ctx.parsed.y)}}}, scales:{x:{grid:{display:false},ticks:{color:'#64748B',font:{size:11}}},y:{grid:{color:'#E2E8F0'},ticks:{color:'#64748B',callback:v=>fmtINRWhole(v)}}} }
  });
}
function renderBudget() {
  if (!state.data) return;
  const rows = state.data.budget || []; const tb = document.getElementById('budgetTbody');
  if (tb) tb.innerHTML = rows.map(b => {
    const over = String(b.status||'').toLowerCase().includes('over');
    const period = b.month && b.year ? `${MONTHS[(Number(b.month)||1)-1]} ${b.year}` : '—';
    return `<tr><td class="mono-id">${esc(b.department)}</td><td>${esc(period)}</td><td class="num">${fmtINR(b.budget)}</td><td class="num">${fmtINR(b.actual)}</td><td class="num">${Number(b.variance)>0?'+':''}${fmtINR(b.variance)}</td><td><span class="status-pill ${over?'status-over':'status-under'}">${esc(b.status)}</span></td></tr>`;
  }).join('');
  if (typeof Chart === 'undefined') return;
  const map = new Map();
  rows.forEach(r => { const e = map.get(r.department) || { b:0, a:0 }; e.b += Number(r.budget)||0; e.a += Number(r.actual)||0; map.set(r.department, e); });
  const labels = Array.from(map.keys());
  destroyChart('budgetChart'); const cv = document.getElementById('budgetChart'); if (!cv) return;
  state.charts.budgetChart = new Chart(cv.getContext('2d'), {
    type:'bar', data:{ labels, datasets:[{ label:'Budget', data:labels.map(l=>map.get(l).b), backgroundColor:'#94A3B8', borderRadius:5 }, { label:'Actual', data:labels.map(l=>map.get(l).a), backgroundColor:'#14B8A6', borderRadius:5 }] },
    options:{ responsive:true, maintainAspectRatio:false, plugins:{legend:{position:'top',align:'end'},tooltip:{callbacks:{label:c=>`${c.dataset.label}: ${fmtINR(c.parsed.y)}`}}}, scales:{x:{grid:{display:false},ticks:{color:'#475569'}},y:{grid:{color:'#E2E8F0'},ticks:{color:'#64748B',callback:v=>fmtINRWhole(v)}}} }
  });
}
function filteredAudit() {
  if (!state.data) return [];
  const all = filterByDate(state.data.transactions||[], state.dateRange);
  const q = state.auditSearch.trim().toLowerCase();
  return sortRows(all.filter(t => {
    if (state.auditDepartment !== 'all' && t.department !== state.auditDepartment) return false;
    if (state.auditRisk !== 'all' && t.risk_level !== state.auditRisk) return false;
    if (q) { const h = [t.expense_id,t.employee_id,t.department,t.category,t.vendor,t.detected_by,t.explanation,t.rules_reasons].join(' ').toLowerCase(); if (!h.includes(q)) return false; }
    return true;
  }), state.auditSort);
}
function renderAudit() {
  const tb = document.getElementById('auditTbody'), emp = document.getElementById('auditEmptyState'), cnt = document.getElementById('auditMatchCount');
  const pi = document.getElementById('auditPageInfo'), firstB = document.getElementById('auditFirst'),
        prevB = document.getElementById('auditPrev'), nextB = document.getElementById('auditNext'), lastB = document.getElementById('auditLast');
  if (!tb) return;
  const rows = filteredAudit();
  const total = rows.length;
  const pages = Math.max(1, Math.ceil(total / state.auditPageSize));
  state.auditPage = Math.min(Math.max(1, state.auditPage), pages);
  const start = (state.auditPage - 1) * state.auditPageSize;
  const pageRows = rows.slice(start, start + state.auditPageSize);

  cnt.textContent = fmtInt(total);
  updateSortHeaders('auditTable', state.auditSort);
  if (pi) pi.textContent = total ? `Showing ${fmtInt(start + 1)}–${fmtInt(Math.min(start + state.auditPageSize, total))} of ${fmtInt(total)} (Page ${state.auditPage} of ${pages})` : 'Showing 0 of 0';
  if (firstB) firstB.disabled = state.auditPage <= 1;
  if (prevB) prevB.disabled = state.auditPage <= 1;
  if (nextB) nextB.disabled = state.auditPage >= pages;
  if (lastB) lastB.disabled = state.auditPage >= pages;

  if (pageRows.length === 0) { tb.innerHTML = ''; emp.hidden = false; return; }
  emp.hidden = true;
  tb.innerHTML = pageRows.map(t => `<tr class="clickable-row" data-tx="${esc(t.expense_id)}"><td class="mono-id">${esc(t.expense_id)}</td><td>${esc(t.employee_id)}</td><td>${esc(t.department)}</td><td>${esc(t.category)}</td><td class="num">${fmtINR(t.amount)}</td><td class="num">${(Number(t.risk_score)||0).toFixed(1)}</td><td><span class="risk-pill ${riskClass(t.risk_level)}">${esc(t.risk_level)}</span></td><td>${esc(t.detected_by)}</td><td class="truncate-cell" title="${esc(t.explanation)}">${esc(t.explanation)}</td><td class="num">${fmtInt(t.rules_triggered)}</td><td><button class="btn btn-secondary btn-sm view-tx" data-id="${esc(t.expense_id)}">View</button></td></tr>`).join('');
}
let activeModalTxId = null;
function openModal(id) {
  if (!state.data) return;
  const t = (state.data.transactions||[]).find(x => x.expense_id === id); if (!t) return;
  activeModalTxId = id;
  const title = document.getElementById('modalTitle'), body = document.getElementById('modalBody'), mb = document.getElementById('txModal');
  title.innerHTML = `${esc(t.expense_id)} <span class="risk-pill ${riskClass(t.risk_level)}">${esc(t.risk_level)}</span>`;
  body.innerHTML = `<div class="modal-grid">${[['Employee',t.employee_id],['Department',t.department],['Category',t.category],['Amount',fmtINR(t.amount)],['Date',fmtDate(t.expense_date)],['Payment',t.payment_method],['Vendor',t.vendor],['Risk Score',(Number(t.risk_score)||0).toFixed(1)+' / 100'],['Models Flagged',`${t.models_flagged} (${t.detected_by})`],['Rule Hits',t.rules_triggered]].map(([l,v]) => `<div class="modal-field"><span class="modal-field-label">${esc(l)}</span><span class="modal-field-value">${esc(v)}</span></div>`).join('')}</div><div class="modal-callout"><h4>Risk Score Breakdown</h4><p>${esc(t.risk_explanation || "—")}</p></div><div class="modal-callout"><h4>Detection Explanation</h4><p>${esc(t.explanation)}</p></div><div class="modal-callout"><h4>Rule Reasons</h4><p>${esc(t.rules_reasons)}</p></div>`;
  mb.hidden = false;
  document.getElementById('modalCloseBtn').focus();
}
function closeModal() { document.getElementById('txModal').hidden = true; }

function renderQuarantineBanner() {
  const qb = document.getElementById('quarantineBanner');
  if (!qb || !state.data) return;
  const qCount = Number(state.data.quarantined_count) || 0;
  if (qCount <= 0) { qb.hidden = true; return; }
  qb.hidden = false;
  qb.innerHTML = `<strong>Row Quarantine Notice:</strong> ${fmtInt(qCount)} malformed row(s) were safely isolated so your audit did not crash. All valid records were analyzed cleanly.`;
}
function renderAll() {
  if (!state.data) return;
  renderDemoBanner(); renderQuarantineBanner(); renderKPIs(); renderMonthly(); renderDetectors(); renderRisk();
  renderHighRisk(); renderDuplicates(); renderDepartments(); renderEmployees();
  renderCategories(); renderBudget(); renderAudit();
}

function download(filename, text, mime) {
  const blob = new Blob([text], { type: mime || 'text/plain' });
  const url = URL.createObjectURL(blob); const a = document.createElement('a');
  a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
  URL.revokeObjectURL(url);
}
function toCSV(rows) {
  if (!rows.length) return '';
  const cols = Object.keys(rows[0]);
  const esc = v => { const s = String(v ?? ''); return /[",\n]/.test(s) ? `"${s.replace(/"/g,'""')}"` : s; };
  return [cols.join(','), ...rows.map(r => cols.map(c => esc(r[c])).join(','))].join('\n');
}

function showLandingView() {
  document.body.classList.add('is-landing');
  document.getElementById('uploadLanding').hidden = false;
  document.getElementById('mainContent').hidden = true;
  document.getElementById('activeSearchWrap').hidden = true;
  document.getElementById('globalDateRange').hidden = true;
  document.getElementById('newAuditBtn').hidden = true;
  document.getElementById('pageTitle').textContent = 'Corporate Expense Anomaly Auditor';
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function showAuditWorkspace(sourceLabel) {
  document.body.classList.remove('is-landing');
  state.highRiskPage = 1;
  state.auditPage = 1;
  document.getElementById('uploadLanding').hidden = true;
  document.getElementById('mainContent').hidden = false;
  document.getElementById('activeSearchWrap').hidden = false;
  document.getElementById('globalDateRange').hidden = false;
  document.getElementById('newAuditBtn').hidden = false;
  document.getElementById('pageTitle').textContent = sourceLabel || 'Executive Overview';
  if (typeof announceCopilotDataset === 'function') announceCopilotDataset(sourceLabel);
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

async function runAuditUpload(file, budgetFile, statusEl) {
  if (!file) return;
  if (statusEl) {
    statusEl.hidden = false;
    statusEl.className = 'landing-status is-loading';
    statusEl.textContent = `Running ML & compliance audit on "${file.name}"...`;
  }
  try {
    const fd = new FormData();
    fd.append('file', file);
    if (budgetFile) fd.append('budgets_file', budgetFile);
    const limVal = document.getElementById('policyAmountLimit')?.value || '50000';
    const wkVal = document.getElementById('policyFlagWeekends')?.checked ?? true;
    fd.append('amount_limit', limVal);
    fd.append('flag_weekends', wkVal ? 'true' : 'false');
    const r = await fetch(`${API.baseUrl}/api/upload`, { method: 'POST', body: fd });
    if (!r.ok) {
      let detail = `Server returned HTTP ${r.status}`;
      try {
        const errBody = await r.json();
        if (errBody && errBody.detail) detail = errBody.detail;
      } catch (_) {}
      throw new Error(detail);
    }
    const data = await r.json();
    window.replaceData(data);
    if (statusEl) {
      statusEl.className = 'landing-status is-success';
      statusEl.textContent = `Audited ${fmtInt(data.summary?.total_transactions || 0)} transactions from ${file.name}.`;
    }
    showAuditWorkspace(`Audit Report — ${file.name}`);
  } catch (err) {
    if (statusEl) {
      statusEl.hidden = false;
      statusEl.className = 'landing-status is-error';
      statusEl.textContent = `Validation Error: ${err.message}`;
    }
  }
}

async function loadDemoRecord() {
  const statusEl = document.getElementById('landingStatus');
  const errB = document.getElementById('errorBanner');
  if (statusEl) {
    statusEl.hidden = false;
    statusEl.className = 'landing-status is-loading';
    statusEl.textContent = 'Loading 1,005-transaction corporate demo dataset...';
  }
  try {
    errB.hidden = true;
    const data = await API.fetchAudit();
    window.replaceData(data);
    if (statusEl) statusEl.hidden = true;
    showAuditWorkspace('Executive Overview — Demo Record (1,005)');
  } catch (e) {
    if (statusEl) {
      statusEl.className = 'landing-status is-error';
      statusEl.textContent = `Could not connect to backend: ${e.message}`;
    }
  }
}

// --- Event bindings
document.addEventListener('DOMContentLoaded', () => {
  showLandingView();

  document.querySelectorAll('.nav-item').forEach(a => {
    a.addEventListener('click', () => {
      document.querySelectorAll('.nav-item').forEach(x => x.classList.remove('active'));
      a.classList.add('active');
      document.getElementById('pageTitle').textContent = a.dataset.title || 'Dashboard';
      if (window.innerWidth <= 960) { document.getElementById('sidebar').classList.remove('open'); document.getElementById('sidebarBackdrop').hidden = true; }
    });
  });
  document.getElementById('menuToggle').addEventListener('click', () => { document.getElementById('sidebar').classList.add('open'); document.getElementById('sidebarBackdrop').hidden = false; });
  document.getElementById('sidebarCloseBtn').addEventListener('click', () => { document.getElementById('sidebar').classList.remove('open'); document.getElementById('sidebarBackdrop').hidden = true; });
  document.getElementById('sidebarBackdrop').addEventListener('click', () => { document.getElementById('sidebar').classList.remove('open'); document.getElementById('sidebarBackdrop').hidden = true; });

  document.getElementById('globalDateRange').addEventListener('change', e => { state.dateRange = e.target.value; renderHighRisk(); renderAudit(); });
  document.getElementById('globalSearch').addEventListener('input', e => { state.auditSearch = e.target.value; document.getElementById('auditSearchInput').value = e.target.value; renderAudit(); });

  document.querySelectorAll('#highRiskTable th.sortable').forEach(th => th.addEventListener('click', () => {
    const k = th.dataset.sort;
    state.highRiskSort = { key:k, dir: state.highRiskSort.key===k && state.highRiskSort.dir==='desc' ? 'asc' : 'desc' };
    renderHighRisk();
  }));
  document.getElementById('highRiskPrev').addEventListener('click', () => { if (state.highRiskPage>1){state.highRiskPage--;renderHighRisk();} });
  document.getElementById('highRiskNext').addEventListener('click', () => { state.highRiskPage++; renderHighRisk(); });

  document.querySelectorAll('#auditTable th.sortable').forEach(th => th.addEventListener('click', () => {
    const k = th.dataset.sort;
    state.auditSort = { key:k, dir: state.auditSort.key===k && state.auditSort.dir==='desc' ? 'asc' : 'desc' };
    renderAudit();
  }));
  document.getElementById('auditSearchInput').addEventListener('input', e => { state.auditSearch = e.target.value; renderAudit(); });
  document.getElementById('auditDeptFilter').addEventListener('change', e => { state.auditDepartment = e.target.value; renderAudit(); });
  document.getElementById('auditRiskFilter').addEventListener('change', e => { state.auditRisk = e.target.value; renderAudit(); });
  document.getElementById('auditResetBtn').addEventListener('click', () => { state.auditSearch=''; state.auditDepartment='all'; state.auditRisk='all'; document.getElementById('auditSearchInput').value=''; document.getElementById('auditDeptFilter').value='all'; document.getElementById('auditRiskFilter').value='all'; renderAudit(); });

  document.addEventListener('click', e => {
    if (e.target.classList.contains('view-tx')) openModal(e.target.dataset.id);
    if (e.target.closest('.dup-header')) {
      const id = e.target.closest('.dup-header').dataset.dup;
      state.expandedDuplicateIds.has(id) ? state.expandedDuplicateIds.delete(id) : state.expandedDuplicateIds.add(id);
      renderDuplicates();
    }
    const row = e.target.closest('tr.clickable-row');
    if (row && !e.target.classList.contains('view-tx')) openModal(row.dataset.tx);
  });

  document.getElementById('modalCloseBtn').addEventListener('click', closeModal);
  document.getElementById('modalDoneBtn').addEventListener('click', closeModal);
  document.getElementById('txModal').addEventListener('click', e => { if (e.target.id === 'txModal') closeModal(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !document.getElementById('txModal').hidden) closeModal(); });

  document.getElementById('exportCsvBtn').addEventListener('click', () => download('audit_report.csv', toCSV(state.data.transactions || []), 'text/csv'));
  document.getElementById('exportSummaryBtn').addEventListener('click', () => download('summary.csv', toCSV([state.data.summary || {}]), 'text/csv'));
  document.getElementById('exportExcelBtn').addEventListener('click', () => download('audit_report.xls', toCSV(state.data.transactions || []), 'application/vnd.ms-excel'));

  const landingFileInp = document.getElementById('landingFileInput');
  const landingBudgetInp = document.getElementById('landingBudgetInput');
  const landingStatus = document.getElementById('landingStatus');
  const dropZone = document.getElementById('dropZone');

  if (landingBudgetInp) {
    landingBudgetInp.addEventListener('change', e => {
      const bf = e.target.files[0];
      document.getElementById('budgetFileLabel').textContent = bf ? `Attached Budget: ${bf.name}` : 'Optional: Attach Department Budgets (.csv / .xlsx)';
    });
  }
  if (landingFileInp) {
    landingFileInp.addEventListener('change', e => {
      const f = e.target.files[0];
      const bf = landingBudgetInp ? landingBudgetInp.files[0] : null;
      runAuditUpload(f, bf, landingStatus);
    });
  }
  if (dropZone && landingFileInp) {
    dropZone.addEventListener('click', () => landingFileInp.click());
    dropZone.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); landingFileInp.click(); } });
    ['dragenter', 'dragover'].forEach(evt => dropZone.addEventListener(evt, e => { e.preventDefault(); dropZone.classList.add('is-dragover'); }));
    ['dragleave', 'drop'].forEach(evt => dropZone.addEventListener(evt, e => { e.preventDefault(); dropZone.classList.remove('is-dragover'); }));
    dropZone.addEventListener('drop', e => {
      const f = e.dataTransfer?.files?.[0];
      const bf = landingBudgetInp ? landingBudgetInp.files[0] : null;
      runAuditUpload(f, bf, landingStatus);
    });
  }

  document.getElementById('expenseFileInput').addEventListener('change', e => {
    const f = e.target.files[0];
    runAuditUpload(f, null, document.getElementById('uploadStatus'));
  });

  document.getElementById('loadDemoBtn')?.addEventListener('click', loadDemoRecord);
  document.getElementById('landingDemoBtn')?.addEventListener('click', loadDemoRecord);
  document.getElementById('newAuditBtn')?.addEventListener('click', () => {
    if (landingFileInp) landingFileInp.value = '';
    if (landingStatus) landingStatus.hidden = true;
    showLandingView();
  });
});


// --- Audit Ledger Pagination Bindings & Aria Human-Like Audit Advisor
document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('auditFirst')?.addEventListener('click', () => { state.auditPage = 1; renderAudit(); });
  document.getElementById('auditPrev')?.addEventListener('click', () => { if (state.auditPage > 1) { state.auditPage--; renderAudit(); } });
  document.getElementById('auditNext')?.addEventListener('click', () => {
    const pages = Math.max(1, Math.ceil(filteredAudit().length / state.auditPageSize));
    if (state.auditPage < pages) { state.auditPage++; renderAudit(); }
  });
  document.getElementById('auditLast')?.addEventListener('click', () => {
    state.auditPage = Math.max(1, Math.ceil(filteredAudit().length / state.auditPageSize));
    renderAudit();
  });

  // Reset auditPage to 1 on search/filter/sort changes
  ['globalSearch', 'auditSearchInput'].forEach(id => document.getElementById(id)?.addEventListener('input', () => { state.auditPage = 1; renderAudit(); }));
  ['auditDeptFilter', 'auditRiskFilter'].forEach(id => document.getElementById(id)?.addEventListener('change', () => { state.auditPage = 1; renderAudit(); }));

  // Copilot UI
  const toggleBtn = document.getElementById('copilotToggleBtn');
  const closeBtn = document.getElementById('copilotCloseBtn');
  const drawer = document.getElementById('copilotDrawer');
  const form = document.getElementById('copilotForm');
  const input = document.getElementById('copilotInput');
  const msgs = document.getElementById('copilotMessages');

  function addBotMsg(htmlText) {
    if (!msgs) return;
    const div = document.createElement('div');
    div.className = 'chat-msg chat-bot';
    div.innerHTML = `<div class="chat-avatar">A</div><div class="chat-bubble">${htmlText}</div>`;
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
  }
  function addUserMsg(text) {
    if (!msgs) return;
    const div = document.createElement('div');
    div.className = 'chat-msg chat-user';
    div.innerHTML = `<div class="chat-bubble">${esc(text)}</div>`;
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
  }

  window.announceCopilotDataset = function(label) {
    if (!state.data || !state.data.summary) return;
    const s = state.data.summary;
    const r = state.data.risk_distribution || {};
    addBotMsg(`I've finished reviewing <strong>${esc(label || 'your ledger')}</strong> (${fmtInt(s.total_transactions)} claims totaling <strong>${fmtINR(s.total_expenses)}</strong>).<br><br>Here is the quick pulse: <strong>${fmtInt(r.High || 0)} High</strong> and <strong>${fmtInt(r.Critical || 0)} Critical</strong> items need attention, plus <strong>${fmtInt(s.duplicate_transactions || 0)}</strong> duplicate-flagged records. Ask me about any Expense ID, employee, or policy rule!`);
  };

  function generateHumanReply(raw) {
    const q = raw.trim();
    const ql = q.toLowerCase();
    const hasData = state.data && Array.isArray(state.data.transactions) && state.data.transactions.length > 0;

    // 1. Specific Expense ID lookup (e.g., EXP1000 or EXP00042)
    const idMatch = q.match(/EXP\d+/i);
    if (idMatch) {
      if (!hasData) return "Please upload an expense file or click <strong>Demo Record (1,005)</strong> first so I can look up that claim for you.";
      const targetId = idMatch[0].toUpperCase();
      const tx = state.data.transactions.find(t => String(t.expense_id).toUpperCase() === targetId);
      if (!tx) return `I searched all ${fmtInt(state.data.transactions.length)} records, but couldn't find <strong>${esc(targetId)}</strong>. Double-check the ID in the Audit table!`;
      return `Here's what I found for <strong>${esc(tx.expense_id)}</strong> (${esc(tx.employee_id)} · ${esc(tx.department)}):<br>• <strong>Amount &amp; Category:</strong> ${fmtINR(tx.amount)} for ${esc(tx.category)} at ${esc(tx.vendor)}<br>• <strong>Risk Score:</strong> <strong>${(Number(tx.risk_score)||0).toFixed(1)} / 100</strong> (${esc(tx.risk_level)})<br>• <strong>Detectors:</strong> ${esc(tx.detected_by)}<br>• <strong>Why:</strong> ${esc(tx.risk_explanation || tx.explanation)}`;
    }

    // 2. Specific Employee ID lookup (e.g., EMP137)
    const empMatch = q.match(/EMP\d+/i);
    if (empMatch) {
      if (!hasData) return "Load a dataset first and I'll pull up that employee's complete expense profile.";
      const eid = empMatch[0].toUpperCase();
      const etxs = state.data.transactions.filter(t => String(t.employee_id).toUpperCase() === eid);
      if (!etxs.length) return `No claims found for <strong>${esc(eid)}</strong> in the active dataset.`;
      const sum = etxs.reduce((a, b) => a + (Number(b.amount)||0), 0);
      const maxTx = etxs.slice().sort((a,b) => (Number(b.risk_score)||0) - (Number(a.risk_score)||0))[0];
      return `<strong>${esc(eid)}</strong> submitted <strong>${fmtInt(etxs.length)}</strong> claims totaling <strong>${fmtINR(sum)}</strong>. Their highest-risk claim is <strong>${esc(maxTx.expense_id)}</strong> (${fmtINR(maxTx.amount)}, score <strong>${(Number(maxTx.risk_score)||0).toFixed(1)}</strong> — ${esc(maxTx.risk_level)}).`;
    }

    // 3. Policy rules & employee guidance
    if (ql.includes('policy') || ql.includes('limit') || ql.includes('rule')) {
      return `Our corporate expense policy checks 5 automatic guardrails so employees know what triggers review:<br>1. <strong>Single Claim Cap:</strong> Claims above <strong>₹50,000</strong><br>2. <strong>Category Caps:</strong> Meals &gt; ₹3,000, Hotels &gt; ₹12,000, Travel &gt; ₹25,000<br>3. <strong>Weekend Spend:</strong> Saturday/Sunday charges &gt; ₹5,000<br>4. <strong>Spending Spike:</strong> &gt; 3× the employee's personal average<br>5. <strong>Department Budget:</strong> Monthly department spend &gt; 110% of budget.`;
    }

    // 4. Risk formula explanation
    if (ql.includes('formula') || ql.includes('score') || ql.includes('how')) {
      return `Every claim gets a transparent <strong>0–100 Risk Score</strong> weighted across four independent signals:<br>• <strong>40% ML Consensus</strong> (K-Means, Isolation Forest, LOF)<br>• <strong>25% Policy Rules</strong> (5 corporate compliance checks)<br>• <strong>20% Duplicate Detection</strong> (exact &amp; 7-day fuzzy matches)<br>• <strong>15% Category IQR</strong> (category-relative outlier fences)<br>Tiers: <strong>Low</strong> (&lt;25), <strong>Medium</strong> (25–49.9), <strong>High</strong> (50–74.9), <strong>Critical</strong> (≥75).`;
    }

    if (!hasData) {
      return "Hi! I'm <strong>Aria</strong>, your Corporate Expense Advisor. Drop a <code>.csv</code> or <code>.xlsx</code> file into the workspace—or click <strong>Demo Record (1,005)</strong>—and I'll walk you through flagged claims, duplicates, and policy compliance.";
    }

    const s = state.data.summary || {};
    const r = state.data.risk_distribution || {};

    // 5. High risk / flagged transactions
    if (ql.includes('high') || ql.includes('risk') || ql.includes('flag') || ql.includes('anomal')) {
      const top = (state.data.transactions || []).filter(t => t.risk_level === 'High' || t.risk_level === 'Critical')
        .sort((a,b) => (Number(b.risk_score)||0) - (Number(a.risk_score)||0)).slice(0, 3);
      if (!top.length) return `Good news—there are <strong>0 High or Critical</strong> risk claims in this dataset! Only <strong>${fmtInt(r.Medium || 0)}</strong> Medium-tier items exist.`;
      return `Out of ${fmtInt(s.total_transactions)} claims, <strong>${fmtInt((r.High||0)+(r.Critical||0))}</strong> are High/Critical:<br>` +
        top.map(t => `• <strong>${esc(t.expense_id)}</strong> (${esc(t.employee_id)}, ${esc(t.category)}): ${fmtINR(t.amount)} — Score <strong>${(Number(t.risk_score)||0).toFixed(1)}</strong>`).join('<br>') +
        `<br><br>Tip: Type any ID like <strong>${esc(top[0].expense_id)}</strong> here to see its full math breakdown!`;
    }

    // 6. Top employee
    if (ql.includes('employee') || ql.includes('who') || ql.includes('person')) {
      const topEmp = (state.data.employees || [])[0];
      if (!topEmp) return "No employee summary is available for this dataset.";
      return `<strong>${esc(topEmp.employee_id)}</strong> currently has the highest risk profile with a max risk score of <strong>${(Number(topEmp.max_risk)||0).toFixed(1)}</strong> across ${fmtInt(topEmp.transactions)} claims (${fmtINR(topEmp.total_spend)} total spend).`;
    }

    // 7. Duplicates
    if (ql.includes('dup') || ql.includes('repeat') || ql.includes('twice')) {
      const dups = state.data.duplicates || [];
      if (!dups.length) return "Clean ledger—no exact or fuzzy duplicate payments were found.";
      return `I detected <strong>${fmtInt(dups.length)} duplicate payment groups</strong> (${fmtInt(s.duplicate_transactions)} total rows). The largest group is <strong>${esc(dups[0].group_id)}</strong> (${fmtInt(dups[0].size)} entries totaling <strong>${fmtINR(dups[0].total_amount)}</strong>). Scroll to the <strong>Duplicates</strong> section to expand each group.`;
    }

    // 8. Default executive summary
    return `Here is your executive audit snapshot:<br>• <strong>Total Spend:</strong> ${fmtINR(s.total_expenses)} across ${fmtInt(s.total_transactions)} claims<br>• <strong>Risk Split:</strong> Low ${fmtInt(r.Low||0)}, Medium ${fmtInt(r.Medium||0)}, High ${fmtInt(r.High||0)}, Critical ${fmtInt(r.Critical||0)}<br>• <strong>Potential Exposure:</strong> ${fmtINR(s.potential_exposure)}<br>Ask me about a specific ID (like <code>EXP1000</code>), duplicates, employees, or policy limits!`;
  }

  addBotMsg("Hi there! I'm <strong>Aria</strong>, your Corporate Expense &amp; Audit Advisor. Upload any expense sheet or load the <strong>Demo Record</strong>, and ask me anything about flagged claims, employees, or company policy limits.");

  toggleBtn?.addEventListener('click', () => {
    drawer.hidden = !drawer.hidden;
    if (!drawer.hidden) input?.focus();
  });
  closeBtn?.addEventListener('click', () => { drawer.hidden = true; });

  form?.addEventListener('submit', e => {
    e.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    addUserMsg(text);
    input.value = '';
    setTimeout(() => addBotMsg(generateHumanReply(text)), 180);
  });

  document.querySelectorAll('.copilot-chip').forEach(chip => {
    chip.addEventListener('click', () => {
      const p = chip.dataset.prompt;
      addUserMsg(p);
      setTimeout(() => addBotMsg(generateHumanReply(p)), 180);
    });
  });
});


// --- SMB Reviewer Triage (Approve / Request Receipt / Reject) & Accounting-Ready Export
document.addEventListener('DOMContentLoaded', () => {
  function setTxDecision(decision) {
    if (!state.data || !activeModalTxId) return;
    const tx = (state.data.transactions || []).find(x => x.expense_id === activeModalTxId);
    if (!tx) return;
    tx.review_status = decision;
    openModal(activeModalTxId);
    const title = document.getElementById('modalTitle');
    if (title) {
      const badgeCls = decision === 'Approved' ? 'risk-low' : (decision === 'Rejected' ? 'risk-critical' : 'risk-medium');
      title.innerHTML += ` <span class="risk-pill ${badgeCls}">${esc(decision)}</span>`;
    }
  }
  document.getElementById('triageApproveBtn')?.addEventListener('click', () => setTxDecision('Approved'));
  document.getElementById('triageHoldBtn')?.addEventListener('click', () => setTxDecision('Receipt Requested'));
  document.getElementById('triageRejectBtn')?.addEventListener('click', () => setTxDecision('Rejected'));

  document.getElementById('exportApprovedBtn')?.addEventListener('click', () => {
    const txs = state.data?.transactions || [];
    const approved = txs.filter(t => t.review_status === 'Approved' || (!t.review_status && t.risk_level === 'Low'));
    const accountingRows = approved.map(t => ({
      Voucher_Date: t.expense_date,
      Reference_ID: t.expense_id,
      Employee_Code: t.employee_id,
      Cost_Center_Dept: t.department,
      Expense_Ledger: t.category,
      Vendor_Party: t.vendor,
      Payment_Mode: t.payment_method,
      Approved_Amount: t.amount,
      Audit_Status: t.review_status || 'Auto-Cleared (Low Risk)'
    }));
    download('approved_reimbursements_accounting.csv', toCSV(accountingRows), 'text/csv');
  });
});
