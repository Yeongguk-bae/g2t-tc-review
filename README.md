# G2T Embedded TC 검토 (자동화)

대상 JQL: `project = G2T AND cf[13867] = Embedded AND issuetype = "Xray Test" AND (labels IS EMPTY OR labels NOT IN ("N/A", "SRS-Pending")) AND summary !~ "\"INTERGRATION TEST\"" AND summary !~ "\"INTEGRATION TEST\"" AND status = "TC_READY FOR EXECUTION"` (작성 중 TC는 같은 조건에서 status != "TC_READY FOR EXECUTION" 또는 레이블 `SRS-Pending` — 개발 티켓 기반 `[AC GEN2][EWP-nnn][NEW]` 임시 TC). Embedded 여부는 System 필드로만 판단하고(레이블 `Embedded` 누락 허용), 레이블 `N/A` TC는 제외. `[INTERGRATION TEST]` 통합테스트는 검토하지 않고 `검토 제외 TestCase` 시트에 목록만 표시(SRS 연결 예외 TC와 함께 구분 열로 구분)(`integ_jql`, 전체 TestCase 수에 포함)

## 최신 결과
- 📂 [latest/](latest/): `YYYYMMDD_G2T_Embedded_TC_검토결과.xlsx`(하이퍼링크 포함 엑셀), `YYYYMMDD_G2T_검토결과.csv`
  - 매일 실행 날짜로 파일명이 갱신됨. 전날과 결과가 같으면 날짜만 바뀌고 요약 시트/커밋 메시지에 `변경 없음` 표시
- 📈 [history/trend.csv](history/trend.csv): 날짜별 분류 건수 추이 (`history/YYYY-MM-DD.json`은 일별 스냅샷)
- 📬 주간 리포트: [`g2t-weekly` Issue](../../issues?q=label%3Ag2t-weekly)

## 자동 실행
[`.github/workflows/g2t-tc-review.yml`](.github/workflows/g2t-tc-review.yml)
- 월~금 07:30 KST: Jira 조회 → 분석 → `latest/`, `history/` 커밋. **한국 공휴일(대체공휴일 포함)은 건너뜀** ([`scripts/schedule.py`](scripts/schedule.py), `holidays` 패키지)
  - 주 트리거: Copilot Automation이 매일 07:30 KST에 `[G2T 자동실행]` Issue를 열면 워크플로가 실행되고 Issue를 닫음 (Actions cron은 수 시간 지연·누락이 잦아 백업으로만 유지)
  - 같은 날 자동 실행이 이미 성공했으면 이후 자동 트리거는 건너뜀
  - 회사 지정 휴무일 등은 `config.json`의 `extra_holidays`에 `{"YYYY-MM-DD": "사유"}`로 추가
- 주간 리포트: **그 주에 아직 발행되지 않았으면** 그 주 첫 자동 실행(보통 월요일, 누락·휴일이면 다음 근무일)에서 분석 직후 지난주 대비 변경 사항을 Issue로 발행(담당자 지정 → GitHub 알림 메일). 지난주 Issue는 자동으로 닫힘 + `MAIL_TO` 수신자에게 엑셀 첨부 메일 발송 ([`scripts/send_mail.py`](scripts/send_mail.py))
- 수동 실행: Actions → *G2T TC Review* → Run workflow (`weekly` 체크 시 리포트 발행)

### 최초 설정
1. https://id.atlassian.com/manage-profile/security/api-tokens 에서 API 토큰 발급
2. 저장소 Settings → Secrets and variables → Actions
   - Secrets: `JIRA_EMAIL`(Jira 로그인 이메일), `JIRA_API_TOKEN`
   - (선택) Variables: `JIRA_BASE_URL` — 기본값은 config.json의 `https://growingenergylabs.atlassian.net` (변경이 필요할 때만 지정)
3. GitHub Settings → Notifications 에서 Issues 메일 알림이 켜져 있는지 확인
4. (주간 리포트 메일) Secrets: `SMTP_USER`(발신 Outlook 주소), `SMTP_PASSWORD`, `MAIL_TO`(수신자, 쉼표 구분)
   - 기본 서버 `smtp.office365.com:587`. 다른 서버는 Variables `SMTP_HOST`/`SMTP_PORT`, 발신자 표시는 `MAIL_FROM`
   - 메일 본문 = 주간 리포트(GitHub 링크 제외) + 최신 엑셀 첨부. Secret이 비어 있으면 발송 생략

## 검토 규칙
[.github/skills/g2t-tc-review/SKILL.md](.github/skills/g2t-tc-review/SKILL.md) 참고. 설정값은 [config.json](config.json).

## 로컬 실행
```bash
pip install -r requirements.txt
JIRA_EMAIL=... JIRA_API_TOKEN=... python scripts/g2t_review.py --weekly-report weekly.md
```
