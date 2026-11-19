# G2T Embedded TC 검토 (자동화)

대상 JQL: `project = G2T AND cf[13867] = Embedded AND labels = Embedded AND status = "TC_READY FOR EXECUTION"`

## 최신 결과
- 📊 [latest/G2T_Embedded_TC_검토결과.xlsx](latest/G2T_Embedded_TC_검토결과.xlsx): 하이퍼링크 포함 엑셀
- 📄 [latest/G2T_검토결과.csv](latest/G2T_검토결과.csv)
- 📈 [history/trend.csv](history/trend.csv): 날짜별 분류 건수 추이 (`history/YYYY-MM-DD.json`은 일별 스냅샷)
- 📬 주간 리포트: [`g2t-weekly` Issue](../../issues?q=label%3Ag2t-weekly)

## 자동 실행
[`.github/workflows/g2t-tc-review.yml`](.github/workflows/g2t-tc-review.yml)
- 평일 09:00 KST: Jira 조회 → 분석 → `latest/`, `history/` 커밋
- 월요일 09:00 KST: 위 작업 + 지난주 대비 변경 사항을 Issue로 발행(담당자 지정 → GitHub 알림 메일). 지난주 Issue는 자동으로 닫힘
- 수동 실행: Actions → *G2T TC Review* → Run workflow (`weekly` 체크 시 리포트 발행)

### 최초 설정
1. https://id.atlassian.com/manage-profile/security/api-tokens 에서 API 토큰 발급
2. 저장소 Settings → Secrets and variables → Actions
   - Secrets: `JIRA_EMAIL`(Jira 로그인 이메일), `JIRA_API_TOKEN`
   - (선택) Variables: `JIRA_BASE_URL` — 기본값 `https://my.desk.qcells.com` 으로 접속이 안 되면 `https://<사이트>.atlassian.net` 지정
3. GitHub Settings → Notifications 에서 Issues 메일 알림이 켜져 있는지 확인

## 검토 규칙
[.github/skills/g2t-tc-review/SKILL.md](.github/skills/g2t-tc-review/SKILL.md) 참고. 설정값은 [config.json](config.json).

## 로컬 실행
```bash
pip install -r requirements.txt
JIRA_EMAIL=... JIRA_API_TOKEN=... python scripts/g2t_review.py --weekly-report weekly.md
```
