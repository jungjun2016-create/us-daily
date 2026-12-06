# -*- coding: utf-8 -*-
"""기업 재무 — SEC XBRL(companyfacts) 손익·재무상태, 10-K XBRL 사업부문, Yahoo 폴백.

SEC 공정 이용 규칙: 초당 10건 이하, User-Agent에 연락처. (환경변수 SEC_UA로 바꿀 수 있다)
"""
import io
import json
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

import net

# SEC 권장 형식: "회사(앱)명 연락처이메일". 403이면 다른 선언형 UA로 한 번 더 시도한다.
SEC_UAS = [u for u in (os.environ.get('SEC_UA'),
                       'UsDailyDashboard jungjun2016-create@users.noreply.github.com',
                       'jungjun2016-create us-daily-dashboard/1.0 (jungjun2016-create@users.noreply.github.com)') if u]
_sec_lock = threading.Lock()
_sec_last = [0.0]
_ua_i = [0]
SEC_STATS = {'ok': 0, 'fail': 0, 'last_err': None}
# 빌드 시작 때 sec_probe()가 채운다. GitHub 러너 IP가 SEC에 막히면 SEC 호출을 건너뛰고 Yahoo로 간다.
SEC_OK = {'data': True, 'www': True}


def sec_probe():
    res = {}
    for key, url in (('data', 'https://data.sec.gov/submissions/CIK0000320193.json'),
                     ('www', 'https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/index.json')):
        try:
            sec_get(url, tries=1)
            SEC_OK[key] = True
            res[key] = 'OK'
        except Exception as e:
            SEC_OK[key] = False
            res[key] = str(e)[:90]
    return res


def sec_get(url, as_json=True, tries=4):
    last = None
    for k in range(len(SEC_UAS)):
        ua = SEC_UAS[(_ua_i[0] + k) % len(SEC_UAS)]
        with _sec_lock:
            wait = 0.13 - (time.time() - _sec_last[0])
            if wait > 0:
                time.sleep(wait)
            _sec_last[0] = time.time()
        try:
            raw = net.fetch(url, headers={'User-Agent': ua, 'Accept': 'application/json, text/xml, */*',
                                          'Accept-Encoding': 'gzip, deflate'},
                            tries=tries, timeout=60, backoff=3)
            out = json.loads(raw.decode('utf-8', 'replace')) if as_json else raw
            _ua_i[0] = (_ua_i[0] + k) % len(SEC_UAS)      # 통한 UA를 계속 쓴다
            SEC_STATS['ok'] += 1
            return out
        except net.HttpError as e:
            last = e
            SEC_STATS['last_err'] = f'{e} {e.body[:120]!r}'
            if e.code not in (403, 401):
                break
        except Exception as e:      # JSON 대신 차단 페이지(HTML)가 온 경우 등
            last = e
            SEC_STATS['last_err'] = f'{type(e).__name__}: {str(e)[:120]}'
            break
    SEC_STATS['fail'] += 1
    raise last


def ticker_map(path):
    """→ ({TICKER: cik}, 오류메시지|None). 7일 캐시, 엔드포인트 3곳 순차 시도."""
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < 7 * 86400:
        try:
            m = json.load(open(path, encoding='utf-8'))
            if len(m) > 1000:
                return m, None
        except Exception:
            pass
    errs = []
    m = {}
    try:
        j = sec_get('https://www.sec.gov/files/company_tickers.json')
        m = {v['ticker'].upper(): int(v['cik_str']) for v in j.values()}
    except Exception as e:
        errs.append(f'company_tickers: {str(e)[:150]}')
    if not m:
        try:
            j = sec_get('https://www.sec.gov/files/company_tickers_exchange.json')
            f = j.get('fields') or []
            ic, it = f.index('cik'), f.index('ticker')
            m = {row[it].upper(): int(row[ic]) for row in j.get('data') or [] if row[it]}
        except Exception as e:
            errs.append(f'tickers_exchange: {str(e)[:150]}')
    if not m:
        try:
            txt = sec_get('https://www.sec.gov/include/ticker.txt', as_json=False).decode('utf-8', 'replace')
            for line in txt.splitlines():
                parts = line.strip().split()
                if len(parts) == 2 and parts[1].isdigit():
                    m[parts[0].upper()] = int(parts[1])
        except Exception as e:
            errs.append(f'ticker.txt: {str(e)[:150]}')
    if m:
        json.dump(m, open(path, 'w', encoding='utf-8'))
        return m, None
    err = ' | '.join(errs)
    print(f'  [SEC] 티커맵 실패: {err}')
    if os.path.exists(path):
        try:
            return json.load(open(path, encoding='utf-8')), err
        except Exception:
            pass
    return {}, err


