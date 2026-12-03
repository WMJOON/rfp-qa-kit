"""저장소 구조 점검: directory.ttl 선언과 실제 파일(git 추적 + 새 파일)을 대조한다.

- 선언됐는데 없는 항목
- 어느 선언에도 속하지 않는 파일 (.gitignore 대상은 제외)
- requires로 가리킨 항목이 없는 경우
- 빌드 폴더 고정 구조(slot·optionalSlot, {v} = 빌드 버전): 이전 빌드(legacy 선언에 걸리는 폴더)를 뺀 모든
  test-case/v*/ 폴더는 slot마다 파일이 정확히 1개, optionalSlot은 0개 이상이고, 그 밖의 파일이 없어야 한다.
"""
import fnmatch, os, re, subprocess, sys
import pyoxigraph as ox

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
Q = """PREFIX dcterms:<http://purl.org/dc/terms/> PREFIX skos:<http://www.w3.org/2004/02/skos/core#>
SELECT ?x ?path ?type ?req WHERE { ?x skos:notation ?path ; dcterms:type ?type OPTIONAL { ?x dcterms:requires ?req } }"""

def main():
    st = ox.Store(); st.load(path=os.path.join(ROOT, "directory.ttl"), format=ox.RdfFormat.TURTLE)
    decl = {}; reqs = []
    for b in st.query(Q):
        decl[b["x"].value] = (b["path"].value, b["type"].value)
        if b["req"] is not None: reqs.append((b["x"].value, b["req"].value))
    files = subprocess.run(["git", "-C", ROOT, "ls-files", "--cached", "--others", "--exclude-standard"], capture_output=True, text=True).stdout.split()
    files = [f for f in files if os.path.exists(os.path.join(ROOT, f))]
    out = []
    plain = {x: (p, t) for x, (p, t) in decl.items() if "{v}" not in p}
    slots = {x: (p, t) for x, (p, t) in decl.items() if "{v}" in p and t in ("slot", "optionalSlot")}
    for x, (p, t) in plain.items():
        if t == "directory" and p != "./" and not os.path.isdir(os.path.join(ROOT, p)): out.append(f"없는 디렉토리 {p}")
        if t == "file" and not os.path.isfile(os.path.join(ROOT, p)): out.append(f"없는 파일 {p}")
        if t == "files" and not any(fnmatch.fnmatch(f, p) for f in files): out.append(f"해당 파일이 하나도 없음 {p}")
    pats = [p for p, t in plain.values() if t in ("file", "files")]
    legacy = [p for p, t in plain.values() if t == "files" and p.startswith("test-case/")]
    builds = sorted({m.group(1) for f in files for m in [re.match(r"test-case/(v[0-9.]+)/", f)] if m})
    slot_pats = []
    for v in builds:
        if any(fnmatch.fnmatch(f, p) for p in legacy for f in files if f.startswith(f"test-case/{v}/")): continue  # 이전 빌드
        for x, (p, t) in slots.items():
            pv = p.replace("{v}", v); slot_pats.append(pv); n = sum(fnmatch.fnmatch(f, pv) for f in files)
            if t == "slot" and n != 1: out.append(f"고정 구조 위반 {pv}: {n}개(정확히 1개여야 함)")
    out += [f"선언되지 않은 파일 {f}" for f in files if not any(fnmatch.fnmatch(f, p) for p in pats + slot_pats)]
    out += [f"requires 대상 없음 {x} → {r}" for x, r in reqs if r not in decl]
    print(f"구조 점검: 선언 {len(decl)}건, 파일 {len(files)}개, 빌드 폴더 {len(builds)}개, 문제 {len(out)}건")
    for o in out: print(" ", o)
    sys.exit(1 if out else 0)

if __name__ == "__main__":
    main()
