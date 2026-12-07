# -*- coding: utf-8 -*-
"""(선택) Anthropic API — 섹터 이슈 웹검색 요약 + 비즈니스 모델 한글 요약.

ANTHROPIC_API_KEY 가 없으면 아무것도 하지 않는다. 실패해도 빌드는 계속된다.
"""
import json
import os
import re

import net

API = 'https://api.anthropic.com/v1/messages'
KEY = os.environ.get('ANTHROPIC_API_KEY', '').strip()
MODEL_BRIEF = os.environ.get('LLM_MODEL_BRIEF') or 'claude-sonnet-5-5'
MODEL_FAST = os.environ.get('LLM_MODEL_FAST') or 'claude-haiku-5-5'
MAX_SEARCH = int(os.environ.get('LLM_MAX_SEARCH') or 6)


def enabled():
    return bool(KEY)


def _post(body, timeout=300):
    raw = net.fetch(API, data=body, timeout=timeout, tries=3, backoff=8,
                    retry_on=(429, 500, 502, 503, 504, 529),
                    headers={'x-api-key': KEY, 'anthropic-version': '2023-06-01',
                             'content-type': 'application/json', 'User-Agent': 'us-daily-dashboard'})
    return json.loads(raw.decode('utf-8'))


def call(model, system, user, tools=None, max_tokens=8000):
    """pause_turn 을 이어 붙여 최종 응답까지. → (text, sources, usage)"""
    messages = [{'role': 'user', 'content': user}]
    blocks, usage = [], {'in': 0, 'out': 0, 'search': 0}
    for _ in range(6):
        body = {'model': model, 'max_tokens': max_tokens, 'system': system, 'messages': messages}
        if tools:
            body['tools'] = tools
        j = _post(body)
        u = j.get('usage') or {}
        usage['in'] += u.get('input_tokens', 0) or 0
        usage['out'] += u.get('output_tokens', 0) or 0
        usage['search'] += ((u.get('server_tool_use') or {}).get('web_search_requests') or 0)
        content = j.get('content') or []
        blocks += content
        if j.get('stop_reason') == 'pause_turn':
            messages = messages + [{'role': 'assistant', 'content': content}]
            continue
        break
    text = ''.join(b.get('text', '') for b in blocks if b.get('type') == 'text')
    srcs = {}
    for b in blocks:
        if b.get('type') == 'web_search_tool_result' and isinstance(b.get('content'), list):
            for r in b['content']:
                if r.get('url'):
                    srcs.setdefault(r['url'], r.get('title') or r['url'])
        for c in b.get('citations') or []:
            if c.get('url'):
                srcs.setdefault(c['url'], c.get('title') or c['url'])
    return text, srcs, usage


def _json_from(text):
    m = re.search(r'<json>([\s\S]*?)</json>', text)
    s = m.group(1) if m else text
    a, b = s.find('{'), s.rfind('}')
    if a < 0 or b < 0:
        raise ValueError('JSON 없음')
    return json.loads(s[a:b + 1])


SYS_BRIEF = """너는 한국 자산운용사 펀드매니저를 위한 미국 주식시장 데일리 브리핑 애널리스트다.
원칙:
- 근거는 (1) 사용자가 준 데이터(지수·테마 ETF 수익률·신고가/신저가 분포·급등락 종목·헤드라인·Reddit/StockTwits 언급)와 (2) web_search 결과뿐이다. 기억에 의존한 사실 서술 금지.
- 주가 변동의 '이유'는 기사·공시·실적 등 출처로 확인된 것만 쓰고, 출처 번호를 단다. 출처가 없는 해석은 문장 끝에 '(해석)'을 붙인다.
- 수치(수익률·종목 수)는 제공 데이터와 정확히 일치시킨다.
- 한국어, 간결한 운용보고서 문체(~함/~임 대신 '~했다', '~이다' 평서문). 과장 금지.
- X(트위터)·Reddit 반응은 검색이나 제공 데이터로 실제 확인된 경우만 적고, 확인 못 했으면 빈 문자열."""

