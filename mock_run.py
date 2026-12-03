#!/usr/bin/env python3
"""오프라인 통합 테스트 — 네트워크 함수를 합성 데이터로 바꿔 build.py 전체를 돌린다.

    python3 tests/mock_run.py [--yahoo-down] [--tv-down] [--llm]
"""
import json
import math
import os
import random
import shutil
import sys
from datetime import date, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import net  # noqa
import fin  # noqa
import market  # noqa

random.seed(7)
YDOWN = '--yahoo-down' in sys.argv
TVDOWN = '--tv-down' in sys.argv
SESSION = '2026-12-02'

# ── 세션 달력 (평일 300개)
cal = []
d = date.fromisoformat(SESSION)
while len(cal) < 300:
    if d.weekday() < 5:
        cal.append(d.isoformat())
    d -= timedelta(days=1)
cal.reverse()

# ── 합성 유니버스
INDS = [('Electronic Technology', 'Semiconductors'), ('Technology Services', 'Packaged Software'),
        ('Health Technology', 'Biotechnology'), ('Finance', 'Regional Banks'), ('Retail Trade', 'Internet Retail'),
        ('Energy Minerals', 'Oil & Gas Production'), ('Utilities', 'Electric Utilities'),
        ('Producer Manufacturing', 'Industrial Machinery'), ('Electronic Technology', 'Aerospace & Defense'),
        ('Consumer Durables', 'Motor Vehicles'), ('Technology Services', 'Internet Software/Services')]
U = {}
names = ['NVIDIA Corporation', 'Apple Inc.', 'Microsoft Corporation', 'Amgen Inc.', 'Tesla, Inc.']
for i in range(320):
    t = ['NVDA', 'AAPL', 'MSFT', 'AMGN', 'TSLA'][i] if i < 5 else 'T' + ''.join(random.choice('ABCDEFGHJKLMNPQRSTUVWXYZ') for _ in range(3))
    if t in U:
        continue
    sec, ind = INDS[i % len(INDS)]
    px = random.uniform(10, 400)
    drift = random.choice([0.0015, -0.0015, 0.0, 0.003, -0.003])
    h, l, c = [], [], []
    for k in range(len(cal)):
        px *= math.exp(drift + random.gauss(0, 0.02))
        hi, lo = px * (1 + abs(random.gauss(0, 0.01))), px * (1 - abs(random.gauss(0, 0.01)))
        h.append(hi); l.append(lo); c.append(px)
    if i % 9 == 0:   # 강제 신고가
        c[-1] = max(h[:-1]) * 1.02; h[-1] = c[-1] * 1.005
    if i % 13 == 0:  # 강제 신저가
        c[-1] = min(l[:-1]) * 0.97; l[-1] = c[-1] * 0.995
    U[t] = {'n': names[i] if i < 5 else f'{t} Holdings Inc.', 'sec': sec, 'ind': ind, 'h': h, 'l': l, 'c': c,
            'mc': random.choice([1.2e9, 3e9, 8e9, 25e9, 120e9, 900e9]) * (50 if i < 3 else 1)}
SPLIT = list(U)[7]   # 이 종목은 캐시가 분할 전 가격이라고 가정


def fake_tv_scan(payload, market='america', tries=3):
    if TVDOWN:
        raise net.HttpError(403, 'tv')
    cols = payload.get('columns') or []
    data = []
    if payload.get('filter') and any(f.get('left') == 'exchange' for f in payload['filter']):
        for t, u in U.items():
            ch = (u['c'][-1] / u['c'][-2] - 1) * 100
            row = {'name': t, 'description': u['n'], 'close': u['c'][-1], 'change': ch, 'high': u['h'][-1],
                   'low': u['l'][-1], 'volume': 1e6, 'market_cap_basic': u['mc'], 'price_earnings_ttm': random.choice([None, 18.2, 35.5]),
                   'dividends_yield_current': random.choice([None, 0, 1.3]), 'sector': u['sec'], 'industry': u['ind'],
                   'price_52_week_high': max(u['h'][-252:]), 'price_52_week_low': min(u['l'][-252:]),
                   'High.3M': max(u['h'][-63:]), 'Low.3M': min(u['l'][-63:]), 'Perf.W': 1.0, 'Perf.1M': 2.0,
                   'Perf.3M': 3.0, 'Perf.YTD': 4.0, 'type': 'stock', 'subtype': 'common', 'currency': 'USD'}
            data.append({'s': 'NASDAQ:' + t, 'd': [row.get(c) for c in cols]})
    elif payload.get('symbols', {}).get('tickers'):
        for s in payload['symbols']['tickers']:
            data.append({'s': s, 'd': [5.0 for _ in cols]})
    return {'totalCount': len(data), 'data': data}


