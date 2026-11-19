---
name: g2t-tc-review
description: G2T Embedded 테스트케이스(Jira Xray)의 SRS(AGSRS) 연결 여부와 제목 [AC Gen2][대분류][중분류] 규칙 준수 여부를 검사하고 엑셀/주간 리포트로 정리한다. G2T TC 검토, SRS 미연결 TC, 제목 분류 오류 확인 요청 시 사용.
---

# G2T TC 검토 스킬

## 대상
`config.json`의 `jql` (기본: `project = G2T AND cf[13867] = Embedded AND issuetype = "Xray Test" AND (labels IS EMPTY OR labels NOT IN ("N/A")) AND summary !~ "\"INTERGRATION TEST\"" AND summary !~ "\"INTEGRATION TEST\"" AND status = "TC_READY FOR EXECUTION"`). Embedded 여부는 System(cf[13867])로만 판단(레이블 `Embedded` 누락 허용), 레이블 `N/A` 제외, 제목 `INTERGRATION TEST`/`INTEGRATION TEST` 통합테스트는 검토 제외 후 `5. 검토 제외 TestCase` 시트로 분리(`integ_jql`)

## 규칙
1. **SRS 미연결**: TC에 `AGSRS-*` 이슈 링크가 없으면 대상. 링크 전무 / Defect만 / 권한상 안 보이는 링크로 세분해 비고에 표시. 단, 대분류 태그가 `srs_exempt_features`(현재 `Performance And Stability` — 비기능 성능 테스트) 또는 중분류 태그가 `srs_exempt_epics`(현재 `Sanity Check`)이면 예외(X)로 분류.
2. **제목 규칙** `[AC Gen2][대분류][중분류] Summary`
   - 대분류 = 연결된 AGSRS Story의 상위 **Feature** 제목, 중분류 = 상위 **Epic** 제목 (앞의 `[SysRS][SIDxxxx]` 태그는 제거 후 비교)
   - 태그 비교: **대소문자는 무시**, 띄어쓰기·문자·기호는 그대로 비교 (`AAA BBB` = `aaa bbb`, `AAA BBB` ≠ `AAABBB`). 연속 공백은 하나로 간주. 다르면 A 또는 B
   - Feature 약칭: `config.json`의 `feature_alias`에 정의된 Feature는 제목에 약칭을 써야 함 (예: `Cloud and Mobile Communication` → `CMC`). 정식 명칭을 쓰면 2-B. 약칭은 대소문자까지 정확히 일치해야 함 (`cmc` ✗)
3. **SRS 1:1 연결**: TC 하나는 AGSRS 하나에만 연결되어야 함 (AGSRS 하나에 여러 TC는 허용). 2개 이상 연결되면 `3. SRS 다중 연결`로 표시하고, 제목 검사는 가장 잘 맞는 SRS 기준으로 수행

한 TC에 오류가 여러 개면 **모두** 표시하고 각 분류에 중복 집계한다 (예: 괄호 형식 오류 + 중분류 명칭 불일치 → `2-C, 2-B`). 괄호가 깨진 제목도 태그를 최대한 추출해 Feature/Epic 비교를 수행한다. 요약/리포트에는 `검토 필요 TestCase (중복 제외)` 건수를 함께 표시.

| 코드 | 분류 | 판정 |
|---|---|---|
| 1 | SRS 미연결 | AGSRS 링크 없음 |
| A | 다른 Feature/Epic으로 매핑 | 태그가 기대값과 다른 항목을 가리킴 |
| B | 명칭 불일치 | 같은 항목이지만 약어·축약·오타 (약어 일치, 토큰 포함관계, 유사도 ≥ `similarity_threshold`) |
| C | 괄호 형식 오류 | `[AC Gen2]` 뒤 대괄호 구조가 깨짐 |
| D | 분류 1개 | `[AC Gen2][xxxx] Summary` (태그가 Feature/Epic 어느 쪽과도 안 맞으면 A/B 추가) |
| F | SRS 계층 없음 | 연결 SRS에 Epic/Feature 부모 없음 |
| M | 3. SRS 다중 연결 | 서로 다른 AGSRS 2개 이상 연결 (1:1 위반) |
| X | SRS 연결 예외 | 링크 없지만 대분류 태그가 `config.json` `srs_exempt_features`(예: `Performance And Stability`) 또는 중분류 태그가 `srs_exempt_epics`(예: `Sanity Check`)에 해당(대소문자 무시) → 문제 아님 (요약 표에는 넣지 않고 `5. 검토 제외 TestCase` 시트에 표시. 요약 맨 아래에는 "작성 중 N건", "검토 제외 N건 (SRS 연결 예외 + 통합 테스트)" 두 줄만) |
| OK | 정상 매칭 | 대소문자만 다르거나 완전 일치 |

