---
name: g2t-tc-review
description: G2T Embedded 테스트케이스(Jira Xray)의 SRS 연결 여부와 제목 [AC GEN2][대분류][중분류] 규칙 준수 여부를 검사하고 엑셀/주간 리포트로 정리한다. G2T TC 검토, SRS 미연결 TC, 제목 분류 오류 확인 요청 시 사용.
---

# G2T Embedded TestCase 검토 규칙

> SRS = `config.json`의 `srs_project` 프로젝트 이슈 (현재 `AGSRS`). 프로젝트가 바뀌면 이 값만 수정.
>
> 규칙·예외 수정 시 **6. 규칙 수정 방법**의 `config.json` 항목만 바꾸면 다음 실행부터 반영됩니다.

## 1. 검토 대상

| 구분 | 조건 | 리포트 위치 |
|---|---|---|
| 공통 | 프로젝트 `G2T` · System = `Embedded` · 유형 = `Xray Test` · 레이블 `N/A` 아님 | – |
| 검토 대상 | 공통 + 상태 = `TC_READY FOR EXECUTION` + 레이블 `SRS-Pending` 아님 (통합 테스트 제외) | A ~ G 시트 |
| 작성 중 | 공통 + (상태 ≠ `TC_READY FOR EXECUTION` 또는 레이블 `SRS-Pending`) (통합 테스트 제외) | 작성 중 TestCase |
| 통합 테스트 | 공통 + 제목에 `INTERGRATION TEST` / `INTEGRATION TEST` | 검토 제외 TestCase |

- **전체 TestCase** = 검토 대상 + 작성 중 + 통합 테스트
- Embedded 여부는 **System 필드로만** 판단 (레이블 `Embedded` 누락은 허용)
- 레이블에 `N/A`가 있으면 모든 집계에서 제외
- 레이블 `SRS-Pending` = SRS 없이 개발 티켓으로 쓴 임시 TC (`[AC GEN2][EWP-nnn][NEW] Summary`). 상태와 관계없이 작성 중으로 분류하고, SRS가 연결되고 레이블이 빠지면 검토 대상이 된다.

## 2. 검토 규칙

### 규칙 ① SRS 연결
- TC 1개는 **SRS 1개에만** 연결 (SRS 1개에 여러 TC 연결은 허용)
- 연결된 SRS는 상위 **Epic → Feature** 계층이 있어야 함

### 규칙 ② 제목 형식
```
[AC GEN2][대분류][중분류] Summary
```
| 항목 | 기준 |
|---|---|
| 대분류 | 연결 SRS의 상위 **Feature** 제목 |
| 중분류 | 연결 SRS의 상위 **Epic** 제목 |
| 접두 | `[AC GEN2]` (`config.json`의 `title_prefix`). **대소문자까지 일치** (`[AC Gen2]`는 D. 형식 오류) |
| 비교 방법 | 대분류·중분류는 대소문자만 무시. 띄어쓰기·문자·기호는 정확히 일치해야 함 (`Web HMI` ≠ `WebHMI`) |
| SRS 접두 태그 | Feature/Epic 제목 앞의 `[SysRS][SIDxxxx]` 등은 제거 후 비교 |
| 축약어 | 축약어가 정해진 Feature는 **축약어만** 사용 (대소문자까지 일치). 예: `Cloud and Mobile Communication` → `CMC` |

### 규칙 ③ Embedded Level1 Category
- TC 필드 **Embedded Level1 Category** 값 = 제목 **대분류**
- 비교 방법: 대소문자·띄어쓰기 **모두 무시** (`WebHMI` = `Web HMI`)
- 축약어(`CMC` = `Cloud and Mobile Communication`)는 같은 값으로 인정. Category 옵션 이름은 SRS Feature 이름과 동일하게 관리 (부득이하게 다르면 `category_alias`에 대응 표기 등록)
- 값이 비어 있으면 불일치

## 3. 분류 기준

