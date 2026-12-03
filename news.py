# -*- coding: utf-8 -*-
"""뉴스·소셜 수집 — Bloomberg/CNBC/MarketWatch/Yahoo RSS, Google News(테마 검색), Reddit(ApeWisdom·r/), StockTwits."""
import html
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import net
from themes import THEMES

FEEDS = [
    ('Bloomberg', 'https://feeds.bloomberg.com/markets/news.rss'),
    ('Bloomberg', 'https://feeds.bloomberg.com/technology/news.rss'),
    ('Bloomberg', 'https://feeds.bloomberg.com/industries/news.rss'),
    ('Bloomberg', 'https://feeds.bloomberg.com/economics/news.rss'),
    ('CNBC', 'https://www.cnbc.com/id/100003114/device/rss/rss.html'),
    ('CNBC', 'https://www.cnbc.com/id/20910258/device/rss/rss.html'),
    ('CNBC', 'https://www.cnbc.com/id/19854910/device/rss/rss.html'),
    ('CNBC', 'https://www.cnbc.com/id/15839135/device/rss/rss.html'),
    ('MarketWatch', 'https://feeds.content.dowjones.io/public/rss/mw_topstories'),
    ('MarketWatch', 'https://feeds.content.dowjones.io/public/rss/mw_marketpulse'),
    ('Yahoo Finance', 'https://finance.yahoo.com/news/rssindex'),
    ('Investing.com', 'https://www.investing.com/rss/news_25.rss'),
    ('Seeking Alpha', 'https://seekingalpha.com/market_currents.xml'),
]

GN_QUERY = {
    'semis': 'semiconductor stocks', 'software': 'software stocks', 'internet': 'internet media stocks',
    'hardware': 'tech hardware stocks', 'biotech': 'biotech stocks', 'medtech': 'medtech healthcare stocks',
    'finance': 'bank stocks', 'crypto': 'bitcoin crypto stocks', 'consumer': 'retail consumer stocks',
    'autos': 'EV auto stocks', 'staples': 'consumer staples stocks', 'industrial': 'industrial stocks',
    'aerodef': 'defense aerospace stocks', 'transport': 'transportation airline stocks',
    'energy': 'oil energy stocks', 'power': 'utility nuclear power stocks', 'clean': 'solar clean energy stocks',
    'materials': 'materials mining stocks', 'reits': 'REIT real estate stocks',
}

_TAG = re.compile(r'<[^>]+>')


def _clean(s):
    return re.sub(r'\s+', ' ', html.unescape(_TAG.sub(' ', s or ''))).strip()


def _when(s):
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        try:
            return datetime.fromisoformat(s.replace('Z', '+00:00'))
        except Exception:
            return None


def parse_rss(raw, source):
    out = []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return out
    for it in root.iter():
        tag = it.tag.rsplit('}', 1)[-1]
        if tag not in ('item', 'entry'):
            continue
        g = {}
        for ch in it:
            k = ch.tag.rsplit('}', 1)[-1]
            if k == 'link' and ch.get('href'):
                g['link'] = ch.get('href')
            elif k not in g:
                g[k] = (ch.text or '').strip()
        title = _clean(g.get('title'))
        link = g.get('link') or g.get('guid')
        if not title or not link:
            continue
        src = source
        if source == 'Google News' and g.get('source'):
            src = _clean(g.get('source'))
        elif source == 'Google News' and ' - ' in title:
            title, src = title.rsplit(' - ', 1)
        ts = _when(g.get('pubDate') or g.get('published') or g.get('updated'))
        out.append({'t': title, 'u': link, 's': src, 'ts': ts.isoformat(timespec='minutes') if ts else None,
                    'd': _clean(g.get('description') or g.get('summary'))[:300]})
    return out


def _feed(src_url):
    src, url = src_url
    try:
        return parse_rss(net.fetch(url, tries=2, timeout=20), src)
    except Exception as e:
        print(f'  [rss] {src} 실패: {str(e)[:90]}')
        return None


def fresh(items, hours=36):
    lim = datetime.now(timezone.utc) - timedelta(hours=hours)
    out = []
    for x in items:
        if not x.get('ts'):
            out.append(x)
            continue
        try:
            if datetime.fromisoformat(x['ts']) >= lim:
                out.append(x)
        except Exception:
            out.append(x)
    return out


def headlines(status, tickers_for_yahoo=()):
    jobs = list(FEEDS)
    for key, q in GN_QUERY.items():
        jobs.append(('Google News', 'https://news.google.com/rss/search?' + urllib.parse.urlencode(
            {'q': q + ' when:1d', 'hl': 'en-US', 'gl': 'US', 'ceid': 'US:en'}), key))
    for t in tickers_for_yahoo:
        jobs.append(('Yahoo Finance', f'https://feeds.finance.yahoo.com/rss/2.0/headline?s={t}&region=US&lang=en-US', '$' + t))
    res, ok, fail = [], 0, 0

    def run(job):
        src, url = job[0], job[1]
        items = _feed((src, url))
        return job, items

    with ThreadPoolExecutor(max_workers=6) as ex:
        for job, items in ex.map(run, jobs):
            if items is None:
                fail += 1
                continue
            ok += 1
            tag = job[2] if len(job) > 2 else None
            for x in items[:25]:
                if tag and tag.startswith('$'):
                    x['tick'] = [tag[1:]]
                elif tag:
                    x['gth'] = tag
                res.append(x)
    # 중복 제거 (제목 정규화)
    seen, out = set(), []
    for x in res:
        k = re.sub(r'[^a-z0-9]', '', x['t'].lower())[:80]
        if k in seen:
            continue
        seen.add(k)
        out.append(x)
    out = fresh(out)
    out.sort(key=lambda x: x.get('ts') or '', reverse=True)
    status['news'] = f'피드 {ok}/{ok + fail} 성공, 헤드라인 {len(out)}건'
    return out


