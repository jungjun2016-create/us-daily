/* US Market Daily — 프론트엔드 (빌드 산출 JSON을 읽어 렌더링) */
'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const S = { D: null, list: 'nh52', sort: { k: 'mc', d: -1 }, unit: 'usd', co: null, coTab: 'ann', bsMode: 'a', isArchive: false };
const PAL = ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263'];
const LISTS = [
  { k: 'nh52', n: '52주 신고가', cls: 'hi' }, { k: 'nh60', n: '60일 신고가', cls: 'hi' },
  { k: 'nl52', n: '52주 신저가', cls: 'lo' }, { k: 'nl60', n: '60일 신저가', cls: 'lo' }];

// ───────────────────────── 포맷
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const safeUrl = u => /^https?:\/\//i.test(u || '') ? esc(u) : '#';
const isNum = v => typeof v === 'number' && isFinite(v);
const nf = (v, d = 0) => isNum(v) ? v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }) : '–';
const cls = v => !isNum(v) ? 'dim' : v > 0 ? 'up' : v < 0 ? 'down' : 'flat';
const pct = (v, d = 1) => isNum(v) ? `<span class="${cls(v)}">${v > 0 ? '+' : ''}${v.toFixed(d)}%</span>` : '<span class="dim">–</span>';
const mult = v => v === 'neg' ? '<span class="dim">적자</span>' : isNum(v) ? (v >= 1000 ? '<span class="dim">>999</span>' : v.toFixed(1)) : '<span class="dim">–</span>';
const dyf = v => isNum(v) ? (v > 0 ? v.toFixed(2) + '%' : '<span class="dim">—</span>') : '<span class="dim">–</span>';
const themeName = k => (S.D && S.D.theme_names && S.D.theme_names[k]) || k || '';
function kst(iso, withDate = true) {
  if (!iso) return '';
  const d = new Date(iso); if (isNaN(d)) return '';
  const k = new Date(d.getTime() + 9 * 3600e3);
  const p = n => String(n).padStart(2, '0');
  return (withDate ? `${p(k.getUTCMonth() + 1)}/${p(k.getUTCDate())} ` : '') + `${p(k.getUTCHours())}:${p(k.getUTCMinutes())}`;
}
function spark(arr, w = 92, h = 22) {
  if (!arr || arr.length < 2) return '';
  const mn = Math.min(...arr), mx = Math.max(...arr), r = (mx - mn) || 1;
  const pts = arr.map((v, i) => `${(i / (arr.length - 1) * (w - 2) + 1).toFixed(1)},${(h - 2 - (v - mn) / r * (h - 4)).toFixed(1)}`).join(' ');
  const c = arr[arr.length - 1] >= arr[0] ? 'var(--up)' : 'var(--down)';
  return `<svg class="sp" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true"><polyline fill="none" stroke="${c}" stroke-width="1.5" points="${pts}"/></svg>`;
}

// ───────────────────────── 데이터 로드
async function getJSON(u) {
  const r = await fetch(u + (u.includes('?') ? '&' : '?') + 'v=' + Date.now(), { cache: 'no-store' });
  if (!r.ok) throw new Error(r.status + ' ' + u);
  return r.json();
}
async function load(date) {
  try {
    S.D = date ? await getJSON(`data/archive/${date}.json`) : await getJSON('data/latest.json');
    S.isArchive = !!date;
  } catch (e) {
    $('#meta').innerHTML = `<span class="up">데이터를 불러오지 못했습니다: ${esc(e.message)}</span>`;
    return;
  }
  renderAll();
}
async function loadArchiveIndex(latestSession) {
  const first = `<option value="">최신 리포트${latestSession ? ` (${esc(latestSession)} 세션)` : ''}</option>`;
  try {
    const j = await getJSON('data/archive/index.json');
    // 최신과 같은 세션은 목록에서 뺀다 (같은 내용이 두 번 보이지 않도록)
    $('#arch').innerHTML = first + (j.dates || []).filter(d => d !== latestSession).map(d => `<option value="${esc(d)}">${esc(d)} 세션</option>`).join('');
  } catch (e) { $('#arch').innerHTML = first; }
  $('#arch').value = '';
}

// ───────────────────────── 상단
function renderMeta() {
  const m = S.D.meta;
  const built = new Date(m.built);
  const ageH = (Date.now() - built.getTime()) / 3600e3;
  $('#meta').innerHTML = [
    `<span>기준 세션 <b>${esc(m.session)}</b> (미 동부) ${m.intraday ? '<span class="pill g">장중 스냅샷</span>' : '마감'}</span>`,
    `<span>갱신 <b>${kst(m.built)} KST</b>${S.isArchive ? '' : ` · ${ageH < 1 ? Math.round(ageH * 60) + '분' : ageH.toFixed(1) + '시간'} 전`}</span>`,
    `<span>원/달러 <b>${nf(m.fx, 1)}</b></span>`,
    `<span>유니버스 <b>나스닥 시총 $${(m.min_mcap / 1e9).toFixed(0)}B+ ${nf(m.universe_n)}종목</b></span>`,
  ].join('');
  const b = $('#banner');
  b.className = 'banner';
  if (S.isArchive) { b.className = 'banner warn'; b.textContent = `과거 리포트(${m.session} 세션)를 보고 있습니다. 상세 재무는 현재 캐시 기준입니다.`; return; }
  const nowKst = new Date(Date.now() + 9 * 3600e3);
  const todayMorning = Date.UTC(nowKst.getUTCFullYear(), nowKst.getUTCMonth(), nowKst.getUTCDate(), 7, 40) - 9 * 3600e3;
  const wd = nowKst.getUTCDay(); // KST 화~토 아침 = 미국 월~금 세션 직후
  const shouldBeFresh = Date.now() > todayMorning && wd >= 2 && wd <= 6;
  if (ageH > 30 || (shouldBeFresh && built.getTime() < todayMorning - 2 * 3600e3)) {
    b.className = 'banner bad';
    b.innerHTML = `⚠ 자동 갱신이 지연되고 있습니다 — 마지막 갱신 ${kst(m.built)} KST. ` +
      (m.repo ? `<a href="https://github.com/${esc(m.repo)}/actions" target="_blank" rel="noopener">Actions 실행 기록 확인</a>` : '');
  } else if (m.degraded) {
    b.className = 'banner warn';
    b.innerHTML = '일부 데이터 소스가 실패해 대체 데이터를 사용했습니다. 하단 「데이터 상태」를 확인하세요.' +
      (m.status && m.status.errors ? ' — ' + esc(m.status.errors.join(' / ')) : '');
  }
}
function renderIdx() {
  $('#idx').innerHTML = (S.D.indices || []).map(x => {
    const dec = x.s === '^TNX' || x.s === '^VIX' ? 2 : (x.p > 1000 ? 0 : 2);
    return `<div class="ix"><div class="k">${esc(x.n)}</div><div class="v">${nf(x.p, dec)}${x.stale ? ' <span class="dim">*</span>' : ''}</div><div class="c">${pct(x.ch, 2)}</div></div>`;
  }).join('');
}
function renderKPIs() {
  const c = S.D.counts || {}, b = S.D.breadth || {};
  const k = (key, label, sub, color) => `<button class="kpi" data-list="${key}"><span class="k">${label}</span><span class="v ${color}">${nf(c[key])}</span><span class="s">${sub}</span></button>`;
  $('#kpis').innerHTML = k('nh52', '52주 신고가', '직전 251거래일 고가 돌파', 'up') + k('nh60', '60일 신고가', '직전 59거래일 고가 돌파', 'up') +
    k('nl52', '52주 신저가', '직전 251거래일 저가 이탈', 'down') + k('nl60', '60일 신저가', '직전 59거래일 저가 이탈', 'down') +
    `<div class="kpi" style="cursor:default"><span class="k">상승 / 하락 종목</span><span class="v"><span class="up">${nf(b.adv)}</span> <span class="dim" style="font-size:16px">/</span> <span class="down">${nf(b.dec)}</span></span><span class="s">유니버스 내 등락</span></div>`;
  $$('.kpi[data-list]').forEach(el => el.onclick = () => { setList(el.dataset.list); $('#sec-lists').scrollIntoView(); });
}