def fake_y_chart(sym, rng='1y', interval='1d', tries=5):
    if YDOWN:
        raise net.HttpError(429, sym)
    u = U.get(sym)
    if u is None:   # 지수/ETF
        rr = random.Random(sym)
        px, h, l, c = 100.0, [], [], []
        for _ in cal:
            px *= math.exp(rr.gauss(0.0005, 0.012)); h.append(px * 1.01); l.append(px * .99); c.append(px)
        return {'t': cal[-252:], 'h': h[-252:], 'l': l[-252:], 'c': c[-252:], 'o': c[-252:], 'v': [0] * 252, 'meta': {}}
    n = 252
    return {'t': cal[-n:], 'h': u['h'][-n:], 'l': u['l'][-n:], 'c': u['c'][-n:], 'o': u['c'][-n:], 'v': [0] * n, 'meta': {}}


def fake_y_quote(symbols, chunk=40):
    if YDOWN:
        return {}
    out = {}
    for s in symbols:
        if s in U:
            u = U[s]
            out[s] = {'symbol': s, 'regularMarketPrice': u['c'][-1], 'regularMarketDayHigh': u['h'][-1], 'regularMarketDayLow': u['l'][-1],
                      'regularMarketChangePercent': (u['c'][-1] / u['c'][-2] - 1) * 100, 'fiftyTwoWeekHigh': max(u['h'][-252:]),
                      'fiftyTwoWeekLow': min(u['l'][-252:]), 'trailingPE': 22.0, 'forwardPE': random.choice([15.5, None, -3]),
                      'epsForward': random.choice([2.0, -1.0]), 'epsTrailingTwelveMonths': 1.5, 'dividendRate': 0.5,
                      'marketCap': u['mc'], 'longName': u['n'], 'earningsTimestamp': 1764000000}
        else:
            out[s] = {'symbol': s, 'regularMarketPrice': 1452.3 if s == 'KRW=X' else 18000.0, 'regularMarketChangePercent': 0.42}
    return out


RSS = """<?xml version="1.0"?><rss><channel>
<item><title>Nvidia shares jump as AI chip demand surges</title><link>https://example.com/a</link><pubDate>{d}</pubDate></item>
<item><title>Biotech stocks slide after FDA rejects drug &amp; trial setback</title><link>https://example.com/b</link><pubDate>{d}</pubDate></item>
<item><title>Tesla robotaxi expansion lifts EV makers ($TSLA)</title><link>https://example.com/c</link><pubDate>{d}</pubDate></item>
<item><title>Oil falls as OPEC signals output hike</title><link>https://example.com/d</link><pubDate>{d}</pubDate></item>
</channel></rss>"""


def fake_fetch(url, **kw):
    from email.utils import format_datetime
    from datetime import datetime, timezone
    if 'api.nasdaq.com' in url:
        return json.dumps({'data': {'rows': [{'symbol': t, 'name': u['n'], 'marketCap': f"{u['mc']:.2f}", 'sector': 'Technology',
                                              'industry': u['ind']} for t, u in U.items()]}}).encode()
    if 'apewisdom' in url:
        return json.dumps({'results': [{'ticker': 'NVDA', 'name': 'NVIDIA', 'mentions': 300, 'mentions_24h_ago': 200, 'rank': 1, 'rank_24h_ago': 2},
                                       {'ticker': 'TSLA', 'name': 'Tesla', 'mentions': 250, 'mentions_24h_ago': 260, 'rank': 2, 'rank_24h_ago': 1}]}).encode()
    if 'reddit.com' in url and url.endswith('15'):
        return json.dumps({'data': {'children': [{'data': {'title': 'NVDA to the moon', 'score': 1200, 'num_comments': 300, 'permalink': '/r/x/1'}}]}}).encode()
    if 'stocktwits' in url:
        raise net.HttpError(403, url)
    return RSS.format(d=format_datetime(datetime.now(timezone.utc))).encode()


# ── SEC 합성: FY가 1월 말 종료(NVDA형) 회사
def q_end(fy, q):   # FYxxxx 는 (xxxx-1)년 2월 ~ xxxx년 1월
    base = date(fy - 1, 1, 28)
    return base + timedelta(days=91 * q)