# ─────────────────────────────────────────────── 매칭
_GENERIC = {'match', 'insight', 'progress', 'target', 'monster', 'block', 'snap', 'box', 'bill', 'zoom', 'open',
            'american', 'united', 'first', 'global', 'national', 'general', 'international', 'digital', 'capital',
            'energy', 'pacific', 'atlantic', 'western', 'eastern', 'southern', 'northern', 'central', 'new',
            'the', 'trade', 'bank', 'financial', 'technologies', 'systems', 'solutions', 'therapeutics',
            'pharmaceuticals', 'health', 'healthcare', 'medical', 'one', 'axon', 'arm', 'apple', 'amazon'}


def build_name_index(rows, top=700):
    """회사명(정규화) → 티커. 흔한 영단어 회사명은 티커 표기($AAPL, (NASDAQ: AAPL))로만 매칭."""
    from market import base_name
    idx = []
    for r in sorted(rows, key=lambda r: -(r.get('mc') or 0))[:top]:
        nm = base_name(r['n'])
        first = nm.split(' ')[0] if nm else ''
        cand = None
        if len(nm) >= 5 and nm.lower() not in _GENERIC:
            cand = nm
        if len(first) >= 5 and first.lower() not in _GENERIC:
            cand = cand or first
        if r['t'] in ('AAPL', 'AMZN', 'ARM', 'AXON'):   # 대형주는 회사명 그대로 허용
            cand = {'AAPL': 'Apple', 'AMZN': 'Amazon', 'ARM': 'Arm Holdings', 'AXON': 'Axon'}[r['t']]
        if cand:
            idx.append((re.compile(r'\b' + re.escape(cand) + r"(?:'s)?\b", re.I), r['t']))
    return idx


_TK = re.compile(r'(?:\$|\b(?:NASDAQ|Nasdaq|NYSE)\s*:\s*)([A-Z]{1,5})\b')


def tag_items(items, idx, universe_set, theme_of_ticker):
    for x in items:
        tk = set(x.get('tick') or [])
        text = x['t']
        for m in _TK.finditer(text + ' ' + (x.get('d') or '')[:120]):
            if m.group(1) in universe_set:
                tk.add(m.group(1))
        for rx, t in idx:
            if rx.search(text):
                tk.add(t)
        x['tick'] = sorted(tk)[:5]
        th = set(theme_of_ticker[t] for t in x['tick'] if t in theme_of_ticker)
        low = ' ' + text.lower() + ' '
        for key, _, _, kws in THEMES:
            if any(k in low for k in kws):
                th.add(key)
        if x.get('gth'):
            th.add(x['gth'])
        x['th'] = sorted(th)
    return items


# ─────────────────────────────────────────────── 소셜
def reddit_social(status):
    out = {'ape': [], 'posts': [], 'st': []}
    try:
        j = net.get_json('https://apewisdom.io/api/v1.0/filter/all-stocks/page/1', tries=2, timeout=20)
        for r in (j.get('results') or [])[:30]:
            out['ape'].append({'t': r.get('ticker'), 'n': _clean(r.get('name')), 'm': r.get('mentions'),
                               'm0': r.get('mentions_24h_ago'), 'up': r.get('upvotes'),
                               'rk': r.get('rank'), 'rk0': r.get('rank_24h_ago')})
    except Exception as e:
        print(f'  [ApeWisdom] 실패: {str(e)[:90]}')
    for sub in ('wallstreetbets', 'stocks', 'investing'):
        got = False
        for url in (f'https://www.reddit.com/r/{sub}/top.json?t=day&limit=15',
                    f'https://old.reddit.com/r/{sub}/top/.rss?t=day'):
            try:
                raw = net.fetch(url, tries=1, timeout=15, headers={'User-Agent': 'us-daily-dashboard/1.0 (by u/usdaily)'})
                if url.endswith('15'):
                    j = __import__('json').loads(raw.decode('utf-8', 'replace'))
                    for c in (j.get('data') or {}).get('children') or []:
                        d = c.get('data') or {}
                        if d.get('stickied'):
                            continue
                        out['posts'].append({'sub': sub, 't': _clean(d.get('title')), 'sc': d.get('score'),
                                             'cm': d.get('num_comments'),
                                             'u': 'https://www.reddit.com' + (d.get('permalink') or '')})
                else:
                    for it in parse_rss(raw, 'Reddit')[:12]:
                        out['posts'].append({'sub': sub, 't': it['t'], 'sc': None, 'cm': None, 'u': it['u']})
                got = True
                break
            except Exception as e:
                print(f'  [reddit] r/{sub} {url[:30]} 실패: {str(e)[:60]}')
        time.sleep(0.5)
    try:
        j = net.get_json('https://api.stocktwits.com/api/2/trending/symbols.json', tries=1, timeout=15)
        for s in (j.get('symbols') or [])[:20]:
            out['st'].append({'t': s.get('symbol'), 'n': s.get('title')})
    except Exception as e:
        print(f'  [stocktwits] 실패: {str(e)[:60]}')
    status['social'] = f"ApeWisdom {len(out['ape'])}, Reddit 글 {len(out['posts'])}, StockTwits {len(out['st'])}"
    return out