// ───────────────────────── 리스트
function setList(k) { S.list = k; renderTabs(); renderTable(); }
function renderTabs() {
  const c = S.D.counts || {};
  $('#tabs').innerHTML = LISTS.map(l => `<button class="tab ${l.cls} ${S.list === l.k ? 'on' : ''}" data-k="${l.k}">${l.n}<b>${nf(c[l.k])}</b></button>`).join('');
  $$('#tabs .tab').forEach(b => b.onclick = () => setList(b.dataset.k));
  $('#ex52wrap').style.display = S.list.endsWith('60') ? '' : 'none';
}
const COLS = [
  { k: 'i', n: '#', num: 1 }, { k: 't', n: '종목', s: 1 }, { k: 'th', n: '테마', s: 1 },
  { k: 'mck', n: '시가총액(억원)', s: 1, num: 1 }, { k: 'pe', n: 'PER', s: 1, num: 1 }, { k: 'fpe', n: 'FW PER', s: 1, num: 1 },
  { k: 'dy', n: '배당수익률', s: 1, num: 1 }, { k: 'c', n: '종가($)', s: 1, num: 1 }, { k: 'ch', n: '1D', s: 1, num: 1 },
  { k: 'r1m', n: '1M', s: 1, num: 1 }, { k: 'ytd', n: 'YTD', s: 1, num: 1 }, { k: 'offhi', n: '52주고점比', s: 1, num: 1 },
  { k: 'sp', n: '60일 추이' }];
function sortVal(r, k) {
  const v = r[k];
  if (k === 't' || k === 'th') return String(k === 'th' ? themeName(v) : v);
  if (v === 'neg') return S.sort.d > 0 ? 1e12 : -1e12;
  return isNum(v) ? v : (S.sort.d > 0 ? 1e13 : -1e13);
}
function filtered() {
  let rows = ((S.D.lists || {})[S.list] || []).slice();
  const q = $('#q').value.trim().toLowerCase(), th = $('#fTheme').value, cap = +$('#fCap').value;
  if (q) rows = rows.filter(r => r.t.toLowerCase().includes(q) || (r.n || '').toLowerCase().includes(q));
  if (th) rows = rows.filter(r => r.th === th);
  if (cap) rows = rows.filter(r => (r.mc || 0) >= cap);
  if (S.list.endsWith('60') && $('#ex52').checked) rows = rows.filter(r => !(S.list === 'nh60' ? r.b52h : r.b52l));
  const { k, d } = S.sort;
  rows.sort((a, b) => { const x = sortVal(a, k), y = sortVal(b, k); return (x > y ? 1 : x < y ? -1 : 0) * d; });
  return rows;
}
function renderTable() {
  const rows = filtered();
  const head = '<thead><tr>' + COLS.map(c => `<th class="${c.num ? 'n' : ''} ${c.s ? 's' : ''} ${S.sort.k === c.k ? (S.sort.d > 0 ? 'asc' : 'desc') : ''}" data-k="${c.k}">${c.n}</th>`).join('') + '</tr></thead>';
  const body = rows.map((r, i) => `<tr class="rw" tabindex="0" data-t="${esc(r.t)}">
    <td class="n dim">${i + 1}</td>
    <td><span class="tk">${esc(r.t)}</span> <span class="nm" title="${esc(r.n)}">${esc(r.n)}</span>${r.young ? '<span class="pill" title="상장 1년 미만 — 상장 이후 고가/저가 기준">상장&lt;1Y</span>' : ''}${r.ax ? '<span class="pill g" title="일봉 이력 부족 — TradingView 52주/3개월 고저 기준 근사">근사</span>' : ''}${S.list.endsWith('60') && (S.list === 'nh60' ? r.b52h : r.b52l) ? '<span class="pill ' + (S.list === 'nh60' ? 'u' : 'd') + '">52주</span>' : ''}${(r.nx || []).length ? '<span class="pill" title="관련 헤드라인 있음">뉴스</span>' : ''}</td>
    <td><span class="th-chip">${esc(themeName(r.th))}</span></td>
    <td class="n">${nf(r.mck)}</td><td class="n">${mult(r.pe)}</td><td class="n">${mult(r.fpe)}</td><td class="n">${dyf(r.dy)}</td>
    <td class="n">${nf(r.c, 2)}</td><td class="n">${pct(r.ch)}</td><td class="n">${pct(r.r1m)}</td><td class="n">${pct(r.ytd)}</td>
    <td class="n">${pct(r.offhi)}</td><td>${spark(r.sp)}</td></tr>`).join('');
  $('#tbl').innerHTML = head + '<tbody>' + (body || `<tr><td colspan="${COLS.length}" class="empty">해당 종목이 없습니다</td></tr>`) + '</tbody>';
  $('#rowCount').textContent = `${rows.length}종목 표시`;
  $$('#tbl th.s').forEach(th => th.onclick = () => {
    const k = th.dataset.k;
    S.sort = S.sort.k === k ? { k, d: -S.sort.d } : { k, d: (k === 't' || k === 'th' || k === 'pe' || k === 'fpe') ? 1 : -1 };
    renderTable();
  });
  bindRows($('#tbl'));
}
function bindRows(root) {
  $$('tr.rw', root).forEach(tr => {
    tr.onclick = () => openDetail(tr.dataset.t);
    tr.onkeydown = e => { if (e.key === 'Enter') openDetail(tr.dataset.t); };
  });
}
function renderMovers() {
  const mk = (rows, title) => `<thead><tr><th>${title}</th><th>테마</th><th class="n">시총(억원)</th><th class="n">1D</th><th class="n">1M</th><th class="n">FW PER</th></tr></thead><tbody>` +
    rows.map(r => `<tr class="rw" tabindex="0" data-t="${esc(r.t)}"><td><span class="tk">${esc(r.t)}</span> <span class="nm" style="max-width:170px">${esc(r.n)}</span></td><td><span class="th-chip">${esc(themeName(r.th))}</span></td><td class="n">${nf(r.mck)}</td><td class="n">${pct(r.ch)}</td><td class="n">${pct(r.r1m)}</td><td class="n">${mult(r.fpe)}</td></tr>`).join('') + '</tbody>';
  const mv = S.D.movers || { up: [], dn: [] };
  $('#mvUp').innerHTML = mk(mv.up || [], '급등'); $('#mvDn').innerHTML = mk(mv.dn || [], '급락');
  bindRows($('#mvUp')); bindRows($('#mvDn'));
}

