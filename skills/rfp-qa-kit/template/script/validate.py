"""__SVC__ QA 모델 검증. tbox + shapes(model/) + abox(model/version/{requirements,entity,sitemap}/, 파일명으로 버전 구분)를 함께 검사한다.

- Core 제약: pyshacl (sh:sparql 제외한 shapes 사본으로 실행)
- sh:sparql 규칙: shapes에 적힌 SELECT를 pyoxigraph로 실행
--selftest: model/fixtures/invalid.ttl에서 위반 15종이 모두 잡히는지 확인한다.
"""
import argparse, glob, os, re, sys
import pyoxigraph as ox
from rdflib import Graph, Namespace
from pyshacl import validate as shacl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TBOX = os.path.join(ROOT, "model", "__svc__-qa.tbox.ttl")
SHAPES = os.path.join(ROOT, "model", "__svc__-qa.shapes.ttl")
SH = Namespace("http://www.w3.org/ns/shacl#")

PARTS = ("requirements", "entity", "sitemap")

def vkey(p):
    m = re.search(r"-v(\d+(?:\.\d+)*)-", os.path.basename(p))
    return [int(x) for x in m.group(1).split(".")] if m else []

def select_abox(versions=None):
    """종류별(requirements·entity·sitemap) abox를 고른다. 버전은 파일명(__SVC__-qa-abox-<종류>-<버전>-<생성일>.ttl)으로 구분한다.
    versions={종류: 버전}, 없으면 종류별 최신."""
    versions = versions or {}; out = {}
    for k in PARTS:
        pat = f"__SVC__-qa-abox-{k}-{versions[k]}-*.ttl" if versions.get(k) else f"__SVC__-qa-abox-{k}-v*.ttl"
        files = sorted(glob.glob(os.path.join(ROOT, "model", "version", k, pat)), key=vkey)
        if not files: raise SystemExit(f"{k} abox가 없다: model/version/{k}/{pat}")
        f = files[-1]; out[k] = ("v" + ".".join(map(str, vkey(f))), f)
    return out

def run(data_files):
    out = []
    # 1) Core (pyshacl): sh:sparql 제약은 빼고 실행
    sg = Graph().parse(SHAPES)
    sparqls = [(str(sg.value(c, SH.message)), str(sg.value(c, SH.select))) for _, _, c in sg.triples((None, SH.sparql, None))]
    for s, p, o in list(sg.triples((None, SH.sparql, None))): sg.remove((s, p, o))
    dg = Graph()
    for f in [TBOX] + data_files: dg.parse(f)
    ok, rg, _ = shacl(dg, shacl_graph=sg, ont_graph=None, inference="none", allow_warnings=True)
    for r in rg.subjects(SH.resultSeverity, None):
        tag = "[경고]" if rg.value(r, SH.resultSeverity) == SH.Warning else "[core]"
        out.append(f"{tag} {rg.value(r, SH.focusNode)} {rg.value(r, SH.resultPath) or ''} {rg.value(r, SH.resultMessage)}")
    # 2) SPARQL 규칙 (pyoxigraph)
    st = ox.Store()
    for f in [TBOX] + data_files: st.load(path=f, format=ox.RdfFormat.TURTLE)
    for msg, q in sparqls:
        for b in st.query(q): out.append(f"[sparql] {b['this'].value} {msg}")
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--selftest", action="store_true")
    for k in PARTS: ap.add_argument(f"--{k}", help=f"{k} 버전 (기본: 최신)")
    a = ap.parse_args()
    if a.selftest:
        v = run([os.path.join(ROOT, "model", "fixtures", "invalid.ttl")])
        expect = ["계정 종류(t2:accountRole)", ".env 키 이름", "권한 워크플레이스(t2:workplaceScope)", "점검 계정(t2:testedAs)", "대분류(t2:category1)", "중분류(t2:category2)", "출처 RFP 요구사항", "되돌리기:", "변경 시 확인 기준", "/req/REQ-12 ", "세부 정책이 하나도 없다", "REQ-900 notation이", "refines 요구사항 번호와", "appliesTo",
                  "/do/BadData ", "skos/core#notation", "자기 자신에 의존", "affects를 직접", "UpperCamel", "POL-900-1 __NS__#writes", "chat-button-01 IRI의 화면", "must conform to one or more", "chat-button-01 __NS__#role", "brandAcme 브랜드 관리자"]
        miss = [e for e in expect if not any(e in x for x in v)]
        print(f"selftest: 위반 {len(v)}건 검출, 기대 {len(expect)}종 중 누락 {len(miss)}종")
        for m in miss: print("  누락:", m)
        sys.exit(1 if miss else 0)
    sel = select_abox({k: getattr(a, k) for k in PARTS})
    allv = run([f for _, f in sel.values()])
    v = [x for x in allv if not x.startswith("[경고]")]; w = [x for x in allv if x.startswith("[경고]")]
    print(", ".join(f"{k} {ver}" for k, (ver, _) in sel.items()) + f": 위반 {len(v)}건, 경고 {len(w)}건")
    for x in v + w: print(" ", x)
    sys.exit(1 if v else 0)

if __name__ == "__main__":
    main()
