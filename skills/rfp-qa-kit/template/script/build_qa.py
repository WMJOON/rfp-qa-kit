"""__SVC__ QA 모델(TTL)에서 RFP·변경 영향표·TC를 생성한다.

입력: model/__svc__-qa.tbox.ttl(스키마) + model/version/{requirements,entity,sitemap}/__SVC__-qa-abox-<종류>-<버전>-<생성일>.ttl(정본 인스턴스, 종류별 최신 또는 --requirements/--entity/--sitemap)
쿼리: model/queries/*.rq (조회·영향 계산은 모두 SPARQL, 이 스크립트는 결과를 파일로 쓰기만 한다)
검증: 생성 전에 model/__svc__-qa.shapes.ttl 규칙으로 검사한다(script/validate.py).
출력: test-case/<빌드 버전>/items/에(테스트 항목). 실행 결과·브리핑은 test-case/<빌드 버전>/ 바로 아래에 run_tc.py·brief.py가 만든다. 빌드 버전은 단일 버전(v0.1.1, v0.1.2 ...)이고, 구성 abox 버전은
  dataset-registry.ttl에 prov:wasDerivedFrom으로 기록한다(같은 조합이면 기존 빌드를 갱신).
  items/01_RFP-<버전>-<생성일>.csv       요구사항 + 세부 정책
  items/02-1_SITEMAP-<버전>-<생성일>.md    IA 구조
  items/02-2_ACCESS-…csv          화면 × 화면 모드 접근권한(✓)
  items/02-3_ELEMENT-…csv         화면 요소와 Playwright locator
  items/03-1_POLICY-<버전>-<생성일>.csv    기능 TC
  items/03-2_IMPACT-<버전>-<생성일>.md     데이터 변경 영향표
  items/03-3_IMPACT-TC-<버전>-<생성일>.csv 영향 TC
"""
import argparse, csv, glob, os, re, sys
from collections import Counter, defaultdict
import pyoxigraph as ox

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QDIR = os.path.join(ROOT, "model", "queries")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validate import run as validate_run, TBOX, PARTS, select_abox

def select(st, name):
    res = st.query(open(os.path.join(QDIR, name + ".rq")).read())
    vs = [v.value for v in res.variables]
    return [{v: (b[v].value if b[v] is not None else "") for v in vs} for b in res]

REG = os.path.join(ROOT, "model", "version", "dataset-registry.ttl")
REG_BASE = "__REPO_URL__/blob/main/"
DS = "__NS__/dataset/"

def load_registry():
    st = ox.Store(); st.load(path=REG, format=ox.RdfFormat.TURTLE, base_iri=REG_BASE); return st

def resolve_build(pv, want=None):
    """같은 abox 조합의 빌드가 있으면 그 버전, 없으면 --build 또는 마지막 빌드 다음 버전."""
    st = load_registry()
    for k in PARTS:
        if not st.query(f"ASK {{ <{DS}{k}-{pv[k]}> ?p ?o }}"):
            raise SystemExit(f"dataset-registry.ttl에 ds:{k}-{pv[k]}가 없다. abox를 먼저 등록한다.")
    q = open(os.path.join(QDIR, "builds.rq")).read()
    builds = defaultdict(set)
    for b in st.query(q):
        s = b["source"].value
        if any(s.startswith(f"{DS}{k}-") for k in PARTS): builds[b["version"].value].add(s)  # abox 조합만 비교
    want_src = {f"{DS}{k}-{pv[k]}" for k in PARTS}
    for ver, src in builds.items():
        if src == want_src and (not want or want == ver): return ver, False
    if want:
        if want in builds or st.query(f"ASK {{ <{DS}build-{want}> ?p ?o }}"): raise SystemExit(f"빌드 {want}는 이미 다른 조합으로 있다.")
        return want, True
    allv = [b["v"].value for b in st.query('PREFIX dcterms:<http://purl.org/dc/terms/> PREFIX owl:<http://www.w3.org/2002/07/owl#> SELECT ?v WHERE { ?b dcterms:type "build" ; owl:versionInfo ?v }')]
    if not allv: return "v0.1.0", True  # 첫 빌드
    last = max(allv, key=lambda v: [int(x) for x in v.lstrip("v").split(".")])
    # 브랜치 작업 규칙: 마지막 빌드에 태그가 없으면(머지 전, 진행 중) 그 빌드를 새 조합으로 갱신한다
    import subprocess
    tagged = subprocess.run(["git", "-C", ROOT, "tag", "-l", last], capture_output=True, text=True).stdout.strip()
    if not tagged:
        reg = open(REG).read()
        reg = re.sub(rf"(ds:build-{re.escape(last)} a dcat:Dataset ;.*?prov:wasDerivedFrom )[^;]*;", lambda m: m.group(1) + " , ".join(sorted(f"ds:{k}-{pv[k]}" for k in PARTS)) + " ;", reg, flags=re.S)
        open(REG, "w").write(reg)
        print(f"빌드 {last}는 머지 전(태그 없음)이라 새 abox 조합으로 갱신한다")
        return last, False
    parts = (last.lstrip("v").split(".") + ["0", "0"])[:3]  # v<메이저>.<마이너>.<패치>, 기본은 패치 증가
    parts[2] = str(int(parts[2]) + 1)
    return "v" + ".".join(parts), True

