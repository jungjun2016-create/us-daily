# -*- coding: utf-8 -*-
"""테마(섹터) 분류 — TradingView / Nasdaq 산업 분류 문자열을 한글 테마로 묶는다."""

# key, 한글명, 대표 ETF(Yahoo), 헤드라인 매칭 키워드
THEMES = [
    ('semis',    '반도체',              'SMH',  ['semiconductor', 'chipmaker', 'chip stock', 'chips ', ' chip ', 'hbm', 'foundry', 'tsmc', 'gpu', 'wafer', 'memory chip']),
    ('software', '소프트웨어·클라우드',  'IGV',  ['software', 'saas', 'cloud', 'cybersecurity', 'data center software', 'enterprise ai']),
    ('internet', '인터넷·미디어',        'XLC',  ['streaming', 'social media', 'advertising', 'search engine', 'internet', 'media', 'video game', 'gaming']),
    ('hardware', 'IT하드웨어·네트워크',  'XLK',  ['server', 'networking', 'optical', 'smartphone', 'iphone', 'pc ', 'hardware', 'storage', 'data center']),
    ('biotech',  '바이오·제약',          'XBI',  ['biotech', 'fda', 'drug', 'trial', 'pharma', 'obesity', 'glp-1', 'vaccine', 'oncology']),
    ('medtech',  '헬스케어 장비·서비스', 'XLV',  ['medical device', 'medtech', 'hospital', 'health insurer', 'healthcare', 'diagnostic']),
    ('finance',  '금융',                 'XLF',  ['bank', 'lender', 'insurer', 'brokerage', 'asset manager', 'credit card', 'fed ', 'interest rate']),
    ('crypto',   '크립토·핀테크',        'IBIT', ['bitcoin', 'crypto', 'ether', 'stablecoin', 'fintech', 'blockchain', 'bitcoin miner']),
    ('consumer', '경기소비재·리테일',    'XLY',  ['retail', 'consumer', 'e-commerce', 'restaurant', 'travel', 'holiday sales', 'black friday', 'cyber monday', 'apparel']),
    ('autos',    '자동차·EV',            'DRIV', ['tesla', ' ev ', 'electric vehicle', 'autonomous', 'robotaxi', 'automaker', 'self-driving']),
    ('staples',  '필수소비재',           'XLP',  ['food', 'beverage', 'grocery', 'staples', 'tobacco', 'household']),
    ('industrial', '산업재',             'XLI',  ['industrial', 'machinery', 'construction', 'infrastructure', 'manufactur', 'robot']),
    ('aerodef',  '항공우주·방산',        'ITA',  ['defense', 'aerospace', 'pentagon', 'missile', 'drone', 'space', 'satellite', 'rocket']),
    ('transport', '운송·물류',           'IYT',  ['airline', 'trucking', 'shipping', 'freight', 'railroad', 'logistics']),
    ('energy',   '에너지',               'XLE',  ['oil', 'crude', 'opec', 'natural gas', 'lng', 'drilling', 'refin']),
    ('power',    '유틸리티·전력·원전',   'XLU',  ['utility', 'utilities', 'power grid', 'electricity', 'nuclear', 'uranium', 'power demand', 'smr']),
    ('clean',    '클린에너지',           'ICLN', ['solar', 'renewable', 'clean energy', 'wind power', 'battery storage', 'hydrogen']),
    ('materials', '소재',                'XLB',  ['chemical', 'steel', 'copper', 'gold', 'lithium', 'mining', 'rare earth', 'aluminum']),
    ('reits',    '부동산·리츠',          'XLRE', ['reit', 'real estate', 'housing', 'homebuilder', 'mortgage']),
    ('other',    '기타',                 None,   []),
]
THEME_NAME = {k: n for k, n, _, _ in THEMES}
THEME_ETF = {k: e for k, _, e, _ in THEMES if e}