# ─────────────────────────────────────────────── 개념 정의
GAAP_IS = {
    'rev': ['Revenues', 'RevenueFromContractWithCustomerExcludingAssessedTax',
            'RevenueFromContractWithCustomerIncludingAssessedTax', 'SalesRevenueNet', 'SalesRevenueGoodsNet',
            'SalesRevenueServicesNet', 'RevenuesNetOfInterestExpense', 'InterestAndDividendIncomeOperating'],
    'cogs': ['CostOfRevenue', 'CostOfGoodsAndServicesSold', 'CostOfGoodsSold', 'CostOfServices',
             'CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization'],
    'gp': ['GrossProfit'],
    'rnd': ['ResearchAndDevelopmentExpense', 'ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost'],
    'sga': ['SellingGeneralAndAdministrativeExpense'],
    'op': ['OperatingIncomeLoss'],
    'pbt': ['IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest',
            'IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments'],
    'ni': ['NetIncomeLoss', 'NetIncomeLossAvailableToCommonStockholdersBasic', 'ProfitLoss'],
    'eps': ['EarningsPerShareDiluted', 'EarningsPerShareBasicAndDiluted', 'EarningsPerShareBasic'],
}
GAAP_BS = {
    'assets': ['Assets'],
    'liab': ['Liabilities'],
    'eq': ['StockholdersEquity', 'StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest'],
    'eqt': ['StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest'],
    'loe': ['LiabilitiesAndStockholdersEquity'],
    'cash': ['CashAndCashEquivalentsAtCarryingValue', 'CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents',
             'Cash', 'CashAndDueFromBanks'],
    'sti': ['ShortTermInvestments', 'MarketableSecuritiesCurrent', 'AvailableForSaleSecuritiesDebtSecuritiesCurrent',
            'HeldToMaturitySecuritiesCurrent', 'OtherShortTermInvestments'],
    'ltd': ['LongTermDebt', 'DebtLongtermAndShorttermCombinedAmount',
            'LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities'],
    'ltdnc': ['LongTermDebtNoncurrent', 'LongTermDebtAndCapitalLeaseObligations', 'ConvertibleDebtNoncurrent',
              'ConvertibleNotesPayable', 'SeniorNotes', 'LongTermNotesPayable', 'OtherLongTermDebtNoncurrent',
              'LongTermLineOfCredit'],
    'ltdc': ['LongTermDebtCurrent', 'LongTermDebtAndCapitalLeaseObligationsCurrent', 'ConvertibleDebtCurrent',
             'ConvertibleNotesPayableCurrent', 'NotesPayableCurrent'],
    'debtc': ['DebtCurrent'],
    'stb': ['ShortTermBorrowings', 'CommercialPaper', 'LinesOfCreditCurrent', 'ShortTermBankLoansAndNotesPayable'],
}
IFRS_IS = {
    'rev': ['Revenue', 'RevenueFromContractsWithCustomers'],
    'cogs': ['CostOfSales'],
    'gp': ['GrossProfit'],
    'rnd': ['ResearchAndDevelopmentExpense'],
    'sga': ['SellingGeneralAndAdministrativeExpense'],
    'op': ['ProfitLossFromOperatingActivities'],
    'pbt': ['ProfitLossBeforeTax'],
    'ni': ['ProfitLossAttributableToOwnersOfParent', 'ProfitLoss'],
    'eps': ['DilutedEarningsLossPerShare', 'BasicEarningsLossPerShare'],
}
IFRS_BS = {
    'assets': ['Assets'], 'liab': ['Liabilities'],
    'eq': ['EquityAttributableToOwnersOfParent', 'Equity'], 'eqt': ['Equity'], 'loe': ['EquityAndLiabilities'],
    'cash': ['CashAndCashEquivalents'], 'sti': ['ShorttermInvestments', 'CurrentInvestments'],
    'ltd': ['Borrowings'], 'ltdnc': ['NoncurrentPortionOfNoncurrentBorrowings', 'LongtermBorrowings'],
    'ltdc': ['CurrentPortionOfLongtermBorrowings'], 'debtc': ['CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings'],
    'stb': ['ShorttermBorrowings'],
}
OK_FORMS = {'10-K', '10-K/A', '10-Q', '10-Q/A', '20-F', '20-F/A', '40-F', '40-F/A', '10-KT', '10-KT/A'}
ANNUAL_FORMS = {'10-K', '10-K/A', '20-F', '20-F/A', '40-F', '40-F/A', '10-KT', '10-KT/A'}