def companyfacts():
    rev = {}   # (fy,q) -> value
    for fy in range(2018, 2028):
        for q in range(1, 5):
            rev[(fy, q)] = 1000 * (1.25 ** (fy - 2018)) * (1 + 0.05 * q)
    facts = {'Revenues': [], 'OperatingIncomeLoss': [], 'NetIncomeLoss': [], 'EarningsPerShareDiluted': [],
             'Assets': [], 'Liabilities': [], 'StockholdersEquity': [], 'CashAndCashEquivalentsAtCarryingValue': [],
             'LongTermDebt': [], 'ShortTermInvestments': []}

    def add_dur(concept, fy_f, form, fp, s, e, v, acc, filed):
        facts[concept].append({'start': s.isoformat(), 'end': e.isoformat(), 'val': v, 'accn': acc, 'fy': fy_f, 'fp': fp,
                               'form': form, 'filed': filed})

    def add_inst(concept, fy_f, form, fp, e, v, acc, filed):
        facts[concept].append({'end': e.isoformat(), 'val': v, 'accn': acc, 'fy': fy_f, 'fp': fp, 'form': form, 'filed': filed})
    for fy in range(2020, 2028):
        for q in (1, 2, 3):
            if fy == 2027 and q > 3:
                continue
            acc = f'Q-{fy}-{q}'; filed = (q_end(fy, q) + timedelta(days=30)).isoformat()
            for f in (fy, fy - 1):
                s, e = q_end(f, q - 1) + timedelta(days=1), q_end(f, q)
                add_dur('Revenues', fy, '10-Q', f'Q{q}', s, e, rev[(f, q)], acc, filed)
                add_dur('OperatingIncomeLoss', fy, '10-Q', f'Q{q}', s, e, rev[(f, q)] * .3, acc, filed)
                add_dur('NetIncomeLoss', fy, '10-Q', f'Q{q}', s, e, rev[(f, q)] * .2, acc, filed)
                add_dur('EarningsPerShareDiluted', fy, '10-Q', f'Q{q}', s, e, round(rev[(f, q)] * .2 / 1000, 2), acc, filed)
                if q > 1:
                    s0 = q_end(f, 0) + timedelta(days=1)
                    add_dur('Revenues', fy, '10-Q', f'Q{q}', s0, e, sum(rev[(f, k)] for k in range(1, q + 1)), acc, filed)
            add_inst('Assets', fy, '10-Q', f'Q{q}', q_end(fy, q), 5000 + fy, acc, filed)
            add_inst('Liabilities', fy, '10-Q', f'Q{q}', q_end(fy, q), 2000 + fy, acc, filed)
            add_inst('StockholdersEquity', fy, '10-Q', f'Q{q}', q_end(fy, q), 3000, acc, filed)
            add_inst('CashAndCashEquivalentsAtCarryingValue', fy, '10-Q', f'Q{q}', q_end(fy, q), 800, acc, filed)
            add_inst('LongTermDebt', fy, '10-Q', f'Q{q}', q_end(fy, q), 500, acc, filed)
        if fy <= 2026:
            acc = f'K-{fy}'; filed = (q_end(fy, 4) + timedelta(days=50)).isoformat()
            for f in (fy, fy - 1, fy - 2):
                s, e = q_end(f, 0) + timedelta(days=1), q_end(f, 4)
                tot = sum(rev[(f, k)] for k in range(1, 5))
                add_dur('Revenues', fy, '10-K', 'FY', s, e, tot, acc, filed)
                add_dur('OperatingIncomeLoss', fy, '10-K', 'FY', s, e, tot * .3, acc, filed)
                add_dur('NetIncomeLoss', fy, '10-K', 'FY', s, e, tot * .2, acc, filed)
                add_dur('EarningsPerShareDiluted', fy, '10-K', 'FY', s, e, round(tot * .2 / 1000, 2), acc, filed)
            for f in (fy, fy - 1):
                for c, v in (('Assets', 6000 + f), ('Liabilities', 2500), ('StockholdersEquity', 3500),
                             ('CashAndCashEquivalentsAtCarryingValue', 900), ('LongTermDebt', 400), ('ShortTermInvestments', 100)):
                    add_inst(c, fy, '10-K', 'FY', q_end(f, 4), v, acc, filed)
    return {'facts': {'us-gaap': {c: {'units': {('USD/shares' if 'PerShare' in c else 'USD'): v}} for c, v in facts.items()}}}, rev


