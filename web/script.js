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


// --- Audit Ledger Pagination Bindings & Full AI Yasir Audit Copilot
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

  ['globalSearch', 'auditSearchInput'].forEach(id => document.getElementById(id)?.addEventListener('input', () => { state.auditPage = 1; renderAudit(); }));
  ['auditDeptFilter', 'auditRiskFilter'].forEach(id => document.getElementById(id)?.addEventListener('change', () => { state.auditPage = 1; renderAudit(); }));

  const toggleBtn = document.getElementById('copilotToggleBtn');
  const closeBtn = document.getElementById('copilotCloseBtn');
  const drawer = document.getElementById('copilotDrawer');
  const form = document.getElementById('copilotForm');
  const input = document.getElementById('copilotInput');
  const msgs = document.getElementById('copilotMessages');
  const chatHistory = [];

  function addBotMsg(htmlText, filterAction) {
    if (!msgs) return;
    const div = document.createElement('div');
    div.className = 'chat-msg chat-bot';
    let actionBtnHtml = '';
    if (filterAction && (filterAction.risk || filterAction.department)) {
      const label = [filterAction.department, filterAction.risk ? `${filterAction.risk} Risk` : ''].filter(Boolean).join(' · ');
      actionBtnHtml = `<div style="margin-top:8px"><button type="button" class="btn btn-secondary btn-sm aria-apply-filter" data-risk="${esc(filterAction.risk || 'all')}" data-dept="${esc(filterAction.department || 'all')}">Filter Audit Table: ${esc(label)}</button></div>`;
    }
    div.innerHTML = `<div class="chat-avatar">Y</div><div class="chat-bubble">${htmlText}${actionBtnHtml}</div>`;
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
    chatHistory.push({ role: 'assistant', text: div.innerText });

    div.querySelector('.aria-apply-filter')?.addEventListener('click', btn => {
      const r = btn.currentTarget.dataset.risk || 'all';
      const d = btn.currentTarget.dataset.dept || 'all';
      state.auditRisk = r;
      state.auditDepartment = d;
      state.auditPage = 1;
      const rSel = document.getElementById('auditRiskFilter');
      const dSel = document.getElementById('auditDeptFilter');
      if (rSel) rSel.value = r;
      if (dSel) dSel.value = d;
      renderAudit();
      document.getElementById('audit')?.scrollIntoView({ behavior: 'smooth' });
    });
  }

  function addUserMsg(text) {
    if (!msgs) return;
    const div = document.createElement('div');
    div.className = 'chat-msg chat-user';
    div.innerHTML = `<div class="chat-bubble">${esc(text)}</div>`;
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
    chatHistory.push({ role: 'user', text });
  }

  function addTyping() {
    if (!msgs) return null;
    const div = document.createElement('div');
    div.className = 'chat-msg chat-bot chat-typing';
    div.innerHTML = `<div class="chat-avatar">Y</div><div class="chat-bubble"><em>Yasir is analyzing your ledger...</em></div>`;
    msgs.appendChild(div);
    msgs.scrollTop = msgs.scrollHeight;
    return div;
  }

  window.announceCopilotDataset = function(label) {
    if (!state.data || !state.data.summary) return;
    const s = state.data.summary;
    const r = state.data.risk_distribution || {};
    addBotMsg(`I've analyzed <strong>${esc(label || 'your dataset')}</strong> (${fmtInt(s.total_transactions)} rows · <strong>${fmtINR(s.total_expenses)}</strong>).<br>• <strong>High / Critical:</strong> ${fmtInt((r.High || 0) + (r.Critical || 0))} claims<br>• <strong>Duplicates:</strong> ${fmtInt(s.duplicate_transactions || 0)} rows<br>Ask me anything—like <em>"Show High risk in Finance"</em>, <em>"Weekend spend"</em>, or any Expense ID!`);
  };

  async function askYasirBackend(question) {
    const typingEl = addTyping();
    try {
      const chatUrl = (typeof API !== 'undefined' && API.baseUrl) ? `${API.baseUrl}/api/chat` : '/api/chat';
      const res = await fetch(chatUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question,
          summary: state.data?.summary || {},
          transactions: (state.data?.transactions || []).slice(0, 5000),
          history: chatHistory.slice(-6)
        })
      });
      const data = await res.json();
      typingEl?.remove();
      if (!res.ok) throw new Error(data.detail || 'Chat error');
      addBotMsg(data.reply, data.filter_action);
    } catch (err) {
      typingEl?.remove();
      addBotMsg("I couldn't reach the live server right now—make sure your file is loaded and try again.");
    }
  }

  addBotMsg("Hi! I'm <strong>Yasir</strong>, your AI Corporate Expense Advisor. Load any file (or the <strong>Demo Record</strong>), and ask me to explain flagged claims, break down departments, check weekend spend, or filter the Audit table for you.");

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
    askYasirBackend(text);
  });

  document.querySelectorAll('.copilot-chip').forEach(chip => {
    chip.addEventListener('click', () => {
      const p = chip.dataset.prompt;
      addUserMsg(p);
      askYasirBackend(p);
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


// --- Real-Time Scroll-Spy for Left Sidebar & Top Scroll Progress Bar + Subtle 3D Parallax
document.addEventListener('DOMContentLoaded', () => {
  const navItems = Array.from(document.querySelectorAll('.nav-item[href^="#"]'));
  const sections = navItems
    .map(a => {
      const id = a.getAttribute('href').slice(1);
      const el = document.getElementById(id);
      return el ? { id, el, link: a, title: a.dataset.title || a.textContent.trim() } : null;
    })
    .filter(Boolean);

  let isClickScrolling = false;
  let clickTimer = null;

  navItems.forEach(a => {
    a.addEventListener('click', () => {
      isClickScrolling = true;
      clearTimeout(clickTimer);
      clickTimer = setTimeout(() => { isClickScrolling = false; }, 750);
    });
  });

  function updateScrollSpy() {
    const progressBar = document.getElementById('scrollProgressBar');
    if (progressBar) {
      const docH = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      const pct = Math.min(100, Math.max(0, (window.scrollY / docH) * 100));
      progressBar.style.width = `${pct}%`;
    }

    if (document.body.classList.contains('is-landing') || isClickScrolling || !sections.length) return;

    const triggerY = window.scrollY + 175;
    let current = sections[0];

    for (const sec of sections) {
      const top = sec.el.getBoundingClientRect().top + window.scrollY;
      if (triggerY >= top) {
        current = sec;
      }
    }

    // If scrolled near bottom of page, activate last section
    if (window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 40) {
      current = sections[sections.length - 1];
    }

    if (current && !current.link.classList.contains('active')) {
      navItems.forEach(x => x.classList.remove('active'));
      current.link.classList.add('active');
      const titleEl = document.getElementById('pageTitle');
      if (titleEl && current.title) titleEl.textContent = current.title;
      current.link.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    }
  }

  window.addEventListener('scroll', updateScrollSpy, { passive: true });
  window.addEventListener('resize', updateScrollSpy, { passive: true });
  setTimeout(updateScrollSpy, 200);

  // Subtle executive 3D mouse parallax on corporate office backdrop
  const backdrop = document.querySelector('.corporate-3d-backdrop');
  if (backdrop) {
    window.addEventListener('mousemove', e => {
      const rx = ((e.clientY / window.innerHeight) - 0.5) * -3.5;
      const ry = ((e.clientX / window.innerWidth) - 0.5) * 4.5;
      backdrop.style.setProperty('--tilt-x', `${rx.toFixed(2)}deg`);
      backdrop.style.setProperty('--tilt-y', `${ry.toFixed(2)}deg`);
    }, { passive: true });
  }
});


// --- Subtle Corporate Office Interior Parallax
document.addEventListener('DOMContentLoaded', () => {
  const bg = document.getElementById('corporateOfficeBg');
  if (!bg) return;
  window.addEventListener('mousemove', e => {
    const x = ((e.clientX / window.innerWidth) - 0.5) * -14;
    const y = ((e.clientY / window.innerHeight) - 0.5) * -10;
    bg.style.backgroundPosition = `calc(50% + ${x.toFixed(1)}px) calc(50% + ${y.toFixed(1)}px)`;
  }, { passive: true });
});


// --- Ensure readable x-axis scale label on Anomaly Detection bar chart
document.addEventListener('DOMContentLoaded', () => {
  const observer = new MutationObserver(() => {
    if (window.Chart && Chart.instances) {
      Object.values(Chart.instances).forEach(ch => {
        if (ch.config.type === 'bar' && ch.options?.indexAxis === 'y' && !ch.options.scales?.x?.title?.display) {
          ch.options.scales = ch.options.scales || {};
          ch.options.scales.x = ch.options.scales.x || {};
          ch.options.scales.x.beginAtZero = true;
          ch.options.scales.x.title = {
            display: true,
            text: 'Flagged Transactions (count out of loaded dataset)',
            color: '#64748b',
            font: { size: 11, weight: '600' }
          };
          ch.update('none');
        }
      });
    }
  });
  observer.observe(document.body, { childList: true, subtree: true });
});


// --- FINAL CLEAN FIX: Sidebar Toggle, Vertical Dock, Bearing Engine & Following Multi-Cursors ---
(function () {
  function boot() {
    ['utilityDockBar','utilCalendarPopup','utilCalcPopup','auditEngineOverlay','miniGraphSquare','sidebarOverviewMap','dsSidebarPanel','fc1','fc2','fc3'].forEach(id => document.getElementById(id)?.remove());

    // 1. Wire Sidebar X close button & Hamburger reopen button
    const wireSidebar = () => {
      const sb = document.querySelector('aside, .sidebar, nav.side-nav');
      if (!sb) return;
      const closeSb = e => { e?.preventDefault(); sb.classList.add('sidebar-collapsed'); document.body.classList.add('sidebar-is-closed'); };
      const toggleSb = () => {
        if (sb.classList.contains('sidebar-collapsed')) { sb.classList.remove('sidebar-collapsed'); document.body.classList.remove('sidebar-is-closed'); }
        else closeSb();
      };
      sb.querySelectorAll('button, [role="button"]').forEach(b => {
        const t = (b.textContent || '').trim(), a = (b.getAttribute('aria-label') || '').toLowerCase(), c = (b.className || '').toLowerCase();
        if ((t === '×' || t === '✕' || a.includes('close') || c.includes('close') || b.querySelector('svg line')) && !b.dataset.cw) {
          b.dataset.cw = '1'; b.addEventListener('click', closeSb);
        }
      });
      document.querySelectorAll('button, [role="button"]').forEach(b => {
        if (sb.contains(b)) return;
        const t = (b.textContent || '').trim(), a = (b.getAttribute('aria-label') || '').toLowerCase(), c = (b.className || '').toLowerCase();
        if ((t === '☰' || a.includes('menu') || a.includes('sidebar') || c.includes('menu')) && !b.dataset.ow) {
          b.dataset.ow = '1'; b.addEventListener('click', toggleSb);
        }
      });
    };
    wireSidebar();
    new MutationObserver(wireSidebar).observe(document.body, { childList: true, subtree: true });

    // 2. Top-Right Vertical Apple Icons
    const now = new Date();
    const bar = document.createElement('div');
    bar.id = 'utilityDockBar'; bar.className = 'utility-dock-bar';
    bar.innerHTML = `
      <button type="button" class="apple-icon-btn" id="utilClockBtn" title="Clock" style="background:#0f172a;">
        <svg viewBox="0 0 100 100" width="34" height="34">
          <circle cx="50" cy="50" r="46" fill="#0f172a"/><circle cx="50" cy="50" r="41" fill="#fff"/>
          <line id="clockHour" x1="50" y1="50" x2="50" y2="28" stroke="#0f172a" stroke-width="4.5" stroke-linecap="round"/>
          <line id="clockMin" x1="50" y1="50" x2="50" y2="19" stroke="#0f172a" stroke-width="3" stroke-linecap="round"/>
          <line id="clockSec" x1="50" y1="55" x2="50" y2="17" stroke="#ef4444" stroke-width="1.8" stroke-linecap="round"/>
          <circle cx="50" cy="50" r="3" fill="#ef4444"/>
        </svg>
      </button>
      <button type="button" class="apple-icon-btn" id="utilCalBtn" title="Calendar">
        <div class="apple-cal-icon"><div class="apple-cal-month">${now.toLocaleString('en-US',{month:'short'}).toUpperCase()}</div><div class="apple-cal-day">${now.getDate()}</div></div>
      </button>
      <button type="button" class="apple-icon-btn" id="utilCalcBtn" title="AI Calculator">
        <div class="apple-calc-icon"><span>+</span><span>−</span><span>×</span><span class="op">=</span></div>
      </button>`;
    document.body.appendChild(bar);
    const tick = () => {
      const d = new Date(), s = d.getSeconds(), m = d.getMinutes() + s/60, h = (d.getHours()%12) + m/60;
      document.getElementById('clockHour')?.setAttribute('transform', `rotate(${h*30} 50 50)`);
      document.getElementById('clockMin')?.setAttribute('transform', `rotate(${m*6} 50 50)`);
      document.getElementById('clockSec')?.setAttribute('transform', `rotate(${s*6} 50 50)`);
    };
    tick(); setInterval(tick, 1000);

    // Calendar & Calculator Popups
    const calPop = document.createElement('div'); calPop.id = 'utilCalendarPopup'; calPop.className = 'util-popup'; document.body.appendChild(calPop);
    const renderCal = () => {
      const d = new Date(), y = d.getFullYear(), mo = d.getMonth();
      const first = new Date(y, mo, 1).getDay(), total = new Date(y, mo + 1, 0).getDate();
      let cells = ['Su','Mo','Tu','We','Th','Fr','Sa'].map(x => `<div class="cal-day-name">${x}</div>`).join('');
      for (let i = 0; i < first; i++) cells += `<div class="cal-cell"></div>`;
      for (let i = 1; i <= total; i++) cells += `<div class="cal-cell${i === d.getDate() ? ' today' : ''}">${i}</div>`;
      calPop.innerHTML = `<div class="cal-header"><span>${d.toLocaleString('en-IN',{month:'long',year:'numeric'})}</span><button type="button" class="calc-close" style="color:#475569" id="closeCalBtn">×</button></div><div class="cal-grid">${cells}</div>`;
      calPop.querySelector('#closeCalBtn').onclick = () => calPop.classList.remove('open');
    };
    const calcPop = document.createElement('div'); calcPop.id = 'utilCalcPopup'; calcPop.className = 'util-popup';
    calcPop.innerHTML = `<div class="calc-drag-handle" id="calcDragHandle"><span>AI Calculator</span><button type="button" class="calc-close" id="closeCalcBtn">×</button></div>
      <div class="calc-body"><input type="text" class="calc-display" id="calcDisplay" placeholder="0"/>
      <div class="calc-ai-row"><input type="text" class="calc-ai-input" id="calcAiInput" placeholder="e.g. 18% of 50000"/><button type="button" class="calc-ai-btn" id="calcAiRun">Ask</button></div>
      <div class="calc-grid">
        <button type="button" class="calc-key clr" data-k="C">C</button><button type="button" class="calc-key op" data-k="(">(</button><button type="button" class="calc-key op" data-k=")">)</button><button type="button" class="calc-key op" data-k="/">÷</button>
        <button type="button" class="calc-key" data-k="7">7</button><button type="button" class="calc-key" data-k="8">8</button><button type="button" class="calc-key" data-k="9">9</button><button type="button" class="calc-key op" data-k="*">×</button>
        <button type="button" class="calc-key" data-k="4">4</button><button type="button" class="calc-key" data-k="5">5</button><button type="button" class="calc-key" data-k="6">6</button><button type="button" class="calc-key op" data-k="-">−</button>
        <button type="button" class="calc-key" data-k="1">1</button><button type="button" class="calc-key" data-k="2">2</button><button type="button" class="calc-key" data-k="3">3</button><button type="button" class="calc-key op" data-k="+">+</button>
        <button type="button" class="calc-key" data-k="0">0</button><button type="button" class="calc-key" data-k=".">.</button><button type="button" class="calc-key eq" data-k="=">=</button>
      </div></div>`;
    document.body.appendChild(calcPop);
    document.getElementById('utilCalBtn').onclick = () => { renderCal(); calPop.classList.toggle('open'); calcPop.classList.remove('open'); };
    document.getElementById('utilCalcBtn').onclick = () => { calcPop.classList.toggle('open'); calPop.classList.remove('open'); };
    document.getElementById('closeCalcBtn').onclick = () => calcPop.classList.remove('open');

    const disp = document.getElementById('calcDisplay');
    const evalSafe = e => { const c = e.replace(/[^0-9+\-*/().%\s]/g,'').replace(/(\d+)%/g,'($1/100)'); try { const r = Function('"use strict";return ('+c+')')(); return Number.isFinite(r) ? Number(r.toFixed(4)).toString() : 'Error'; } catch { return 'Error'; } };
    calcPop.querySelectorAll('.calc-key').forEach(b => b.onclick = () => { const k = b.dataset.k; disp.value = k==='C' ? '' : k==='=' ? evalSafe(disp.value) : disp.value+k; });
    const runAi = () => {
      const q = document.getElementById('calcAiInput').value.trim().toLowerCase();
      const pct = q.match(/([\d.]+)\s*%\s*of\s*([\d.,]+)/);
      if (pct) { disp.value = Number(((parseFloat(pct[1])/100)*parseFloat(pct[2].replace(/,/g,''))).toFixed(2)).toString(); return; }
      disp.value = evalSafe(q);
    };
    document.getElementById('calcAiRun').onclick = runAi;

    // 3. Mechanical Bearing/Gear Upload Engine Overlay
    const overlay = document.createElement('div'); overlay.id = 'auditEngineOverlay';
    overlay.innerHTML = `<div class="engine-card">
      <svg viewBox="0 0 180 120" width="160" height="106" style="margin:0 auto;display:block;">
        <g class="gear-spin-cw">
          <circle cx="60" cy="60" r="34" fill="none" stroke="#14b8a6" stroke-width="6" stroke-dasharray="10 8"/>
          <circle cx="60" cy="60" r="22" fill="#0b1220" stroke="#2dd4bf" stroke-width="3"/>
          <circle cx="60" cy="60" r="7" fill="#2dd4bf"/>
        </g>
        <g class="gear-spin-ccw">
          <circle cx="122" cy="86" r="22" fill="none" stroke="#38bdf8" stroke-width="5" stroke-dasharray="8 6"/>
          <circle cx="122" cy="86" r="13" fill="#0b1220" stroke="#38bdf8" stroke-width="2.5"/>
          <circle cx="122" cy="86" r="5" fill="#38bdf8"/>
        </g>
      </svg>
      <div class="engine-title">Audit Engine Running…</div>
      <div class="engine-sub" id="engineStepText">Parsing schema &amp; bearings online</div>
      <div class="engine-bar"><div class="engine-bar-fill"></div></div>
    </div>`;
    document.body.appendChild(overlay);

    // 4. Larger Multi-Cursors That Follow Your Mouse After Upload Completes
    const cursors = [
      { id: 'fc1', label: '↗ AI Ensemble', x: 100, y: 100, lag: 0.14, ox: 22, oy: 18 },
      { id: 'fc2', label: '↗ IQR Engine',  x: 100, y: 100, lag: 0.09, ox: -28, oy: 38 },
      { id: 'fc3', label: '↗ Risk Scorer', x: 100, y: 100, lag: 0.055, ox: 34, oy: -26 },
    ].map(c => {
      const el = document.createElement('div');
      el.id = c.id; el.className = 'follow-cursor-badge'; el.textContent = c.label;
      document.body.appendChild(el);
      return { ...c, el };
    });

    let mx = window.innerWidth / 2, my = window.innerHeight / 2, followActive = false;
    document.addEventListener('mousemove', e => { mx = e.clientX; my = e.clientY; });
    function animCursors() {
      if (followActive) {
        cursors.forEach(c => {
          c.x += (mx + c.ox - c.x) * c.lag;
          c.y += (my + c.oy - c.y) * c.lag;
          c.el.style.transform = `translate(${c.x}px, ${c.y}px)`;
        });
      }
      requestAnimationFrame(animCursors);
    }
    animCursors();

    const activateFollow = () => {
      followActive = false;
      cursors.forEach(c => c.el.classList.add('active'));
      setTimeout(() => { followActive = false; cursors.forEach(c => c.el.classList.remove('active')); }, 12000);
    };

    if (!window.__finalFetchHook) {
      window.__finalFetchHook = true;
      const orig = window.fetch.bind(window);
      window.fetch = async (...args) => {
        const u = String(args[0] || '');
        const isAudit = u.includes('/api/upload') || u.includes('/api/audit');
        if (isAudit) overlay.classList.add('active');
        try { return await orig(...args); }
        finally {
          if (isAudit) setTimeout(() => { overlay.classList.remove('active'); activateFollow(); }, 250);
        }
      };
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();


// --- CLOCKWORK ENGINE OVERLAY ---
(function () {
  function upgradeClockworkGearEngine() {
    const card = document.querySelector('#auditEngineOverlay .engine-card');
    if (!card || card.dataset.clockwork) return;
    card.dataset.clockwork = '1';
    const title = card.querySelector('.engine-title');
    const sub = card.querySelector('.engine-sub');
    const bar = card.querySelector('.engine-bar');
    card.innerHTML = `
      <svg viewBox="0 0 220 156" width="210" height="148" style="margin:0 auto 8px;display:block;" aria-label="Clockwork Audit Engine">
        <defs>
          <radialGradient id="brassRing" cx="40%" cy="35%" r="70%">
            <stop offset="0%" stop-color="#f0d399"/>
            <stop offset="55%" stop-color="#b88a4a"/>
            <stop offset="100%" stop-color="#6b4a24"/>
          </radialGradient>
          <radialGradient id="bronzeRing" cx="40%" cy="35%" r="70%">
            <stop offset="0%" stop-color="#d7b07c"/>
            <stop offset="60%" stop-color="#8c6239"/>
            <stop offset="100%" stop-color="#4e351c"/>
          </radialGradient>
        </defs>
        <g class="cw-gear-1">
          <circle cx="90" cy="78" r="46" fill="none" stroke="url(#brassRing)" stroke-width="10" stroke-dasharray="11 6"/>
          <circle cx="90" cy="78" r="36" fill="none" stroke="url(#brassRing)" stroke-width="5"/>
          <circle cx="90" cy="78" r="14" fill="#1f1d1b" stroke="#e5c185" stroke-width="4"/>
          <line x1="90" y1="42" x2="90" y2="114" stroke="url(#brassRing)" stroke-width="4"/>
          <line x1="54" y1="78" x2="126" y2="78" stroke="url(#brassRing)" stroke-width="4"/>
          <circle cx="90" cy="78" r="5" fill="#f0d399"/>
        </g>
        <g class="cw-gear-2">
          <circle cx="152" cy="54" r="24" fill="none" stroke="url(#bronzeRing)" stroke-width="8" stroke-dasharray="8 5"/>
          <circle cx="152" cy="54" r="17" fill="#1f1d1b" stroke="#d7b07c" stroke-width="3"/>
          <line x1="152" y1="37" x2="152" y2="71" stroke="#b88a4a" stroke-width="3"/>
          <line x1="135" y1="54" x2="169" y2="54" stroke="#b88a4a" stroke-width="3"/>
          <circle cx="152" cy="54" r="4" fill="#f0d399"/>
        </g>
        <g class="cw-gear-3">
          <circle cx="146" cy="116" r="22" fill="none" stroke="#9ca3af" stroke-width="7" stroke-dasharray="7 5"/>
          <circle cx="146" cy="116" r="14" fill="#1f1d1b" stroke="#cbd5e1" stroke-width="2.5"/>
          <circle cx="146" cy="116" r="4.5" fill="#e2e8f0"/>
        </g>
      </svg>
    `;
    if (title) card.appendChild(title);
    if (sub) card.appendChild(sub);
    if (bar) card.appendChild(bar);
  }
  document.addEventListener('DOMContentLoaded', upgradeClockworkGearEngine);
  new MutationObserver(upgradeClockworkGearEngine).observe(document.body, { childList: true, subtree: true });
})();


// --- Force Hide Budget vs Actual & Variance Ledger ---
(function () {
  function killBudgetSection() {
    // Target any heading or element whose exact text is Budget vs Actual or Variance Ledger
    document.querySelectorAll('h1,h2,h3,h4,h5,div,span,p').forEach(el => {
      if (el.children.length > 1) return;
      const t = (el.textContent || '').trim();
      if (t === 'Budget vs Actual' || t === 'Department Budget vs Actual' || t === 'Variance Ledger') {
        // Hide the heading itself
        el.style.setProperty('display', 'none', 'important');
        // Also hide its closest card/section wrapper if it doesn't contain Audit Investigation
        let p = el.parentElement;
        while (p && p !== document.body) {
          const txt = p.textContent || '';
          if (txt.includes('Audit Investigation') || txt.includes('Workshop & FDP')) break;
          if (p.tagName === 'SECTION' || (p.className && /card|panel|box|section|budget|variance/i.test(String(p.className)))) {
            p.style.setProperty('display', 'none', 'important');
          }
          p = p.parentElement;
        }
        // Also hide the immediate next sibling if it holds the chart/table
        const nxt = el.nextElementSibling;
        if (nxt && !(nxt.textContent || '').includes('Audit Investigation')) {
          nxt.style.setProperty('display', 'none', 'important');
        }
      }
    });

    // Also hide the "Budget" sidebar link if present
    document.querySelectorAll('aside a, aside button, .sidebar a, .sidebar button').forEach(a => {
      if ((a.textContent || '').trim() === 'Budget') {
        a.style.setProperty('display', 'none', 'important');
      }
    });
  }
  killBudgetSection();
  document.addEventListener('DOMContentLoaded', killBudgetSection);
  setInterval(killBudgetSection, 400);
})();
