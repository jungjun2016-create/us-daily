# -*- coding: utf-8 -*-
"""시장 스냅샷 · 일봉 캐시 · 52주/60일 신고가·신저가 · 밸류에이션 · ETF/지수."""
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

import net
from themes import theme_of, THEME_ETF, EXTRA_ETFS, INDICES

NY = timezone(timedelta(hours=-5))  # 표준시 근사 (서머타임 보정은 ny_now에서)


def ny_now():
    """미국 동부 현재 시각 (서머타임: 3월 둘째 일요일 ~ 11월 첫째 일요일)."""
    u = datetime.now(timezone.utc)
    y = u.year
    mar = datetime(y, 3, 8, 7, tzinfo=timezone.utc)
    dst_start = mar + timedelta(days=(6 - mar.weekday()) % 7)
    nov = datetime(y, 11, 1, 6, tzinfo=timezone.utc)
    dst_end = nov + timedelta(days=(6 - nov.weekday()) % 7)
    off = -4 if dst_start <= u < dst_end else -5
    return u.astimezone(timezone(timedelta(hours=off)))


def expected_session():
    """지금 시점에 '마감된' 최근 미국 정규장 날짜 (공휴일은 모름 → 평일 기준)."""
    n = ny_now()
    d = n.date()
    if n.weekday() < 5 and (n.hour, n.minute) >= (16, 5):
        return d.isoformat()
    d -= timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.isoformat()


# ───────────────────────────────────────────── 세션 달력 / 지수 / 환율
def session_calendar(status):
    """^IXIC 1년 일봉으로 세션 달력. 실패하면 평일 달력으로 대체."""
    for sym in ('^IXIC', 'QQQ', 'SPY'):
        try:
            ch = net.y_chart(sym, '1y', '1d', tries=4)
            if len(ch['t']) > 150:
                status['calendar'] = f'Yahoo {sym}'
                return ch['t']
        except Exception as e:
            print(f'  [calendar] {sym} 실패: {e}')
    status['calendar'] = '평일 근사(공휴일 미반영)'
    end = datetime.fromisoformat(expected_session()).date()
    out, d = [], end - timedelta(days=400)
    while d <= end:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


TV_INDEX = {'^IXIC': 'NASDAQ:IXIC', '^NDX': 'NASDAQ:NDX', '^GSPC': 'SP:SPX', '^DJI': 'DJ:DJI',
            '^RUT': 'TVC:RUT', '^SOX': 'NASDAQ:SOX', '^VIX': 'CBOE:VIX', '^TNX': 'TVC:US10Y',
            'DX-Y.NYB': 'TVC:DXY', 'CL=F': 'NYMEX:CL1!', 'GC=F': 'COMEX:GC1!', 'BTC-USD': 'BITSTAMP:BTCUSD',
            'KRW=X': 'FX_IDC:USDKRW'}


def indices(status, prev):
    out = []
    q = net.y_quote([s for s, _ in INDICES])
    miss = [s for s, _ in INDICES if s not in q or q[s].get('regularMarketPrice') is None]
    tv = {}
    if miss:
        try:
            cols = ['close', 'change']
            j = net.tv_scan({'symbols': {'tickers': [TV_INDEX[s] for s in miss if s in TV_INDEX]},
                             'columns': cols}, market='global')
            for r in net.tv_rows(j, cols):
                tv[r['_s']] = r
        except Exception as e:
            print(f'  [index] TV 폴백 실패: {e}')
    prev_map = {x['s']: x for x in (prev or [])}
    for s, name in INDICES:
        r = q.get(s)
        if r and r.get('regularMarketPrice') is not None:
            out.append({'s': s, 'n': name, 'p': r.get('regularMarketPrice'),
                        'ch': r.get('regularMarketChangePercent'), 'src': 'Yahoo'})
        elif TV_INDEX.get(s) in tv:
            t = tv[TV_INDEX[s]]
            out.append({'s': s, 'n': name, 'p': t.get('close'), 'ch': t.get('change'), 'src': 'TradingView'})
        elif s in prev_map:
            out.append(dict(prev_map[s], stale=True))
    status['indices'] = f'{sum(1 for x in out if not x.get("stale"))}/{len(INDICES)}'
    return out