CF, REV = companyfacts()
INSTANCE = """<?xml version="1.0"?>
<xbrl xmlns="http://www.xbrl.org/2003/instance" xmlns:xbrldi="http://xbrl.org/2006/xbrldi" xmlns:us-gaap="http://fasb.org/us-gaap/2024" xmlns:srt="http://fasb.org/srt/2024">
<context id="c1"><entity><segment><xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">nvda:ComputeAndNetworkingMember</xbrldi:explicitMember></segment></entity><period><startDate>2025-01-27</startDate><endDate>2026-01-25</endDate></period></context>
<context id="c2"><entity><segment><xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">nvda:GraphicsMember</xbrldi:explicitMember><xbrldi:explicitMember dimension="srt:ConsolidationItemsAxis">us-gaap:OperatingSegmentsMember</xbrldi:explicitMember></segment></entity><period><startDate>2025-01-27</startDate><endDate>2026-01-25</endDate></period></context>
<context id="c3"><entity><segment><xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">nvda:ComputeAndNetworkingMember</xbrldi:explicitMember></segment></entity><period><startDate>2024-01-29</startDate><endDate>2025-01-26</endDate></period></context>
<context id="c4"><entity><segment><xbrldi:explicitMember dimension="us-gaap:StatementBusinessSegmentsAxis">nvda:GraphicsMember</xbrldi:explicitMember></segment></entity><period><startDate>2024-01-29</startDate><endDate>2025-01-26</endDate></period></context>
<us-gaap:Revenues contextRef="c1" unitRef="usd" decimals="-6">180000000000</us-gaap:Revenues>
<us-gaap:Revenues contextRef="c2" unitRef="usd" decimals="-6">20000000000</us-gaap:Revenues>
<us-gaap:Revenues contextRef="c3" unitRef="usd" decimals="-6">116000000000</us-gaap:Revenues>
<us-gaap:Revenues contextRef="c4" unitRef="usd" decimals="-6">14000000000</us-gaap:Revenues>
<us-gaap:OperatingIncomeLoss contextRef="c1" unitRef="usd" decimals="-6">120000000000</us-gaap:OperatingIncomeLoss>
<us-gaap:OperatingIncomeLoss contextRef="c3" unitRef="usd" decimals="-6">80000000000</us-gaap:OperatingIncomeLoss>
</xbrl>"""
LAB = """<?xml version="1.0"?><linkbase xmlns="http://www.xbrl.org/2003/linkbase" xmlns:xlink="http://www.w3.org/1999/xlink"><labelLink>
<loc xlink:type="locator" xlink:href="nvda-20260125.xsd#nvda_ComputeAndNetworkingMember" xlink:label="loc1"/>
<label xlink:type="resource" xlink:label="lab1" xlink:role="http://www.xbrl.org/2003/role/terseLabel">Compute &amp; Networking</label>
<labelArc xlink:type="arc" xlink:from="loc1" xlink:to="lab1"/></labelLink></linkbase>"""


def fake_sec_get(url, as_json=True, tries=4):
    if 'company_tickers' in url:
        return {'0': {'cik_str': 1045810, 'ticker': 'NVDA', 'title': 'NVIDIA'}}
    if 'companyfacts' in url:
        return CF
    if 'submissions' in url:
        return {'filings': {'recent': {'form': ['10-K', '10-Q', '10-K'], 'accessionNumber': ['0001-26-000001', 'x', '0001-23-000001'],
                                       'reportDate': ['2026-01-25', '2025-10-26', '2023-01-29']}}}
    if url.endswith('index.json'):
        return {'directory': {'item': [{'name': 'nvda-20260125_htm.xml'}, {'name': 'nvda-20260125_lab.xml'}, {'name': 'FilingSummary.xml'}]}}
    if url.endswith('_htm.xml'):
        return INSTANCE.encode()
    if url.endswith('_lab.xml'):
        return LAB.encode()
    raise net.HttpError(404, url)


def fake_summary(sym, modules=()):
    return {'assetProfile': {'sector': 'Technology', 'industry': 'Semiconductors', 'fullTimeEmployees': 36000,
                             'website': 'https://www.nvidia.com', 'city': 'Santa Clara', 'state': 'CA', 'country': 'United States',
                             'longBusinessSummary': f'{sym} designs things & sells <them>.'},
            'price': {'longName': U.get(sym, {}).get('n', sym)}}


def fake_ts(sym, types, start_ts=0):
    return {'annualTotalRevenue': [('2022-12-31', 100.0, 'USD'), ('2023-12-31', 120.0, 'USD'), ('2024-12-31', 150.0, 'USD')],
            'quarterlyTotalRevenue': [('2024-03-31', 30.0, 'USD'), ('2024-06-30', 35.0, 'USD'), ('2024-09-30', 40.0, 'USD'),
                                      ('2024-12-31', 45.0, 'USD'), ('2025-03-31', 50.0, 'USD')],
            'annualTotalAssets': [('2024-12-31', 500.0, 'USD')], 'quarterlyTotalAssets': [('2025-03-31', 520.0, 'USD')]}


