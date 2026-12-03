"""저장소 관리 데이터(directory.ttl, model/version/dataset-registry.ttl)를
model/repo.tbox.ttl + model/repo.shapes.ttl로 검증한다. --selftest는 위반 예시가 모두 걸리는지 본다."""
import argparse, os, sys
import rdflib, pyshacl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "__REPO_URL__/blob/main/"
DATA = ["directory.ttl", "model/version/dataset-registry.ttl"]  # 기록은 script/memory.py check

def run(files):
    g = rdflib.Graph(); g.parse(os.path.join(ROOT, "model/repo.tbox.ttl"))
    for f in files: g.parse(os.path.join(ROOT, f), publicID=BASE)
    sg = rdflib.Graph().parse(os.path.join(ROOT, "model/repo.shapes.ttl"))
    ok, rg, _ = pyshacl.validate(g, shacl_graph=sg)
    SH = rdflib.Namespace("http://www.w3.org/ns/shacl#")
    return sorted({f"{rg.value(r, SH.focusNode)} {rg.value(r, SH.resultPath) or ''} {rg.value(r, SH.resultMessage)}" for r in rg.subjects(SH.focusNode, None)})

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--selftest", action="store_true"); a = ap.parse_args()
    if a.selftest:
        v = run(["model/fixtures/repo-invalid.ttl"])
        bad = ["dir/Bad_Name", "dir/noLabel", "entity-latest", "sitemap-v0.9"]
        miss = [b for b in bad if not any(b in x for x in v)]
        print(f"selftest: 위반 {len(v)}건, 기대 {len(bad)}개 항목 중 누락 {len(miss)} {miss}"); sys.exit(1 if miss else 0)
    v = run(DATA)
    print(f"저장소 관리 데이터 검증: 위반 {len(v)}건"); [print(" ", x) for x in v]; sys.exit(1 if v else 0)

if __name__ == "__main__":
    main()