# 시장 전반 모니터용 ETF (테마 대표 ETF 외)
EXTRA_ETFS = [('QQQ', '나스닥100'), ('SPY', 'S&P500'), ('IWM', '러셀2000'), ('ARKK', '혁신성장'),
              ('URA', '우라늄·원전'), ('QTUM', '양자·AI'), ('KRE', '지역은행'), ('GDX', '금광'),
              ('TLT', '미 장기채'), ('SOXX', '반도체(iShares)')]

INDICES = [('^IXIC', '나스닥'), ('^NDX', '나스닥100'), ('^GSPC', 'S&P500'), ('^DJI', '다우'),
           ('^RUT', '러셀2000'), ('^SOX', '필라델피아 반도체'), ('^VIX', 'VIX'), ('^TNX', '미 10년물'),
           ('DX-Y.NYB', '달러인덱스'), ('CL=F', 'WTI'), ('GC=F', '금'), ('BTC-USD', '비트코인'),
           ('KRW=X', '원/달러')]

# 산업 문자열 키워드 → 테마 (먼저 맞는 것이 우선)
_IND_RULES = [
    ('semis',     ['semiconductor', 'electronic production equipment']),
    ('aerodef',   ['aerospace', 'defense', 'military']),
    ('biotech',   ['biotech', 'pharmaceutical', 'biological product', 'medicinal chemicals', 'in vitro']),
    ('medtech',   ['medical', 'hospital', 'health', 'ophthalmic', 'dental', 'surgical']),
    ('software',  ['packaged software', 'prepackaged software', 'software', 'information technology services',
                   'edp services', 'data processing', 'computer services']),
    ('internet',  ['internet software', 'internet', 'advertising', 'broadcasting', 'cable', 'movies',
                   'entertainment', 'publishing', 'media', 'video chains', 'wireless telecommunications',
                   'telecommunications services', 'major telecommunications', 'specialty telecommunications',
                   'casinos/gaming', 'electronic gaming']),
    ('hardware',  ['computer communications', 'telecommunications equipment', 'computer peripheral',
                   'computer processing', 'electronic components', 'electronic equipment',
                   'computer manufacturing', 'electronics distributors', 'electronic', 'office equipment',
                   'radio and television', 'computer']),
    ('autos',     ['motor vehicle', 'auto parts', 'automotive', 'auto manufacturing', 'recreational vehicles']),
    ('transport', ['trucking', 'airline', 'air freight', 'railroad', 'marine', 'shipping', 'other transportation',
                   'transportation']),
    ('energy',    ['oil', 'gas production', 'integrated oil', 'contract drilling', 'coal', 'energy minerals',
                   'natural gas']),
    ('clean',     ['alternative power', 'solar', 'renewable']),
    ('power',     ['electric utilities', 'gas distributor', 'water utilities', 'utilities', 'power generation',
                   'nuclear', 'uranium']),
    ('reits',     ['real estate investment', 'reit', 'real estate']),
    ('crypto',    ['crypto', 'blockchain']),
    ('finance',   ['bank', 'savings', 'insurance', 'investment', 'finance', 'financial', 'brokers',
                   'asset management', 'credit', 'consumer lending']),
    ('materials', ['chemical', 'steel', 'aluminum', 'precious metals', 'metals', 'mining', 'forest',
                   'containers', 'packaging', 'construction materials', 'agricultural commodities',
                   'textiles', 'industrial specialties']),
    ('staples',   ['food', 'beverage', 'household', 'tobacco', 'personal products', 'drugstore',
                   'consumer non-durables', 'farming', 'packaged foods']),
    ('industrial', ['industrial', 'machinery', 'building products', 'electrical products', 'engineering',
                    'construction', 'trucks', 'tools', 'metal fabrication', 'environmental services',
                    'commercial services', 'miscellaneous manufacturing', 'pollution', 'business services',
                    'professional services', 'personnel', 'diversified commercial', 'wholesale distributors']),
    ('consumer',  ['retail', 'restaurant', 'hotel', 'casino', 'apparel', 'home furnishing', 'recreational',
                   'consumer', 'catalog', 'specialty stores', 'department stores', 'homebuilding',
                   'education', 'other consumer', 'leisure', 'movies/entertainment', 'footwear', 'jewelry']),
]

