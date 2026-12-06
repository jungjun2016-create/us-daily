# -*- coding: utf-8 -*-
"""HTTP 공통 + Yahoo / TradingView / Nasdaq 클라이언트 (표준 라이브러리만 사용).

GitHub Actions 러너(데이터센터 IP)는 Yahoo가 429로 막는 일이 잦다. 그래서
  - 일일 스냅샷은 TradingView 스캐너 1~2회 호출로 끝내고
  - Yahoo는 쿠키+crumb 세션 → v7 일괄 quote → v8 chart 개별 재시도(query1↔query2) 순으로 쓴다.
"""
import gzip
import http.cookiejar
import json
import random
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')

_jar = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))


class HttpError(Exception):
    def __init__(self, code, url, body=''):
        super().__init__(f'HTTP {code} {url[:140]}')
        self.code = code
        self.body = body


def _decode(raw, enc):
    if enc == 'gzip':
        return gzip.decompress(raw)
    if enc == 'deflate':
        try:
            return zlib.decompress(raw)
        except zlib.error:
            return zlib.decompress(raw, -zlib.MAX_WBITS)
    return raw


def fetch(url, data=None, headers=None, timeout=30, tries=3, backoff=2.0, method=None,
          retry_on=(429, 500, 502, 503, 504), opener=None):
    """bytes 반환. 404 등은 즉시 HttpError, 429/5xx/네트워크 오류는 지수 백오프 재시도."""
    hdr = {'User-Agent': UA, 'Accept': '*/*', 'Accept-Language': 'en-US,en;q=0.9',
           'Accept-Encoding': 'gzip, deflate'}
    if headers:
        hdr.update(headers)
    if isinstance(data, (dict, list)):
        data = json.dumps(data).encode()
        hdr.setdefault('Content-Type', 'application/json')
    elif isinstance(data, str):
        data = data.encode()
    last = None
    for i in range(max(1, tries)):
        try:
            req = urllib.request.Request(url, data=data, headers=hdr, method=method)
            with (opener or _opener).open(req, timeout=timeout) as r:
                return _decode(r.read(), r.headers.get('Content-Encoding', ''))
        except urllib.error.HTTPError as e:
            body = ''
            try:
                body = _decode(e.read(), e.headers.get('Content-Encoding', '')).decode('utf-8', 'replace')[:400]
            except Exception:
                pass
            last = HttpError(e.code, url, body)
            if e.code not in retry_on:
                raise last
        except Exception as e:  # 네트워크 오류, 타임아웃
            last = e
        if i < tries - 1:
            time.sleep(min(45, backoff * (2 ** i)) + random.uniform(0, 1.2))
    raise last


def get_text(url, **kw):
    return fetch(url, **kw).decode('utf-8', 'replace')


def get_json(url, **kw):
    return json.loads(fetch(url, **kw).decode('utf-8', 'replace'))


# ─────────────────────────────────────────────────────────── Yahoo Finance
Y_HOSTS = ['https://query1.finance.yahoo.com', 'https://query2.finance.yahoo.com']
_crumb = None
_crumb_lock = threading.Lock()
_y_hdr = {'Accept': 'application/json,text/plain,*/*', 'Origin': 'https://finance.yahoo.com',
          'Referer': 'https://finance.yahoo.com/'}


def y_crumb(force=False):
    global _crumb
    with _crumb_lock:
        if _crumb and not force:
            return _crumb
        for seed in ('https://fc.yahoo.com/', 'https://finance.yahoo.com/quote/AAPL/'):
            try:
                fetch(seed, timeout=15, tries=1)
            except Exception:
                pass
        for h in Y_HOSTS:
            try:
                c = get_text(h + '/v1/test/getcrumb', timeout=15, tries=2, headers=_y_hdr).strip()
                if c and len(c) < 40 and '{' not in c and '<' not in c:
                    _crumb = c
                    return _crumb
            except Exception:
                pass
        return None


def y_get(path, params=None, tries=5, need_crumb=False):
    """path 예: '/v8/finance/chart/AAPL'. query1/query2 를 번갈아 쓴다."""
    params = dict(params or {})
    last = None
    for i in range(tries):
        cr = y_crumb() if (need_crumb or i >= 2) else _crumb
        p = dict(params)
        if cr:
            p['crumb'] = cr
        url = Y_HOSTS[i % 2] + path + ('?' + urllib.parse.urlencode(p) if p else '')
        try:
            return get_json(url, timeout=25, tries=1, headers=_y_hdr)
        except HttpError as e:
            last = e
            if e.code == 404:
                raise
            if e.code in (401, 403):
                y_crumb(force=True)
        except Exception as e:
            last = e
        time.sleep(min(40, 2.5 * (2 ** i)) + random.uniform(0, 1.5))
    raise last if last else RuntimeError('yahoo 실패')


def y_quote(symbols, chunk=40):
    """v7 일괄 quote → {symbol: dict}. 일부 청크가 실패해도 나머지는 돌려준다."""
    out = {}
    syms = list(dict.fromkeys(s for s in symbols if s))
    for i in range(0, len(syms), chunk):
        part = syms[i:i + chunk]
        try:
            j = y_get('/v7/finance/quote', {'symbols': ','.join(part), 'formatted': 'false',
                                             'lang': 'en-US', 'region': 'US'}, need_crumb=True)
            for r in (j.get('quoteResponse') or {}).get('result') or []:
                out[r.get('symbol')] = r
        except Exception as e:
            print(f'  [yahoo quote] 청크 실패 {part[0]}..: {e}')
        time.sleep(0.6)
    return out


