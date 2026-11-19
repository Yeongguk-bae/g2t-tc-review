#!/usr/bin/env python3
"""G2T Embedded TC 검토: SRS(AGSRS) 연결 여부와 제목 [대분류][중분류] 규칙을 검사한다.

사용법
  python scripts/g2t_review.py                 # Jira 조회 → latest/, history/ 갱신
  python scripts/g2t_review.py --weekly-report weekly.md   # 주간 리포트 본문도 생성
  python scripts/g2t_review.py --from-cache DIR            # 저장된 원본(DIR/raw.json)으로 재분석

환경변수: JIRA_EMAIL, JIRA_API_TOKEN, (선택) JIRA_BASE_URL
"""
import argparse, base64, csv, datetime as dt, difflib, glob, json, os, re, sys, urllib.error, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
KST = dt.timezone(dt.timedelta(hours=9))

CATS = {  # code: (label, sheet, is_problem)
    "1": ("1. SRS 미연결", "1_SRS미연결", True),
    "A": ("2-A 다른 Feature/Epic으로 매핑", "2A_분류오류", True),
    "B": ("2-B 명칭 불일치(약어/축약/오타)", "2B_명칭불일치", True),
    "C": ("2-C 괄호 형식 오류", "2C_형식오류", True),
    "D": ("2-D [AC Gen2][xxxx] 형식(분류 1개)", "2D_분류1개", True),
    "F": ("2-F 연결 SRS의 Epic/Feature 없음", "2F_SRS계층없음", True),
    "M": ("3. SRS 다중 연결(1:1 위반)", "3_SRS다중연결", True),
    "OK": ("정상", None, False),
}