_SECTOR_RULES = {
    'electronic technology': 'hardware', 'technology services': 'software', 'technology': 'software',
    'health technology': 'biotech', 'health care': 'medtech', 'health services': 'medtech',
    'finance': 'finance', 'retail trade': 'consumer', 'consumer services': 'consumer',
    'consumer durables': 'consumer', 'consumer discretionary': 'consumer',
    'consumer non-durables': 'staples', 'consumer staples': 'staples',
    'producer manufacturing': 'industrial', 'industrials': 'industrial', 'industrial services': 'industrial',
    'commercial services': 'industrial', 'distribution services': 'industrial',
    'energy minerals': 'energy', 'energy': 'energy', 'utilities': 'power', 'transportation': 'transport',
    'communications': 'internet', 'telecommunications': 'internet', 'process industries': 'materials',
    'non-energy minerals': 'materials', 'basic materials': 'materials', 'real estate': 'reits',
}

# 분류가 애매하거나 시장이 다르게 보는 대표 종목
OVERRIDES = {
    # 크립토·핀테크
    'COIN': 'crypto', 'MSTR': 'crypto', 'MARA': 'crypto', 'RIOT': 'crypto', 'CLSK': 'crypto', 'HUT': 'crypto',
    'IREN': 'crypto', 'CIFR': 'crypto', 'WULF': 'crypto', 'BTDR': 'crypto', 'CORZ': 'crypto', 'HOOD': 'crypto',
    'SOFI': 'crypto', 'GLXY': 'crypto', 'BTBT': 'crypto', 'BITF': 'crypto', 'AFRM': 'crypto', 'UPST': 'crypto',
    'PYPL': 'crypto', 'LC': 'crypto', 'TOST': 'crypto', 'SEZL': 'crypto', 'DAVE': 'crypto', 'MQ': 'crypto',
    # 클린에너지
    'FSLR': 'clean', 'ENPH': 'clean', 'SEDG': 'clean', 'RUN': 'clean', 'NXT': 'clean', 'SHLS': 'clean',
    'ARRY': 'clean', 'PLUG': 'clean', 'FCEL': 'clean', 'BE': 'clean', 'EOSE': 'clean',
    # 자동차·EV
    'TSLA': 'autos', 'RIVN': 'autos', 'LCID': 'autos', 'LI': 'autos', 'XPEV': 'autos', 'NIO': 'autos',
    # 인터넷·미디어
    'GOOGL': 'internet', 'GOOG': 'internet', 'META': 'internet', 'NFLX': 'internet', 'PDD': 'consumer',
    'AMZN': 'consumer', 'BKNG': 'consumer', 'ABNB': 'consumer', 'MELI': 'consumer', 'DASH': 'consumer',
    'APP': 'software', 'PLTR': 'software', 'MSFT': 'software',
    # 하드웨어
    'AAPL': 'hardware', 'SMCI': 'hardware', 'DELL': 'hardware', 'CSCO': 'hardware',
    # 원전·전력
    'NNE': 'power', 'CEG': 'power', 'VST': 'power', 'TLN': 'power', 'OKLO': 'power', 'SMR': 'power', 'LEU': 'power',
    # 우주·방산
    'RKLB': 'aerodef', 'ASTS': 'aerodef', 'LUNR': 'aerodef', 'KTOS': 'aerodef', 'AVAV': 'aerodef', 'PL': 'aerodef',
}


def theme_of(ticker, sector, industry):
    if ticker in OVERRIDES:
        return OVERRIDES[ticker]
    ind = (industry or '').lower()
    if ind:
        for key, kws in _IND_RULES:
            if any(k in ind for k in kws):
                return key
    sec = (sector or '').lower()
    if sec in _SECTOR_RULES:
        return _SECTOR_RULES[sec]
    for s, k in _SECTOR_RULES.items():
        if s in sec:
            return k
    return 'other'