def y_chart(sym, rng='1y', interval='1d', tries=5):
    """→ {'t': [yyyy-mm-dd], 'o','h','l','c','v': [...], 'meta': {...}} (None 행 제거)."""
    from datetime import datetime, timezone, timedelta
    j = y_get('/v8/finance/chart/' + urllib.parse.quote(sym),
              {'range': rng, 'interval': interval, 'includePrePost': 'false', 'events': 'div,splits'},
              tries=tries)
    res = (j.get('chart') or {}).get('result')
    if not res:
        raise RuntimeError(f'{sym} chart 결과 없음')
    r = res[0]
    meta = r.get('meta') or {}
    off = meta.get('gmtoffset', -18000)
    ts = r.get('timestamp') or []
    q = ((r.get('indicators') or {}).get('quote') or [{}])[0]
    out = {'t': [], 'o': [], 'h': [], 'l': [], 'c': [], 'v': [], 'meta': meta}
    for k, t in enumerate(ts):
        c = (q.get('close') or [None])[k] if k < len(q.get('close') or []) else None
        h = (q.get('high') or [None])[k] if k < len(q.get('high') or []) else None
        l = (q.get('low') or [None])[k] if k < len(q.get('low') or []) else None
        if c is None or h is None or l is None:
            continue
        d = datetime.fromtimestamp(t + off, tz=timezone.utc).strftime('%Y-%m-%d')
        if out['t'] and out['t'][-1] == d:   # 같은 날짜 중복(장중 스냅샷) → 마지막 값으로 교체
            for key in ('t', 'o', 'h', 'l', 'c', 'v'):
                out[key].pop()
        out['t'].append(d)
        out['o'].append((q.get('open') or [None])[k])
        out['h'].append(h)
        out['l'].append(l)
        out['c'].append(c)
        out['v'].append((q.get('volume') or [None])[k])
    return out


def y_summary(sym, modules=('assetProfile', 'price', 'summaryDetail', 'defaultKeyStatistics', 'financialData')):
    j = y_get('/v10/finance/quoteSummary/' + urllib.parse.quote(sym),
              {'modules': ','.join(modules), 'formatted': 'false'}, need_crumb=True, tries=3)
    res = (j.get('quoteSummary') or {}).get('result') or []
    return res[0] if res else {}


def y_timeseries(sym, types, start_ts=1483142400):
    """fundamentals-timeseries → {type: [(asOfDate, value, currency)]}
    연간·분기·TTM을 한 번에 요청하면 연간이 최신 1개로 잘리는 경우가 있어 주기별로 나눠 요청한다."""
    end = int(time.time()) + 86400
    groups = {}
    for t in types:
        key = 'annual' if t.startswith('annual') else ('quarterly' if t.startswith('quarterly') else 'other')
        groups.setdefault(key, []).append(t)
    out = {}
    for key, tlist in groups.items():
        try:
            j = y_get('/ws/fundamentals-timeseries/v1/finance/timeseries/' + urllib.parse.quote(sym),
                      {'symbol': sym, 'type': ','.join(tlist), 'period1': start_ts, 'period2': end,
                       'lang': 'en-US', 'region': 'US'}, tries=3)
        except Exception as e:
            print(f'  [yahoo ts] {sym} {key} 실패: {str(e)[:80]}')
            continue
        for r in (j.get('timeseries') or {}).get('result') or []:
            typ = ((r.get('meta') or {}).get('type') or [None])[0]
            if not typ or typ not in r:
                continue
            rows = []
            for it in r.get(typ) or []:
                if not it:
                    continue
                rv = (it.get('reportedValue') or {}).get('raw')
                if rv is None:
                    continue
                rows.append((it.get('asOfDate'), rv, it.get('currencyCode')))
            if len(rows) >= len(out.get(typ, [])):
                out[typ] = rows
    return out


# ─────────────────────────────────────────────────────────── TradingView
def tv_scan(payload, market='america', tries=3):
    url = f'https://scanner.tradingview.com/{market}/scan'
    return get_json(url, data=json.dumps(payload).encode(), tries=tries, timeout=40,
                    headers={'Content-Type': 'text/plain;charset=UTF-8',
                             'Origin': 'https://www.tradingview.com',
                             'Referer': 'https://www.tradingview.com/'})


def tv_rows(j, cols):
    out = []
    for row in j.get('data') or []:
        d = dict(zip(cols, row.get('d') or []))
        d['_s'] = row.get('s')
        out.append(d)
    return out


# ─────────────────────────────────────────────────────────── Nasdaq
NASDAQ_HDR = {'Accept': 'application/json, text/plain, */*', 'Origin': 'https://www.nasdaq.com',
              'Referer': 'https://www.nasdaq.com/'}


def nasdaq_json(path, params=None, tries=3):
    url = 'https://api.nasdaq.com' + path + ('?' + urllib.parse.urlencode(params) if params else '')
    return get_json(url, headers=NASDAQ_HDR, tries=tries, timeout=30)


def stooq_daily(sym):
    """마지막 폴백: stooq 일봉 CSV (미국 보통주만)."""
    if any(ch in sym for ch in '^=.'):
        return None
    txt = get_text(f'https://stooq.com/q/d/l/?s={sym.lower().replace("-", ".")}.us&i=d', tries=2, timeout=25)
    rows = [r.split(',') for r in txt.strip().splitlines()]
    if len(rows) < 3 or rows[0][0] != 'Date':
        return None
    out = {'t': [], 'h': [], 'l': [], 'c': []}
    for r in rows[1:][-300:]:
        try:
            out['t'].append(r[0]); out['h'].append(float(r[2])); out['l'].append(float(r[3])); out['c'].append(float(r[4]))
        except (ValueError, IndexError):
            continue
    return out if out['t'] else None