def usdkrw(idx, prev_fx):
    for x in idx:
        if x['s'] == 'KRW=X' and x.get('p') and 900 < x['p'] < 2500:
            return float(x['p'])
    return prev_fx or 1450.0


# ───────────────────────────────────────────── 유니버스 스냅샷
TV_COLS = ['name', 'description', 'close', 'change', 'high', 'low', 'volume', 'market_cap_basic',
           'price_earnings_ttm', 'dividends_yield_current', 'sector', 'industry',
           'price_52_week_high', 'price_52_week_low', 'High.3M', 'Low.3M',
           'Perf.W', 'Perf.1M', 'Perf.3M', 'Perf.YTD', 'type', 'subtype', 'currency']


SAFE_COLS = ['name', 'description', 'close', 'change', 'high', 'low', 'volume', 'market_cap_basic',
             'price_earnings_ttm', 'dividends_yield_current', 'sector', 'industry',
             'price_52_week_high', 'price_52_week_low', 'Perf.W', 'Perf.1M', 'Perf.3M', 'Perf.YTD']


def _tv_universe(min_mcap):
    """TV 스캐너. 필터/컬럼이 거부되면 단계적으로 줄여서 다시 시도."""
    flt_full = [{'left': 'exchange', 'operation': 'equal', 'right': 'NASDAQ'},
                {'left': 'market_cap_basic', 'operation': 'egreater', 'right': min_mcap},
                {'left': 'type', 'operation': 'in_range', 'right': ['stock', 'dr']},
                {'left': 'is_primary', 'operation': 'equal', 'right': True}]
    flt_min = flt_full[:2]
    last = None
    for flt, cols in ((flt_full, TV_COLS), (flt_min, TV_COLS), (flt_min, SAFE_COLS)):
        try:
            j = net.tv_scan({'filter': flt, 'options': {'lang': 'en'}, 'markets': ['america'],
                             'symbols': {'query': {'types': []}, 'tickers': []},
                             'columns': cols, 'sort': {'sortBy': 'market_cap_basic', 'sortOrder': 'desc'},
                             'range': [0, 4000]})
            rows = net.tv_rows(j, cols)
            if len(rows) > 100:
                return rows
            last = RuntimeError(f'TV 결과가 너무 적음 {len(rows)}')
        except Exception as e:
            last = e
            print(f'  [TV] 필터 {len(flt)}개·컬럼 {len(cols)}개 실패: {e} {getattr(e, "body", "")[:200]}')
    raise last


def _nasdaq_universe(min_mcap):
    """최후 폴백: Nasdaq 스크리너 API (종목·시총·섹터만)."""
    j = net.nasdaq_json('/api/screener/stocks', {'tableonly': 'true', 'limit': '25', 'offset': '0',
                                                 'exchange': 'nasdaq', 'download': 'true'})
    out = []
    for r in ((j.get('data') or {}).get('rows') or []):
        t = (r.get('symbol') or '').strip()
        try:
            mc = float(str(r.get('marketCap') or '0').replace(',', '') or 0)
        except ValueError:
            mc = 0
        if not t or any(c in t for c in '^/ ') or mc < min_mcap:
            continue
        out.append({'t': t, 'n': r.get('name'), 'sec': r.get('sector'), 'ind': r.get('industry'), 'mc': mc})
    if len(out) < 100:
        raise RuntimeError(f'Nasdaq 유니버스 부족 {len(out)}')
    return out


def _tv_extra(tickers):
    """보조 컬럼(차기 FY EPS 컨센서스). 실패해도 무방."""
    cols = ['earnings_per_share_forecast_next_fy']
    try:
        j = net.tv_scan({'symbols': {'tickers': ['NASDAQ:' + t for t in tickers]}, 'columns': cols})
        return {r['_s'].split(':')[-1]: r for r in net.tv_rows(j, cols)}
    except Exception as e:
        print(f'  [TV extra] 실패(무시): {e}')
        return {}


