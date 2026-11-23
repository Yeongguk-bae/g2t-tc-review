"""오늘(KST) 루틴 실행 여부와 주간 리포트 발송 여부를 결정해 GITHUB_OUTPUT에 기록.

- 자동 실행(07:30 KST, Actions cron 또는 Copilot Automation이 연 트리거 Issue):
  월~금 중 한국 공휴일(대체공휴일 포함)과 config.json `extra_holidays`는 건너뜀.
  같은 날 자동 실행이 이미 성공했으면 건너뜀 (cron 지연 실행·중복 트리거 대비)
- 주간 리포트: 이번 주(월요일~) 아직 발행되지 않았으면 그 주 첫 자동 실행에서 발행
  (월요일 실행이 누락·휴일이면 다음 근무일이 이어받음)
- 수동 실행: 휴일이어도 실행, 주간 리포트는 입력값을 따름
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path

import holidays

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
KST = dt.timezone(dt.timedelta(hours=9))


def holiday_name(d):
    extra = CONFIG.get("extra_holidays", {})
    return extra.get(d.isoformat()) or holidays.KR(years=d.year).get(d)


def is_workday(d):
    return d.weekday() < 5 and not holiday_name(d)


def decide(today, manual=False, weekly_input=False, auto_ran_today=False, last_weekly=None):
    if manual:
        return True, weekly_input, "수동 실행"
    if not is_workday(today):
        return False, False, f"휴일 건너뜀 ({holiday_name(today) or '주말'})"
    if auto_ran_today:
        return False, False, "오늘 자동 실행 이미 완료 → 건너뜀"
    monday = today - dt.timedelta(days=today.weekday())
    weekly = last_weekly is None or last_weekly < monday
    return True, weekly, "근무일" + (" · 이번 주 주간 리포트 미발행 → 발송" if weekly else "")


def kst_date(iso):
    """GitHub ISO 시각(UTC, 'Z')을 KST 날짜로. 빈 값이면 None."""
    if not iso:
        return None
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(KST).date()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", default="schedule")
    ap.add_argument("--weekly", default="false")
    ap.add_argument("--date", help="테스트용 기준일 YYYY-MM-DD")
    ap.add_argument("--auto-ran-today", default="false", help="오늘 자동 실행이 이미 성공했으면 true")
    ap.add_argument("--last-weekly", default="", help="마지막 주간 리포트 Issue 생성 시각 (ISO, UTC)")
    a = ap.parse_args()
    today = dt.date.fromisoformat(a.date) if a.date else dt.datetime.now(KST).date()
    run, weekly, reason = decide(today, a.event == "workflow_dispatch", a.weekly == "true",
                                 a.auto_ran_today == "true", kst_date(a.last_weekly))
    print(f"{today} run={run} weekly={weekly} ({reason})")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"run={str(run).lower()}\nweekly={str(weekly).lower()}\nreason={reason}\n")


if __name__ == "__main__":
    main()
