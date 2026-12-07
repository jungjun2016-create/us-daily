#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""US Market Daily 빌드 — 데이터 수집 → data/ 갱신 → _site/ 조립.

    python3 build.py                  # 정상 빌드
    python3 build.py --force-details  # 기업 상세 캐시 전부 재수집

어떤 단계가 실패해도 가능한 데이터로 페이지를 만든다. (리스트가 하나도 없을 때만 실패 종료)
"""
import hashlib
import json
import os
import shutil
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fin      # noqa: E402
import llm      # noqa: E402
import market   # noqa: E402
import news     # noqa: E402
from themes import THEMES, THEME_NAME, THEME_ETF, EXTRA_ETFS  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))   # 모든 파일이 레포 최상위에 있는 평면 구조
DATA = os.path.join(ROOT, 'data')
CO = os.path.join(DATA, 'co')
ARCH = os.path.join(DATA, 'archive')
CACHE = os.path.join(ROOT, '.cache')
SITE_FILES = ['index.html', 'app.js']
OUT = os.path.join(ROOT, '_site')
KST = timezone(timedelta(hours=9))

MIN_MCAP = float(os.environ.get('MIN_MCAP_USD') or 1e9)
MOVER_MCAP = float(os.environ.get('MOVER_MIN_MCAP_USD') or 2e9)
DETAIL_BUDGET = int(os.environ.get('DETAIL_BUDGET_SEC') or 900)
DETAIL_MAX_AGE = int(os.environ.get('DETAIL_MAX_AGE_DAYS') or 45)
LLM_MAX_BM = int(os.environ.get('LLM_MAX_BM') or 120)
FORCE_DETAILS = '--force-details' in sys.argv or os.environ.get('FORCE_DETAILS') == 'true'


def jload(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return default


def jdump(obj, p, pretty=False):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        if pretty:
            json.dump(obj, f, ensure_ascii=False, indent=1)
        else:
            json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))


def rnd(x, n=2):
    return round(x, n) if isinstance(x, (int, float)) else x


def step(name, fn, status, default=None):
    t = time.time()
    print(f'\n▶ {name}')
    try:
        r = fn()
        print(f'  ✓ {name} ({time.time() - t:.0f}s)')
        return r
    except Exception as e:
        traceback.print_exc()
        status.setdefault('errors', []).append(f'{name}: {str(e)[:160]}')
        print(f'  ✗ {name} 실패 → 대체값 사용')
        return default


def item(r):
    """리스트/상세 공통 행."""
    return {'t': r['t'], 'n': r.get('ename') or r['n'], 'th': r['th'], 'mc': rnd(r.get('mc'), 0), 'mck': r.get('mck'),
            'pe': r.get('pe'), 'fpe': r.get('fpe'), 'dy': r.get('dy'), 'c': rnd(r['c'], 2), 'ch': rnd(r.get('ch')),
            'r1w': rnd(r.get('r1w'), 1), 'r1m': rnd(r.get('r1m'), 1), 'r3m': rnd(r.get('r3m'), 1),
            'ytd': rnd(r.get('ytd'), 1), 'offhi': rnd(r.get('offhi'), 1), 'hi52': rnd(r.get('hi52v')),
            'lo52': rnd(r.get('lo52v')), 'young': r.get('young') or None, 'ax': r.get('approx') or None,
            'b52h': r.get('nh52') or None, 'b52l': r.get('nl52') or None, 'ind': r.get('ind'),
            'sp': r.get('spark')}


def auto_stance(t):
    e = t.get('etf') or {}
    w1, d1 = e.get('w1'), e.get('d1')
    net_hl = (t['nh52'] + t['nh60'] * 0.5) - (t['nl52'] + t['nl60'] * 0.5)
    score = (w1 or 0) * 0.6 + (d1 or 0) * 0.8 + net_hl * 0.15 + (t['avg'] or 0) * 0.5
    t['score'] = round(score, 2)
    if score >= 1.5:
        return '강세'
    if score <= -1.5:
        return '약세'
    return '혼조'


def main():
    T0 = time.time()
    status = {}
    os.makedirs(CO, exist_ok=True)
    os.makedirs(ARCH, exist_ok=True)
    os.makedirs(CACHE, exist_ok=True)
    state = jload(os.path.join(DATA, 'state.json'), {}) or {}
    prev_latest = jload(os.path.join(ARCH, (state.get('session') or 'none') + '.json'), {}) or {}

    cal = step('세션 달력', lambda: market.session_calendar(status), status, default=None)
    if not cal:
        cal = [market.expected_session()]
    session = cal[-1]
    ny = market.ny_now()
    intraday = ny.date().isoformat() == session and (ny.hour, ny.minute) < (16, 0) and ny.weekday() < 5
    print(f'세션 {session} (장중 여부 {intraday})')

    idx = step('지수·환율', lambda: market.indices(status, prev_latest.get('indices')), status, default=[]) or []
    fx = market.usdkrw(idx, (prev_latest.get('meta') or {}).get('fx'))

    rows = step('유니버스 스냅샷', lambda: market.snapshot(MIN_MCAP, status, os.path.join(DATA, 'universe.json')),
                status, default=None)
    if not rows:
        print('유니버스를 만들지 못했다 — 이전 페이지를 유지한다')
        sys.exit(2)
    H = step('일봉 캐시', lambda: market.update_history(rows, cal, session, os.path.join(CACHE, 'hist.json'), status),
             status, default={}) or {}
    market.classify(rows, H, session, fx)
    approx_n = sum(1 for r in rows if r['approx'])
    status['approx'] = f'{approx_n}/{len(rows)}종목 근사 판정' if approx_n else '전 종목 일봉 기준 판정'
    by_t = {r['t']: r for r in rows}

    def pick(flag):
        return sorted([r for r in rows if r[flag]], key=lambda r: -(r.get('mc') or 0))

    L = {'nh52': pick('nh52'), 'nh60': pick('nh60'), 'nl52': pick('nl52'), 'nl60': pick('nl60')}
    big = [r for r in rows if (r.get('mc') or 0) >= MOVER_MCAP and r.get('ch') is not None]
    movers = {'up': sorted(big, key=lambda r: -r['ch'])[:15], 'dn': sorted(big, key=lambda r: r['ch'])[:15]}
    listed = list(dict.fromkeys([r['t'] for k in L for r in L[k]] + [r['t'] for k in movers for r in movers[k]]))
    step('밸류에이션', lambda: market.valuations(by_t, listed, status), status)
    etfs = step('테마 ETF', lambda: market.etf_perf(status), status, default={}) or {}

    # 테마 집계
    themes = []
    for key, name, etf, _ in THEMES:
        mem = [r for r in rows if r['th'] == key]
        if not mem and key != 'other':
            continue
        chs = [r['ch'] for r in mem if r.get('ch') is not None]
        wsum = sum((r.get('mc') or 0) for r in mem if r.get('ch') is not None) or 1
        cap_avg = sum((r.get('mc') or 0) * r['ch'] for r in mem if r.get('ch') is not None) / wsum if chs else None
        mv = sorted([r for r in mem if r.get('ch') is not None and (r.get('mc') or 0) >= MOVER_MCAP],
                    key=lambda r: -abs(r['ch']))
        themes.append({'key': key, 'name': name, 'etf_s': etf, 'etf': etfs.get(etf) if etf else None,
                       'n': len(mem), 'adv': sum(1 for c in chs if c > 0), 'dec': sum(1 for c in chs if c < 0),
                       'avg': rnd(cap_avg), 'nh52': sum(r['nh52'] for r in mem), 'nl52': sum(r['nl52'] for r in mem),
                       'nh60': sum(r['nh60'] for r in mem), 'nl60': sum(r['nl60'] for r in mem),
                       'top': [r['t'] for r in mv[:8]],
                       'top_d': [{'t': r['t'], 'n': r.get('ename') or r['n'], 'ch': rnd(r['ch']), 'mck': r.get('mck')}
                                 for r in mv[:8]]})
    for t in themes:
        t['stance'] = auto_stance(t)
    themes.sort(key=lambda t: -abs(t['score']))

    # 뉴스·소셜
    hot = [r['t'] for r in (movers['up'][:6] + movers['dn'][:6] + L['nh52'][:6] + L['nl52'][:4])]
    hot = list(dict.fromkeys(hot))[:20]
    heads = step('뉴스 헤드라인', lambda: news.headlines(status, [market.ysym(t) for t in hot]), status, default=[]) or []
    if heads:
        idx_names = news.build_name_index(rows)
        news.tag_items(heads, idx_names, set(by_t), {r['t']: r['th'] for r in rows})
    social = step('Reddit·StockTwits', lambda: news.reddit_social(status), status,
                  default={'ape': [], 'posts': [], 'st': []})

    # 기업 상세
    probe = step('SEC 접속 점검', fin.sec_probe, status, default={}) or {}
    status['sec_probe'] = ' / '.join(f'{k}.sec.gov {v}' for k, v in probe.items())
    tm = step('SEC 티커맵', lambda: fin.ticker_map(os.path.join(DATA, 'sec_tickers.json')), status, default=({}, 'step 실패'))
    tmap, sec_err = tm if isinstance(tm, tuple) else (tm or {}, None)
    status['sec'] = f'티커맵 {len(tmap):,}개' + (f' (오류: {sec_err})' if sec_err else '')
    detail_targets = list(dict.fromkeys(listed + [t for th in themes for t in th['top'][:4]]))
    detail_targets.sort(key=lambda t: -((by_t.get(t) or {}).get('mc') or 0))

    def need_refresh(t):
        p = os.path.join(CO, t + '.json')
        if FORCE_DETAILS or not os.path.exists(p):
            return True
        d = jload(p, {}) or {}
        try:
            upd = datetime.fromisoformat(d.get('updated'))
        except Exception:
            return True
        age = (datetime.now(timezone.utc) - upd).days
        if age >= DETAIL_MAX_AGE:
            return True
        if len((d.get('annual') or {}).get('cols') or []) < 2 and \
                datetime.now(timezone.utc) - upd > timedelta(hours=20):
            return True       # 예전 방식으로 받은 1개년짜리 Yahoo 재무는 다시 받는다
        cik = tmap.get(t.upper()) or tmap.get(t.replace('.', '-').upper())
        cik = cik or d.get('cik')
        if cik and fin.SEC_OK['data'] and 'SEC' not in (d.get('src') or '') and \
                datetime.now(timezone.utc) - upd > timedelta(hours=20):
            return True       # SEC 대상인데 지난번에 SEC를 못 받은 종목은 다음 날 다시 시도
        earn = (by_t.get(t) or {}).get('earn')
        if earn:
            e = datetime.fromtimestamp(earn, tz=timezone.utc)
            if upd < e < datetime.now(timezone.utc) - timedelta(days=2):
                return True       # 실적 발표 후 10-Q/10-K 반영
        return not d.get('annual')

    todo = [t for t in detail_targets if need_refresh(t)]
    missing_first = sorted(todo, key=lambda t: (os.path.exists(os.path.join(CO, t + '.json')),
                                                -((by_t.get(t) or {}).get('mc') or 0)))
    print(f'\n▶ 기업 상세: 대상 {len(detail_targets)}, 갱신 필요 {len(todo)}')
    done, t_start = 0, time.time()

    def one(t):
        prev = jload(os.path.join(CO, t + '.json'), {}) or {}
        cik = tmap.get(t.upper()) or tmap.get(t.replace('.', '-').upper())
        d = fin.build_company(t, market.ysym(t), cik, prev=prev)
        r = by_t.get(t) or {}
        d['name'] = d.get('profile', {}).get('name') or r.get('ename') or r.get('n')
        d['th'] = r.get('th')
        d['ind'] = r.get('ind')
        return t, d

    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {}
        it = iter(missing_first)
        for _ in range(3):
            t = next(it, None)
            if t:
                futs[ex.submit(one, t)] = t
        while futs:
            for f in as_completed(list(futs)):
                futs.pop(f)
                try:
                    t, d = f.result()
                    jdump(d, os.path.join(CO, t + '.json'))
                    done += 1
                    print(f"  {t:6s} 연간 {len((d.get('annual') or {}).get('cols') or [])} 분기 "
                          f"{len((d.get('quarter') or {}).get('cols') or [])} 부문 "
                          f"{len((d.get('seg') or {}).get('items') or [])} {'; '.join(d.get('notes') or [])}")
                except Exception as e:
                    print(f'  상세 실패: {e}')
                if time.time() - t_start < DETAIL_BUDGET:
                    t = next(it, None)
                    if t:
                        futs[ex.submit(one, t)] = t
                break
    status['details'] = f'갱신 {done}/{len(todo)} (대상 {len(detail_targets)})'
    src_cnt = {}
    for f in os.listdir(CO):
        if f.endswith('.json'):
            sname = ((jload(os.path.join(CO, f), {}) or {}).get('src') or '없음').split(' (')[0]
            src_cnt[sname] = src_cnt.get(sname, 0) + 1
    status['details_src'] = ', '.join(f'{k} {v}' for k, v in sorted(src_cnt.items(), key=lambda x: -x[1]))
    status['sec_req'] = f"성공 {fin.SEC_STATS['ok']} / 실패 {fin.SEC_STATS['fail']}" + (
        f" · 마지막 오류 {fin.SEC_STATS['last_err']}" if fin.SEC_STATS['last_err'] else '')

    # LLM
    brief, llm_note = None, None
    if llm.enabled():
        def do_bm():
            cands = []
            for t in detail_targets:
                d = jload(os.path.join(CO, t + '.json'), {}) or {}
                pr = d.get('profile') or {}
                en = pr.get('bm_en')
                if not en:
                    continue
                h = hashlib.md5(en.encode()).hexdigest()[:10]
                if pr.get('bm_h') == h and pr.get('bm_kr') and pr.get('bm_v') == llm.BM_VERSION:
                    continue
                cands.append((t, d, en, h))
            cands = cands[:LLM_MAX_BM]
            parts = [cands[i:i + 5] for i in range(0, len(cands), 5)]

            def work(part):
                try:
                    res, _ = llm.bm_translate([{'t': t, 'n': d.get('name') or t, 'en': en} for t, d, en, h in part])
                    return part, res
                except Exception as e:
                    print(f'  BM 번역 실패: {e}')
                    return part, {}
            n = 0
            with ThreadPoolExecutor(max_workers=3) as ex:
                for part, res in ex.map(work, parts):
                    for t, d, en, h in part:
                        x = res.get(t)
                        if isinstance(x, dict):
                            x = x.get('bm') or x.get('ko')
                        if isinstance(x, str) and len(x) > 20:
                            d['profile']['bm_kr'] = x.strip(); d['profile']['pts'] = []
                            d['profile']['bm_h'] = h; d['profile']['bm_v'] = llm.BM_VERSION
                            jdump(d, os.path.join(CO, t + '.json'))
                            n += 1
            return n
        nbm = step('BM 한글 번역 (Claude)', do_bm, status, default=0)
        status['llm_bm'] = f'{nbm}건'

        def ctx():
            L1 = [f'기준: 미국 {session} 정규장{" (장중 스냅샷)" if intraday else " 마감"} / 생성 {datetime.now(KST):%Y-%m-%d %H:%M} KST',
                  f'유니버스: 나스닥 상장 시총 ${MIN_MCAP/1e9:.0f}B 이상 {len(rows)}종목',
                  '지수: ' + ', '.join(f"{x['n']} {x['p']:.2f} ({x['ch']:+.2f}%)" for x in idx if x.get('p') and x.get('ch') is not None),
                  f"신고가/신저가: 52주 신고가 {len(L['nh52'])} / 60일 신고가 {len(L['nh60'])} / 52주 신저가 {len(L['nl52'])} / 60일 신저가 {len(L['nl60'])}",
                  '', '## 테마 (key | 이름 | ETF 1D/1W/1M | 시총가중 1D | 상승/하락 | 52주 신고/신저 | 60일 신고/신저 | 큰 변동 종목)']
            for t in themes:
                e = t.get('etf') or {}
                f = lambda v: f'{v:+.1f}%' if isinstance(v, (int, float)) else '-'
                tops = ', '.join(f"{x}({by_t[x]['ch']:+.1f}%)" for x in t['top'][:6] if x in by_t)
                L1.append(f"{t['key']} | {t['name']} | {t['etf_s'] or '-'} {f(e.get('d1'))}/{f(e.get('w1'))}/{f(e.get('m1'))} | "
                          f"{f(t['avg'])} | {t['adv']}/{t['dec']} | {t['nh52']}/{t['nl52']} | {t['nh60']}/{t['nl60']} | {tops}")
            L1.append('\n## 급등 (시총 $2B+)')
            L1 += [f"{r['t']} {r.get('ename') or r['n']} {r['ch']:+.1f}% 시총 ${(r.get('mc') or 0)/1e9:.1f}B [{THEME_NAME[r['th']]}]" for r in movers['up'][:12]]
            L1.append('\n## 급락 (시총 $2B+)')
            L1 += [f"{r['t']} {r.get('ename') or r['n']} {r['ch']:+.1f}% 시총 ${(r.get('mc') or 0)/1e9:.1f}B [{THEME_NAME[r['th']]}]" for r in movers['dn'][:12]]
            L1.append('\n## 52주 신고가 상위(시총순)')
            L1.append(', '.join(f"{r['t']}({r.get('ch') or 0:+.1f}%)" for r in L['nh52'][:30]))
            L1.append('\n## 52주 신저가 상위(시총순)')
            L1.append(', '.join(f"{r['t']}({r.get('ch') or 0:+.1f}%)" for r in L['nl52'][:20]))
            L1.append('\n## Reddit 언급 상위 (ApeWisdom: 티커 언급수 / 24h전)')
            L1.append(', '.join(f"{x['t']} {x['m']}/{x['m0']}" for x in (social or {}).get('ape', [])[:20]))
            if (social or {}).get('posts'):
                L1.append('\n## Reddit 인기글')
                L1 += [f"r/{p['sub']}: {p['t'][:140]}" for p in social['posts'][:12]]
            if (social or {}).get('st'):
                L1.append('\n## StockTwits 트렌딩: ' + ', '.join(x['t'] for x in social['st'][:20]))
            L1.append('\n## 최근 헤드라인 (출처 | 제목 | URL)')
            for x in heads[:90]:
                L1.append(f"{x['s']} | {x['t'][:160]} | {x['u']}")
            return '\n'.join(L1)

        prev_full = jload(os.path.join(DATA, 'latest.json'), {}) or {}
        pb = prev_full.get('brief')
        reuse = (pb and (prev_full.get('meta') or {}).get('session') == session and len(pb.get('themes') or []) >= 8
                 and os.environ.get('FORCE') != 'true')
        if reuse:
            brief = pb
            llm_note = ((prev_full.get('meta') or {}).get('llm_note') or '') + ' · 같은 세션이라 재사용'
            status['llm_brief_reuse'] = '같은 세션 — 이전 브리핑 재사용(비용 0)'
        else:
            context = ctx()
            brief = step('섹터 브리핑 (Claude 웹검색)', lambda: llm.sector_brief(context), status, default=None)
        if brief and not reuse:
            u = brief.get('_usage') or {}
            llm_note = f"{brief.get('_model')} · 입력 {u.get('in', 0):,} / 출력 {u.get('out', 0):,} 토큰 · 검색 {u.get('search', 0)}회"
            status['llm_brief'] = llm_note
    else:
        status['llm'] = 'ANTHROPIC_API_KEY 미설정 — 자동 집계 모드'

    # 테마별 뉴스 연결
    for t in themes:
        t['news'] = [i for i, x in enumerate(heads) if t['key'] in (x.get('th') or [])][:8]
    for k in L:
        for r in L[k]:
            r['nidx'] = [i for i, x in enumerate(heads) if r['t'] in (x.get('tick') or [])][:3]

    # 기업 상세 보유 여부
    have_co = set(f[:-5] for f in os.listdir(CO) if f.endswith('.json'))

    def items(lst, with_news=True):
        out = []
        for r in lst:
            x = item(r)
            x['co'] = r['t'] in have_co
            if with_news and r.get('nidx'):
                x['nx'] = r['nidx']
            out.append(x)
        return out

    built = datetime.now(KST)
    degraded = (bool(status.get('errors')) or 'Yahoo 폴백' in status.get('universe', '') or approx_n > len(rows) * 0.3
                or len(etfs) < 10 or '근사' in status.get('calendar', ''))
    meta = {'built': built.isoformat(timespec='seconds'), 'session': session, 'intraday': intraday, 'fx': fx,
            'min_mcap': MIN_MCAP, 'universe_n': len(rows), 'llm': bool(brief), 'llm_note': llm_note,
            'degraded': degraded, 'elapsed': round(time.time() - T0), 'status': status,
            'run': os.environ.get('GITHUB_RUN_ID'), 'repo': os.environ.get('GITHUB_REPOSITORY'),
            'event': os.environ.get('GITHUB_EVENT_NAME')}
    latest = {
        'meta': meta,
        'indices': idx,
        'counts': {k: len(v) for k, v in L.items()},
        'breadth': {'adv': sum(1 for r in rows if (r.get('ch') or 0) > 0), 'dec': sum(1 for r in rows if (r.get('ch') or 0) < 0)},
        'lists': {k: items(v) for k, v in L.items()},
        'movers': {k: items(v, False) for k, v in movers.items()},
        'themes': [{k: v for k, v in t.items()} for t in themes],
        'etfs_extra': [dict(etfs[s], n=n) for s, n in EXTRA_ETFS if s in etfs],
        'news': heads[:220],
        'social': social,
        'brief': brief,
        'theme_names': THEME_NAME,
    }
    # 산출물 (data/latest.json 도 커밋해 두어, 빌드를 건너뛴 실행도 같은 데이터로 다시 배포할 수 있게 한다)
    jdump(latest, os.path.join(DATA, 'latest.json'))
    arch = {k: latest[k] for k in ('meta', 'indices', 'counts', 'breadth', 'themes', 'brief', 'theme_names', 'etfs_extra')}
    arch['lists'] = {k: [{kk: vv for kk, vv in x.items() if kk not in ('sp', 'nx')} for x in v] for k, v in latest['lists'].items()}
    arch['movers'] = {k: [{kk: vv for kk, vv in x.items() if kk != 'sp'} for x in v] for k, v in latest['movers'].items()}
    jdump(arch, os.path.join(ARCH, session + '.json'))
    dates = sorted((f[:-5] for f in os.listdir(ARCH) if f[:4].isdigit() and f.endswith('.json')), reverse=True)
    jdump({'dates': dates}, os.path.join(ARCH, 'index.json'))
    import assemble
    assemble.main()
    jdump({'built': meta['built'], 'session': session, 'degraded': degraded, 'intraday': intraday},
          os.path.join(DATA, 'state.json'), pretty=True)
    with open(os.path.join(OUT, '.nojekyll'), 'w') as f:
        f.write('')
    print(f"\n완료 {time.time() - T0:.0f}s — 52H {len(L['nh52'])} / 60H {len(L['nh60'])} / 52L {len(L['nl52'])} / 60L {len(L['nl60'])}")
    print(json.dumps(status, ensure_ascii=False, indent=1))
    summ = os.environ.get('GITHUB_STEP_SUMMARY')
    if summ:
        with open(summ, 'a', encoding='utf-8') as f:
            f.write(f"### US Daily {session}\n\n- 52주 신고가 {len(L['nh52'])} · 60일 신고가 {len(L['nh60'])} · "
                    f"52주 신저가 {len(L['nl52'])} · 60일 신저가 {len(L['nl60'])}\n")
            for k, v in status.items():
                f.write(f'- **{k}**: {v}\n')


if __name__ == '__main__':
    main()