| 코드 | 분류 | 판정 기준 | 예시 |
|---|---|---|---|
| A | SRS 미연결 | TestCase에 SRS가 링크되지 않음 (비고: 링크 없음 / Defect만 연결 / 권한상 안 보이는 링크) | G2T-66 |
| B | 분류 오류 | TestCase와 SRS 미스매치 — 대분류·중분류가 **다른** Feature/Epic을 가리킴 | `[Remote Update]` → 기대 `[UniEP Update Adapter & Installed-Criteria Handling]` |
| C | 명칭 불일치 | 같은 항목이지만 띄어쓰기·약어·오타 등 표기 차이, 축약어 미사용 | `[Web HMI]` → `[WebHMI]`, `[Cloud and Mobile Communication]` → `[CMC]` |
| D | 형식 오류 | 제목 형식이 룰과 다른 경우 (대괄호 구조 깨짐, 분류 태그 1개, 접두 대소문자 불일치 등) | `[AC GEN2][Web HMI] Summary`, `[AC Gen2][Energy Control][TOU Support] Summary` |
| E | SRS 자체 오류 | 연결 SRS에 상위 Epic/Feature가 없음 | – |
| F | SRS 연결 오류 | SRS 중복 연결 — 서로 다른 SRS 2개 이상 (1:1 매칭 룰 위반) | – |
| G | 카테고리 불일치 | Embedded Level1 Category와 제목 대분류가 다름 (규칙 ③) | G2T-2746: Category `DB` ≠ 대분류 `Unified Edge Platform` |
| – | 정상 매칭 | 규칙 ①·②·③ 모두 충족 | – |

- 한 TC에 오류가 여러 개면 **모두 표시**하고 분류별로 중복 집계 (예: `C, D`). `검토 필요` 합계는 TC 기준 중복 제외
- B / C 구분: 태그가 기대값과 **같은 항목**으로 판단되면 C(약어 일치·단어 포함·유사도 ≥ 0.75), 아니면 B
- 형식이 깨진 제목도 태그를 최대한 추출해 B/C 비교를 함께 수행
- SRS가 2개 이상이면 제목과 가장 잘 맞는 SRS 기준으로 B/C 판정

## 4. 예외 (검토 제외)

| 예외 | 조건 | 사유 | 리포트 표시 |
|---|---|---|---|
| SRS 연결 예외 · 중분류 | 중분류 = `Sanity Check` | SRS 연결 대상 아님 | 검토 제외 TestCase |
| SRS 연결 예외 · 대분류 | 대분류 = `Performance And Stability` | 비기능 성능 테스트 (SRS 없음) | 검토 제외 TestCase |
| 통합 테스트 | 제목에 `INTERGRATION TEST` / `INTEGRATION TEST` | 검토 대상 아님 (목록만 표시) | 검토 제외 TestCase |
| N/A 레이블 | 레이블에 `N/A` 포함 | 대상 아님 | 표시 안 함 |

- SRS 연결 예외는 **SRS 링크가 없을 때만** 적용 (조건 비교 시 대소문자 무시)

## 5. 리포트 구성

| 시트 | 내용 |
|---|---|
| 요약 | 핵심 지표(전체 / 검토 대상 / 정상 매칭 / 검토 필요 / 전일 대비), 분류별 현황, 검사 기준 |
| A. SRS 미연결 ~ G. 카테고리 불일치 | 분류별 TC 목록. 공통 열: No. / G2T No. / 제목 / 추천 제목 / … / 연결 SRS. 시트별 추가 열: B~E는 제목 대분류·중분류(틀린 태그 셀 빨간색). G는 카테고리 필드만 고치므로 **추천 제목 없이** 제목 / 제목 대분류 / Embedded Level1 Category(빨간색) |
| 작성 중 TestCase | 제목 / 상태 / 연결 SRS (미연결은 빨간색) |
| 검토 제외 TestCase | 제목 / 구분 (SRS 연결 예외 · 통합 테스트) |
| 축약어 | 정식 명칭 / 축약어·카테고리 대응 표기 / 해당 TC 수 |