_SUFFIX = re.compile(r'\b(class [a-z]|cl [a-z]|series [a-z]|common stock|ordinary shares?|american depositary shares?|'
                     r'ads|adr|inc\.?|corp\.?|corporation|holdings?|ltd\.?|plc|n\.v\.|s\.a\.|co\.?|company|group|'
                     r'limited|the)\b', re.I)


def base_name(desc):
    s = _SUFFIX.sub(' ', desc or '')
    s = re.sub(r'[^\w&\- ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def snapshot(min_mcap, status, univ_cache_path):
    """→ list[dict] 각 종목 스냅샷. TV 실패 시 캐시 유니버스 + Yahoo quote."""
    rows = None
    try:
        raw = _tv_universe(min_mcap)
        rows = []
        for r in raw:
            t = r.get('name')
            if not t or (r.get('subtype') or '') in ('preferred', 'warrant', 'right', 'unit'):
                continue
            if r.get('close') is None or r.get('high') is None or r.get('low') is None:
                continue
            rows.append({'t': t, 'n': r.get('description') or t, 'sec': r.get('sector'), 'ind': r.get('industry'),
                         'c': r['close'], 'h': r['high'], 'l': r['low'], 'ch': r.get('change'),
                         'v': r.get('volume'), 'mc': r.get('market_cap_basic'),
                         'pe': r.get('price_earnings_ttm'), 'dy': r.get('dividends_yield_current'),
                         'h52': r.get('price_52_week_high'), 'l52': r.get('price_52_week_low'),
                         'h3m': r.get('High.3M'), 'l3m': r.get('Low.3M'),
                         'pw': r.get('Perf.W'), 'p1m': r.get('Perf.1M'), 'p3m': r.get('Perf.3M'),
                         'pytd': r.get('Perf.YTD'), 'src': 'TV'})
        status['universe'] = f'TradingView {len(rows)}종목'
    except Exception as e:
        print(f'[universe] TradingView 실패 → Yahoo 폴백: {e}')
        rows = None

    if rows is None:
        base_rows = None
        if os.path.exists(univ_cache_path):
            try:
                base_rows = json.load(open(univ_cache_path, encoding='utf-8'))['rows']
            except Exception:
                base_rows = None
        if not base_rows:
            base_rows = _nasdaq_universe(min_mcap)
        q = net.y_quote([x['t'].replace('.', '-') for x in base_rows])
        rows = []
        for x in base_rows:
            r = q.get(x['t'].replace('.', '-'))
            if not r or r.get('regularMarketPrice') is None:
                continue
            mc = r.get('marketCap')
            if mc and mc < min_mcap:
                continue
            rows.append({'t': x['t'], 'n': r.get('longName') or x.get('n'), 'sec': x.get('sec'), 'ind': x.get('ind'),
                         'c': r.get('regularMarketPrice'),
                         'h': r.get('regularMarketDayHigh') or r.get('regularMarketPrice'),
                         'l': r.get('regularMarketDayLow') or r.get('regularMarketPrice'),
                         'ch': r.get('regularMarketChangePercent'),
                         'v': r.get('regularMarketVolume'), 'mc': mc, 'pe': r.get('trailingPE'), 'dy': None,
                         'h52': r.get('fiftyTwoWeekHigh'), 'l52': r.get('fiftyTwoWeekLow'),
                         'h3m': None, 'l3m': None, 'pw': None, 'p1m': None, 'p3m': None, 'pytd': None, 'src': 'Yahoo',
                         'pe_y': r.get('trailingPE')})
        rows = [r for r in rows if r['h'] is not None and r['l'] is not None]
        status['universe'] = f'Yahoo 폴백 {len(rows)}종목 (TV 실패)'
        if len(rows) < 100:
            raise RuntimeError('Yahoo 폴백 유니버스도 부족')

    # 같은 회사 복수 클래스(GOOG/GOOGL 등) → 거래량 큰 쪽만
    best = {}
    for r in rows:
        key = base_name(r['n']).lower() or r['t']
        if key not in best or (r.get('v') or 0) > (best[key].get('v') or 0):
            best[key] = r
    keep = set(id(r) for r in best.values())
    rows = [r for r in rows if id(r) in keep]
    for r in rows:
        r['th'] = theme_of(r['t'], r.get('sec'), r.get('ind'))
    # 다음 실패에 대비해 유니버스 캐시 저장
    json.dump({'updated': datetime.now(timezone.utc).isoformat(timespec='seconds'),
               'rows': [{'t': r['t'], 'n': r['n'], 'sec': r.get('sec'), 'ind': r.get('ind'), 'mc': r.get('mc')}
                        for r in rows]},
              open(univ_cache_path, 'w', encoding='utf-8'), ensure_ascii=False)
    return rows


# ───────────────────────────────────────────── 일봉 캐시
KEEP_BARS = 300


def ysym(t):
    return t.replace('.', '-').replace('/', '-')


def _fetch_hist(t):
    try:
        ch = net.y_chart(ysym(t), '1y', '1d', tries=4)
        if ch['t']:
            return t, {'t': ch['t'], 'h': ch['h'], 'l': ch['l'], 'c': ch['c']}, 'yahoo'
    except Exception as e:
        err = e
    try:
        st = net.stooq_daily(t)
        if st:
            return t, st, 'stooq'
    except Exception:
        pass
    return t, None, None


def update_history(rows, cal, session, hist_path, status, budget_sec=480, workers=4):
    """캐시에 오늘 바를 붙이고, 끊기거나 의심스러운 종목은 1년치를 다시 받는다."""
    H = {}
    if os.path.exists(hist_path):
        try:
            H = json.load(open(hist_path, encoding='utf-8')).get('s', {})
        except Exception as e:
            print(f'  [hist] 캐시 손상 → 새로 시작: {e}')
    try:
        si = cal.index(session)
        prev_sess = cal[si - 1] if si > 0 else None
    except ValueError:
        prev_sess = cal[-1] if cal and cal[-1] < session else None

    need = []
    for r in rows:
        t = r['t']
        h = H.get(t)
        if not h or not h.get('t'):
            need.append(t)
            continue
        last = h['t'][-1]
        if last == session:
            base_i = len(h['t']) - 2
        elif last == prev_sess:
            base_i = len(h['t']) - 1
        else:
            need.append(t)       # 공백 발생
            continue
        if base_i < 0:
            need.append(t)
            continue
        # 전일 종가 정합성 검사 (분할·오류 감지): close/(1+chg) ≈ 캐시 전일 종가
        if r.get('ch') is not None and r['c']:
            exp_prev = r['c'] / (1 + r['ch'] / 100.0)
            cp = h['c'][base_i]
            if cp and abs(exp_prev / cp - 1) > 0.025:
                need.append(t)
                continue
        if last == session:
            h['h'][-1], h['l'][-1], h['c'][-1] = r['h'], r['l'], r['c']
        else:
            h['t'].append(session); h['h'].append(r['h']); h['l'].append(r['l']); h['c'].append(r['c'])

    got, src_cnt, t0 = 0, {}, time.time()
    if need:
        print(f'  [hist] 재수집 {len(need)}종목')
        snap = {r['t']: r for r in rows}
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(_fetch_hist, t): t for t in need}
            for f in as_completed(futs):
                t, data, src = f.result()
                if data:
                    r = snap[t]
                    if data['t'][-1] < session:          # 야후가 아직 오늘 바를 안 붙였으면 스냅샷으로 보충
                        data['t'].append(session); data['h'].append(r['h']); data['l'].append(r['l']); data['c'].append(r['c'])
                    elif data['t'][-1] == session:       # 같은 날이면 스냅샷 값을 우선(마감 확정치)
                        data['h'][-1], data['l'][-1], data['c'][-1] = r['h'], r['l'], r['c']
                    H[t] = data
                    got += 1
                    src_cnt[src] = src_cnt.get(src, 0) + 1
                if time.time() - t0 > budget_sec:
                    print('  [hist] 시간 예산 초과 → 남은 종목은 근사치로')
                    for ff in futs:
                        ff.cancel()
                    break
    for t, h in H.items():
        for k in ('t', 'h', 'l', 'c'):
            h[k] = h[k][-KEEP_BARS:]
        h['h'] = [round(x, 4) for x in h['h']]
        h['l'] = [round(x, 4) for x in h['l']]
        h['c'] = [round(x, 4) for x in h['c']]
    os.makedirs(os.path.dirname(hist_path), exist_ok=True)
    json.dump({'v': 1, 'session': session, 's': H}, open(hist_path, 'w', encoding='utf-8'), separators=(',', ':'))
    status['history'] = f'캐시 {len(rows) - len(need)} + 재수집 {got}/{len(need)} {src_cnt or ""}'.strip()
    return H


