# G2T Embedded TC 검토 결과

대상: `project = G2T AND cf[13867] = Embedded AND labels = Embedded AND status = "TC_READY FOR EXECUTION"` (405건, 2026-11-19 기준)

## 다운로드
- 📊 [G2T_Embedded_TC_검토결과.xlsx](G2T_Embedded_TC_검토결과.xlsx): 하이퍼링크가 걸린 엑셀 (시트별 분류)
- 📄 [G2T_검토결과.csv](G2T_검토결과.csv): 같은 내용의 CSV (utf-8-sig)

## 검토 기준
1. **SRS 미연결**: AGSRS 링크가 없는 티켓
2. **제목 분류 검증**: `[AC Gen2][대분류][중분류] Summary`
   - 대분류 = 연결된 AGSRS의 상위 Feature 제목
   - 중분류 = 연결된 AGSRS의 상위 Epic 제목
   - 비교할 때 Feature/Epic 제목 앞의 `[SysRS][SIDxxxx]` 접두어는 제외

## 결과 요약
| 구분 | 건수 |
|---|---|
| 1. SRS 미연결 | 54 |
| 2-A. 다른 Feature/Epic으로 매핑 (분류 오류) | 50 |
| 2-B. 명칭 불일치 (약어/축약/오타) | 57 |
| 2-C. 괄호 형식 오류 | 13 |
| 2-D. `[AC Gen2][xxxx]` 형식 (분류 1개) | 3 |
| 2-E. 대소문자/띄어쓰기만 다름 (참고) | 115 |
| 정상 | 113 |

`scripts/`에는 분석과 엑셀 생성에 사용한 스크립트가 있습니다.