- **추천 제목** (A~F 시트): 규칙대로 고친 제목. **바뀌어야 하는 글자만 빨간색**(굵게, 공백은 밑줄)으로 표시하고, 원래 제목 열에도 바뀌거나 지워질 글자를 빨간색으로 표시한다.
  - SRS가 연결돼 있으면 Feature/Epic 기준으로 고친다. 이미 맞는 태그는 그대로 둔다 (대소문자만 다른 태그는 허용이므로 바꾸지 않음).
  - SRS가 없으면(A. SRS 미연결) 접두(`[AC GEN2]`)만 고친다. 고칠 곳이 없으면 `-`.
  - 태그 안의 절반 이상이 바뀌면 태그 전체를 빨간색으로 표시한다 (B. 분류 오류 등).
  - 글자가 지워지기만 하는 곳은 추천 제목에서 그 자리 양옆 글자를 빨간색으로 표시한다 (예: `Web HMI` → `WebHMI`의 `bH`).
- 실행: 월~금 07:30 KST (한국 공휴일·회사 휴무일 제외)
- 주간 리포트: 그 주 첫 근무일 07:30 실행에서 분석 직후 GitHub Issue 발행 + 지정 수신자에게 메일 발송 (엑셀 첨부)

## 6. 규칙 수정 방법 (`config.json`)

| 수정하고 싶은 것 | 항목 | 예시 |
|---|---|---|
| 축약어 추가 | `feature_alias` | `{"Cloud and Mobile Communication": "CMC"}` |
| 카테고리 대응 표기 추가 (옵션 이름이 Feature와 다를 때만) | `category_alias` (Category 값 → 정식 Feature 이름) | `{"Real-Time Monitor": "Real-time monitor"}` |
| Category 필드 | `category_field` | `"customfield_14100"` |
| SRS 예외 대분류 추가 | `srs_exempt_features` | `["Performance And Stability"]` |
| SRS 예외 중분류 추가 | `srs_exempt_epics` | `["Sanity Check"]` |
| 회사 휴무일 추가 | `extra_holidays` | `{"2026-12-31": "창립기념일"}` |
| 명칭 불일치 유사도 기준 | `similarity_threshold` | `0.75` |
| SRS 프로젝트 | `srs_project` | `"AGSRS"` |
| 제목 접두 | `title_prefix` | `"[AC GEN2]"` |
| 검토 대상 조건 | `jql` / `wip_jql` / `integ_jql` / `all_jql` | 검토 대상 / 작성 중 / 통합 / 전체 |

---

## 부록: 자동화 참고 (관리자용)
- 워크플로: `.github/workflows/g2t-tc-review.yml` (휴일 판단 `scripts/schedule.py`), 분석 `scripts/g2t_review.py`, 메일 `scripts/send_mail.py` (Secrets `SMTP_USER`/`SMTP_PASSWORD`/`MAIL_TO`, 기본 `smtp.office365.com:587`)
- 로컬 실행: `JIRA_EMAIL=... JIRA_API_TOKEN=... python scripts/g2t_review.py [--weekly-report weekly.md]`
- Copilot 채팅(Atlassian MCP)로 실행: MCP로 TC(`summary,issuelinks,status,assignee,updated`), `wip_jql`·`integ_jql` 결과, SRS 프로젝트 전체(`summary,issuetype,parent,status`)를 조회해 `{"tcs","jql_linked_keys","srs","wip","integ"}` 형태 `raw.json`을 만든 뒤 `--from-cache DIR`로 실행 (`jql_linked_keys` = `<jql> AND issueLinkType IS NOT EMPTY` 결과 키)
- 산출물: `latest/YYYYMMDD_G2T_Embedded_TC_검토결과.xlsx`, `latest/YYYYMMDD_G2T_검토결과.csv`, `history/YYYY-MM-DD.json`, `history/trend.csv`