# ───────────────────────────────────────────── 신고가 / 신저가
def _ret(c, n):
    if len(c) > n and c[-1 - n]:
        return (c[-1] / c[-1 - n] - 1) * 100
    return None


def classify(rows, H, session, usdkrw):
    """각 종목에 52주/60일 신고·신저가 플래그와 수익률을 붙인다."""
    year0 = session[:4] + '-01-01'
    for r in rows:
        h = H.get(r['t'])
        r.update(nh52=False, nl52=False, nh60=False, nl60=False, young=False, approx=False)
        r['mck'] = round(r['mc'] * usdkrw / 1e8) if r.get('mc') else None
        if h and h['t'] and h['t'][-1] == session and len(h['t']) >= 21:
            hh, ll, cc = h['h'], h['l'], h['c']
            p52h, p52l = hh[-252:-1], ll[-252:-1]
            p60h, p60l = hh[-60:-1], ll[-60:-1]
            r['young'] = len(hh) - 1 < 240
            if len(p52h) >= 60:
                r['nh52'] = hh[-1] > max(p52h)
                r['nl52'] = ll[-1] < min(p52l)
            if len(p60h) >= 40:
                r['nh60'] = hh[-1] > max(p60h)
                r['nl60'] = ll[-1] < min(p60l)
            r['hi52v'] = max(hh[-252:]); r['lo52v'] = min(ll[-252:])
            r['r1w'] = _ret(cc, 5); r['r1m'] = _ret(cc, 21); r['r3m'] = _ret(cc, 63)
            base = [c for t, c in zip(h['t'], cc) if t < year0]
            r['ytd'] = (cc[-1] / base[-1] - 1) * 100 if base else None
            r['offhi'] = (cc[-1] / r['hi52v'] - 1) * 100 if r['hi52v'] else None
            r['spark'] = [round(x, 2) for x in cc[-60:]]
        else:
            # 근사: TV 52주 고저(당일 포함) / 3개월 고저(≈63거래일)
            r['approx'] = True
            if r.get('h52'):
                r['nh52'] = r['h'] >= r['h52'] * 0.9995
            if r.get('l52'):
                r['nl52'] = r['l'] <= r['l52'] * 1.0005
            if r.get('h3m'):
                r['nh60'] = r['h'] >= r['h3m'] * 0.9995
            if r.get('l3m'):
                r['nl60'] = r['l'] <= r['l3m'] * 1.0005
            r['hi52v'] = r.get('h52'); r['lo52v'] = r.get('l52')
            r['r1w'] = r.get('pw'); r['r1m'] = r.get('p1m'); r['r3m'] = r.get('p3m'); r['ytd'] = r.get('pytd')
            r['offhi'] = (r['c'] / r['h52'] - 1) * 100 if r.get('h52') else None
    return rows


