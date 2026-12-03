# US Market Daily — 나스닥 신고가·신저가 & 섹터 이슈

**사이트: https://jungjun2016-create.github.io/us-daily/**

매일 아침 미국장 마감 직후 자동으로 갱신되는 데일리 체크 페이지.

| 영역 | 내용 |
|---|---|
| 신고가·신저가 | 나스닥 상장 시총 $1B+ 종목 중 52주 / 60일 신고가·신저가. 종목명·시가총액(억원)·PER·FW PER·배당수익률·등락률·60일 추이 |
| 종목 상세(클릭) | 비즈니스 모델, 2020~ 연간·분기 손익(YoY·마진, 4분기는 연간−1~3분기 차감), 사업부문별 매출·이익, 자산·부채·자본·순차입금(순현금) |
| 섹터 이슈 | 테마 ETF 수익률, 테마별 신고/신저가 분포, 급등락 종목, Bloomberg·CNBC·MarketWatch·Yahoo·Google News 헤드라인, Reddit(ApeWisdom)·StockTwits. `ANTHROPIC_API_KEY`가 있으면 Claude가 웹검색으로 강세·약세 이유를 출처와 함께 정리 |

## 자동 갱신 구조 — 왜 외부 트리거를 쓰나
GitHub Actions의 `schedule`(cron)은 몇 시간씩 늦게 돌거나 아예 건너뛰는 일이 잦다
(포트폴리오 레포의 07:30 예약은 실제로 대부분 10~16시에 돌았다). 그래서

1. **정시 실행 = 외부 스케줄러 → `workflow_dispatch` API 호출** (지연 없이 즉시 실행)
2. **예비 = GitHub cron** 06:37 / 07:07 / 08:43 KST
3. `guard.py`가 "오늘 06:00 KST 이후 이미 정상 빌드"면 건너뛴다 → 몇 번 호출돼도 하루 한 번만 돈다
4. 빌드 결과는 커밋을 거치지 않고 **Pages에 바로 배포**(actions/deploy-pages)

### 외부 스케줄러 설정 (cron-job.org, 무료)
1. GitHub → Settings → Developer settings → **Fine-grained tokens** → Generate
   - Repository access: *Only select repositories* → `us-daily`
   - Permissions → Repository → **Actions: Read and write**
   - 만료일은 최대치로. 만료되면 같은 방법으로 다시 발급해 2번의 헤더만 교체
2. https://console.cron-job.org → CREATE CRONJOB
   - URL: `https://api.github.com/repos/jungjun2016-create/us-daily/actions/workflows/us-daily.yml/dispatches`
   - Schedule: Custom → 매일 **06:35**, 시간대 **Asia/Seoul** (예비로 07:05 작업 하나 더)
   - Advanced → Request method **POST**, Request body `{"ref":"main"}`
   - Headers: `Accept: application/vnd.github+json` · `Authorization: Bearer <토큰>` · `X-GitHub-Api-Version: 2022-11-28` · `Content-Type: application/json`
   - 실행 결과가 **204**면 정상

## 설정값
| 종류 | 이름 | 설명 |
|---|---|---|
| Secret | `ANTHROPIC_API_KEY` | (선택) Claude 섹터 요약·BM 한글 요약. 없으면 자동 집계 모드 |
| Variable | `MIN_MCAP_USD` | 유니버스 시총 하한(기본 `1000000000`) |
| Variable | `SEC_UA` | SEC 요청 User-Agent(이름+이메일) |

## 수동 실행
Actions → `US Daily 빌드` → **Run workflow** (`force` 체크 = 오늘 이미 갱신됐어도 다시, `force_details` = 재무 캐시 전체 재수집)

## 데이터 소스와 폴백
- 유니버스·당일 시세: TradingView 스캐너 → (실패 시) 캐시 유니버스/Nasdaq API + Yahoo quote
- 52주/60일 판정: 일봉 캐시(actions/cache) 기준 정확 계산. 이력이 없으면 TradingView 52주·3개월 고저로 근사(페이지에 「근사」 표시)
- 밸류에이션: PER(TTM) TradingView→Yahoo, FW PER Yahoo(차기 FY 컨센서스)→TradingView, 배당수익률 TradingView→Yahoo
- 재무: SEC EDGAR XBRL(companyfacts, 10-K 인스턴스) → 외국기업 등은 Yahoo fundamentals
- 어느 단계가 실패해도 가능한 데이터로 페이지를 만들고, 상단 배너와 하단 「데이터 상태」에 표시

## 구성 (웹 업로드가 쉽도록 모든 파일을 최상위에 둔 평면 구조)
| 경로 | 역할 |
|---|---|
| `build.py` | 전체 빌드 오케스트레이션 → `data/`, `_site/` |
| `market.py` | 세션 달력·지수·유니버스·일봉 캐시·신고/신저가·밸류에이션·ETF |
| `fin.py` | SEC XBRL 손익/재무상태/사업부문, Yahoo 폴백 |
| `news.py` | RSS·Google News·Reddit·StockTwits 수집과 종목/테마 매칭 |
| `llm.py` | (선택) Anthropic API — 섹터 브리핑, BM 한글 요약 |
| `themes.py` | 테마 분류 규칙·대표 ETF |
| `net.py` | HTTP·Yahoo·TradingView·Nasdaq 클라이언트 |
| `guard.py` | 하루 중복 실행 방지 |
| `index.html`, `app.js` | 페이지 |
| `.github/workflows/us-daily.yml` | 워크플로 (반드시 이 경로) |
| `data/co/*.json` | 기업 상세 캐시(봇이 생성, 실적 발표 후·45일 경과 시 갱신) |
| `data/archive/*.json` | 세션별 리포트 보관(봇이 생성, 페이지 상단 드롭다운) |