net.tv_scan = fake_tv_scan
net.y_chart = fake_y_chart
net.y_quote = fake_y_quote
net.fetch = fake_fetch
net.y_summary = fake_summary
net.y_timeseries = fake_ts
net.stooq_daily = lambda s: None
fin.sec_get = fake_sec_get
fin.net = net

if '--llm' in sys.argv:
    import llm
    llm.KEY = 'test'
    _n = {'i': 0}

    def fake_post(body, timeout=300):
        _n['i'] += 1
        sysmsg = body.get('system', '')
        if '리서치 어시스턴트' in sysmsg:   # BM 번역
            txt = body['messages'][0]['content']
            import re as _re
            tks = _re.findall(r'^### (\S+) \|', txt, _re.M)
            return {'content': [{'type': 'text', 'text': '<json>' + json.dumps({t: {'bm': f'{t}는 반도체를 설계해 판매한다.', 'pts': ['데이터센터 GPU', '게이밍']} for t in tks}, ensure_ascii=False) + '</json>'}],
                    'stop_reason': 'end_turn', 'usage': {'input_tokens': 1000, 'output_tokens': 300}}
        if len(body['messages']) == 1:    # 첫 호출은 pause_turn
            return {'content': [{'type': 'server_tool_use', 'id': 's1', 'name': 'web_search', 'input': {'query': 'nvidia'}},
                                {'type': 'web_search_tool_result', 'tool_use_id': 's1', 'content': [{'type': 'web_search_result', 'url': 'https://www.bloomberg.com/x', 'title': 'Nvidia rallies'}]}],
                    'stop_reason': 'pause_turn', 'usage': {'input_tokens': 20000, 'output_tokens': 100, 'server_tool_use': {'web_search_requests': 1}}}
        brief = {'market': {'headline': 'AI 반도체 강세, 바이오 약세', 'bullets': ['나스닥 +0.4%', 'SMH 1주 +4.0%']},
                 'themes': [{'key': 'semis', 'name': '반도체', 'stance': '강세', 'title': 'AI 칩 수요 재확인',
                             'reasons': [{'text': '엔비디아 데이터센터 매출 가이던스 상향', 'src': [0]}, {'text': '수급 개선 (해석)', 'src': []}],
                             'stocks': [{'t': 'NVDA', 'note': '실적 후 상승'}], 'social': 'r/wallstreetbets에서 NVDA 언급 50% 증가'},
                            {'key': 'quantum', 'name': '양자컴퓨팅', 'stance': '강세', 'title': '정부 지원 기대',
                             'reasons': [{'text': '테스트', 'src': [1]}], 'stocks': [], 'social': ''}],
                 'watch': ['12/05 고용지표'], 'sources': [{'title': 'Nvidia rallies', 'url': 'https://www.bloomberg.com/x', 'outlet': 'Bloomberg'},
                                                     {'title': 'Quantum', 'url': 'https://example.com/q', 'outlet': 'Reuters'}]}
        return {'content': [{'type': 'text', 'text': '정리합니다.\n<json>' + json.dumps(brief, ensure_ascii=False) + '</json>'}],
                'stop_reason': 'end_turn', 'usage': {'input_tokens': 30000, 'output_tokens': 3000}}
    llm._post = fake_post

if __name__ == '__main__':
    # 깨끗한 상태로 (캐시는 '분할 전' 종목을 하나 심어 둔다)
    for p in (('_site',) if '--keep' in sys.argv else ('data', '.cache', '_site')):
        shutil.rmtree(os.path.join(ROOT, p), ignore_errors=True)
    os.makedirs(os.path.join(ROOT, '.cache'), exist_ok=True)
    if '--seed-cache' in sys.argv:
        H = {}
        for t, u in list(U.items())[:200]:
            mult = 4 if t == SPLIT else 1
            H[t] = {'t': cal[-251:-1], 'h': [x * mult for x in u['h'][-251:-1]], 'l': [x * mult for x in u['l'][-251:-1]],
                    'c': [x * mult for x in u['c'][-251:-1]]}
        json.dump({'s': H}, open(os.path.join(ROOT, '.cache', 'hist.json'), 'w'))
    market.expected_session = lambda: SESSION
    import build
    build.main()