def register_build(V, D, pv):
    src = " , ".join(f"ds:{k}-{pv[k]}" for k in PARTS)
    import subprocess
    commit = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip() or "unknown"
    block = f"""
ds:catalog dcat:dataset ds:build-{V} .
ds:build-{V} a dcat:Dataset ;
    rdfs:label "빌드 {V}"@ko ; dcterms:type "build" ;
    owl:versionInfo "{V}" ; dcterms:created "{D}"^^xsd:date ;
    prov:wasDerivedFrom {src} ;
    prov:wasGeneratedBy [ a prov:Activity ; rdfs:comment "코드 기준 커밋 {commit}" ] ;
    dcat:downloadURL <test-case/{V}/> .
"""
    open(REG, "a").write(block)

def main():
    ap = argparse.ArgumentParser()
    for k in PARTS: ap.add_argument(f"--{k}", help=f"{k} 버전 (기본: 최신)")
    ap.add_argument("--build", help="빌드 버전 (기본: 같은 abox 조합의 기존 빌드, 없으면 다음 버전)")
    a = ap.parse_args()
    sel = select_abox({k: getattr(a, k) for k in PARTS})
    abox = [f for _, f in sel.values()]
    v = validate_run(abox)
    warn = [x for x in v if x.startswith("[경고]")]; v = [x for x in v if not x.startswith("[경고]")]
    if v: print("검증 실패 (script/validate.py):"); [print(" ", x) for x in v]; sys.exit(1)
    for x in warn: print("경고:", x)
    st = ox.Store()
    for f in [TBOX] + abox: st.load(path=f, format=ox.RdfFormat.TURTLE)

    # 빌드 버전: 단일 버전. 어느 abox 버전으로 만들었는지는 dataset-registry.ttl에 기록한다.
    pv = {m["part"]: m["version"] for m in select(st, "meta")}
    D = __import__("datetime").date.today().isoformat()
    V, is_new = resolve_build(pv, a.build)
    vdir = os.path.join(ROOT, "test-case", V, "items"); os.makedirs(vdir, exist_ok=True)
    # 고정 구조(directory.ttl의 slot): 다시 빌드하면 이전 생성일의 항목·계정 목록을 지워 슬롯마다 1개만 남긴다
    for old in glob.glob(os.path.join(vdir, "*")) + glob.glob(os.path.join(ROOT, "test-case", V, "02_ACCOUNT-*.csv")):
        if os.path.isfile(old): os.remove(old)  # 테스트 항목은 items/, 결과·브리핑은 버전 폴더 바로 아래
    VERS = "| 빌드 | 생성일 |\n| --- | --- |\n" + f"| {V} | {D} |\n\n구성 abox 버전은 model/version/dataset-registry.ttl의 ds:build-{V}에 있다."
    reqs = {r["id"]: r for r in select(st, "requirements")}
    # 요구사항이 처음 들어온 RFP 버전: 등록된 requirements abox 버전을 차례로 질의해 처음 나온 버전
    since = {}
    for f_ in sorted(glob.glob(os.path.join(ROOT, "model/version/requirements/__SVC__-qa-abox-requirements-v*.ttl")), key=lambda p: [int(x) for x in re.findall(r"-v(\d+(?:\.\d+)*)-", p)[0].split(".")]):
        s_ = ox.Store(); s_.load(path=f_, format=ox.RdfFormat.TURTLE)
        ver_ = "v" + re.findall(r"-v(\d+(?:\.\d+)*)-", f_)[0]
        for x in select(s_, "requirements"): since.setdefault(x["id"], ver_)
    NOREQ = {"id": "", "cat1": "", "cat2": "", "label": "", "mandatory": "true", "comment": "", "audience": "", "source": ""}
    src_rfp = lambda p: f"{p['reqId']}(RFP {since.get(p['reqId'], '?')} 도입)" if p["reqId"] else "출처 없음 - 점검 필요"
    pols = select(st, "policies")
    impact = select(st, "impact")
    writers = defaultdict(list)
    for w in select(st, "writers"): writers[w["doId"]].append(w["polId"])
    impact_tc = select(st, "impact-tc")

    # ---- RFP ----
    with open(os.path.join(vdir, f"01_RFP-{V}-{D}.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["요구사항 ID", "RFP 버전", "생성일", "도입 RFP 버전", "대분류", "중분류", "소분류(요구사항명)", "필수/권장", "요구사항 내용", "대상 화면",
                    "정책 ID", "세부 정책", "정책 내용", "적용 화면", "의존 데이터", "쓰는 데이터", "근거", "현재 상태"])
        for p in pols:
            r = reqs.get(p["reqId"], NOREQ)
            w.writerow([r["id"] or "출처 없음 - 점검 필요", V, D, since.get(r["id"], ""), r["cat1"], r["cat2"], r["label"], "필수" if r["mandatory"] == "true" else "권장", r["comment"], r["audience"],
                        p["id"], p["label"], p["comment"], p["screens"], p["deps"], p["writes"], p["source"] or r["source"] or "사이트맵", p["status"]])

    # ---- 영향표 ----
    by_do = defaultdict(list); do_label = {}
    for i in impact: by_do[i["doId"]].append(i); do_label[i["doId"]] = i["doLabel"]
    for w in writers: do_label.setdefault(w, w)
    L = ["# __SVC__ 데이터 변경 영향표", "", VERS, "",
         "데이터가 바뀌면 다시 점검할 화면·정책·데이터다. 정본 TTL의 dependsOn을 거꾸로 따라가(SPARQL dependsOn+) 간접 영향까지 모았다. 쿼리는 model/queries/impact.rq다.", "", "---", "",
         "## 요약", "", "| 데이터 | 바꾸는 정책 | 영향 데이터 | 영향 화면 | 영향 정책 수 |", "| --- | --- | --- | --- | --- |"]
    for d in sorted(by_do):
        items = by_do[d]; pick = lambda k: ", ".join(sorted({i["targetLabel"] for i in items if i["kind"] == k})) or "-"
        L.append(f"| {do_label[d]} | {', '.join(writers.get(d, [])) or '-'} | {pick('데이터')} | {pick('화면')} | {len({i['targetId'] for i in items if i['kind']=='정책'})} |")
    for d in sorted(by_do):
        L += ["", "---", "", f"## {do_label[d]}", "", "| 구분 | 대상 | 경로 |", "| --- | --- | --- |"]
        for i in by_do[d]:
            L.append(f"| {i['kind']} | {(i['targetId'] + ' ') if i['kind']=='정책' else ''}{i['targetLabel']} | {'직접' if i['direct']=='true' else '간접'} |")
    L += ["", "---", "", "## 비고", "", "- 바꾸는 정책은 TTL의 t2:writes로 정한다(model/queries/writers.rq).", "- [추정]이 붙은 의존관계는 화면만 보고 정한 것이라 개발 측 확인이 필요하다."]
    open(os.path.join(vdir, f"03-2_IMPACT-{V}-{D}.md"), "w").write("\n".join(L) + "\n")

    # ---- TC ----
    tcs = []; pid2tc = {}
    def add(**k): k["TC ID"] = f"TC-{len(tcs)+1:03d}"; tcs.append(k); return k["TC ID"]
    for p in pols:
        r = reqs.get(p["reqId"], NOREQ); ch = bool(p["writes"]); nosrc = not p["reqId"]
        pid2tc[p["id"]] = add(유형="기능", **{"요구사항 ID": r["id"], "정책 ID": p["id"], "화면": r["audience"], "적용 화면": p["screens"], "경로": p["paths"],
            "점검 항목": p["label"], "절차": p["steps"] or f"{p['screens']}에서 {p['label']} 확인", "기대 결과": p["comment"], "선행 TC": "",
            "출처 RFP": src_rfp(p), "점검 계정": p["account"],
            "우선순위": "높음" if r["mandatory"] == "true" else "중간", "점검 방식": "개발 예정" if "개발 예정" in p.get("scrNotes", "") else "수동" if ch or nosrc or "[추정]" in p["source"] or p["steps"] else "스모크", "데이터 변경": p["writes"],
            "비고": "; ".join(x for x in ["출처 RFP 없음: 요구사항을 먼저 정하고 refines를 단다" if nosrc else "", p["status"], "워크플레이스 관리자 화면 미리보기는 모든 회사를 순회(회사별 허용은 sitemap abox)" if "워크플레이스 관리자" in r["audience"] and p["account"] != "워크플레이스 관리자" else "", "테스트 데이터로만 진행, 실행 전 사용자 승인" if ch else ""] if x)})
    # 영향 TC: (바뀌는 데이터, 화면)마다 한 건. 기대 결과는 화면이 직접 기대는 데이터의 확인 기준(skos:scopeNote)
    def josa(w, a, b):  # 받침 있으면 a(을/이), 없으면 b(를/가)
        c = next((ch for ch in reversed(re.sub(r"\(.*?\)", "", w).strip()) if "가" <= ch <= "힣"), "")
        return w + (a if c and (ord(c) - 0xAC00) % 28 else b)
    grp = {}
    for i in impact_tc: grp.setdefault((i["doId"], i["scrPath"]), []).append(i)
    for (_, _), its in grp.items():
        i = its[0]; pids = sorted({p for x in its for p in x["polIds"].split(", ")})
        direct = any(x["midId"] == x["doId"] for x in its)
        checks = " ".join(dict.fromkeys(x["midNote"] for x in its))
        via = ", ".join(dict.fromkeys(x["midLabel"] for x in its if x["midId"] != x["doId"]))
        add(유형="영향", **{"점검 계정": "서비스 운영자", "요구사항 ID": ", ".join(sorted({r for x in its for r in x["reqIds"].split(", ")})), "정책 ID": ", ".join(pids),
            "화면": "", "적용 화면": i["scrLabel"], "경로": i["scrPath"],
            "점검 항목": f"{i['doLabel']} 변경 후 {i['scrLabel']}",
            "절차": f"1) " + ", ".join(sorted({r for x in its for r in x["polRefs"].split(", ")})) + f"{'' if len(pids) == 1 else ' 가운데 하나'}로 테스트 데이터의 {josa(i['doLabel'], '을', '를')} 바꾼다. 2) {i['scrLabel']}({i['scrPath']})에서 " + (f"{via}에 미친 영향을 " if via else "바뀐 내용을 ") + "확인한다.",
            "기대 결과": checks, "선행 TC": ", ".join(pid2tc[p] for p in pids),
            "우선순위": "중간" if direct else "낮음", "점검 방식": "수동", "데이터 변경": i["doLabel"], "비고": "직접 영향" if direct else f"간접 영향({via} 경유)"})
    cols = ["TC ID", "TC 버전", "생성일", "유형", "요구사항 ID", "정책 ID", "출처 RFP", "점검 계정", "화면", "적용 화면", "경로", "점검 항목", "절차", "기대 결과", "선행 TC", "우선순위", "점검 방식", "데이터 변경", "결과", "실제 결과", "점검일", "비고"]
    # 기능 TC는 03-1_POLICY, 영향 TC는 03-3_IMPACT-TC(영향표 md 03-2_IMPACT 뒤) (TC ID는 하나의 순번)
    for kind, name in (("기능", "03-1_POLICY"), ("영향", "03-3_IMPACT-TC")):
        with open(os.path.join(vdir, f"{name}-{V}-{D}.csv"), "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=cols); w.writeheader()
            for t in tcs:
                if t["유형"] == kind: w.writerow({**{c: "" for c in cols}, "TC 버전": V, "생성일": D, **t})
    # ---- 테스트 계정 목록: 결과 폴더 02_ACCOUNT (비밀번호 없음, .env 키 등록 여부만) ----
    env = {}
    if os.path.exists(os.path.join(ROOT, ".env")):
        for l_ in open(os.path.join(ROOT, ".env")):
            if "=" in l_ and not l_.lstrip().startswith("#"): k_, v_ = l_.strip().split("=", 1); env[k_] = bool(v_)
    acols = ["계정 ID", "버전", "생성일", "계정", "계정 종류", "권한 워크플레이스", ".env 키", ".env 등록", "점검 정책 수", "로그인 결과", "점검일"]
    accounts = select(st, "accounts")
    with open(os.path.join(os.path.dirname(vdir), f"02_ACCOUNT-{V}-{D}.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=acols); w.writeheader()
        for a_ in accounts:
            keys = a_["keys"].split(", ")
            w.writerow({"계정 ID": a_["id"], "버전": V, "생성일": D, "계정": a_["label"], "계정 종류": a_["role"], "권한 워크플레이스": a_["scope"], ".env 키": a_["keys"],
                        ".env 등록": "등록" if all(env.get(k) for k in keys) else "미등록", "점검 정책 수": a_["policies"], "로그인 결과": "", "점검일": ""})
    # ---- 사이트맵(IA): 공통 영역 → 메뉴 구분 → 화면 → 화면 요소, 화면 모드별 접근, 요소 locator ----
    sm = select(st, "sitemap"); ui = select(st, "ui-elements")
    L = ["# __SVC__ 사이트맵(IA)", "", VERS, "",
         "화면 구조(IA)와 화면 모드별 접근 범위, 화면 요소다. 정본은 sitemap abox TTL이고 쿼리는 model/queries/sitemap.rq, ui-elements.rq다.", ""]
    views = list(dict.fromkeys((r["viewId"], r["viewLabel"]) for r in sm))
    screens = list(dict.fromkeys((r["screenId"], r["screenLabel"], r["path"], r["section"], int(r["order"])) for r in sm))
    screens.sort(key=lambda x: x[4])
    by_scr = defaultdict(list)
    for e in ui: by_scr[e["path"]].append(e)
    KIND = {"button": "버튼", "input": "입력란", "select": "선택", "tab": "탭", "table": "표", "link": "링크", "heading": "제목"}
    def elems(path):
        es = by_scr.get(path, [])
        if not es: return ""
        g = defaultdict(list)
        for e in es: g[KIND.get(e["type"], e["type"])].append(re.sub(r"^표: ", "", e["label"]).replace("|", "/"))
        cut = lambda s: s if len(s) <= 40 else s[:39] + "…"
        return "; ".join(f"{k} {len(v)}개" if k == "표" and len(v) > 2 else f"{k} {', '.join(cut(x) for x in v)}" for k, v in g.items())
    T = ["__SVC__ 관리자", "├─ 로그인 (/signin/)" + (f"  [{elems('/signin/')}]" if elems('/signin/') else ""),
         "├─ 공통 영역 (모든 화면)",
         "│  ├─ 헤더: 회사 관리자 화면 보기, 프로필" + (f"  [{elems('header')}]" if elems('header') else ""),
         "│  └─ 사이드바 메뉴 (화면 모드별 허용 메뉴만 표시)",
         "└─ 대시보드 (/dashboard/)"]
    secs = list(dict.fromkeys(s[3] for s in screens))
    for si, sec in enumerate(secs):
        last_s = si == len(secs) - 1; p1 = "   " + ("└─ " if last_s else "├─ ")
        T.append(p1 + sec)
        sec_scr = [s for s in screens if s[3] == sec]
        for k, (sid, sl, path, _, _) in enumerate(sec_scr):
            last_i = k == len(sec_scr) - 1
            base = "   " + ("   " if last_s else "│  ")
            T.append(base + ("└─ " if last_i else "├─ ") + f"{sl} ({path})")
            ex = elems(path)
            if ex: T.append(base + ("   " if last_i else "│  ") + "   " + ex)
    L += ["---", "", "## IA 구조", "", "```", *T, "```", ""]
    acc = {(r["screenId"], r["viewId"]) for r in sm}
    vcols = [vl for _, vl in views]
    # 접근권한 csv: 화면 × 접근권한(서비스 운영자, 워크플레이스 관리자). 회사별 허용은 sitemap abox(availableIn)
    op_v = [vid for vid, vl in views if vl.startswith("서비스 운영자")]; wa_v = [vid for vid, vl in views if vid not in op_v]
    with open(os.path.join(vdir, f"02-2_ACCESS-{V}-{D}.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["버전", "생성일", "메뉴 구분", "메뉴 순서", "화면", "경로", "서비스 운영자", "워크플레이스 관리자"])
        for sid, sl, path, sec, order in screens:
            w.writerow([V, D, sec, order, sl, path, "✓" if any((sid, v) in acc for v in op_v) else "", "✓" if any((sid, v) in acc for v in wa_v) else ""])
    # 화면 요소 csv: Playwright locator와 요소가 보이는 화면 모드
    with open(os.path.join(vdir, f"02-3_ELEMENT-{V}-{D}.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(["버전", "생성일", "요소 ID", "화면", "경로", "요소", "종류", "role", "accessible name", "css", *vcols])
        for e in ui:
            ev = set(e["views"].split(", "))
            w.writerow([V, D, e["id"], e["screenLabel"], e["path"], e["label"], e["type"], e["role"], e["name"], e["css"], *["✓" if vl in ev else "" for vl in vcols]])
    L += ["---", "", "## 접근권한과 화면 요소", "", "화면 모드별 접근권한은 02-1_SITEMAP-ACCESS csv, 화면 요소와 locator는 02-1_SITEMAP-ELEMENT csv에 있다.", ""]
    L += ["", "---", "", "## 비고", "",
          "- 접근권한 csv의 워크플레이스 관리자 열은 회사 설정에 따라 열릴 수 있는 화면이다. 회사마다 열리는 화면은 sitemap abox(t2:availableIn)에 있고, 점검은 TC 결과에 회사별로 나온다. 회사가 생기거나 없어지면 sitemap abox의 View·availableIn을 고친다.",
          "- IA 구조의 화면 요소는 sitemap abox에 등록된 요소만 보인다. 표 안 행마다 있는 수정·삭제 버튼은 요소로 넣지 않았다.",
          "- locator는 role+name을 먼저 쓰고, 이름이 없거나 같은 요소가 여러 개면 cssSelector를 쓴다."]
    open(os.path.join(vdir, f"02-1_SITEMAP-{V}-{D}.md"), "w").write("\n".join(L) + "\n")

    if is_new: register_build(V, D, pv)
    print(f"빌드 {V} ({'새로 등록' if is_new else '기존 빌드 갱신'}, " + ", ".join(f"{k} {pv[k]}" for k in PARTS) + f") {D}: 요구사항 {len(reqs)}, 정책 {len(pols)}, 화면 요소 {len(ui)}, TC {len(tcs)}, 테스트 계정 {len(accounts)} {dict(Counter(t['유형'] for t in tcs))} {dict(Counter(t['점검 방식'] for t in tcs))}")

if __name__ == "__main__":
    main()