// ───────────────────────── 섹터 이슈
const STANCE = { '강세': 'bull', '약세': 'bear', '혼조': 'mix' };
function rowOf(t) {
  const D = S.D; if (!D) return null;
  for (const k of Object.keys(D.lists || {})) { const r = D.lists[k].find(x => x.t === t); if (r) return r; }
  for (const k of Object.keys(D.movers || {})) { const r = D.movers[k].find(x => x.t === t); if (r) return r; }
  for (const th of D.themes || []) { const r = (th.top_d || []).find(x => x.t === t); if (r) return Object.assign({ th: th.key }, r); }
  return null;
}
function etfStats(t) {
  if (!t) return '';
  const e = t.etf || {};
  return `<div class="stats">${t.etf_s ? `<span>${esc(t.etf_s)} 1D ${pct(e.d1)} · 1W ${pct(e.w1)} · 1M ${pct(e.m1)}</span>` : ''}
    <span>상승/하락 <b class="up">${t.adv}</b>/<b class="down">${t.dec}</b></span>
    <span>52주 신고/신저 <b class="up">${t.nh52}</b>/<b class="down">${t.nl52}</b></span>
    <span>60일 <b class="up">${t.nh60}</b>/<b class="down">${t.nl60}</b></span></div>`;
}
function newsLines(idxs, n = 4) {
  const N = S.D.news || [];
  const items = (idxs || []).map(i => N[i]).filter(Boolean).slice(0, n);
  if (!items.length) return '';
  return `<div class="nl">${items.map(x => `<div><span class="dim">${esc(x.s)} ${kst(x.ts)}</span> · <a href="${safeUrl(x.u)}" target="_blank" rel="noopener">${esc(x.t)}</a></div>`).join('')}</div>`;
}
function stockChip(t, note) {
  const r = rowOf(t);
  return `<li><span class="chip" data-t="${esc(t)}">${esc(t)} ${r ? pct(r.ch) : ''}</span> ${note ? esc(note) : (r ? `<span class="dim">${esc(r.n)}</span>` : '')}</li>`;
}
function autoCards(list) {
  const N = S.D.news || [];
  return list.map(t => {
      const st = STANCE[t.stance] || 'mix', e = t.etf || {};
      const tops = (t.top || []).slice(0, 5).map(tk => {
        const hit = N.find(x => (x.tick || []).includes(tk));
        return stockChip(tk, hit ? hit.t : '');
      }).join('');
      const lines = [];
      if (t.etf_s && isNum(e.w1)) lines.push(`테마 ETF ${esc(t.etf_s)} 1주 ${pct(e.w1)}, 1개월 ${pct(e.m1)}`);
      if (isNum(t.avg)) lines.push(`유니버스 ${t.n}종목 시총가중 1D ${pct(t.avg)} (상승 ${t.adv} / 하락 ${t.dec})`);
      if (t.nh52 + t.nl52 + t.nh60 + t.nl60) lines.push(`52주 신고가 ${t.nh52} · 신저가 ${t.nl52} / 60일 신고가 ${t.nh60} · 신저가 ${t.nl60}`);
      return `<article class="tc ${st}"><div class="top"><span class="nm2">${esc(t.name)}</span><span class="stance ${st}">${esc(t.stance)}</span></div>
        <ul>${lines.map(l => `<li>${l}</li>`).join('')}</ul>
        ${tops ? `<div><div class="dim" style="font-size:11.5px;margin-bottom:3px">변동 큰 종목 · 관련 헤드라인</div><ul style="list-style:none;padding:0;display:flex;flex-direction:column;gap:4px">${tops}</ul></div>` : ''}
        ${newsLines(t.news, 4)}</article>`;
  }).join('');
}
function renderThemes() {
  const D = S.D, B = D.brief, TQ = Object.fromEntries((D.themes || []).map(t => [t.key, t]));
  const tag = $('#briefTag');
  let html = '', cards = '';
  if (B && B.themes) {
    tag.innerHTML = `<span class="src-tag ai">Claude 요약 · 웹검색·뉴스 근거</span> <span class="dim">${esc(D.meta.llm_note || '')}</span>`;
    const src = B.sources || [];
    const refs = arr => (arr || []).filter(i => src[i]).map(i => `<sup class="r"><a href="${safeUrl(src[i].url)}" target="_blank" rel="noopener" title="${esc(src[i].title)}">[${i + 1}]</a></sup>`).join('');
    if (B.market) {
      html = `<div class="brief"><div class="hl">${esc(B.market.headline)}</div><ul>${(B.market.bullets || []).map(b => `<li>${esc(b)}</li>`).join('')}</ul>
        ${(B.watch || []).length ? `<div style="margin-top:10px;font-size:12.5px;color:var(--muted)"><b style="color:var(--gold)">체크포인트</b> · ${B.watch.map(esc).join(' · ')}</div>` : ''}</div>`;
    }
    cards = (B.themes || []).map(t => {
      const q = TQ[t.key], st = STANCE[t.stance] || 'mix';
      return `<article class="tc ${st}"><div class="top"><span class="nm2">${esc(t.name || themeName(t.key))}</span><span class="stance ${st}">${esc(t.stance || '혼조')}</span></div>
        <div class="ttl">${esc(t.title || '')}</div>${etfStats(q)}
        ${t.summary ? `<div class="sum">${esc(t.summary)}${refs(t.summary_src)}</div>` : ''}
        ${(t.reasons || []).length ? `<ul>${t.reasons.map(r => `<li>${esc(r.text)}${refs(r.src)}</li>`).join('')}</ul>` : ''}
        ${(t.stocks || []).length ? `<div><div class="dim" style="font-size:11.5px;margin-bottom:3px">특징 종목</div><ul style="list-style:none;padding:0;display:flex;flex-direction:column;gap:4px">${t.stocks.map(s => stockChip(s.t, s.note)).join('')}</ul></div>` : ''}
        ${t.social ? `<div class="so">💬 ${esc(t.social)}</div>` : ''}
        ${q ? newsLines(q.news, 3) : ''}</article>`;
    }).join('');
    const covered = new Set((B.themes || []).map(t => t.key));
    const rest = (D.themes || []).filter(t => t.key !== 'other' && !covered.has(t.key)).slice(0, Math.max(0, 12 - covered.size));
    if (rest.length) cards += autoCards(rest);
    if (src.length) {
      html += `<details class="st" style="margin-top:10px"><summary>출처 ${src.length}건</summary><div style="font-family:var(--sans)">${src.map((s, i) => `<div>[${i + 1}] <a href="${safeUrl(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a> <span class="dim">${esc(s.outlet || '')}</span></div>`).join('')}</div></details>`;
    }
  } else {
    tag.innerHTML = `<span class="src-tag auto">자동 집계 · ETF 수익률·신고가 분포·헤드라인 매칭</span>`;
    html = `<div class="note">Claude 요약이 꺼져 있어 수치와 헤드라인 매칭으로 정리했습니다. 주목도(ETF 수익률·신고/신저가 순증·시총가중 등락) 순입니다.</div>`;
    cards = autoCards((D.themes || []).filter(t => t.key !== 'other').slice(0, 12));
  }
  $('#brief').innerHTML = html;
  $('#themes').innerHTML = cards || '<div class="empty">섹터 데이터가 없습니다</div>';
  $$('#themes .chip[data-t]').forEach(c => c.onclick = () => openDetail(c.dataset.t));
}
function renderEtf() {
  const T = (S.D.themes || []).filter(t => t.key !== 'other');
  const head = `<thead><tr><th>테마</th><th>ETF</th><th class="n">1D</th><th class="n">1W</th><th class="n">1M</th><th class="n">3M</th><th class="n">YTD</th><th>60일</th><th class="n">종목수</th><th class="n">상승/하락</th><th class="n">52주 신고/신저</th><th class="n">60일 신고/신저</th><th class="n">시총가중 1D</th><th>자동 판단</th></tr></thead>`;
  const body = T.map(t => {
    const e = t.etf || {}, st = STANCE[t.stance] || 'mix';
    return `<tr><td>${esc(t.name)}</td><td class="tk">${esc(t.etf_s || '')}</td><td class="n">${pct(e.d1)}</td><td class="n">${pct(e.w1)}</td><td class="n">${pct(e.m1)}</td><td class="n">${pct(e.m3)}</td><td class="n">${pct(e.ytd)}</td>
      <td>${spark(e.spark, 80, 20)}</td><td class="n">${t.n}</td><td class="n"><span class="up">${t.adv}</span>/<span class="down">${t.dec}</span></td>
      <td class="n"><span class="up">${t.nh52}</span>/<span class="down">${t.nl52}</span></td><td class="n"><span class="up">${t.nh60}</span>/<span class="down">${t.nl60}</span></td>
      <td class="n">${pct(t.avg, 2)}</td><td><span class="stance ${st}">${esc(t.stance)}</span></td></tr>`;
  }).join('');
  const ex = (S.D.etfs_extra || []).map(e => `<tr><td class="dim">${esc(e.n)}</td><td class="tk">${esc(e.s)}</td><td class="n">${pct(e.d1)}</td><td class="n">${pct(e.w1)}</td><td class="n">${pct(e.m1)}</td><td class="n">${pct(e.m3)}</td><td class="n">${pct(e.ytd)}</td><td>${spark(e.spark, 80, 20)}</td><td colspan="6"></td></tr>`).join('');
  $('#etfTbl').innerHTML = head + '<tbody>' + body + (ex ? `<tr><td colspan="14" class="dim" style="background:var(--surf2);font-size:11.5px">시장 참고 ETF</td></tr>` + ex : '') + '</tbody>';
}
function renderSocial() {
  const so = S.D.social || {};
  const ape = (so.ape || []).slice(0, 15);
  let h = '';
  if (ape.length) {
    h += `<h3>Reddit 언급 상위 <span class="src-tag">ApeWisdom · 24h</span></h3><div class="scroll" style="margin-bottom:14px"><table><thead><tr><th class="n">#</th><th>티커</th><th class="n">언급</th><th class="n">24h 전</th><th class="n">변화</th></tr></thead><tbody>` +
      ape.map(x => { const ch = x.m0 ? (x.m / x.m0 - 1) * 100 : null; return `<tr class="${rowOf(x.t) ? 'rw' : ''}" data-t="${esc(x.t)}"><td class="n dim">${x.rk}</td><td><span class="tk">${esc(x.t)}</span> <span class="nm" style="max-width:150px">${esc(x.n)}</span></td><td class="n">${nf(x.m)}</td><td class="n dim">${nf(x.m0)}</td><td class="n">${pct(ch, 0)}</td></tr>`; }).join('') + '</tbody></table></div>';
  }
  if ((so.posts || []).length) {
    h += `<h3>Reddit 인기글 <span class="src-tag">r/wallstreetbets · r/stocks · r/investing</span></h3><div style="display:flex;flex-direction:column;gap:5px;font-size:12.5px;margin-bottom:14px">` +
      so.posts.slice(0, 12).map(p => `<div><span class="dim">r/${esc(p.sub)}${isNum(p.sc) ? ' · ▲' + nf(p.sc) : ''}</span> <a href="${safeUrl(p.u)}" target="_blank" rel="noopener">${esc(p.t)}</a></div>`).join('') + '</div>';
  }
  if ((so.st || []).length) {
    h += `<h3>StockTwits 트렌딩</h3><div class="chips" style="margin-bottom:10px">${so.st.map(x => `<span class="chip" ${rowOf(x.t) ? `data-t="${esc(x.t)}"` : ''} title="${esc(x.n || '')}">${esc(x.t)}</span>`).join('')}</div>`;
  }
  h += `<div class="note">X(트위터)는 공개 API가 막혀 있어 직접 수집하지 않습니다. Claude 요약이 켜져 있으면 웹검색에서 확인된 X 반응만 섹터 카드의 💬 항목에 들어갑니다.</div>`;
  $('#social').innerHTML = h || '<div class="empty">소셜 데이터 수집 실패</div>';
  bindRows($('#social'));
  $$('#social .chip[data-t]').forEach(c => c.onclick = () => openDetail(c.dataset.t));
}
function renderNews() {
  const N = S.D.news || [];
  const srcs = [...new Set(N.map(x => x.s))].sort();
  const fs = $('#fSrc'), cur = fs.value;
  fs.innerHTML = '<option value="">전체 출처</option>' + srcs.map(s => `<option ${s === cur ? 'selected' : ''}>${esc(s)}</option>`).join('');
  const ft = $('#fNTheme'), curT = ft.value;
  ft.innerHTML = '<option value="">전체 테마</option>' + Object.entries(S.D.theme_names || {}).map(([k, v]) => `<option value="${k}" ${k === curT ? 'selected' : ''}>${esc(v)}</option>`).join('');
  const draw = () => {
    const s = fs.value, t = ft.value;
    const rows = N.filter(x => (!s || x.s === s) && (!t || (x.th || []).includes(t))).slice(0, 120);
    $('#news').innerHTML = rows.map(x => `<div class="nw"><div class="w"><b>${esc(x.s)}</b>${kst(x.ts)}</div><div><a href="${safeUrl(x.u)}" target="_blank" rel="noopener">${esc(x.t)}</a>
      ${(x.tick || []).length ? ' ' + x.tick.map(tk => `<span class="chip" data-t="${esc(tk)}">${esc(tk)}</span>`).join(' ') : ''}</div></div>`).join('') || '<div class="empty">헤드라인이 없습니다</div>';
    $$('#news .chip[data-t]').forEach(c => c.onclick = () => openDetail(c.dataset.t));
  };
  fs.onchange = ft.onchange = draw;
  draw();
  $('#newsNote').textContent = N.length ? `최근 36시간 ${N.length}건 · Bloomberg·CNBC·MarketWatch·Yahoo·Google News` : '';
}
function renderFoot() {
  const m = S.D.meta, st = m.status || {};
  $('#foot').innerHTML = `
  <div><b>정의</b> · 52주 신고가 = 당일 고가가 직전 251거래일 고가를 초과 / 60일 신고가 = 직전 59거래일 고가 초과 (신저가는 저가 기준). 일봉 이력이 부족한 종목은 TradingView 52주·3개월 고저로 근사하며 「근사」로 표시합니다.
  60일 탭은 기본으로 52주 신고·신저가 종목을 빼고 보여줍니다.</div>
  <div><b>밸류에이션</b> · PER = TTM(TradingView→Yahoo), FW PER = 차기 회계연도 컨센서스 EPS 기준(Yahoo), 배당수익률 = 연환산 배당/주가. 시가총액(억원) = 시총(USD) × 당일 원/달러.</div>
  <div><b>재무제표</b> · SEC EDGAR XBRL(10-K/10-Q) 원문 수치를 PC 수집기로 받아 우선 사용(2020년~, 4분기는 연간−1~3분기 차감 †, 사업부문은 10-K 부문 공시). 아직 수집 전이거나 외국 기업(20-F 등)은 Yahoo Finance(최근 4년·5분기).</div>
  <div><b>출처</b> · TradingView 스캐너, Yahoo Finance, SEC EDGAR, Bloomberg·CNBC·MarketWatch·Investing.com·Seeking Alpha RSS, Google News, ApeWisdom(Reddit), StockTwits${m.llm ? ', Claude(Anthropic API, 웹검색)' : ''}.
  <span class="src-tag ai">Claude 요약</span> 표시는 AI가 출처를 근거로 정리한 문장이며, 나머지 수치는 원천 데이터 그대로입니다.</div>
  <details class="st" style="margin-top:8px"><summary>데이터 상태 (빌드 ${m.elapsed}s${m.run && m.repo ? ` · <a href="https://github.com/${esc(m.repo)}/actions/runs/${esc(m.run)}" target="_blank" rel="noopener">실행 로그</a>` : ''})</summary>
  <div>${Object.entries(st).map(([k, v]) => `${esc(k)}: ${esc(Array.isArray(v) ? v.join(' / ') : v)}`).join('<br>')}</div></details>
  <div id="secRun" style="margin-top:6px"></div>
  <div style="margin-top:8px">매일 06:35 KST(예비 07:05) 자동 갱신. 투자 판단의 참고 자료이며 정확성을 보장하지 않습니다.</div>`;
}
function renderThemeFilter() {
  const sel = $('#fTheme'), cur = sel.value;
  const present = new Set(Object.values(S.D.lists || {}).flat().map(r => r.th));
  sel.innerHTML = '<option value="">전체 테마</option>' + Object.entries(S.D.theme_names || {}).filter(([k]) => present.has(k)).map(([k, v]) => `<option value="${k}" ${k === cur ? 'selected' : ''}>${esc(v)}</option>`).join('');
}
function renderAll() {
  renderMeta(); renderIdx(); renderKPIs(); renderThemeFilter(); renderTabs(); renderTable(); renderMovers();
  renderThemes(); renderEtf(); renderSocial(); renderNews(); renderFoot(); loadSecIndex();
  $('#listNote').textContent = '행을 누르면 비즈니스 모델·손익·사업부문·재무상태가 열립니다';
}

