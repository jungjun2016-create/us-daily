#!/usr/bin/env python3
"""중복 실행 판정 → GITHUB_OUTPUT 에 skip=true/false.

오늘(KST) 06:00 이후 이미 정상 빌드했으면 건너뛴다. (외부 트리거 + 예비 cron 이 겹쳐도 한 번만 돈다)
직전 빌드가 '부분 실패(degraded)'였거나 장중 스냅샷이었으면 다시 돈다. FORCE=true 면 항상 돈다.
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
force = os.environ.get('FORCE') == 'true'
path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'state.json')
st = {}
if os.path.exists(path):
    try:
        st = json.load(open(path, encoding='utf-8'))
    except Exception:
        st = {}
now = datetime.now(KST)
today6 = now.replace(hour=6, minute=0, second=0, microsecond=0)
skip, why = False, '첫 빌드'
if force:
    why = '강제 실행'
elif st.get('built'):
    built = datetime.fromisoformat(st['built'])
    if st.get('degraded'):
        why = f"직전 빌드({st['built']})가 부분 실패 → 재시도"
    elif st.get('intraday'):
        why = '직전 빌드가 장중 스냅샷 → 재빌드'
    elif now >= today6 and built >= today6:
        skip, why = True, f"오늘 이미 갱신됨 ({st['built']})"
    else:
        why = f"마지막 갱신 {st['built']} → 갱신 필요"
print(f'[guard] {why} → skip={skip}', file=sys.stderr)
print('skip=' + ('true' if skip else 'false'))
