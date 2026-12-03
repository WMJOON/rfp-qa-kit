"""브리핑 문서 생성: 최신(또는 --build) 빌드의 구성, 점검 결과, 실패 항목, 미해결 이슈, 주요 결정을 한 장으로 요약한다.

입력: model/version/dataset-registry.ttl, test-case/<빌드>/03_TEST-RESULT-*.csv(최신), context-memory/records.ttl
출력: test-case/<빌드>/01_BRIEF-<빌드>-<작성일>.md (화면에도 출력)
"""
import argparse, csv, datetime, glob, os, re
from collections import Counter
import pyoxigraph as ox

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "__REPO_URL__/blob/main/"
DS = "__NS__/dataset/"
vkey = lambda v: [int(x) for x in re.findall(r"\d+", v)]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--build"); a = ap.parse_args()
    st = ox.Store()
    st.load(path=os.path.join(ROOT, "model/version/dataset-registry.ttl"), format=ox.RdfFormat.TURTLE, base_iri=BASE)
    st.load(path=os.path.join(ROOT, "context-memory/records.ttl"), format=ox.RdfFormat.TURTLE)
    P = "PREFIX dcterms:<http://purl.org/dc/terms/> PREFIX owl:<http://www.w3.org/2002/07/owl#> PREFIX prov:<http://www.w3.org/ns/prov#> "
    builds = [b["v"].value for b in st.query(P + 'SELECT ?v WHERE { ?b dcterms:type "build" ; owl:versionInfo ?v }')]
    V = a.build or max(builds, key=vkey)
    src = sorted(b["s"].value.split("/")[-1] for b in st.query(P + f"SELECT ?s WHERE {{ <{DS}build-{V}> prov:wasDerivedFrom ?s }}"))
    today = datetime.date.today().isoformat(); vdir = os.path.join(ROOT, "test-case", V)

    L = [f"# __SVC__ QA 브리핑 ({V})", "", "| 빌드 | 구성 | 작성일 |", "| --- | --- | --- |",
         f"| {V} | {', '.join(src) or '-'} | {today} |", "", "---", "", "## 점검 결과", ""]
    res = sorted(glob.glob(os.path.join(vdir, f"03_TEST-RESULT-{V}-*.csv")))
    fails = []
    if res:
        rows = list(csv.DictReader(open(res[-1], encoding="utf-8-sig")))
        c = Counter(r["결과"] for r in rows); m = Counter(r["점검 방식"] for r in rows)
        run_day = max((r["점검일"] for r in rows if r["점검일"]), default="-")
        L += ["| 전체 TC | 자동(스모크) | 수동 | 통과 | 실패 | 미실행 | 점검일 |", "| --- | --- | --- | --- | --- | --- | --- |",
              f"| {len(rows)} | {m['스모크']} | {m['수동']} | {c['PASS']} | {c['FAIL']} | {c['미실행']} | {run_day} |", ""]
        fails = [r for r in rows if r["결과"] == "FAIL"]
        L += ["수동 TC는 아직 실행하지 않았으며, 자동 점검은 화면 요소와 오류 응답을 확인하는 수준이다." if m["수동"] else ""]
    else:
        L += ["이 빌드의 실행 결과가 없다. python3 script/run_tc.py로 실행한다."]
    L += ["", "---", "", "## 실패 항목", ""]
    if fails:
        L += ["| TC | 화면 | 점검 항목 | 실제 결과 |", "| --- | --- | --- | --- |"]
        L += [f"| {r['TC ID']} | {r['적용 화면']} | {r['점검 항목']} | {(lambda t: t if len(t) <= 120 else t[:118] + '…')(r['실제 결과'].replace('|', '/'))} |" for r in fails]
    else: L += ["없음"]

    recs = list(st.query(open(os.path.join(ROOT, "model/queries/brief-records.rq")).read().replace("?BUILD", f"<{DS}build-{V}>")))
    g = lambda b, k: b[k].value if b[k] is not None else ""
    issues = [b for b in recs if g(b, "status") == "open"]
    others = [b for b in recs if g(b, "type") in ("decision", "change")]
    L += ["", "---", "", "## 미해결 이슈", ""]
    L += ["| 기록 | 날짜 | 내용 |", "| --- | --- | --- |"] + [f"| {g(b,'r').split('/')[-1]} | {g(b,'date')} | {g(b,'title')} |" for b in issues] if issues else ["없음"]
    L += ["", "---", "", "## 주요 결정·변경", ""]
    kind = {"decision": "결정", "change": "변경"}
    L += ["| 기록 | 종류 | 날짜 | 내용 |", "| --- | --- | --- | --- |"] + [f"| {g(b,'r').split('/')[-1]} | {kind[g(b,'type')]} | {g(b,'date')} | {g(b,'title')} |" for b in others] if others else ["없음"]
    L += ["", "---", "", "## 비고", "", f"- 상세는 test-case/{V}/의 결과 csv, items/의 점검 항목(01_RFP~03-3_IMPACT-TC), 02_ACCOUNT(테스트 계정)과 context-memory/records.ttl(python3 script/memory.py search)에 있다."]
    text = "\n".join(L) + "\n"
    for old in glob.glob(os.path.join(vdir, f"01_BRIEF-{V}-*.md")): os.remove(old)  # 고정 구조: 브리핑은 1개
    dst = os.path.join(vdir, f"01_BRIEF-{V}-{today}.md"); open(dst, "w").write(text)
    print(text); print(dst)

if __name__ == "__main__":
    main()
