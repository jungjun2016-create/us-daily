#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""레포에 커밋된 데이터로 배포용 _site/ 를 만든다.

빌드를 건너뛴 실행(같은 날 두 번째 호출 등)도 이 단계로 마지막 데이터를 다시 배포한다.
→ 어느 한 번의 배포가 실패해도 다음 호출(07:05 예비, GitHub 예약)이 자동으로 복구한다.
"""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(ROOT, '_site')


def main():
    latest = os.path.join(DATA, 'latest.json')
    if not os.path.exists(latest):
        print('data/latest.json 이 없습니다 — Run workflow 에서 force 를 체크해 한 번 빌드하세요.')
        sys.exit(1)
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, 'data'))
    for f in ('index.html', 'app.js'):
        shutil.copy(os.path.join(ROOT, f), os.path.join(OUT, f))
    shutil.copy(latest, os.path.join(OUT, 'data', 'latest.json'))
    for sub in ('archive', 'co'):
        src = os.path.join(DATA, sub)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(OUT, 'data', sub))
    open(os.path.join(OUT, '.nojekyll'), 'w').close()
    n = sum(len(fs) for _, _, fs in os.walk(OUT))
    print(f'_site 조립 완료: 파일 {n}개')


if __name__ == '__main__':
    main()