# ───────────────────────────────────────────── 밸류에이션 (리스트 종목)
def _num(x):
    try:
        x = float(x)
        return x if x == x and abs(x) != float('inf') else None
    except (TypeError, ValueError):
        return None


def valuations(rows_by_t, tickers, status):
    q = net.y_quote([ysym(t) for t in tickers])
    extra = {}
    miss_f = [t for t in tickers if _num((q.get(ysym(t)) or {}).get('forwardPE')) is None]
    if miss_f:
        extra = _tv_extra(miss_f)
    ok = 0
    for t in tickers:
        r = rows_by_t[t]
        y = q.get(ysym(t)) or {}
        if y:
            ok += 1
        price = r['c']
        # PER (TTM): TV → Yahoo. 적자면 'neg'
        pe = _num(r.get('pe'))
        if pe is None:
            pe = _num(y.get('trailingPE'))
        eps_t = _num(y.get('epsTrailingTwelveMonths'))
        r['pe'] = round(pe, 1) if pe and pe > 0 else ('neg' if (eps_t is not None and eps_t <= 0) else None)
        # Forward PER: Yahoo forwardPE → TV 차기 FY EPS
        fpe = _num(y.get('forwardPE'))
        eps_f = _num(y.get('epsForward'))
        if fpe is None:
            e2 = _num((extra.get(t) or {}).get('earnings_per_share_forecast_next_fy'))
            if e2:
                eps_f = e2
                fpe = price / e2 if e2 > 0 else None
        r['fpe'] = round(fpe, 1) if fpe and fpe > 0 else ('neg' if (eps_f is not None and eps_f <= 0) else None)
        # 배당수익률(%): TV current → Yahoo dividendRate/price → trailing
        dy = _num(r.get('dy'))
        if dy is None:
            rate = _num(y.get('dividendRate')) or _num(y.get('trailingAnnualDividendRate'))
            dy = rate / price * 100 if rate and price else (0.0 if y else None)
        r['dy'] = round(dy, 2) if dy is not None else None
        if not r.get('mc') and _num(y.get('marketCap')):
            r['mc'] = _num(y.get('marketCap'))
        r['ename'] = y.get('longName') or y.get('shortName') or r['n']
        r['earn'] = y.get('earningsTimestamp')
    status['valuation'] = f'Yahoo quote {ok}/{len(tickers)}' + (f', TV 보조 {len(extra)}' if extra else '')


