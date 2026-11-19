"""주간 리포트(weekly.md)를 SMTP로 메일 발송하고 최신 엑셀을 첨부한다.

환경변수
  SMTP_USER, SMTP_PASSWORD  발신 계정 (없으면 발송 생략)
  MAIL_TO                   수신자 (쉼표/줄바꿈 구분, 없으면 발송 생략)
  SMTP_HOST, SMTP_PORT      기본 smtp.office365.com:587 (STARTTLS)
  MAIL_FROM                 기본 SMTP_USER
"""
import argparse, glob, os, re, smtplib, sys
from email.message import EmailMessage
from pathlib import Path

import markdown

CSS = ("body{font-family:'Malgun Gothic',Calibri,sans-serif;font-size:14px;color:#222}"
       "table{border-collapse:collapse;margin:8px 0}th,td{border:1px solid #bbb;padding:4px 10px}"
       "th{background:#1F3864;color:#fff}td:nth-child(n+2){text-align:right}"
       "blockquote{color:#666;margin:8px 0;padding-left:10px;border-left:3px solid #ccc}")


def build(md_text, attach, sender, to, subject):
    # 외부 수신자는 GitHub 저장소에 접근할 수 없으므로 GitHub 링크 줄은 첨부 안내로 대체
    lines = [l for l in md_text.splitlines() if "github.com/" not in l]
    if attach:
        lines += ["", f"📎 첨부: {attach.name}"]
    md_text = "\n".join(lines)
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, sender, ", ".join(to)
    msg.set_content(md_text)
    html = markdown.markdown(md_text, extensions=["tables"])
    msg.add_alternative(f"<html><head><style>{CSS}</style></head><body>{html}</body></html>", subtype="html")
    if attach:
        msg.add_attachment(attach.read_bytes(), maintype="application",
                           subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename=attach.name)
    return msg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("report", type=Path)
    ap.add_argument("--subject", required=True)
    ap.add_argument("--attach-glob", default="latest/*_G2T_Embedded_TC_검토결과.xlsx")
    a = ap.parse_args()

    user, pw = os.environ.get("SMTP_USER", "").strip(), os.environ.get("SMTP_PASSWORD", "")
    to = [x.strip() for x in re.split(r"[,;\n]", os.environ.get("MAIL_TO", "")) if x.strip()]
    if not (user and pw and to):
        print("::notice::SMTP_USER / SMTP_PASSWORD / MAIL_TO 미설정 — 메일 발송 생략")
        return
    files = sorted(glob.glob(a.attach_glob))
    attach = Path(files[-1]) if files else None
    msg = build(a.report.read_text(encoding="utf-8"), attach, os.environ.get("MAIL_FROM") or user, to, a.subject)

    host = os.environ.get("SMTP_HOST") or "smtp.office365.com"
    port = int(os.environ.get("SMTP_PORT") or 587)
    with smtplib.SMTP(host, port, timeout=60) as s:
        s.starttls()
        s.login(user, pw)
        s.send_message(msg)
    print(f"메일 발송 완료: {len(to)}명, 첨부 {attach.name if attach else '없음'}")


if __name__ == "__main__":
    try:
        main()
    except smtplib.SMTPAuthenticationError as e:
        sys.exit(f"::error::SMTP 인증 실패 — 계정/비밀번호 또는 Office 365 'SMTP AUTH' 허용 여부 확인 필요: {e}")
