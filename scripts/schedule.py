"""오늘(KST) 루틴 실행 여부와 주간 리포트 발송 여부를 결정해 GITHUB_OUTPUT에 기록.

- 정기 실행(09:00 KST): 월~금 중 한국 공휴일(대체공휴일 포함)과 config.json `extra_holidays`는 건너뜀
- 주간 리포트(08:00 KST): 그 주의 첫 근무일에만 실행 (월요일이 휴일이면 화요일, 화요일도 휴일이면 수요일 …)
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


WEEKLY_CRON = "0 23 * * 0-4"  # 08:00 KST (월~금) — 워크플로 cron과 같아야 함


def decide(today, manual=False, weekly_input=False, weekly_slot=False):
    if manual:
        return True, weekly_input, "수동 실행"
    if not is_workday(today):
        return False, False, f"휴일 건너뜀 ({holiday_name(today) or '주말'})"
    monday = today - dt.timedelta(days=today.weekday())
    first = next((monday + dt.timedelta(days=i) for i in range(5) if is_workday(monday + dt.timedelta(days=i))), None)
    if weekly_slot:
        if today != first:
            return False, False, "주간 리포트 시간이지만 이번 주 첫 근무일 아님"
        return True, True, "이번 주 첫 근무일 → 주간 리포트 발송"
    return True, False, "근무일"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", default="schedule")
    ap.add_argument("--weekly", default="false")
    ap.add_argument("--cron", default="", help="schedule 이벤트의 cron 식 (github.event.schedule)")
    ap.add_argument("--date", help="테스트용 기준일 YYYY-MM-DD")
    a = ap.parse_args()
    today = dt.date.fromisoformat(a.date) if a.date else dt.datetime.now(KST).date()
    run, weekly, reason = decide(today, a.event == "workflow_dispatch", a.weekly == "true",
                                 a.cron.strip() == WEEKLY_CRON)
    print(f"{today} run={run} weekly={weekly} ({reason})")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"run={str(run).lower()}\nweekly={str(weekly).lower()}\n")


if __name__ == "__main__":
    main()