# ───────────────────────────────────────────── ETF 성과
def _etf_one(sym):
    ch = net.y_chart(sym, '1y', '1d', tries=4)
    c, t = ch['c'], ch['t']
    if len(c) < 30:
        return None
    y0 = [x for d, x in zip(t, c) if d < t[-1][:4] + '-01-01']
    return {'s': sym, 'last': t[-1], 'p': round(c[-1], 2), 'd1': _ret(c, 1), 'w1': _ret(c, 5), 'm1': _ret(c, 21),
            'm3': _ret(c, 63), 'ytd': (c[-1] / y0[-1] - 1) * 100 if y0 else None,
            'spark': [round(x, 2) for x in c[-60:]]}


def etf_perf(status):
    syms = list(dict.fromkeys(list(THEME_ETF.values()) + [s for s, _ in EXTRA_ETFS]))
    out = {}
    with ThreadPoolExecutor(max_workers=3) as ex:
        for f in as_completed([ex.submit(_etf_one, s) for s in syms]):
            try:
                r = f.result()
                if r:
                    out[r['s']] = r
            except Exception as e:
                print(f'  [etf] 실패: {e}')
    miss = [s for s in syms if s not in out]
    if miss:   # TV 폴백 (기간수익률만)
        cols = ['name', 'close', 'change', 'Perf.W', 'Perf.1M', 'Perf.3M', 'Perf.YTD']
        try:
            j = net.tv_scan({'filter': [{'left': 'name', 'operation': 'in_range', 'right': miss}],
                             'markets': ['america'], 'symbols': {'query': {'types': []}, 'tickers': []},
                             'columns': cols, 'range': [0, 100]})
            for r in net.tv_rows(j, cols):
                if r['name'] in miss and r['name'] not in out:
                    out[r['name']] = {'s': r['name'], 'p': r['close'], 'd1': r['change'], 'w1': r['Perf.W'],
                                      'm1': r['Perf.1M'], 'm3': r['Perf.3M'], 'ytd': r['Perf.YTD'], 'spark': []}
        except Exception as e:
            print(f'  [etf] TV 폴백 실패: {e}')
    status['etf'] = f'{len(out)}/{len(syms)}'
    return out