// ───────────────────────── 상세 패널
function unitInfo() {
  const c = S.co || {}, cur = c.cur || 'USD';
  if (S.unit === 'krw' && cur === 'USD') return { f: v => v * S.D.meta.fx / 1e8, lab: '억원 (현재 환율 환산)', d: 0 };
  return { f: v => v / 1e6, lab: `백만 ${cur}`, d: 0 };
}
function money(v, U) {
  if (!isNum(v)) return '<span class="dim">–</span>';
  const x = U.f(v), d = Math.abs(x) < 10 ? 1 : 0;
  return x < 0 ? `<span class="down">(${nf(-x, d)})</span>` : nf(x, d);
}
function yoyCell(cur, prev) {
  if (!isNum(cur) || !isNum(prev)) return '<span class="dim">–</span>';
  if (prev > 0 && cur > 0) return pct((cur / prev - 1) * 100);
  if (prev <= 0 && cur > 0) return '<span class="up">흑전</span>';
  if (prev > 0 && cur <= 0) return '<span class="down">적전</span>';
  return '<span class="dim">적지</span>';
}
function marginCell(a, b) { return isNum(a) && isNum(b) && b > 0 ? `<span class="dim">${(a / b * 100).toFixed(1)}%</span>` : '<span class="dim">–</span>'; }
const IS_ROWS = [['rev', '매출액', 'v', 'em'], ['rev', 'YoY', 'yoy'], ['gp', '매출총이익', 'v'], ['gp', 'GPM', 'm'],
  ['op', '영업이익', 'v', 'em sep'], ['op', 'YoY', 'yoy'], ['op', 'OPM', 'm'], ['pbt', '세전이익', 'v', 'sep'],
  ['ni', '순이익(지배)', 'v', 'em sep'], ['ni', 'YoY', 'yoy'], ['ni', 'NPM', 'm'], ['eps', 'EPS(희석, $)', 'eps', 'sep'], ['eps', 'YoY', 'yoy'],
  ['rnd', '연구개발비', 'v', 'sep'], ['sga', '판매관리비', 'v']];