SCHEMA = """출력은 반드시 <json> 태그 안의 JSON 하나:
<json>{
 "market": {"headline": "오늘 시장 한 줄", "bullets": ["핵심 흐름 3~5개"]},
 "themes": [
   {"key": "semis", "name": "반도체", "stance": "강세|약세|혼조",
    "title": "테마 한 줄 요약",
    "summary": "왜 강세/약세인지 2~3문장. 촉매(뉴스·실적·정책·수급)와 대표 종목 움직임을 구체적으로.",
    "summary_src": [0, 2],
    "reasons": [{"text": "보조 근거 한 문장", "src": [0, 2]}],
    "stocks": [{"t": "NVDA", "note": "무슨 일이 있었는지 한 줄"}],
    "social": "Reddit/X 반응 한 줄(확인된 경우만, 없으면 빈 문자열)"}
 ],
 "watch": ["다음 1~3 거래일 체크포인트(실적·지표·이벤트)"],
 "sources": [{"title": "기사 제목", "url": "https://...", "outlet": "Bloomberg"}]
}</json>
- themes 는 제공된 테마 표의 '위에서부터 12개'(기타 제외) 모두에 대해 작성한다(표는 주목도 순으로 정렬돼 있다). summary 는 반드시 2~3문장, reasons 는 0~2개.
- key 는 제공된 테마 키를 쓰되, 데이터상 뚜렷한 별도 테마(예: 양자컴퓨팅, 원전 SMR, AI 인프라)는 새 영문 key 와 name 으로 최대 3개 추가 가능.
- reasons[].src·summary_src 는 sources 배열의 인덱스. sources 에는 실제로 근거로 쓴 기사만 최대 20개(제공 헤드라인 URL 또는 검색 결과 URL).
- 분량 절약: title 1줄, summary 2~3문장, reasons 0~2개, stocks 최대 3개, social 1줄. 군더더기 없이."""


def sector_brief(context_text):
    tools = [{'type': 'web_search_20250305', 'name': 'web_search', 'max_uses': MAX_SEARCH}]
    user = (context_text + '\n\n' + SCHEMA +
            f'\n\nweb_search 는 최대 {MAX_SEARCH}회. 우선순위: ① 상위 테마의 촉매(정책·실적·수급) ② 급등락 대형주의 원인 '
            '③ X·Reddit 반응. 검색 후 마지막에 JSON만 출력.')
    text, srcs, usage = call(MODEL_BRIEF, SYS_BRIEF, user, tools=tools, max_tokens=24000)
    try:
        data = _json_from(text)
    except Exception:
        fix, _, u2 = call(MODEL_BRIEF, SYS_BRIEF,
                          '아래 초안을 스키마에 맞는 JSON으로만 다시 출력해라. 테마는 하나도 빼지 말 것.\n\n' + text[-40000:] + '\n\n' + SCHEMA,
                          max_tokens=24000)
        usage['in'] += u2['in']; usage['out'] += u2['out']
        data = _json_from(fix)
    # 근거 URL 이 하나도 없는 출처는 검색 결과 목록으로 보강
    if not data.get('sources') and srcs:
        data['sources'] = [{'title': t, 'url': u, 'outlet': ''} for u, t in list(srcs.items())[:20]]
    data['_usage'] = usage
    data['_model'] = MODEL_BRIEF
    return data


SYS_BM = """너는 증권사 리서치 번역가다. 영문 회사 소개를 한국 펀드매니저가 읽기 좋은 한국어로 '전문 번역'한다.
- 요약하거나 빼먹지 말고 원문의 모든 문장·정보(사업부문, 제품, 고객, 지역, 설립연도, 본사 등)를 빠짐없이 옮긴다.
- 원문에 없는 내용은 추가하지 않는다. 회사명·제품명·브랜드는 원문 표기를 유지하고 필요하면 괄호로 한글을 덧붙인다.
- 자연스러운 경어체 없는 평서문(~한다, ~이다)으로 쓴다."""
BM_VERSION = 2


def bm_translate(items):
    """items: [{t, n, ind, en}] → {t: '번역문'}"""
    blocks = []
    for it in items:
        blocks.append(f"### {it['t']} | {it['n']}\n{(it.get('en') or '')[:4000]}")
    user = ('아래 각 회사 소개를 한국어로 전문 번역해라. 출력은 <json>{"TICKER": "번역문", ...}</json> 하나만.\n\n'
            + '\n\n'.join(blocks))
    text, _, usage = call(MODEL_FAST, SYS_BM, user, max_tokens=12000)
    return _json_from(text), usage