# ---------------------------------------------------------------- Jira 조회
class Jira:
    def __init__(self, base, email, token):
        self.base = base.rstrip("/")
        self.auth = "Basic " + base64.b64encode(f"{email}:{token}".encode()).decode()

    def _req(self, path, body=None):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode() if body else None,
                                     method="POST" if body else "GET",
                                     headers={"Authorization": self.auth, "Content-Type": "application/json",
                                              "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                login = r.headers.get("X-Seraph-LoginReason")
                if login and "OK" not in login:
                    sys.exit(f"Jira 인증 실패 (X-Seraph-LoginReason={login}): JIRA_EMAIL/JIRA_API_TOKEN 확인")
                return json.load(r)
        except urllib.error.HTTPError as e:
            sys.exit(f"Jira API 오류 {e.code} ({self.base}{path}): {e.read()[:500].decode(errors='replace')}")
        except urllib.error.URLError as e:
            sys.exit(f"Jira 접속 실패 ({self.base}): {e.reason} — 사내망/IP 제한이면 JIRA_BASE_URL을 *.atlassian.net 주소로 지정")

    def search(self, jql, fields):
        out, token = [], None
        while True:
            body = {"jql": jql, "fields": fields, "maxResults": 100}
            if token:
                body["nextPageToken"] = token
            d = self._req("/rest/api/3/search/jql", body)
            out += d.get("issues", [])
            token = d.get("nextPageToken")
            if d.get("isLast", not token) or not token:
                return out


def fetch(cache_dir):
    base = os.environ.get("JIRA_BASE_URL") or CONFIG["jira_base_url"]
    email, token = (os.environ.get("JIRA_EMAIL") or "").strip(), (os.environ.get("JIRA_API_TOKEN") or "").strip()
    if not (email and token):
        sys.exit("JIRA_EMAIL / JIRA_API_TOKEN 환경변수가 필요합니다.")
    print(f"자격증명: email=***@{email.partition('@')[2] or '(@없음)'}, token 길이={len(token)}, "
          f"형식={'ATATT(일반 API 토큰)' if token.startswith('ATATT') else '알 수 없음'}")
    j = Jira(base, email, token)
    me = j._req("/rest/api/3/myself")
    if not me.get("accountId"):
        sys.exit("Jira 인증 실패: /myself 응답에 계정 정보가 없습니다 (익명 접근). JIRA_EMAIL/JIRA_API_TOKEN 확인")
    print(f"Jira 인증 OK ({base}, accountType={me.get('accountType')})")
    tcs = j.search(CONFIG["jql"] + " ORDER BY key ASC", ["summary", "issuelinks"])
    linked = [i["key"] for i in j.search(CONFIG["jql"] + " AND issueLinkType IS NOT EMPTY", ["summary"])]
    srs = j.search(f"project = {CONFIG['srs_project']} ORDER BY key ASC", ["summary", "issuetype", "parent", "status"])
    print(f"조회: TC {len(tcs)}건, AGSRS {len(srs)}건")
    if not tcs or not srs:
        sys.exit("조회 결과가 0건입니다. 계정 권한(G2T/AGSRS 프로젝트 조회) 또는 JQL을 확인하세요. 결과는 저장하지 않습니다.")
    raw = {"tcs": tcs, "jql_linked_keys": linked, "srs": srs}
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "raw.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    return raw


# ---------------------------------------------------------------- 분석
TITLE2 = re.compile(r"^\s*\[AC GEN2\]\s*\[([^\]]*)\]\s*\[([^\]]*)\]\s*(.*)$", re.I)
TITLE1 = re.compile(r"^\s*\[AC GEN2\]\s*\[([^\]]*)\]\s*(?!\[)(.*)$", re.I)
# 괄호가 깨진 제목에서도 태그를 최대한 추출 (예: "[AC Gen2]Feature][Epic] Summary")
LOOSE2 = re.compile(r"^\s*\[?\s*AC\s*GEN\s*2\s*\]?\s*\[?([^\[\]]+)\]\s*\[?([^\[\]]+)\]\s*(.*)$", re.I)
LOOSE1 = re.compile(r"^\s*\[?\s*AC\s*GEN\s*2\s*\]?\s*\[?([^\[\]]+)\]\s*(.*)$", re.I)
SEVERITY = ["1", "M", "A", "F", "C", "D", "B"]  # 대표 분류 우선순위
WEIGHT = {"A": 5, "F": 4, "B": 2}  # SRS가 여러 개일 때 가장 잘 맞는 SRS 선택용
STOP = {"and", "the", "of", "from", "for", "with", "to"}


def strip_tags(s):  # "[SysRS][SID0101] Real-time device monitoring" -> "Real-time device monitoring"
    return re.sub(r"^\s*(\[[^\]]*\]\s*)*", "", s or "").strip()


def norm(s):  # 대소문자/공백/쉼표 등만 무시하고 & / 는 의미 있는 차이로 본다
    return re.sub(r"[^0-9a-z가-힣&/]", "", (s or "").lower())


def tag_eq(tag, expected, exact=False):
    """제목 태그 일치 여부: 대소문자는 무시, 띄어쓰기·문자는 그대로 비교 (약칭은 대소문자까지 정확히)."""
    if exact:
        return tag.strip() == expected
    sq = lambda x: re.sub(r"\s+", " ", x or "").strip().casefold()
    return sq(tag) == sq(expected)


def tokens(s):
    return {t for t in re.split(r"[^0-9a-z가-힣]+", (s or "").lower()) if t and t not in STOP}


def acronym(s):
    return "".join(w[0] for w in re.split(r"[^0-9A-Za-z가-힣]+", s or "") if w and w.lower() not in STOP).lower()


def same_entity(tag, expected):
    """제목 태그가 (표기만 다를 뿐) 기대 Feature/Epic을 가리키는지."""
    if not expected:
        return False
    a, b = tokens(tag), tokens(expected)
    alnum = lambda x: re.sub(r"[^0-9a-z]", "", x.lower())
    if (alnum(tag) == acronym(expected) or alnum(expected) == acronym(tag)) and min(len(tag), len(expected)) >= 2:
        return True
    if a and b and (a <= b or b <= a):
        return True
    return difflib.SequenceMatcher(None, norm(tag), norm(expected)).ratio() >= CONFIG["similarity_threshold"]


def analyze(raw):
    srs = {}
    for i in raw["srs"]:
        f = i["fields"]
        srs[i["key"]] = {"s": strip_tags(f["summary"]), "p": (f.get("parent") or {}).get("key"),
                         "st": f["status"]["name"]}
    prefix = CONFIG["srs_project"] + "-"
    linked_by_jql = set(raw.get("jql_linked_keys", []))
    items, notes = [], []
    for tc in raw["tcs"]:
        k, title = tc["key"], tc["fields"]["summary"].strip()
        links = tc["fields"].get("issuelinks") or []
        srs_links, other = [], []
        for l in links:
            o = l.get("outwardIssue") or l.get("inwardIssue") or {}
            (srs_links if o.get("key", "").startswith(prefix) else other).append((l["type"]["name"], o.get("key")))
        for t, key in srs_links:
            if t != "Test":
                notes.append((k, f"{key} 연결 링크 유형이 '{t}' (Test 아님)"))
        for t, key in other:
            if t == "Test":
                notes.append((k, f"{CONFIG['srs_project']} 외 {key}에도 Test 링크 존재"))
        base = {"k": k, "title": title}
        if not srs_links:
            if other:
                sub, note = "Defect 등 다른 링크만 존재", ", ".join(x for _, x in other)
            elif k in linked_by_jql:
                sub, note = "권한 밖 링크만 존재", "JQL상 링크는 있으나 조회 불가 – 웹에서 확인 필요"
            else:
                sub, note = "링크 없음", ""
            items.append({**base, "cat": "1", "cats": ["1"], "sub": sub, "note": note})
            continue
        best = None
        for _, key in srs_links:
            r = evaluate(title, key, srs)
            if best is None or score(r) < score(best):
                best = r
        srs_keys = list(dict.fromkeys(key for _, key in srs_links))
        if len(srs_keys) > 1:  # TC : SRS = N : 1 이어야 함
            best["cats"] = sorted(set(best["cats"]) - {"OK"} | {"M"}, key=SEVERITY.index)
            best["cat"] = best["cats"][0]
            best["srs_all"] = ", ".join(srs_keys)
        items.append({**base, **best})
    items.sort(key=lambda i: int(i["k"].split("-")[1]))
    return items, notes


def score(r):
    return sum(WEIGHT.get(c, 0) for c in r["cats"])


def evaluate(title, key, srs):
    s = srs.get(key) or {}
    ep = srs.get(s.get("p")) if s.get("p") else None
    fe = srs.get(ep["p"]) if ep and ep.get("p") else None
    r = {"srs": key, "srs_st": s.get("st", "?"), "ep": s.get("p"), "E": ep["s"] if ep else "",
         "fe": ep["p"] if ep else None, "F": fe["s"] if fe else "", "t1": "", "t2": "", "bad": ""}
    alias = {norm(k): v for k, v in CONFIG.get("feature_alias", {}).items()}
    full_f = r["F"]
    r["F"] = alias.get(norm(full_f), full_f)  # 약칭 규칙: 제목에는 약칭을 써야 함
    is_alias = r["F"] != full_f

    cats, t1, t2, body = [], None, None, title
    if m := TITLE2.match(title):
        t1, t2, body = m.groups()
    elif m := TITLE1.match(title):
        cats.append("D")
        t1, body = m.groups()
    else:
        cats.append("C")
        if m := LOOSE2.match(title):
            t1, t2, body = m.groups()
        elif m := LOOSE1.match(title):
            t1, body = m.groups()
    t1, t2 = (t1 or "").strip(), (t2 or "").strip()
    r.update(t1=t1, t2=t2, ok1=tag_eq(t1, r["F"], is_alias), ok2=tag_eq(t2, r["E"]))
    if ep and fe:  # 규칙대로 고친 제목
        r["rec"] = f"[AC Gen2][{r['F']}][{r['E']}] {re.sub(r'\s+', ' ', body or '').strip()}"

    if t1:
        if not (ep and fe):
            cats.append("F")
        elif t2:
            ok1, ok2 = tag_eq(t1, r["F"], is_alias), tag_eq(t2, r["E"])
            if not (ok1 and ok2):
                r["bad"] = "/".join(n for n, ok in (("대분류", ok1), ("중분류", ok2)) if not ok)
                wrong = ((not ok1 and not (same_entity(t1, r["F"]) or same_entity(t1, full_f))) or
                         (not ok2 and not same_entity(t2, r["E"])))
                cats.append("A" if wrong else "B")
        else:  # 분류 태그가 1개뿐이면 Feature 또는 Epic 중 하나와 맞는지 확인
            if not (tag_eq(t1, r["F"], is_alias) or tag_eq(t1, r["E"])):
                r["bad"] = "대분류"
                cats.append("B" if any(same_entity(t1, x) for x in (r["F"], full_f, r["E"])) else "A")
    r["cats"] = sorted(cats, key=SEVERITY.index) or ["OK"]
    r["cat"] = r["cats"][0]
    return r


# ---------------------------------------------------------------- 출력
def browse(k):
    return f"{CONFIG['browse_base_url'].rstrip('/')}/browse/{k}"


def short(c):  # "2-A 다른 ..." -> "2-A"
    return CATS[c][0].split()[0].rstrip(".")


def labels(cats):
    return ", ".join(short(c) for c in cats)


def cats_of(v):  # 이전 스냅샷(단일 cat) 호환
    return v.get("cats") or [v["cat"]]


PROBLEM = {c for c, v in CATS.items() if v[2]}


def jql_link(keys):
    return f"{CONFIG['browse_base_url'].rstrip('/')}/issues/?jql=" + urllib.parse.quote(
        f"key in ({','.join(keys)}) ORDER BY key ASC")


def write_csv(items, path):
    H = ["구분", "G2T", "제목", "연결 AGSRS", "제목 대분류", "기대 대분류(Feature)", "제목 중분류", "기대 중분류(Epic)", "불일치/비고"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(H)
        for i in items:
            w.writerow([" / ".join(CATS[c][0] for c in i["cats"]), i["k"], i["title"], i.get("srs_all") or i.get("srs", ""), i.get("t1", ""), i.get("F", ""),
                        i.get("t2", ""), i.get("E", ""), i.get("bad") or i.get("sub", "")])


XLSX_NAME, CSV_NAME = "G2T_Embedded_TC_검토결과.xlsx", "G2T_검토결과.csv"


def write_xlsx(items, notes, path, run_at, diff=""):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    HF, HFILL = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="305496")
    LF = Font(color="0563C1", underline="single")
    RED, YEL = PatternFill("solid", fgColor="F8CBAD"), PatternFill("solid", fgColor="FFF2CC")
    thin = Side(style="thin", color="BFBFBF")
    BD = Border(left=thin, right=thin, top=thin, bottom=thin)
    WRAP = Alignment(vertical="center", wrap_text=True)

    def link(c, k):
        if k:
            c.value, c.hyperlink, c.font = k, browse(k), LF

    def sheet(title, headers, widths):
        ws = wb.create_sheet(title)
        ws.append(headers)
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
            c = ws.cell(1, j)
            c.font, c.fill = HF, HFILL
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.freeze_panes = "A2"
        return ws

    def finish(ws):
        ws.auto_filter.ref = ws.dimensions
        for row in ws.iter_rows():
            for c in row:
                c.border = BD
                if c.row > 1:
                    c.alignment = WRAP

    by = {c: [i for i in items if c in i["cats"]] for c in CATS}
    n_problem = sum(1 for i in items if PROBLEM & set(i["cats"]))
    S = wb.active
    S.title = "요약"
    S["A1"] = f"G2T Embedded TC 검토 결과 ({len(items)}건, {run_at:%Y-%m-%d %H:%M} KST)"
    S["A1"].font = Font(bold=True, size=14)
    S["A2"].value = "원본 JQL 목록 열기"
    S["A2"].hyperlink = f"{CONFIG['browse_base_url'].rstrip('/')}/issues/?jql=" + urllib.parse.quote(CONFIG["jql"])
    S["A2"].font = LF
    S["A4"] = f"전일 대비: {diff}"
    S["A3"] = ("기준: 대분류 = 연결 AGSRS의 상위 Feature 제목, 중분류 = 상위 Epic 제목 ([SysRS][SIDxxxx] 접두어 제외). "
               "한 TC에 오류가 여러 개면 해당 분류마다 중복 집계")
    S.append([])
    S.append(["구분", "건수", "상세 시트", "Jira에서 일괄 보기"])
    for j in range(1, 5):
        c = S.cell(6, j)
        c.font, c.fill, c.border = HF, HFILL, BD
    for code, (label, sh, _) in CATS.items():
        keys = [i["k"] for i in by[code]]
        S.append([label, len(keys), sh or "전체", "열기" if keys else ""])
        r = S.max_row
        S.cell(r, 3).hyperlink, S.cell(r, 3).font = f"#'{sh or '전체'}'!A1", LF
        if keys and len(keys) <= 150:
            S.cell(r, 4).hyperlink, S.cell(r, 4).font = jql_link(keys), LF
        for j in range(1, 5):
            S.cell(r, j).border = BD
    S.append(["문제 TC 수 (중복 제외)", n_problem, "전체", ""])
    for j in range(1, 5):
        S.cell(S.max_row, j).border, S.cell(S.max_row, j).font = BD, Font(bold=True)
    S.cell(S.max_row, 3).hyperlink, S.cell(S.max_row, 3).font = "#'전체'!A1", LF
    for col, w in zip("ABCD", [40, 8, 20, 18]):
        S.column_dimensions[col].width = w
    if notes:
        S.append([])
        S.append(["참고"])
        S.cell(S.max_row, 1).font = Font(bold=True)
        for k, t in notes:
            S.append([f"{k}: {t}"])
            S.cell(S.max_row, 1).hyperlink, S.cell(S.max_row, 1).font = browse(k), LF

    ws = sheet(CATS["1"][1], ["No", "G2T", "제목", "구분", "비고"], [6, 12, 80, 24, 40])
    for n, i in enumerate(by["1"], 1):
        ws.append([n, None, i["title"], i["sub"], i["note"]])
        link(ws.cell(ws.max_row, 2), i["k"])
    finish(ws)

    for code in ["A", "B", "C", "D", "F"]:
        ws = sheet(CATS[code][1], ["No.", "G2T No.", "현재 제목", "추천 제목", "현재 제목 대분류", "현재 제목 중분류",
                                   "연결 AGSRS"], [6, 12, 70, 70, 30, 38, 12])
        for n, i in enumerate(by[code], 1):
            ws.append([n, None, i["title"], i.get("rec", ""), i["t1"], i["t2"], None])
            r = ws.max_row
            link(ws.cell(r, 2), i["k"])
            link(ws.cell(r, 7), i["srs"])
            if i.get("rec"):
                for col, cur, exp, ok in ((5, i["t1"], i["F"], i["ok1"]), (6, i["t2"], i["E"], i["ok2"])):
                    if not ok:  # 틀린 분류만 색상 표시
                        ws.cell(r, col).fill = RED
        finish(ws)

    ws = sheet(CATS["M"][1], ["No", "G2T", "제목", "연결된 AGSRS (전체)", "제목 검사에 사용한 AGSRS", "다른 오류"],
               [6, 12, 80, 30, 16, 14])
    for n, i in enumerate(by["M"], 1):
        ws.append([n, None, i["title"], i["srs_all"], None, labels([c for c in i["cats"] if c != "M"])])
        link(ws.cell(ws.max_row, 2), i["k"])
        link(ws.cell(ws.max_row, 5), i["srs"])
    finish(ws)

    ws = sheet("전체", ["No", "G2T", "제목", "연결 AGSRS", "판정", "기대 대분류 (Feature)", "기대 중분류 (Epic)"],
               [6, 12, 80, 12, 30, 30, 38])
    for n, i in enumerate(items, 1):
        ws.append([n, None, i["title"], None, " / ".join(CATS[c][0] for c in i["cats"]), i.get("F", ""), i.get("E", "")])
        r = ws.max_row
        link(ws.cell(r, 2), i["k"])
        link(ws.cell(r, 4), i.get("srs"))
        if {"1", "A", "F"} & set(i["cats"]):
            ws.cell(r, 5).fill = RED
        elif {"B", "C", "D"} & set(i["cats"]):
            ws.cell(r, 5).fill = YEL
    finish(ws)

    ws = sheet("축약어", ["No.", "구분", "정식 명칭", "축약어 (제목에 사용)", "해당 TC 수"], [6, 12, 50, 22, 12])
    for n, (full, short) in enumerate(CONFIG.get("feature_alias", {}).items(), 1):
        ws.append([n, "대분류", full, short, sum(1 for i in items if i.get("F") == short)])
    finish(ws)
    ws.append([])
    ws.append(["※ 제목에는 축약어만 사용 (정식 명칭·다른 표기는 2-B). 축약어는 대소문자까지 정확히 일치해야 함. "
               "축약어 추가/변경은 config.json의 feature_alias에서 관리"])
    wb.save(path)


def snapshot(items, run_at):
    return {"date": run_at.strftime("%Y-%m-%d"), "generated_at": run_at.isoformat(),
            "counts": {c: sum(1 for i in items if c in i["cats"]) for c in CATS}
                      | {"problem_tcs": sum(1 for i in items if PROBLEM & set(i["cats"])), "total": len(items)},
            "items": {i["k"]: {"cat": i["cat"], "cats": i["cats"], "title": i["title"]} for i in items}}


def update_trend(path, snap):
    rows = []
    if path.exists():
        rows = [r for r in csv.DictReader(open(path, encoding="utf-8-sig")) if r["date"] != snap["date"]]
    fields = [*CATS, "problem_tcs", "total"]
    rows.append({"date": snap["date"], **{c: snap["counts"][c] for c in fields}})
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["date", *fields], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def previous_snapshot(hist_dir, today, min_days):
    cands = []
    for p in sorted(hist_dir.glob("*.json")):
        d = dt.date.fromisoformat(p.stem)
        if (today - d).days >= min_days:
            cands.append(p)
    if not cands:  # 기준 이전 스냅샷이 없으면 가장 오래된 것과 비교
        cands = [p for p in sorted(hist_dir.glob("*.json")) if p.stem != today.isoformat()][:1]
    return json.loads(cands[-1].read_text(encoding="utf-8")) if cands else None


def weekly_report(snap, prev, repo, sha, xlsx_name):
    cur = snap["items"]
    lines = [f"## G2T Embedded TC 주간 검토 ({snap['date']})", ""]
    if prev:
        lines.append(f"비교 기준: {prev['date']} 스냅샷")
    lines += ["", "| 구분 | 건수 | 증감 |", "|---|---:|---:|"]

    def row(label, key, bold=False):
        n, b = snap["counts"][key], "**" if bold else ""
        d = n - prev["counts"].get(key, 0) if prev and key in prev["counts"] else None
        return f"| {b}{label}{b} | {b}{n}{b} | {'-' if d is None else ('+' if d > 0 else '') + str(d)} |"

    lines += [row(label, c) for c, (label, _, _) in CATS.items()]
    lines += [row("문제 TC (중복 제외)", "problem_tcs", True), row("전체", "total")]
    lines.append("")
    lines.append("> 한 TC에 오류가 여러 개면 해당 분류마다 중복 집계됩니다.")

    def lst(title, rows):
        out = ["", f"### {title} ({len(rows)}건)"]
        if not rows:
            return out + ["- 없음"]
        out += [f"- [{k}]({browse(k)}) {t}" for k, t in rows[:60]]
        if len(rows) > 60:
            out.append(f"- … 외 {len(rows) - 60}건 (엑셀 참고)")
        return out

    if prev:
        old = prev["items"]
        new, fixed = [], []
        for k, v in cur.items():
            gained = [c for c in cats_of(v) if c in PROBLEM and (k not in old or c not in cats_of(old[k]))]
            if gained:
                new.append((k, f"`{labels(gained)}` {v['title']}"))
        for k, o in old.items():
            now = cats_of(cur[k]) if k in cur else []
            gone = [c for c in cats_of(o) if c in PROBLEM and c not in now]
            if gone:
                rest = [c for c in now if c in PROBLEM]
                state = "대상 제외" if k not in cur else (f"남은 오류 {labels(rest)}" if rest else "해결")
                fixed.append((k, f"`{labels(gone)}` → {state} · {cur[k]['title'] if k in cur else o['title']}"))
        added = [(k, v["title"]) for k, v in cur.items() if k not in old]
        lines += lst("신규 오류", new) + lst("해결된 오류", fixed) + lst("이번 주 대상에 새로 추가된 TC", added)
    url = f"https://github.com/{repo}/blob/{sha}/latest/{urllib.parse.quote(xlsx_name)}"
    lines += ["", f"📊 [엑셀 다운로드]({url}) · [추이(trend.csv)](https://github.com/{repo}/blob/{sha}/history/trend.csv)"]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-cache", type=Path, help="raw.json이 있는 폴더로 재분석 (Jira 조회 생략)")
    ap.add_argument("--weekly-report", type=Path, help="주간 리포트 Markdown 출력 경로")
    a = ap.parse_args()
    run_at = dt.datetime.now(KST)
    latest, hist = ROOT / "latest", ROOT / "history"
    latest.mkdir(exist_ok=True)
    hist.mkdir(exist_ok=True)
    raw = (json.loads((a.from_cache / "raw.json").read_text(encoding="utf-8")) if a.from_cache
           else fetch(ROOT / ".cache"))
    items, notes = analyze(raw)
    snap = snapshot(items, run_at)
    before = [p for p in sorted(hist.glob("*.json")) if p.stem < snap["date"]]
    last = json.loads(before[-1].read_text(encoding="utf-8")) if before else None
    if last is None:
        diff = "최초 실행"
    else:
        n = sum(1 for k in set(snap["items"]) | set(last["items"])
                if snap["items"].get(k) != last["items"].get(k))
        diff = f"{last['date']} 대비 변경 없음" if n == 0 else f"{last['date']} 대비 변경 {n}건"
    for p in latest.iterdir():  # 이전 날짜 파일 제거 → 오늘 날짜 prefix로 갱신
        if p.suffix in (".xlsx", ".csv"):
            p.unlink()
    prefix = run_at.strftime("%Y%m%d_")
    write_xlsx(items, notes, latest / f"{prefix}{XLSX_NAME}", run_at, diff)
    write_csv(items, latest / f"{prefix}{CSV_NAME}")
    (hist / f"{snap['date']}.json").write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    update_trend(hist / "trend.csv", snap)
    print(json.dumps(snap["counts"], ensure_ascii=False))
    print(diff)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"diff={diff}\n")
    if a.weekly_report:
        prev = previous_snapshot(hist, run_at.date(), 7)
        a.weekly_report.write_text(weekly_report(snap, prev, os.environ.get("GITHUB_REPOSITORY") or CONFIG["repo"],
                                                 os.environ.get("REPORT_SHA") or "main",
                                                 f"{prefix}{XLSX_NAME}"), encoding="utf-8")


if __name__ == "__main__":
    main()
