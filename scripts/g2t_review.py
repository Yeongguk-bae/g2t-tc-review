#!/usr/bin/env python3
"""G2T Embedded TC 검토: SRS(`srs_project`) 연결 여부와 제목 [대분류][중분류] 규칙을 검사한다.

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
CAT_FIELD = CONFIG.get("category_field", "customfield_14100")  # Embedded Level1 Category
PREFIX = CONFIG.get("title_prefix", "[AC GEN2]")

CATS = {  # 내부 code(이력 호환용): (label, sheet, is_problem) — 화면 표기는 A~F
    "1": ("A. SRS 미연결", "A. SRS 미연결", True),
    "A": ("B. 분류 오류", "B. 분류 오류", True),
    "B": ("C. 명칭 불일치", "C. 명칭 불일치", True),
    "C": ("D. 형식 오류", "D. 형식 오류", True),
    "F": ("E. SRS 자체 오류", "E. SRS 자체 오류", True),
    "M": ("F. SRS 연결 오류", "F. SRS 연결 오류", True),
    "G": ("G. 카테고리 불일치", "G. 카테고리 불일치", True),
    "X": ("SRS 연결 예외", None, False),
    "OK": ("정상 매칭", None, False),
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
    tcs = j.search(CONFIG["jql"] + " ORDER BY key ASC", ["summary", "issuelinks", "status", "assignee", "updated", CAT_FIELD])
    linked = [i["key"] for i in j.search(CONFIG["jql"] + " AND issueLinkType IS NOT EMPTY", ["summary"])]
    srs = j.search(f"project = {CONFIG['srs_project']} ORDER BY key ASC", ["summary", "issuetype", "parent", "status"])
    wip = j.search(CONFIG["wip_jql"] + " ORDER BY key ASC", ["summary", "status", "issuelinks", CAT_FIELD]) \
        if CONFIG.get("wip_jql") else []
    integ = j.search(CONFIG["integ_jql"] + " ORDER BY key ASC", ["summary", "status", "assignee", "updated"]) \
        if CONFIG.get("integ_jql") else []
    print(f"조회: TC {len(tcs)}건, SRS {len(srs)}건, 작성 중 TC {len(wip)}건, 통합 TC {len(integ)}건")
    if not tcs or not srs:
        sys.exit("조회 결과가 0건입니다. 계정 권한(G2T/SRS 프로젝트 조회) 또는 JQL을 확인하세요. 결과는 저장하지 않습니다.")
    raw = {"tcs": tcs, "jql_linked_keys": linked, "srs": srs, "wip": wip, "integ": integ}
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "raw.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    return raw


# ---------------------------------------------------------------- 분석
TITLE2 = re.compile(r"^\s*\[AC GEN2\]\s*\[([^\]]*)\]\s*\[([^\]]*)\]\s*(.*)$", re.I)
TITLE1 = re.compile(r"^\s*\[AC GEN2\]\s*\[([^\]]*)\]\s*(?!\[)(.*)$", re.I)
# 괄호가 깨진 제목에서도 태그를 최대한 추출 (예: "[AC Gen2]Feature][Epic] Summary")
LOOSE2 = re.compile(r"^\s*\[?\s*AC\s*GEN\s*2\s*\]?\s*\[?([^\[\]]+)\]\s*\[?([^\[\]]+)\]\s*(.*)$", re.I)
LOOSE1 = re.compile(r"^\s*\[?\s*AC\s*GEN\s*2\s*\]?\s*\[?([^\[\]]+)\]\s*(.*)$", re.I)
SEVERITY = ["1", "M", "A", "F", "C", "B", "G"]  # 대표 분류 우선순위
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
            m = TITLE2.match(title) or LOOSE2.match(title)
            ex_f = m and any(tag_eq(m.group(1), e) for e in CONFIG.get("srs_exempt_features", []))
            ex_e = m and any(tag_eq(m.group(2), e) for e in CONFIG.get("srs_exempt_epics", []))
            if ex_f or ex_e:
                why = f"SRS 연결 예외 · {'대분류 [' + m.group(1) if ex_f else '중분류 [' + m.group(2)}]"
                items.append({**base, "cat": "X", "cats": ["X"], "why": why, "f": tc["fields"]})
                continue
            if other:
                sub, note = "Defect 등 다른 링크만 존재", ", ".join(x for _, x in other)
            elif k in linked_by_jql:
                sub, note = "권한 밖 링크만 존재", "JQL상 링크는 있으나 조회 불가 – 웹에서 확인 필요"
            else:
                sub, note = "링크 없음", ""
            items.append({**base, "cat": "1", "cats": ["1"], "sub": sub, "note": note})
            check_category(items[-1], tc["fields"])
            check_prefix(items[-1])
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
        check_category(items[-1], tc["fields"])
        check_prefix(items[-1])
    for i in items:
        i["rec"] = i.get("rec") or fix_prefix(i["title"])
    items.sort(key=lambda i: int(i["k"].split("-")[1]))
    return items, notes


TOK = re.compile(r"\s+|[0-9A-Za-z가-힣]+|.")


def diff_marks(src, dst):
    """src → dst에서 바뀌는 부분 표시: ([(text, changed)] for src, [...] for dst). 비슷한 단어는 글자 단위로 비교."""
    a, b, out_a, out_b = TOK.findall(src), TOK.findall(dst), [], []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        sa, sb = "".join(a[i1:i2]), "".join(b[j1:j2])
        if op == "equal":
            out_a.append((sa, False)), out_b.append((sb, False))
        elif op == "replace" and difflib.SequenceMatcher(None, sa.lower(), sb.lower()).ratio() >= 0.6:
            for o, x1, x2, y1, y2 in difflib.SequenceMatcher(None, sa, sb, autojunk=False).get_opcodes():
                out_a.append((sa[x1:x2], o != "equal")), out_b.append((sb[y1:y2], o != "equal"))
        else:
            out_a.append((sa, True)), out_b.append((sb, True))
    return _whole_tags(out_a), _whole_tags(out_b)


def _whole_tags(parts):
    """[태그] 안에서 절반 이상 바뀌면 태그 전체를 바뀐 것으로 표시 (단어가 띄엄띄엄 빨개지지 않게)."""
    text = "".join(t for t, _ in parts)
    marks = [c for t, c in parts for _ in t]
    pos = 0
    for t, c in parts:  # 지워지기만 한 자리("", True)는 양옆 글자를 표시 (예: Web HMI → WebHMI의 "bH")
        if c and not t:
            for k in (pos - 1, pos):
                if 0 <= k < len(text):
                    marks[k] = True
        pos += len(t)
    for m in re.finditer(r"\[([^\[\]]*)\]", text):
        idx = [k for k in range(m.start(1), m.end(1)) if not text[k].isspace()]
        if idx and sum(marks[k] for k in idx) / len(idx) >= 0.5:
            marks[m.start(1):m.end(1)] = [True] * (m.end(1) - m.start(1))
    out = []
    for ch, c in zip(text, marks):
        if out and out[-1][1] == c:
            out[-1][0] += ch
        else:
            out.append([ch, c])
    return [tuple(x) for x in out]


def title_t1(title):
    m = TITLE2.match(title) or TITLE1.match(title) or LOOSE2.match(title) or LOOSE1.match(title)
    return m.group(1).strip() if m else ""


def category_ok(cat, t1):
    """Embedded Level1 Category ↔ 제목 대분류: 대소문자·공백 무시, category_alias/feature_alias 표기는 같은 값으로 본다."""
    sq = lambda x: re.sub(r"\s+", "", x or "").casefold()
    fa = {sq(k): v for k, v in CONFIG.get("feature_alias", {}).items()}
    ca = {sq(k): v for k, v in CONFIG.get("category_alias", {}).items()}
    names = {cat, ca.get(sq(cat), cat)}
    names |= {fa[sq(n)] for n in names if sq(n) in fa}
    return bool(cat) and sq(t1) in {sq(n) for n in names}


def check_category(item, fields):
    cat = (fields.get(CAT_FIELD) or {}).get("value") or ""
    t1 = item.get("t1") or title_t1(item["title"])
    item["catv"], item["t1"] = cat, t1
    if not category_ok(cat, t1):
        item["cats"] = sorted(set(item["cats"]) - {"OK"} | {"G"}, key=SEVERITY.index)
        item["cat"] = item["cats"][0]


def check_prefix(item):
    """제목 접두는 대소문자까지 일치해야 함 (예: [AC Gen2] → D. 형식 오류)."""
    if not item["title"].lstrip().startswith(PREFIX):
        item["cats"] = sorted(set(item["cats"]) - {"OK"} | {"C"}, key=SEVERITY.index)
        item["cat"] = item["cats"][0]
        item["bad"] = "/".join(x for x in ("접두", item.get("bad")) if x)


def fix_prefix(title):
    """SRS 기준 추천이 없을 때: 접두만 규칙대로 고친 제목."""
    t = title.strip()
    m = re.match(r"^\[?\s*AC\s*GEN\s*2\s*\]?\s*", t, re.I)
    return PREFIX + (t[m.end():] if m else t)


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
    elif m := TITLE1.match(title):  # [AC GEN2][xxxx] 분류 1개도 형식 오류
        cats.append("C")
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
        r["rec"] = (f"{PREFIX}[{t1 if r['ok1'] else r['F']}][{t2 if r['ok2'] else r['E']}] "
                    f"{re.sub(r'\s+', ' ', body or '').strip()}")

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


def short(c):  # "B. 분류 오류" -> "B"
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
    H = ["구분", "G2T No.", "제목", "연결 SRS", "제목 대분류", "기대 대분류(Feature)", "제목 중분류", "기대 중분류(Epic)", "불일치/비고"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(H)
        for i in items:
            w.writerow([" / ".join(CATS[c][0] for c in i["cats"]), i["k"], i["title"], i.get("srs_all") or i.get("srs", ""), i.get("t1", ""), i.get("F", ""),
                        i.get("t2", ""), i.get("E", ""), i.get("bad") or i.get("sub", "")])


_ASCII_W = dict(zip(  # Calibri 11 글자 폭 (엑셀 열 너비 단위, 실제 화면으로 보정)
    ' !"#$%&\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_`abcdefghijklmnopqrstuvwxyz{|}~',
    [0.48, 0.69, 0.85, 1.05, 1.07, 1.51, 1.44, 0.47, 0.64, 0.64, 1.05, 1.05, 0.53, 0.65, 0.53, 0.82, 1.07, 1.07,
     1.07, 1.07, 1.07, 1.07, 1.07, 1.07, 1.07, 1.07, 0.56, 0.56, 1.05, 1.05, 1.05, 0.98, 1.89, 1.22, 1.15, 1.13,
     1.3, 1.03, 0.97, 1.33, 1.32, 0.53, 0.67, 1.1, 0.89, 1.8, 1.36, 1.4, 1.09, 1.42, 1.15, 0.97, 1.03, 1.35, 1.2,
     1.88, 1.1, 1.03, 0.99, 0.65, 0.82, 0.65, 1.05, 1.05, 0.61, 1.01, 1.11, 0.89, 1.11, 1.05, 0.64, 0.99, 1.11,
     0.48, 0.51, 0.96, 0.48, 1.69, 1.11, 1.11, 1.11, 1.11, 0.74, 0.83, 0.71, 1.11, 0.95, 1.51, 0.91, 0.96, 0.83,
     0.66, 0.97, 0.66, 1.05]))


def text_width(v):  # 엑셀 열 너비 단위 근사: 영문은 Calibri 글자 폭, 한글 등 전각 문자는 1.95칸
    import unicodedata
    return sum(_ASCII_W[ch] * 1.03 if ch in _ASCII_W else (1.95 if unicodedata.east_asian_width(ch) in "WF" else 1.0) for ch in str(v or ""))


def exempt_desc(md=False):  # "대분류 [Performance And Stability], 중분류 [Sanity Check]"
    q = (lambda e: e) if md else (lambda e: f"[{e}]")
    parts = [(lbl, CONFIG.get(key, [])) for lbl, key in (("대분류", "srs_exempt_features"), ("중분류", "srs_exempt_epics"))]
    return ", ".join(f"{lbl} {', '.join(q(e) for e in es)}" for lbl, es in parts if es)


SUMMARY = {  # code: (표시 코드, 이름, 설명)
    "1": ("A", "SRS 미연결", "TestCase에 SRS가 링크되지 않음"),
    "A": ("B", "분류 오류", "TestCase와 SRS 미스매치 (대분류/중분류가 다른 Feature/Epic)"),
    "B": ("C", "명칭 불일치", "같은 항목이지만 띄어쓰기·약어·오타 등 표기 차이"),
    "C": ("D", "형식 오류", "제목 형식이 룰과 다른 경우"),
    "F": ("E", "SRS 자체 오류", "연결 SRS에 상위 Epic/Feature 없음"),
    "M": ("F", "SRS 연결 오류", "SRS 중복 연결 (1:1 매칭 룰 위반)"),
    "G": ("G", "카테고리 불일치", "Embedded Level1 Category와 제목 대분류가 다름"),
    "X": ("-", "SRS 연결 예외", exempt_desc() + " TC — SRS 연결 불필요 (검사 제외)"),
    "OK": ("-", "정상 매칭", "SRS 연결·제목 규칙 모두 충족"),
}


def summary_sheet(S, items, by, n_problem, notes, run_at, diff, last, wip=(), integ=()):
    from openpyxl.formatting.rule import DataBarRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    NAVY, GRAY, LIGHT = "1F3864", "595959", "F2F2F2"
    fill = lambda c: PatternFill("solid", fgColor=c)
    thin = Side(style="thin", color="D9D9D9")
    BD = Border(left=thin, right=thin, top=thin, bottom=thin)
    C, L = Alignment(horizontal="center", vertical="center"), Alignment(vertical="center")
    LF = Font(color="0563C1", underline="single")
    S.sheet_view.showGridLines = False
    # A는 여백, B~K 10열을 같은 너비로 두고 카드(2열씩)와 표(병합)를 이 격자에 맞춘다
    S.column_dimensions["A"].width = 2
    for j in range(2, 12):
        S.column_dimensions[get_column_letter(j)].width = 13
    last_col = 11
    TABLE = [(2, 2), (3, 4), (5, 8), (9, 9), (10, 10), (11, 11)]  # 코드/구분/내용/건수/비율/전일 대비
    PCT = "0.0%"

    def put(r, c, v, font=None, fill_=None, align=None, border=None, link=None):
        cell = S.cell(r, c, v)
        if font: cell.font = font
        if fill_: cell.fill = fill_
        if align: cell.alignment = align
        if border: cell.border = border
        if link: cell.hyperlink, cell.font = link, LF
        return cell

    def trow(r, values, font=None, fill_=None, height=20):
        for (c1, c2), v in zip(TABLE, values):
            if c2 > c1:
                S.merge_cells(start_row=r, start_column=c1, end_row=r, end_column=c2)
            for c in range(c1, c2 + 1):
                S.cell(r, c).border = BD
                if fill_:
                    S.cell(r, c).fill = fill_
            cell = put(r, c1, v, font, None, L if (c1, c2) in ((3, 4), (5, 8)) else C)
            if isinstance(v, float):
                cell.number_format = PCT
        S.row_dimensions[r].height = height

    def band(r, text, size=11, color=NAVY, fg="FFFFFF", height=22):
        S.merge_cells(start_row=r, start_column=2, end_row=r, end_column=last_col)
        put(r, 2, text, Font(bold=True, size=size, color=fg), fill(color), Alignment(vertical="center", indent=1))
        S.row_dimensions[r].height = height

    # 제목
    band(2, "G2T Embedded TC 검토 리포트", 16, height=34)
    wd = "월화수목금토일"[run_at.weekday()]
    put(3, 2, f"기준 일시  {run_at:%Y-%m-%d}({wd}) {run_at:%H:%M} KST   ·   대상  Embedded TestCase",
        Font(size=10, color=GRAY), align=Alignment(vertical="center", indent=1))
    put(3, last_col, "Embedded 전체 TC 목록 열기 ↗", align=Alignment(horizontal="right", vertical="center"),
        link=f"{CONFIG['browse_base_url'].rstrip('/')}/issues/?jql=" + urllib.parse.quote(CONFIG.get("all_jql") or CONFIG["jql"]))

    # 핵심 지표 카드
    total, ok = len(items), len(by["OK"])
    pct = lambda n: f"{n / total:.1%}" if total else "-"
    ratio = lambda n: n / total if total else 0.0
    prev = (last or {}).get("counts", {})
    ccol = GRAY
    if not last:
        change = ("-", "비교 기준 없음 (최초 실행)")
    elif diff.endswith("변경 없음"):
        change = ("-", f"{last['date'][5:]} 대비 변경 없음")
    else:
        d = n_problem - prev.get("problem_tcs", n_problem)
        change = ("-" if not d else f"{'▲' if d > 0 else '▼'} {abs(d)}",
                  f"{last['date'][5:]} 대비 · 변경 TC {diff.split('변경 ')[-1]}")
        ccol = GRAY if not d else ("C00000" if d > 0 else "375623")
    cards = [("전체 TestCase", total + len(wip) + len(integ), f"검토 대상 {total} + 작성 중 {len(wip)} + 통합 {len(integ)}",
              NAVY, "DEEAF6"),
             ("검토 대상 TestCase", total, "TC_READY FOR EXECUTION 상태", "2F5597", "EDF2F9"),
             ("SRS 정상 매칭", ok, f"검토 대상의 {pct(ok)}", "375623", "E2EFDA"),
             ("검토 필요", n_problem, f"검토 대상의 {pct(n_problem)} · 중복 제외", "C00000", "FCE4D6"),
             ("전일 대비 (검토 필요)", *change, ccol, LIGHT)]
    spans = [(2, 3), (4, 5), (6, 7), (8, 9), (10, 11)]
    for (lab, val, sub, fg, bg), (c1, c2) in zip(cards, spans):
        for r, v, f in ((5, lab, Font(size=10, bold=True, color=GRAY)), (6, val, Font(size=22, bold=True, color=fg)),
                        (7, sub, Font(size=9, color=GRAY))):
            if c2 > c1:
                S.merge_cells(start_row=r, start_column=c1, end_row=r, end_column=c2)
            for c in range(c1, c2 + 1):
                S.cell(r, c).fill = fill(bg)
            put(r, c1, v, f, align=C)
    S.row_dimensions[6].height = 36

    # 분류별 현황
    band(9, "분류별 현황", height=20)
    trow(10, ["코드", "구분", "내용", "건수", "비율", "전일 대비"], Font(bold=True, color=NAVY), fill("D9E1F2"))
    for c1, _ in TABLE:
        S.cell(10, c1).alignment = C
    r = 10
    for code in [c for c in CATS if c != "X"]:  # 예외(X)는 표 대신 맨 아래 한 줄로 표시
        code_s, name, desc = SUMMARY[code]
        n, r = len(by[code]), r + 1
        is_prob = CATS[code][2]
        muted = Font(color="A6A6A6") if (n == 0 and is_prob) else None
        d = n - prev[code] if code in prev else None
        delta = "-" if d is None else ("±0" if d == 0 else f"{'▲' if d > 0 else '▼'} {abs(d)}")
        dcol = "A6A6A6" if not d else (("C00000" if d > 0 else "375623") if is_prob else ("375623" if d > 0 else "C00000"))
        code_v = int(code_s) if code_s.isdigit() else code_s  # 숫자 코드는 숫자로 저장 (텍스트 숫자 경고 방지)
        trow(r, [code_v, name, desc, n, ratio(n), delta], muted, None if is_prob else fill("F3F9EE"))
        S.cell(r, 3).font = Font(bold=True, color=muted.color if muted else ("375623" if code == "OK" else "000000"))
        S.cell(r, 11).font = Font(bold=True, color=dcol)
    first, r = 11, r + 1
    S.conditional_formatting.add(f"I{first}:I{r - 1}", DataBarRule(start_type="num", start_value=0, end_type="num",
                                                                     end_value=total, color="9BC2E6"))
    d = n_problem - prev["problem_tcs"] if "problem_tcs" in prev else None
    trow(r, [None, "검토 필요 합계", None, n_problem, ratio(n_problem),
             "-" if d is None else ("±0" if d == 0 else f"{'▲' if d > 0 else '▼'} {abs(d)}")], Font(bold=True), fill(LIGHT))
    S.cell(r, 11).font = Font(bold=True, color="A6A6A6" if not d else ("C00000" if d > 0 else "375623"))
    total_row = r

    # 검사 기준
    r += 2
    band(r, "검사 기준", height=20)
    rules = [
        "검토 대상: TC_READY FOR EXECUTION 상태의 Embedded TestCase",
        "SRS 연결: TC는 SRS 1개에만 연결 (SRS 하나에 여러 TC는 허용)",
        f"제목 형식: {PREFIX}[대분류][중분류] Summary  —  대분류 = 연결 SRS의 상위 Feature, 중분류 = 상위 Epic "
        "([SysRS][SIDxxxx] 접두어 제외)",
        f"비교 방식: 대소문자는 무시, 띄어쓰기·문자·기호 차이는 오류  (예: Web HMI ≠ WebHMI). 단 접두 {PREFIX}는 대소문자까지 일치",
        "축약어: '축약어' 시트에 등록된 Feature는 축약어로만 표기, 대소문자까지 일치 (예: CMC)",
        "카테고리: Embedded Level1 Category = 제목 대분류 (대소문자·띄어쓰기 무시, 축약어·'축약어' 시트의 카테고리 대응 표기는 같은 값)",
        "한 TC에 오류가 여러 개면 해당 분류마다 집계 → 분류별 건수 합계와 검토 필요 합계는 다를 수 있음",
    ]
    for t in rules:
        r += 1
        put(r, 2, f"•  {t}", Font(size=10), align=Alignment(vertical="center", indent=1))
        S.row_dimensions[r].height = 18


    need = max(text_width(S.cell(i, 5).value) for i in range(10, total_row + 1))  # 내용(E~H)이 한 줄에 들어가게
    if need + 3 > 13 * 4:
        S.column_dimensions["H"].width = 13 + need + 3 - 13 * 4

    n_ex = len(by["X"])
    r += 1
    for text, sheet in ((f"※ 작성 중 TestCase {len(wip)}건 — '{WIP_SHEET}' 시트 참고", WIP_SHEET),
                        (f"※ 검토 제외 TestCase {n_ex + len(integ)}건 (SRS 연결 예외 {n_ex} + 통합 테스트 {len(integ)}) "
                         f"— '{EXCL_SHEET}' 시트 참고", EXCL_SHEET)):
        r += 1
        put(r, 2, text, align=Alignment(indent=1), link=f"#'{sheet}'!A1")
        S.cell(r, 2).font = Font(size=10, color="0563C1", underline="single")

    S.page_setup.orientation = "landscape"
    S.page_setup.fitToWidth, S.page_setup.fitToHeight = 1, 0
    S.sheet_properties.pageSetUpPr.fitToPage = True


XLSX_NAME, CSV_NAME = "G2T_Embedded_TC_검토결과.xlsx", "G2T_검토결과.csv"


WIP_SHEET = "작성 중 TestCase"
EXCL_SHEET = "검토 제외 TestCase"


def kst_date(ts):  # "2026-11-18T17:58:06.973-0800" -> "2026-11-19"
    try:
        return dt.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%f%z").astimezone(KST).strftime("%Y-%m-%d")
    except (TypeError, ValueError):
        return (ts or "")[:10]


def write_xlsx(items, notes, path, run_at, diff="", last=None, wip=(), integ=()):
    from openpyxl import Workbook
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    import openpyxl.cell.rich_text as _rt

    def _keep_space(node):  # openpyxl은 공백만 있는 조각에 xml:space를 안 붙여 엑셀이 공백을 지움
        if node.text and node.text != node.text.strip():
            node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    _rt.whitespace = _keep_space

    wb = Workbook()
    RF, RFU = InlineFont(color="C00000", b=True), InlineFont(color="C00000", b=True, u="single")

    def rich(parts):  # 바뀌는 글자만 빨간색 (공백은 밑줄로 보이게)
        if not any(c for t, c in parts if t):
            return "".join(t for t, _ in parts)
        merged = []
        for t, c in parts:
            if not t:
                continue
            if merged and merged[-1][1] == c:
                merged[-1][0] += t
            else:
                merged.append([t, c])
        return CellRichText([TextBlock(RFU if t.isspace() else RF, t) if c else t for t, c in merged])

    def titles(i):  # (제목, 추천 제목) — 고칠 곳이 없으면 추천 제목은 "-"
        if i["rec"] == i["title"]:
            return i["title"], "-"
        a, b = diff_marks(i["title"], i["rec"])
        return rich(a), rich(b)
    HF, HFILL = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="305496")
    LF = Font(color="0563C1", underline="single")
    RED, YEL = PatternFill("solid", fgColor="F8CBAD"), PatternFill("solid", fgColor="FFF2CC")
    thin = Side(style="thin", color="BFBFBF")
    BD = Border(left=thin, right=thin, top=thin, bottom=thin)
    ONE = Alignment(vertical="center")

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
            c.alignment = Alignment(horizontal="center", vertical="center")
        ws.freeze_panes = "A2"
        return ws

    def finish(ws):
        ws.auto_filter.ref = ws.dimensions
        for row in ws.iter_rows():
            for c in row:
                c.border = BD
                if c.row > 1:
                    c.alignment = ONE
        for col in ws.iter_cols():  # 한 줄에 딱 맞게: 내용 + 1칸, 헤더는 굵은 글씨 + 필터 버튼 자리
            need = max([text_width(c.value) + 1 for c in col[1:]] + [text_width(col[0].value) * 1.1 + 4])
            ws.column_dimensions[col[0].column_letter].width = round(need, 1)

    by = {c: [i for i in items if c in i["cats"]] for c in CATS}
    n_problem = sum(1 for i in items if PROBLEM & set(i["cats"]))
    S = wb.active
    S.title = "요약"
    summary_sheet(S, items, by, n_problem, notes, run_at, diff, last, wip, integ)

    ws = sheet(CATS["1"][1], ["No.", "G2T No.", "제목", "추천 제목", "구분", "비고"], [6, 12, 70, 70, 24, 40])
    for n, i in enumerate(by["1"], 1):
        ws.append([n, None, *titles(i), i["sub"], i["note"]])
        link(ws.cell(ws.max_row, 2), i["k"])
    finish(ws)

    for code in ["A", "B", "C", "F"]:
        ws = sheet(CATS[code][1], ["No.", "G2T No.", "제목", "추천 제목", "제목 대분류", "제목 중분류",
                                   "연결 SRS"], [6, 12, 70, 70, 30, 38, 12])
        for n, i in enumerate(by[code], 1):
            ws.append([n, None, *titles(i), i.get("t1", ""), i.get("t2", ""), None])
            r = ws.max_row
            link(ws.cell(r, 2), i["k"])
            link(ws.cell(r, 7), i.get("srs"))
            if i.get("srs") and i.get("F") and i.get("E"):  # SRS 기준 추천이 있을 때만
                for col, cur, exp, ok in ((5, i["t1"], i["F"], i["ok1"]), (6, i["t2"], i["E"], i["ok2"])):
                    if not ok:  # 틀린 분류만 색상 표시
                        ws.cell(r, col).fill = RED
        finish(ws)

    ws = sheet(CATS["M"][1], ["No.", "G2T No.", "제목", "추천 제목", "연결 SRS", "제목 검사에 사용한 SRS", "다른 오류"],
               [6, 12, 70, 70, 30, 16, 14])
    for n, i in enumerate(by["M"], 1):
        ws.append([n, None, *titles(i), i["srs_all"], None, labels([c for c in i["cats"] if c != "M"])])
        link(ws.cell(ws.max_row, 2), i["k"])
        link(ws.cell(ws.max_row, 6), i["srs"])
    finish(ws)


    # G는 카테고리 필드만 고친다 (제목 오류는 다른 시트에서 잡으므로 추천 제목 없음)
    ws = sheet(CATS["G"][1], ["No.", "G2T No.", "제목", "제목 대분류", "Embedded Level1 Category", "연결 SRS"],
               [6, 12, 70, 30, 30, 12])
    for n, i in enumerate(by["G"], 1):
        ws.append([n, None, i["title"], i["t1"], i["catv"] or "(값 없음)", None])
        r = ws.max_row
        link(ws.cell(r, 2), i["k"])
        link(ws.cell(r, 6), i.get("srs"))
        ws.cell(r, 5).fill = RED
    finish(ws)

    ws = sheet(WIP_SHEET, ["No.", "G2T No.", "제목", "상태", "연결 SRS"], [6, 12, 70, 14, 16])
    prefix = CONFIG["srs_project"] + "-"
    for n, w in enumerate(wip, 1):
        f = w["fields"]
        srs = sorted({o.get("key") for l in f.get("issuelinks") or []
                      for o in [l.get("outwardIssue") or l.get("inwardIssue") or {}]
                      if o.get("key", "").startswith(prefix)}, key=lambda x: int(x.split("-")[1]))
        ws.append([n, None, f["summary"].strip(), (f.get("status") or {}).get("name", ""), None])
        r = ws.max_row
        link(ws.cell(r, 2), w["key"])
        if len(srs) == 1:
            link(ws.cell(r, 5), srs[0])
        elif srs:
            ws.cell(r, 5).value = ", ".join(srs)
        else:
            ws.cell(r, 5).value, ws.cell(r, 5).fill = "미연결", RED
            ws.cell(r, 5).font = Font(bold=True, color="C00000")
    finish(ws)

    excl = [(i["k"], i["title"], i["why"]) for i in items if i["cat"] == "X"] \
        + [(w["key"], w["fields"]["summary"].strip(), "통합 테스트") for w in integ]
    ws = sheet(EXCL_SHEET, ["No.", "G2T No.", "제목", "구분"], [6, 12, 70, 30])
    for n, (k, title, why) in enumerate(excl, 1):
        ws.append([n, None, title, why])
        link(ws.cell(ws.max_row, 2), k)
    finish(ws)

    ws = sheet("축약어", ["No.", "구분", "정식 명칭", "축약어 · 대응 표기", "해당 TC 수"], [6, 12, 50, 22, 12])
    for n, (full, short) in enumerate(CONFIG.get("feature_alias", {}).items(), 1):
        ws.append([n, "대분류", full, short, sum(1 for i in items if i.get("F") == short)])
    for n, (cat, full) in enumerate(CONFIG.get("category_alias", {}).items(), ws.max_row):
        ws.append([n, "카테고리", full, cat, sum(1 for i in items if i.get("catv") == cat)])
    finish(ws)
    ws.append([])
    ws.append(["※ 제목에는 축약어만 사용 (정식 명칭·다른 표기는 C. 명칭 불일치). 축약어는 대소문자까지 정확히 일치해야 함. "
               "축약어 추가/변경은 config.json의 feature_alias에서 관리"])
    ws.append(["※ 구분 '카테고리': Embedded Level1 Category 값(축약어 열)을 정식 명칭과 같은 값으로 인정. "
               "추가/변경은 config.json의 category_alias에서 관리"])
    wb.save(path)


def snapshot(items, run_at, wip=(), integ=()):
    return {"date": run_at.strftime("%Y-%m-%d"), "generated_at": run_at.isoformat(),
            "counts": {c: sum(1 for i in items if c in i["cats"]) for c in CATS}
                      | {"problem_tcs": sum(1 for i in items if PROBLEM & set(i["cats"])), "total": len(items), "wip": len(wip),
                         "integ": len(integ)},
            "items": {i["k"]: {"cat": i["cat"], "cats": i["cats"], "title": i["title"]} for i in items}}


def update_trend(path, snap):
    rows = []
    if path.exists():
        rows = [r for r in csv.DictReader(open(path, encoding="utf-8-sig")) if r["date"] != snap["date"]]
    fields = [*CATS, "problem_tcs", "total", "wip", "integ"]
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

    lines += [row(label, c) for c, (label, _, _) in CATS.items() if c != "X"]
    lines += [row("검토 필요 TestCase (중복 제외)", "problem_tcs", True), row("검토 대상 TestCase (Ready)", "total")]
    if "wip" in snap["counts"]:
        lines.append(row("작성 중 TestCase (검토 제외)", "wip"))
    if "integ" in snap["counts"]:
        lines.append(row("통합 TestCase (검토 제외)", "integ"))
    lines.append("")
    lines.append("> 한 TC에 오류가 여러 개면 해당 분류마다 중복 집계됩니다.")
    if snap["counts"].get("X"):
        lines.append(">")
        lines.append(f"> SRS 연결 예외({exempt_desc(md=True)}) "
                     f"{snap['counts']['X']}건은 SRS 미연결 집계에서 제외됩니다.")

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
                state = ("대상 제외" if k not in cur else f"남은 오류 {labels(rest)}" if rest
                         else "SRS 연결 예외" if "X" in now else "해결")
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
    snap = snapshot(items, run_at, raw.get("wip", []), raw.get("integ", []))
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
    write_xlsx(items, notes, latest / f"{prefix}{XLSX_NAME}", run_at, diff, last, raw.get("wip", []), raw.get("integ", []))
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