function prevQLabel(l) { const m = /^(\d)Q(\d\d)$/.exec(l); return m ? `${m[1]}Q${String(+m[2] - 1).padStart(2, '0')}` : null; }
function isTable(T, mode) {
  if (!T || !T.cols || !T.cols.length) return '<div class="empty">손익 데이터가 없습니다</div>';
  const U = unitInfo(), R = T.rows || {}, cols = T.cols;
  const idxOf = {}; cols.forEach((c, i) => idxOf[c] = i);
  const show = cols.map((c, i) => i).filter(i => mode === 'a' ? +cols[i].slice(2) >= 2020 : +cols[i].slice(2) >= 20);
  const prevIdx = i => mode === 'a' ? idxOf['FY' + (+cols[i].slice(2) - 1)] : idxOf[prevQLabel(cols[i])];
  const der = T.der || {};
  let h = `<table class="ft"><thead><tr><th>${esc(U.lab)}</th>${show.map(i => `<th class="n" title="${esc((T.ends || [])[i] || '')} 종료">${esc(cols[i])}</th>`).join('')}</tr></thead><tbody>`;
  for (const [k, lab, typ, cl] of IS_ROWS) {
    if (!R[k]) continue;
    if (typ === 'm' && !R.rev) continue;
    const sub = typ === 'yoy' || typ === 'm';
    h += `<tr class="${sub ? 'sub' : ''} ${cl || ''}"><td>${lab}</td>` + show.map(i => {
      const v = R[k][i];
      if (typ === 'v') return `<td class="n">${money(v, U)}${der[k] && der[k][i] ? '<span class="der" title="연간−1~3분기 차감 등으로 산출">†</span>' : ''}</td>`;
      if (typ === 'eps') return `<td class="n">${isNum(v) ? (v < 0 ? `<span class="down">(${(-v).toFixed(2)})</span>` : v.toFixed(2)) : '<span class="dim">–</span>'}${der[k] && der[k][i] ? '<span class="der">†</span>' : ''}</td>`;
      if (typ === 'yoy') { const p = prevIdx(i); return `<td class="n">${yoyCell(v, p != null ? R[k][p] : null)}</td>`; }
      if (typ === 'm') return `<td class="n">${marginCell(v, R.rev[i])}</td>`;
      return '<td></td>';
    }).join('') + '</tr>';
  }
  return h + '</tbody></table>';
}
function bsTable(T) {
  if (!T || !T.cols || !T.cols.length) return '<div class="empty">재무상태표 데이터가 없습니다</div>';
  const U = unitInfo(), R = T.rows, mode = S.bsMode;
  const show = T.cols.map((c, i) => i).filter(i => mode === 'a' ? +T.cols[i].slice(2) >= 2020 : +T.cols[i].slice(2) >= 20);
  const fin = ['finance'].includes((S.co || {}).th);
  const rows = [['assets', '자산총계', 'em'], ['liab', '부채총계'], ['eq', '자본총계(지배)', 'em'], ['_dr', '부채비율', 'sub'],
    ['cash', '현금·단기투자', 'sep'], ['debt', '총차입금'], ['netdebt', '순차입금 (−: 순현금)', 'em']];
  let h = `<table class="ft"><thead><tr><th>${esc(U.lab)}</th>${show.map(i => `<th class="n" title="${esc(T.ends[i])}">${esc(T.cols[i])}</th>`).join('')}</tr></thead><tbody>`;
  for (const [k, lab, cl] of rows) {
    h += `<tr class="${cl || ''}"><td>${lab}</td>` + show.map(i => {
      if (k === '_dr') { const l = R.liab[i], e = R.eq[i]; return `<td class="n">${isNum(l) && isNum(e) && e > 0 ? (l / e * 100).toFixed(0) + '%' : '<span class="dim">–</span>'}</td>`; }
      const v = R[k][i];
      if (k === 'netdebt' && isNum(v)) return `<td class="n">${v < 0 ? `<span class="down">순현금 ${nf(-U.f(v))}</span>` : `<span class="up">${nf(U.f(v))}</span>`}</td>`;
      if (k === 'debt' && T.nodebt && T.nodebt[i]) return `<td class="n"><span class="dim" title="차입금 계정 미보고 → 0으로 간주">0*</span></td>`;
      return `<td class="n">${money(v, U)}</td>`;
    }).join('') + '</tr>';
  }
  h += '</tbody></table>';
  h += `<div class="note" style="margin-top:6px">총차입금 = 장·단기 차입금·사채·CP(리스부채 제외). 순차입금 = 총차입금 − 현금·단기투자.${fin ? ' <b style="color:var(--warn)">금융업은 예금·조달 구조상 순차입금 의미가 제한적입니다.</b>' : ''} * 차입금 계정이 없는 기간은 0으로 간주.</div>`;
  return h;
}
function segView(seg) {
  if (!seg || seg.none || !seg.items || !seg.items.length) return '<div class="empty">10-K XBRL에 사업부문 매출 공시가 없거나 단일 부문입니다.</div>';
  const U = unitInfo(), cols = seg.cols, n = cols.length, li = n - 1;
  // 합계성 항목(Product 전체, Subtotal, 한 항목이 회사 매출의 90% 이상 등)은 구성비 계산에서 뺀다
  const A = (S.co && S.co.annual) || {}, aIdx = {}; (A.cols || []).forEach((c, i) => aIdx[c] = i);
  const coRev = c => { const i = aIdx[c]; return i != null && A.rows && A.rows.rev ? A.rows.rev[i] : null; };
  const isAgg = (it, i) => /subtotal|total|합계|소계/i.test(it.name) ||
    (seg.items.length > 2 && isNum(it.rev[i]) && isNum(coRev(cols[i])) && coRev(cols[i]) > 0 && it.rev[i] >= 0.9 * coRev(cols[i]));
  seg.items.forEach(it => { it._agg = cols.some((c, i) => isAgg(it, i)); });
  const pos = seg.items.filter(it => !it._agg && isNum(it.rev[li]) && it.rev[li] > 0 && !/limination/i.test(it.name));
  const tot = pos.reduce((a, it) => a + it.rev[li], 0);
  let comp = '';
  if (tot > 0) {
    const sorted = pos.slice().sort((a, b) => b.rev[li] - a.rev[li]);
    const main = sorted.slice(0, 7), rest = sorted.slice(7).reduce((a, it) => a + it.rev[li], 0);
    const parts = main.map((it, i) => ({ n: it.name, v: it.rev[li], c: PAL[i] }));
    if (rest > 0) parts.push({ n: '기타', v: rest, c: '#5B6B84' });
    let x = 0;
    const W = 1000;
    const rects = parts.map(p => { const w = p.v / tot * W; const r = `<rect x="${x + 1}" y="0" width="${Math.max(0, w - 2)}" height="26" rx="3" fill="${p.c}" data-tip="${esc(p.n)} · ${(p.v / tot * 100).toFixed(1)}% · ${nf(U.f(p.v))}"/>`; x += w; return r; }).join('');
    comp = `<div class="chart"><div class="ct">${esc(cols[li])} 매출 구성</div><svg viewBox="0 0 ${W} 26" width="100%" height="26" preserveAspectRatio="none" class="hov">${rects}</svg>
      <div class="legend">${parts.map(p => `<span><i style="background:${p.c}"></i>${esc(p.n)} <b style="font-family:var(--mono);color:var(--text)">${(p.v / tot * 100).toFixed(1)}%</b></span>`).join('')}</div></div>`;
  }
  let h = `<table class="ft"><thead><tr><th>${esc(seg.axis)} · ${esc(U.lab)}</th>${cols.map(c => `<th class="n">${esc(c)}</th>`).join('')}</tr></thead><tbody>`;
  for (const it of seg.items) {
    h += `<tr class="em sep"${it._agg ? ' style="opacity:.6"' : ''}><td title="${esc(it.name)}${it._agg ? ' (합계성 항목 — 구성비 제외)' : ''}">${esc(it.name.length > 34 ? it.name.slice(0, 33) + '…' : it.name)}${it._agg ? ' <span class="pill">합계</span>' : ''}</td>${it.rev.map(v => `<td class="n">${money(v, U)}</td>`).join('')}</tr>`;
    h += `<tr class="sub"><td>YoY</td>${it.rev.map((v, i) => `<td class="n">${i ? yoyCell(v, it.rev[i - 1]) : '<span class="dim">–</span>'}</td>`).join('')}</tr>`;
    const tots = cols.map((c, i) => seg.items.filter(x => !x._agg && !/limination/i.test(x.name)).reduce((a, x) => a + (isNum(x.rev[i]) && x.rev[i] > 0 ? x.rev[i] : 0), 0));
    if (!it._agg) h += `<tr class="sub"><td>매출 비중</td>${it.rev.map((v, i) => `<td class="n">${isNum(v) && tots[i] > 0 ? (v / tots[i] * 100).toFixed(1) + '%' : '<span class="dim">–</span>'}</td>`).join('')}</tr>`;
    if (it.op) {
      h += `<tr><td style="padding-left:20px">영업이익</td>${it.op.map(v => `<td class="n">${money(v, U)}</td>`).join('')}</tr>`;
      h += `<tr class="sub"><td>OPM</td>${it.op.map((v, i) => `<td class="n">${marginCell(v, it.rev[i])}</td>`).join('')}</tr>`;
    }
  }
  h += '</tbody></table>';
  return comp + `<div class="scroll" style="margin-top:12px">${h}</div><div class="note" style="margin-top:6px">출처: ${esc(seg.src || 'SEC 10-K XBRL')} · 부문 이익은 회사가 XBRL에 영업이익으로 태깅한 경우만 표시</div>`;
}
function barChart(title, labels, vals, U, opts = {}) {
  const pts = labels.map((l, i) => ({ l, v: isNum(vals[i]) ? U(vals[i]) : null })).filter(p => p.v != null);
  if (pts.length < 2) return '';
  const W = 460, H = 150, pl = 6, pb = 18, pt = 10;
  const mx = Math.max(0, ...pts.map(p => p.v)), mn = Math.min(0, ...pts.map(p => p.v)), r = (mx - mn) || 1;
  const bw = (W - pl * 2) / pts.length, y0 = pt + (mx / r) * (H - pt - pb);
  const bars = pts.map((p, i) => {
    const h = Math.abs(p.v) / r * (H - pt - pb), x = pl + i * bw + 2, y = p.v >= 0 ? y0 - h : y0;
    const c = p.v >= 0 ? (opts.color || '#338ced') : '#eb6263';
    return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${Math.max(2, bw - 4).toFixed(1)}" height="${Math.max(1, h).toFixed(1)}" rx="2" fill="${c}" data-tip="${esc(p.l)} · ${opts.pct ? p.v.toFixed(1) + '%' : nf(p.v, Math.abs(p.v) < 10 ? 1 : 0)}"/>` +
      (pts.length <= 14 || i % 2 === pts.length % 2 ? `<text x="${(x + (bw - 4) / 2).toFixed(1)}" y="${H - 4}" text-anchor="middle" font-size="9.5" fill="#63758F" font-family="IBM Plex Mono">${esc(p.l)}</text>` : '');
  }).join('');
  const last = pts[pts.length - 1];
  return `<div class="chart"><div class="ct">${esc(title)} <span style="float:right;font-family:var(--mono);color:var(--text)">${esc(last.l)} ${opts.pct ? last.v.toFixed(1) + '%' : nf(last.v, Math.abs(last.v) < 10 ? 1 : 0)}</span></div>
    <svg viewBox="0 0 ${W} ${H}" width="100%" class="hov"><line x1="0" x2="${W}" y1="${y0.toFixed(1)}" y2="${y0.toFixed(1)}" stroke="#24344F"/>${bars}</svg></div>`;
}
function coCharts(mode) {
  const c = S.co, T = mode === 'a' ? c.annual : c.quarter;
  if (!T || !T.rows || !T.rows.rev) return '';
  const U = unitInfo();
  let idx = T.cols.map((x, i) => i).filter(i => mode === 'a' ? +T.cols[i].slice(2) >= 2020 : true);
  if (mode === 'q') idx = idx.slice(-12);
  const labs = idx.map(i => T.cols[i]);
  const rev = idx.map(i => T.rows.rev[i]);
  const opm = idx.map(i => isNum((T.rows.op || [])[i]) && T.rows.rev[i] > 0 ? T.rows.op[i] / T.rows.rev[i] * 100 : null);
  return `<div class="charts">${barChart(`매출액 (${U.lab})`, labs, rev, U.f)}${barChart('영업이익률 (%)', labs, opm, v => v, { pct: 1, color: '#00a888' })}</div>`;
}
function renderCo() {
  const c = S.co, r = rowOf(c.t) || {}, p = c.profile || {};
  const tabs = [['ann', '연간 손익'], ['qtr', '분기 손익'], ['seg', '사업부문'], ['bs', '재무상태']];
  let body = '';
  if (S.coTab === 'ann') body = coCharts('a') + `<div class="scroll" style="margin-top:12px">${isTable(c.annual, 'a')}</div>`;
  if (S.coTab === 'qtr') body = coCharts('q') + `<div class="scroll qs" style="margin-top:12px">${isTable(c.quarter, 'q')}</div><div class="note" style="margin-top:6px">YoY는 전년 동기 대비. † = 4분기(연간−1~3분기) 등 차감 산출값.</div>`;
  if (S.coTab === 'seg') body = segView(c.seg);
  if (S.coTab === 'bs') body = `<div class="bar"><label><input type="radio" name="bsm" value="a" ${S.bsMode === 'a' ? 'checked' : ''}> 연말</label><label><input type="radio" name="bsm" value="q" ${S.bsMode === 'q' ? 'checked' : ''}> 분기말</label></div><div class="scroll qs">${bsTable(S.bsMode === 'a' ? c.bs_annual : c.bs_quarter)}</div>`;
  const bmKr = p.bm_kr ? `<div class="bm">${esc(p.bm_kr).replace(/\n+/g, '<br>')} <span class="src-tag ai">Claude 번역 (Yahoo 원문)</span>${(p.pts || []).length ? `<ul>${p.pts.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}</div>` : '';
  const bmEn = p.bm_en ? `<details ${p.bm_kr ? '' : 'open'}><summary class="dim" style="cursor:pointer;font-size:12px">회사 소개 원문 (Yahoo Finance)</summary><div class="bm" style="font-size:12.5px;color:var(--muted);margin-top:6px">${esc(p.bm_en)}</div></details>` : '';
  $('#drIn').innerHTML = `
    <div class="hd"><div><div class="eyebrow">${esc(themeName(c.th || r.th))}${c.ind || r.ind ? ' · ' + esc(c.ind || r.ind) : ''}</div>
      <h2><span class="tk" style="font-size:21px">${esc(c.t)}</span> ${esc(c.name || r.n || '')}</h2>
      <div class="meta">${p.hq ? `<span>${esc(p.hq)}</span>` : ''}${p.emp ? `<span>임직원 ${nf(p.emp)}명</span>` : ''}${p.web ? `<span><a href="${safeUrl(p.web)}" target="_blank" rel="noopener">${esc(p.web.replace(/^https?:\/\//, ''))}</a></span>` : ''}
      <span><a href="https://finance.yahoo.com/quote/${encodeURIComponent(c.t)}" target="_blank" rel="noopener">Yahoo</a> · <a href="https://www.tradingview.com/symbols/NASDAQ-${encodeURIComponent(c.t)}/" target="_blank" rel="noopener">TradingView</a>${c.cik ? ` · <a href="https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${c.cik}&type=10-&dateb=&owner=include&count=40" target="_blank" rel="noopener">SEC 공시</a>` : ''}</span></div></div>
      <button class="x" id="drX" aria-label="닫기">×</button></div>
    <div class="kv">
      <div><div class="k">종가 / 1D</div><div class="v">${nf(r.c, 2)} ${pct(r.ch)}</div></div>
      <div><div class="k">시가총액(억원)</div><div class="v">${nf(r.mck)}</div></div>
      <div><div class="k">PER / FW PER</div><div class="v">${mult(r.pe)} / ${mult(r.fpe)}</div></div>
      <div><div class="k">배당수익률</div><div class="v">${dyf(r.dy)}</div></div>
      <div><div class="k">52주 고가 / 저가</div><div class="v">${nf(r.hi52, 2)} / ${nf(r.lo52, 2)}</div></div>
      <div><div class="k">1M / YTD</div><div class="v">${pct(r.r1m)} / ${pct(r.ytd)}</div></div></div>
    <section><h3>비즈니스 모델</h3>${bmKr}${bmEn || (bmKr ? '' : '<div class="note">회사 소개를 가져오지 못했습니다.</div>')}</section>
    <section><div class="tabs">${tabs.map(([k, n]) => `<button class="tab ${S.coTab === k ? 'on' : ''}" data-k="${k}">${n}</button>`).join('')}
      <span style="flex:1"></span><button class="btn" id="unit2" style="margin:4px 0">${S.unit === 'usd' ? '억원 환산 보기' : '백만 USD 보기'}</button></div>${body}</section>
    <div class="note">재무 출처: ${esc(c.src || '–')} · 회계연도 기준(FY 라벨은 회사 회계연도) · 갱신 ${kst(c.updated)} KST${(c.notes || []).length ? ' · ' + esc(c.notes.join(' / ')) : ''}</div>`;
  $('#drX').onclick = closeDetail;
  $$('#drIn .tabs .tab').forEach(b => b.onclick = () => { S.coTab = b.dataset.k; renderCo(); });
  $('#unit2').onclick = toggleUnit;
  $$('input[name=bsm]').forEach(i => i.onchange = () => { S.bsMode = i.value; renderCo(); });
  $$('#drIn .qs').forEach(el => el.scrollLeft = el.scrollWidth);
  bindTips($('#drIn'));
}
// PC에서 SEC 원문을 받아 레포 data/sec/ 에 올린 재무 (raw.githubusercontent.com 은 CORS 허용)
function repoName() { return (S.D && S.D.meta && S.D.meta.repo) || 'jungjun2016-create/us-daily'; }
async function getSec(t) {
  try {
    const r = await fetch(`https://raw.githubusercontent.com/${repoName()}/main/data/sec/${encodeURIComponent(t)}.json?v=${Math.floor(Date.now() / 300000)}`);
    if (!r.ok) return null;
    const j = await r.json();
    return j && j.annual && j.annual.cols && j.annual.cols.length ? j : null;
  } catch (e) { return null; }
}
async function loadSecIndex() {
  try {
    const r = await fetch(`https://raw.githubusercontent.com/${repoName()}/main/data/sec/_index.json?v=${Math.floor(Date.now() / 300000)}`);
    S.secIdx = r.ok ? await r.json() : null;
  } catch (e) { S.secIdx = null; }
  const el = $('#secRun'); if (!el) return;
  const run = S.secIdx && (S.secIdx.runs || [])[0];
  const n = S.secIdx ? Object.values(S.secIdx.items || {}).filter(x => x.ok && !x.none).length : 0;
  el.innerHTML = run ? `<b>SEC 재무(PC 수집)</b> · 마지막 수집 ${kst(run.at)} KST · 보유 ${nf(n)}종목 · 이번 실행 새로 ${run.updated} / 변동없음 ${run.unchanged} / 실패 ${run.errors}`
    : '<b>SEC 재무(PC 수집)</b> · 아직 수집 기록이 없습니다 — 이 동안 재무는 Yahoo(최근 4년·5분기) 기준입니다';
}
async function openDetail(t) {
  if (!t) return;
  $('#ov').classList.add('on'); const dr = $('#dr'); dr.classList.add('on'); dr.setAttribute('aria-hidden', 'false');
  document.body.style.overflow = 'hidden';
  const r = rowOf(t);
  $('#drIn').innerHTML = `<div class="hd"><h2><span class="tk">${esc(t)}</span> ${esc(r ? r.n : '')}</h2><button class="x" id="drX">×</button></div><div class="loading">재무 데이터를 불러오는 중…</div>`;
  $('#drX').onclick = closeDetail;
  if (location.hash !== '#t=' + t) history.replaceState(null, '', '#t=' + encodeURIComponent(t));
  const [co, sec] = await Promise.all([getJSON(`data/co/${encodeURIComponent(t)}.json`).catch(() => null), getSec(t)]);
  S.co = co || { t, name: r ? r.n : t, th: r ? r.th : null, profile: {}, notes: ['상세 데이터가 아직 수집되지 않았습니다 — 다음 갱신 때 수집됩니다'] };
  if (sec) {
    // SEC 원문(2020년~·사업부문)이 있으면 재무는 그것을 쓰고, 회사 소개·시세는 기존 값을 쓴다
    S.co = Object.assign({}, S.co, {
      annual: sec.annual, quarter: sec.quarter, bs_annual: sec.bs_annual, bs_quarter: sec.bs_quarter,
      cur: sec.cur || S.co.cur, seg: (sec.seg && !sec.seg.none) ? sec.seg : S.co.seg, cik: sec.cik || S.co.cik,
      src: `${sec.src} (${kst(sec.fetched)} KST)`,
      notes: (S.co.notes || []).filter(n => !/SEC/.test(n)),
    });
  }
  S.coTab = S.coTab || 'ann';
  renderCo();
  dr.scrollTop = 0;
}
function closeDetail() {
  $('#ov').classList.remove('on'); const dr = $('#dr'); dr.classList.remove('on'); dr.setAttribute('aria-hidden', 'true');
  document.body.style.overflow = '';
  if (location.hash.startsWith('#t=')) history.replaceState(null, '', location.pathname + location.search);
}
function toggleUnit() {
  S.unit = S.unit === 'usd' ? 'krw' : 'usd';
  $('#unitBtn').textContent = S.unit === 'usd' ? '단위: 백만 USD' : '단위: 억원(환산)';
  if ($('#dr').classList.contains('on') && S.co) renderCo();
}
function bindTips(root) {
  const tip = $('#tip');
  $$('svg.hov [data-tip]', root).forEach(el => {
    el.addEventListener('mousemove', e => { tip.style.display = 'block'; tip.textContent = el.dataset.tip; tip.style.left = (e.clientX + 12) + 'px'; tip.style.top = (e.clientY - 28) + 'px'; el.style.opacity = .8; });
    el.addEventListener('mouseleave', () => { tip.style.display = 'none'; el.style.opacity = 1; });
  });
}

// ───────────────────────── 초기화
['#q', '#fTheme', '#fCap', '#ex52'].forEach(s => $(s).addEventListener(s === '#q' ? 'input' : 'change', renderTable));
$('#ov').onclick = closeDetail;
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeDetail(); });
$('#unitBtn').onclick = toggleUnit;
$('#arch').onchange = e => load(e.target.value || null);
window.addEventListener('hashchange', () => {
  const m = /^#t=([A-Za-z0-9.\-]+)/.exec(location.hash);
  if (m && S.D) openDetail(decodeURIComponent(m[1]));
});
(async () => {
  await load(null);
  await loadArchiveIndex(S.D && S.D.meta ? S.D.meta.session : null);
  const m = /^#t=([A-Za-z0-9.\-]+)/.exec(location.hash);
  if (m && S.D) openDetail(decodeURIComponent(m[1]));
})();