## 실행 방법
- **자동**: `.github/workflows/g2t-tc-review.yml` — 월~금 09:00 KST 실행 후 `latest/`, `history/` 커밋 (한국 공휴일·`extra_holidays`는 `scripts/schedule.py`가 건너뜀). 그 주 첫 근무일(월요일, 휴일이면 화요일…) 또는 수동 실행 시 weekly 체크하면 `g2t-weekly` 라벨 Issue를 생성해 담당자에게 메일 알림.
- **로컬**: `JIRA_EMAIL=... JIRA_API_TOKEN=... python scripts/g2t_review.py [--weekly-report weekly.md]`
- **Copilot 채팅(Atlassian MCP)**: Jira REST 대신 MCP `searchJiraIssuesUsingJql`로 TC(`summary,issuelinks`)와 AGSRS 전체(`summary,issuetype,parent,status`)를 100건씩 조회해 `{"tcs":[...],"jql_linked_keys":[...],"srs":[...]}` 형태의 `raw.json`을 만든 뒤 `--from-cache DIR`로 실행. `jql_linked_keys`는 `<jql> AND issueLinkType IS NOT EMPTY` 결과 키 목록.

## 산출물
- `latest/YYYYMMDD_G2T_Embedded_TC_검토결과.xlsx` — 요약/분류별 시트/축약어, Jira 하이퍼링크, 불일치 태그 빨간색
  - `요약` 시트: 상단 우측 "Embedded 전체 TC 목록 열기" 링크(`all_jql`: System = Embedded, N/A 제외, 전체 상태·통합 포함). 핵심 지표 카드(전체 TestCase = 검토 대상 + 작성 중 + 통합 / 검토 대상 TestCase(Ready) / SRS 정상 매칭 / 검토 필요 / 전일 대비), 분류별 현황(코드·구분·내용·건수·비율·전일 대비; 숫자는 숫자 서식으로 저장, 검토 필요 합계 행은 내용 비움), 검사 기준, 하단 안내 2줄 (링크 유형 참고 정보는 표시하지 않음)
  - 모든 셀은 줄바꿈 없이 한 줄 표시 (열 너비는 Calibri 글자 폭·한글 1.95칸 기준으로 계산해 내용 + 1칸으로 타이트하게, 헤더는 필터 버튼 자리 포함)
  - `4. 작성 중 TestCase` 시트: `config.json` `wip_jql`(같은 조건 + 상태 ≠ TC_READY FOR EXECUTION, 유형 = Xray Test) 목록. 검사 대상 아님 (No. / G2T No. / 제목 / 상태 / 연결 AGSRS — 링크 없으면 빨간 "미연결")
  - `5. 검토 제외 TestCase` 시트: SRS 연결 예외(X) TC + 통합 테스트(`config.json` `integ_jql`: System = Embedded, N/A 제외, 제목에 INTERGRATION/INTEGRATION TEST, 전체 상태) 목록. 열: No. / G2T No. / 구분(예: "SRS 연결 예외 · 중분류 [Sanity Check]", "통합 테스트") / 제목 / 상태 / 담당자 / 최근 수정일
  - 마지막 `축약어` 시트: `feature_alias` 목록(정식 명칭 / 축약어 / 해당 TC 수). 축약어 추가 요청 시 `config.json`만 갱신
  - 시트 이름은 `번호. 이름` 형식으로 통일 (1. SRS 미연결 / 2-A. 분류 오류 / 2-B. 명칭 불일치 / 2-C. 형식 오류 / 2-D. 분류 1개 / 2-F. SRS 계층 없음 / 3. SRS 다중 연결 / 4. 작성 중 TestCase / 5. 검토 제외 TestCase / 축약어)
  - 2-A~2-F 시트 열: No. / G2T No. / 현재 제목 / 추천 제목(`[AC Gen2][Feature][Epic] Summary`, 약칭 적용) / 현재 제목 대분류 / 현재 제목 중분류 (기대값과 다를 때만 빨간색) / 연결 AGSRS
- `latest/YYYYMMDD_G2T_검토결과.csv`
- 파일명 prefix는 실행일(KST). 이전 날짜 파일은 삭제되고, 전날과 결과가 같으면 날짜만 갱신 (요약 시트 `전일 대비` 행과 커밋 메시지에 `변경 없음`/`변경 N건`)
- `history/YYYY-MM-DD.json` (일별 스냅샷), `history/trend.csv` (분류별 건수 추이)
- 주간 Issue: 분류별 건수·증감, 신규/변경 문제, 해결 항목, 신규 TC