def _d(s):
    return date.fromisoformat(s[:10])


def _fallback_fy(end):
    e = _d(end)
    return e.year - 1 if (e.month == 1 and e.day <= 10) else e.year


class Facts:
    """정규화된 팩트 모음: series[key][concept] = [{s,e,v,f,filed,fy,fp,acc}]"""

    def __init__(self):
        self.series = {}
        self.cur = 'USD'
        self.fymap = {}       # 회계연도 종료일 → FY 라벨
        self.src = ''

    # ---------- SEC companyfacts
    @classmethod
    def from_companyfacts(cls, cf):
        self = cls()
        facts = cf.get('facts') or {}
        tax = 'us-gaap' if 'us-gaap' in facts else ('ifrs-full' if 'ifrs-full' in facts else None)
        if not tax:
            return None
        IS, BS = (GAAP_IS, GAAP_BS) if tax == 'us-gaap' else (IFRS_IS, IFRS_BS)
        T = facts[tax]
        # 통화 결정: 매출/자산 단위 중 가장 많은 통화
        cur_count = {}
        for c in IS['rev'] + BS['assets']:
            for u, arr in ((T.get(c) or {}).get('units') or {}).items():
                if re.fullmatch(r'[A-Z]{3}', u):
                    cur_count[u] = cur_count.get(u, 0) + len(arr)
        self.cur = max(cur_count, key=cur_count.get) if cur_count else 'USD'
        prim = {}
        for key, concepts in list(IS.items()) + list(BS.items()):
            for c in concepts:
                units = (T.get(c) or {}).get('units') or {}
                u = f'{self.cur}/shares' if key == 'eps' else self.cur
                arr = units.get(u)
                if arr is None and key == 'eps':
                    arr = next((v for k, v in units.items() if k.endswith('/shares')), None)
                if not arr:
                    continue
                rows = []
                for f in arr:
                    if f.get('form') not in OK_FORMS or f.get('val') is None:
                        continue
                    rows.append({'s': f.get('start'), 'e': f['end'], 'v': f['val'], 'f': f.get('form'),
                                 'filed': f.get('filed', ''), 'fy': f.get('fy'), 'fp': f.get('fp'), 'acc': f.get('accn')})
                    if f.get('form') in ANNUAL_FORMS:
                        prim[f['accn']] = max(prim.get(f['accn'], ''), f['end'])
                if rows:
                    self.series.setdefault(key, {})[c] = rows
        # FY 라벨: 연간 보고서의 주 기간(가장 늦은 종료일) 팩트의 fy
        for key, cs in self.series.items():
            for c, rows in cs.items():
                for r in rows:
                    if r['f'] in ANNUAL_FORMS and r['e'] == prim.get(r['acc']) and r['fy']:
                        if abs(int(r['fy']) - _d(r['e']).year) <= 1:
                            self.fymap.setdefault(r['e'], int(r['fy']))
        self.src = 'SEC EDGAR XBRL (' + ('US-GAAP' if tax == 'us-gaap' else 'IFRS') + ')'
        return self if self.series.get('rev') or self.series.get('ni') else None

    # ---------- Yahoo fundamentals-timeseries
    @classmethod
    def from_yahoo(cls, ts):
        self = cls()
        mp = {'rev': 'TotalRevenue', 'gp': 'GrossProfit', 'op': 'OperatingIncome', 'pbt': 'PretaxIncome',
              'ni': 'NetIncomeCommonStockholders', 'eps': 'DilutedEPS', 'rnd': 'ResearchAndDevelopment',
              'sga': 'SellingGeneralAndAdministration', 'cogs': 'CostOfRevenue',
              'assets': 'TotalAssets', 'liab': 'TotalLiabilitiesNetMinorityInterest', 'eq': 'StockholdersEquity',
              'cash': 'CashAndCashEquivalents', 'sti': 'OtherShortTermInvestments', 'ltd': 'TotalDebt'}
        curs = {}
        for key, nm in mp.items():
            rows = []
            for pre, days in (('annual', 364), ('quarterly', 90)):
                for (asof, v, cur) in ts.get(pre + nm, []):
                    if not asof:
                        continue
                    e = _d(asof)
                    s = None if key in ('assets', 'liab', 'eq', 'cash', 'sti', 'ltd') else (e - timedelta(days=days)).isoformat()
                    rows.append({'s': s, 'e': asof, 'v': v, 'f': '10-K' if pre == 'annual' else '10-Q',
                                 'filed': asof, 'fy': None, 'fp': None, 'acc': None})
                    if cur:
                        curs[cur] = curs.get(cur, 0) + 1
            if rows:
                self.series[key] = {nm: rows}
        self.cur = max(curs, key=curs.get) if curs else 'USD'
        self.src = 'Yahoo Finance (최근 4~5년)'
        return self if self.series.get('rev') or self.series.get('ni') else None

    def label_of(self, end):
        if end in self.fymap:
            return self.fymap[end]
        e = _d(end)
        for k, v in self.fymap.items():
            if abs((_d(k) - e).days) <= 7:
                return v
        return _fallback_fy(end)


def _dur(r):
    return (_d(r['e']) - _d(r['s'])).days if r.get('s') else None


def _latest(rows):
    """같은 (시작,종료) 중 가장 최근 제출값."""
    best = {}
    for r in rows:
        k = (r.get('s'), r['e'])
        if k not in best or r['filed'] >= best[k]['filed']:
            best[k] = r
    return list(best.values())


def build_tables(F, first_fy=2019):
    """→ annual / quarter / bs_annual / bs_quarter 딕셔너리."""
    # 1) 회계연도 창 (연간 기간 팩트 전체에서)
    win = {}
    for key in ('rev', 'ni', 'op', 'gp', 'eps'):
        for c, rows in (F.series.get(key) or {}).items():
            for r in rows:
                d = _dur(r)
                if d and 350 <= d <= 380:
                    lab = F.label_of(r['e'])
                    if lab not in win or r['filed'] > win[lab][2]:
                        win[lab] = (r['s'], r['e'], r['filed'])
    if not win:
        return None
    labs = sorted(win)
    last_lab = labs[-1]
    win = {k: (v[0], v[1]) for k, v in win.items()}

    def locate(end):
        """종료일 → (FY라벨, 분기번호)"""
        e = _d(end)
        for lab, (s, en) in win.items():
            if _d(s) - timedelta(days=3) <= e <= _d(en) + timedelta(days=3):
                q = max(1, min(4, round((e - _d(s)).days / 91.3)))
                return lab, q
        # 진행 중인 회계연도(마지막 연간 이후) / 그 이전
        s_last, e_last = win[last_lab]
        if e > _d(e_last):
            k = 1 + int((e - _d(e_last)).days // 366)
            start = _d(e_last) + timedelta(days=1) + timedelta(days=365 * (k - 1))
            return last_lab + k, max(1, min(4, round((e - start).days / 91.3)))
        lab0 = labs[0]
        s0 = _d(win[lab0][0])
        k = 1 + int((s0 - e).days // 366)
        start = s0 - timedelta(days=365 * k)
        return lab0 - k, max(1, min(4, round((e - start).days / 91.3)))

    def dur_series(key):
        """→ annual{lab: v}, quarter{(lab,q): (v, derived)}, ends"""
        A, Q, ends_a, ends_q = {}, {}, {}, {}
        concepts = F.series.get(key) or {}
        for c, rows in concepts.items():          # 우선순위 순서
            rows = _latest(rows)
            a_c, disc, cum = {}, {}, {}
            for r in rows:
                d = _dur(r)
                if d is None:
                    continue
                if 350 <= d <= 380:
                    lab = F.label_of(r['e'])
                    a_c[lab] = r['v']; ends_a.setdefault(lab, r['e'])
                elif 75 <= d <= 105:
                    lab, q = locate(r['e'])
                    disc[(lab, q)] = r['v']; ends_q.setdefault((lab, q), r['e'])
                elif 165 <= d <= 200 or 255 <= d <= 290:
                    lab, q = locate(r['e'])
                    if lab in win and abs((_d(r['s']) - _d(win[lab][0])).days) > 6:
                        continue
                    cum[(lab, q)] = r['v']; ends_q.setdefault((lab, q), r['e'])
            for lab, v in a_c.items():
                A.setdefault(lab, v)
            fys = set(l for l, _ in disc) | set(l for l, _ in cum) | set(a_c)
            for lab in fys:
                qv = {}
                for q in (1, 2, 3, 4):
                    if (lab, q) in disc:
                        qv[q] = (disc[(lab, q)], False)
                    elif q == 1:
                        continue
                    elif q == 4:
                        if lab in a_c and all(k in qv for k in (1, 2, 3)) and key != 'eps':
                            qv[4] = (a_c[lab] - sum(qv[k][0] for k in (1, 2, 3)), True)
                        elif lab in a_c and all(k in qv for k in (1, 2, 3)) and key == 'eps':
                            qv[4] = (round(a_c[lab] - sum(qv[k][0] for k in (1, 2, 3)), 2), True)
                    else:
                        cur, prev = cum.get((lab, q)), (cum.get((lab, q - 1)) if q > 2 else
                                                        (disc.get((lab, 1)) if (lab, 1) in disc else None))
                        if cur is not None and prev is not None and key != 'eps':
                            qv[q] = (cur - prev, True)
                        elif cur is not None and all(k in qv for k in range(1, q)) and key != 'eps':
                            qv[q] = (cur - sum(qv[k][0] for k in range(1, q)), True)
                    if q == 4 and lab in win:
                        ends_q.setdefault((lab, 4), win[lab][1])
                for q, val in qv.items():
                    Q.setdefault((lab, q), val)
        return A, Q, ends_a, ends_q

    def inst_series(key):
        out = {}
        for c, rows in (F.series.get(key) or {}).items():
            for r in _latest(rows):
                if r.get('s'):
                    continue
                if r['e'] not in out:
                    out[r['e']] = r['v']
        return out

    # 2) 손익
    IS_KEYS = ['rev', 'cogs', 'gp', 'rnd', 'sga', 'op', 'pbt', 'ni', 'eps']
    ann, qtr, der = {}, {}, {}
    all_a, all_q = set(), set()
    ends_a_all, ends_q_all = {}, {}
    for k in IS_KEYS:
        A, Q, ea, eq = dur_series(k)
        ann[k], qtr[k] = A, Q
        all_a |= set(A); all_q |= set(Q)
        for kk, vv in ea.items():
            ends_a_all.setdefault(kk, vv)
        for kk, vv in eq.items():
            ends_q_all.setdefault(kk, vv)
    # 매출총이익 보충 = 매출 − 매출원가
    for lab in all_a:
        if lab not in ann['gp'] and lab in ann['rev'] and lab in ann['cogs']:
            ann['gp'][lab] = ann['rev'][lab] - ann['cogs'][lab]
    for kq in all_q:
        if kq not in qtr['gp'] and kq in qtr['rev'] and kq in qtr['cogs']:
            qtr['gp'][kq] = (qtr['rev'][kq][0] - qtr['cogs'][kq][0], True)

    a_labs = sorted(l for l in all_a if l >= first_fy and any(l in ann[k] for k in ('rev', 'ni')))
    q_labs = sorted(kq for kq in all_q if kq[0] >= first_fy and any(kq in qtr[k] for k in ('rev', 'ni')))
    annual = {'cols': [f'FY{l}' for l in a_labs], 'ends': [ends_a_all.get(l, win.get(l, ('', ''))[1]) for l in a_labs],
              'rows': {k: [ann[k].get(l) for l in a_labs] for k in IS_KEYS if any(ann[k].get(l) is not None for l in a_labs)}}
    quarter = {'cols': [f'{q}Q{str(l)[2:]}' for l, q in q_labs], 'ends': [ends_q_all.get(kq, '') for kq in q_labs],
               'rows': {k: [(qtr[k].get(kq) or (None,))[0] for kq in q_labs] for k in IS_KEYS
                        if any(qtr[k].get(kq) for kq in q_labs)},
               'der': {k: [bool((qtr[k].get(kq) or (None, False))[1]) for kq in q_labs] for k in IS_KEYS
                       if any((qtr[k].get(kq) or (None, False))[1] for kq in q_labs)}}

    # 3) 재무상태 (시점)
    I = {k: inst_series(k) for k in ('assets', 'liab', 'eq', 'eqt', 'loe', 'cash', 'sti', 'ltd', 'ltdnc', 'ltdc', 'debtc', 'stb')}
    dates = sorted(set(I['assets']))

    def bs_at(dt):
        g = lambda k: I[k].get(dt)
        assets, eq = g('assets'), g('eq')
        liab = g('liab')
        if liab is None and g('loe') is not None and (g('eqt') or eq) is not None:
            liab = g('loe') - (g('eqt') or eq)
        cash = g('cash')
        sti = g('sti') or 0
        parts = None
        if g('ltd') is not None:
            parts = g('ltd') + (g('stb') or 0)
        elif g('debtc') is not None or g('ltdnc') is not None:
            parts = (g('ltdnc') or 0) + (g('debtc') if g('debtc') is not None else (g('ltdc') or 0) + (g('stb') or 0))
        elif g('ltdc') is not None or g('stb') is not None:
            parts = (g('ltdc') or 0) + (g('stb') or 0)
        debt = parts if parts is not None else (0 if (assets is not None and cash is not None) else None)
        netdebt = (debt - (cash or 0) - sti) if (debt is not None and cash is not None) else None
        return {'assets': assets, 'liab': liab, 'eq': eq, 'cash': (cash + sti) if cash is not None else None,
                'debt': debt, 'netdebt': netdebt, 'nodebt': parts is None}

    fy_end_lab = {}
    for lab, (s, e) in win.items():
        fy_end_lab[e] = lab
    bsa_cols, bsa_vals, bsq_cols, bsq_vals = [], [], [], []
    for dt in dates:
        lab, q = locate(dt)
        if lab < first_fy:
            continue
        v = bs_at(dt)
        is_fy = dt in fy_end_lab or any(abs((_d(dt) - _d(e)).days) <= 3 for e in fy_end_lab)
        if is_fy:
            bsa_cols.append((lab, dt)); bsa_vals.append(v)
        bsq_cols.append((lab, q, dt)); bsq_vals.append(v)

    def pack(cols, vals, fmt):
        keys = ['assets', 'liab', 'eq', 'cash', 'debt', 'netdebt']
        seen, cc, vv = set(), [], []
        for c, v in zip(cols, vals):
            lbl = fmt(c)
            if lbl in seen:
                continue
            seen.add(lbl); cc.append((lbl, c[-1])); vv.append(v)
        return {'cols': [c for c, _ in cc], 'ends': [e for _, e in cc],
                'rows': {k: [v[k] for v in vv] for k in keys},
                'nodebt': [v['nodebt'] for v in vv]}

    bs_annual = pack(bsa_cols, bsa_vals, lambda c: f'FY{c[0]}')
    bs_quarter = pack(bsq_cols, bsq_vals, lambda c: f'{c[1]}Q{str(c[0])[2:]}')
    return {'annual': annual, 'quarter': quarter, 'bs_annual': bs_annual, 'bs_quarter': bs_quarter,
            'cur': F.cur, 'src': F.src, 'fy_windows': {str(k): v for k, v in win.items()}}


# ─────────────────────────────────────────────── 사업부문 (10-K XBRL 인스턴스)
SEG_AXES = [('StatementBusinessSegmentsAxis', '사업부문'), ('ProductOrServiceAxis', '제품·서비스'),
            ('SegmentsAxis', '사업부문')]
REV_SET = set(GAAP_IS['rev'] + IFRS_IS['rev'])
OP_SET = {'OperatingIncomeLoss', 'ProfitLossFromOperatingActivities'}


def _local(tag):
    return tag.rsplit('}', 1)[-1] if '}' in tag else tag.split(':')[-1]


def parse_instance(raw):
    ctx, facts = {}, []
    for ev, el in ET.iterparse(io.BytesIO(raw), events=('end',)):
        loc = _local(el.tag)
        if loc == 'context':
            s = e = None
            dims = []
            for sub in el.iter():
                l = _local(sub.tag)
                if l == 'startDate':
                    s = (sub.text or '').strip()
                elif l in ('endDate', 'instant'):
                    e = (sub.text or '').strip()
                elif l == 'explicitMember':
                    dims.append(((sub.get('dimension') or '').split(':')[-1], (sub.text or '').strip()))
                elif l == 'typedMember':
                    dims.append(((sub.get('dimension') or '').split(':')[-1], '#typed'))
            ctx[el.get('id')] = (s, e, dims)
            el.clear()
        elif el.get('contextRef') and (loc in REV_SET or loc in OP_SET):
            try:
                v = float((el.text or '').strip())
            except ValueError:
                v = None
            if v is not None:
                facts.append((loc, el.get('contextRef'), v))
            el.clear()
    return ctx, facts


def parse_labels(raw):
    locs, res, arcs = {}, {}, []
    for ev, el in ET.iterparse(io.BytesIO(raw), events=('end',)):
        l = _local(el.tag)
        attrs = {_local(k): v for k, v in el.attrib.items()}
        if l == 'loc':
            locs[attrs.get('label')] = (attrs.get('href') or '').split('#')[-1]
        elif l == 'label' and attrs.get('label'):
            res.setdefault(attrs['label'], []).append((attrs.get('role') or '', (el.text or '').strip()))
        elif l == 'labelArc':
            arcs.append((attrs.get('from'), attrs.get('to')))
    out = {}
    for fr, to in arcs:
        cid = locs.get(fr)
        if not cid:
            continue
        cands = res.get(to) or []
        best = None
        for role, txt in cands:
            if role.endswith('terseLabel'):
                best = txt
                break
            if role.endswith('/label'):
                best = best or txt
        if best:
            out[cid] = re.sub(r'\s*\[Member\]$', '', best)
    return out


def _pretty(member):
    s = member.split(':')[-1]
    s = re.sub(r'Member$', '', s)
    s = re.sub(r'(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])', ' ', s)
    return s.strip()


def _filing_files(cik, acc):
    j = sec_get(f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace("-", "")}/index.json')
    names = [it['name'] for it in (j.get('directory') or {}).get('item') or []]
    inst = next((n for n in names if n.endswith('_htm.xml')), None)
    if not inst:
        inst = next((n for n in names if n.endswith('.xml') and not re.search(r'_(cal|def|lab|pre)\.xml$', n)
                     and n not in ('FilingSummary.xml',) and not n.startswith('R')), None)
    lab = next((n for n in names if n.endswith('_lab.xml')), None)
    base = f'https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace("-", "")}/'
    return (base + inst if inst else None), (base + lab if lab else None)


def ten_k_list(cik):
    j = sec_get(f'https://data.sec.gov/submissions/CIK{cik:010d}.json')
    rec = (j.get('filings') or {}).get('recent') or {}
    out = []
    for f, acc, rd in zip(rec.get('form', []), rec.get('accessionNumber', []), rec.get('reportDate', [])):
        if f in ('10-K', '10-KT') and rd:
            out.append((rd, acc))
    out.sort(reverse=True)
    return out, j


def segments(cik, label_of, cached=None):
    """최근 10-K + 3년 전 10-K로 최대 6개 회계연도 사업부문 매출·영업이익."""
    tks, _ = ten_k_list(cik)
    if not tks:
        return None
    latest_acc = tks[0][1]
    if cached and cached.get('acc') == latest_acc:
        return cached
    picks = [tks[0]]
    y0 = int(tks[0][0][:4])
    older = [x for x in tks if int(x[0][:4]) <= y0 - 3]
    if older:
        picks.append(older[0])
    data = {}    # axis -> member -> lab -> {'rev','op'}
    labels = {}
    used = []
    for rd, acc in picks:
        try:
            inst_url, lab_url = _filing_files(cik, acc)
            if not inst_url:
                continue
            ctx, facts = parse_instance(sec_get(inst_url, as_json=False))
            if lab_url:
                try:
                    labels.update(parse_labels(sec_get(lab_url, as_json=False)))
                except Exception:
                    pass
            used.append(rd[:4])
        except Exception as e:
            print(f'    [seg] {acc} 실패: {e}')
            continue
        rev_rank = {c: i for i, c in enumerate(GAAP_IS['rev'] + IFRS_IS['rev'])}
        for concept, cref, v in facts:
            c = ctx.get(cref)
            if not c or not c[0] or not c[1]:
                continue
            # 부문 × ConsolidationItemsAxis(OperatingSegments) 조합도 부문 단독 값으로 본다
            dims = [d for d in c[2] if not (d[0] == 'ConsolidationItemsAxis' and d[1].endswith('OperatingSegmentsMember'))]
            if len(dims) != 1:
                continue
            days = (_d(c[1]) - _d(c[0])).days
            if not (350 <= days <= 380):
                continue
            axis, member = dims[0]
            if axis not in dict(SEG_AXES) or member == '#typed':
                continue
            lab = label_of(c[1])
            slot = data.setdefault(axis, {}).setdefault(member, {}).setdefault(lab, {})
            if concept in OP_SET:
                if acc == picks[0][1] or 'op' not in slot:
                    slot['op'] = v
            else:
                r = rev_rank.get(concept, 99)
                if 'rev' not in slot or r < slot.get('_rr', 99) or (acc == picks[0][1] and r <= slot.get('_rr', 99)):
                    slot['rev'] = v; slot['_rr'] = r
    pick_axis = None
    for ax, nm in SEG_AXES:
        mem = data.get(ax) or {}
        if sum(1 for m in mem.values() if any('rev' in s for s in m.values())) >= 2:
            pick_axis = (ax, nm)
            break
    if not pick_axis:
        return {'acc': latest_acc, 'none': True}
    ax, nm = pick_axis
    mem = data[ax]
    labs = sorted(set(l for m in mem.values() for l in m))
    items = []
    for m, byl in mem.items():
        rev = [byl.get(l, {}).get('rev') for l in labs]
        op = [byl.get(l, {}).get('op') for l in labs]
        if not any(x is not None for x in rev + op):
            continue
        cid = m.replace(':', '_')
        items.append({'name': labels.get(cid) or _pretty(m), 'rev': rev,
                      'op': op if any(x is not None for x in op) else None})
    last = len(labs) - 1
    items.sort(key=lambda it: (('limination' in it['name']) or ('orporate' in it['name']),
                               -((it['rev'][last] if it['rev'][last] is not None else -1e30))))
    return {'acc': latest_acc, 'axis': nm, 'cols': [f'FY{l}' for l in labs], 'items': items[:14],
            'src': '10-K XBRL (' + ', '.join(sorted(used)) + ' 제출분)'}


# ─────────────────────────────────────────────── 회사 상세 조립
YF_TYPES = [p + t for p in ('annual', 'quarterly') for t in
            ('TotalRevenue', 'GrossProfit', 'OperatingIncome', 'PretaxIncome', 'NetIncomeCommonStockholders',
             'DilutedEPS', 'ResearchAndDevelopment', 'SellingGeneralAndAdministration', 'CostOfRevenue',
             'TotalAssets', 'TotalLiabilitiesNetMinorityInterest', 'StockholdersEquity',
             'CashAndCashEquivalents', 'OtherShortTermInvestments', 'TotalDebt')]


def build_company(t, ysym, cik, prev=None, want_seg=True):
    """→ dict (data/co/{t}.json). 실패한 부분은 이전 캐시 값을 유지."""
    out = dict(prev or {})
    out['t'] = t
    notes = []
    # 1) 프로필
    try:
        s = net.y_summary(ysym, modules=('assetProfile', 'price', 'secFilings'))
        if not cik:
            for fl in ((s.get('secFilings') or {}).get('filings') or []):
                m = re.search(r'_(\d{3,10})(?:$|[?#/])', fl.get('edgarUrl') or '')
                if m:
                    cik = int(m.group(1))
                    break
        ap = s.get('assetProfile') or {}
        pr = s.get('price') or {}
        prof = out.get('profile') or {}
        prof.update({'name': pr.get('longName') or pr.get('shortName') or prof.get('name'),
                     'sector': ap.get('sector'), 'industry': ap.get('industry'),
                     'emp': ap.get('fullTimeEmployees'), 'web': ap.get('website'),
                     'hq': ', '.join(x for x in (ap.get('city'), ap.get('state'), ap.get('country')) if x),
                     'bm_en': ap.get('longBusinessSummary') or prof.get('bm_en')})
        out['profile'] = prof
    except Exception as e:
        notes.append(f'프로필 실패: {str(e)[:80]}')
    # 2) 재무
    F, sub_err = None, None
    if cik and SEC_OK['data']:
        try:
            cf = sec_get(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json')
            F = Facts.from_companyfacts(cf)
        except Exception as e:
            sub_err = str(e)[:80]
    if cik and sub_err:
        notes.append(f'SEC 실패: {sub_err}')
    elif cik and not SEC_OK['data']:
        notes.append('SEC 서버가 GitHub 실행 환경을 차단 → Yahoo 재무로 대체')
    elif cik and F is None:
        notes.append('SEC XBRL에 손익 데이터 없음')
    tables = build_tables(F) if F else None
    if tables and not tables['quarter']['cols']:
        tables = None if not tables['annual']['cols'] else tables
    if tables is None or len(tables['quarter']['cols']) < 4:
        try:
            Y = Facts.from_yahoo(net.y_timeseries(ysym, YF_TYPES))
            ty = build_tables(Y) if Y else None
            if ty and tables is None:
                tables = ty
            elif ty and tables is not None:          # SEC 연간 + Yahoo 분기
                tables['quarter'] = ty['quarter']; tables['bs_quarter'] = ty['bs_quarter']
                tables['src'] += ' + 분기: Yahoo'
        except Exception as e:
            notes.append(f'Yahoo 재무 실패: {str(e)[:80]}')
    if tables:
        out.update(tables)
    # 3) 사업부문
    if cik and want_seg and F and SEC_OK['www']:
        try:
            seg = segments(cik, F.label_of, cached=out.get('seg'))
            if seg:
                out['seg'] = seg
        except Exception as e:
            notes.append(f'사업부문 실패: {str(e)[:80]}')
    out['cik'] = cik
    out['updated'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    out['notes'] = notes
    return out
