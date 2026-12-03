"""context-memory: 중요한 결정·변경 이유·추적 이슈 기록 (정본 context-memory/records.ttl).

add     기록 추가
search  버전 데이터셋(--dataset)·단어·종류로 찾기. 빌드 데이터셋이면 구성 abox 기록까지 함께 찾는다.
check   필수 항목 점검
"""
import argparse, datetime, os, re, sys
import pyoxigraph as ox

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REC = os.path.join(ROOT, "context-memory", "records.ttl")
REG = os.path.join(ROOT, "model", "version", "dataset-registry.ttl")
BASE = "__REPO_URL__/blob/main/"
DS = "__NS__/dataset/"
P = "PREFIX dcterms:<http://purl.org/dc/terms/> PREFIX skos:<http://www.w3.org/2004/02/skos/core#> PREFIX prov:<http://www.w3.org/ns/prov#> PREFIX cm:<__NS__/memory/> "
HEAD = """@prefix cm:      <__NS__/memory/> .
@prefix ds:      <__NS__/dataset/> .
@prefix dcterms: <http://purl.org/dc/terms/> .
@prefix skos:    <http://www.w3.org/2004/02/skos/core#> .
@prefix prov:    <http://www.w3.org/ns/prov#> .
@prefix xsd:     <http://www.w3.org/2001/XMLSchema#> .

@prefix owl:     <http://www.w3.org/2002/07/owl#> .

# __SVC__ QA context-memory (정본). 기록 기준은 context-memory/README.md.
# 스키마 model/context-memory.tbox.ttl, 규칙(SHACL) model/context-memory.shapes.ttl. 검증: python3 script/memory.py check

<__NS__/memory/records> a owl:Ontology ;
    owl:imports <__NS__/memory> .
"""
esc = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')

def store():
    st = ox.Store()
    st.load(path=REC, format=ox.RdfFormat.TURTLE)
    st.load(path=REG, format=ox.RdfFormat.TURTLE, base_iri=BASE)
    return st

def add(a):
    if not os.path.exists(REC): open(REC, "w").write(HEAD)
    today = datetime.date.today().strftime("%Y%m%d")
    n = len(re.findall(rf"^cm:CM-{today}-\d+ ", open(REC).read(), re.M)) + 1
    rid = f"CM-{today}-{n:02d}"
    for d in a.dataset or []:
        if not store().query(f"ASK {{ <{DS}{d}> ?p ?o }}"): sys.exit(f"레지스트리에 없는 데이터셋 {d}")
    L = [f"\ncm:{rid} a prov:Entity ;", f'    dcterms:type "{a.type}" ;', f'    dcterms:date "{datetime.date.today()}"^^xsd:date ;',
         f'    dcterms:title "{esc(a.title)}"@ko ;', f'    dcterms:description "{esc(a.reason)}"@ko']
    if a.dataset: L[-1] += " ;"; L.append("    dcterms:relation " + " , ".join(f"ds:{d}" for d in a.dataset))
    if a.ref: L[-1] += " ;"; L.append("    dcterms:references " + " , ".join(f'"{esc(r)}"' for r in a.ref))
    if a.type == "issue": L[-1] += " ;"; L.append('    skos:editorialNote "open"')
    open(REC, "a").write("\n".join(L) + " .\n"); print(rid)

def search(a):
    st = store(); f = []
    if a.dataset:
        f.append(f"""{{ ?r dcterms:relation <{DS}{a.dataset}> }} UNION {{ <{DS}{a.dataset}> prov:wasDerivedFrom ?src . ?r dcterms:relation ?src }}""")
    if a.type: f.append(f'FILTER(?type = "{a.type}")')
    if a.open: f.append('?r skos:editorialNote "open"')
    if a.keyword: f.append(f'FILTER(CONTAINS(LCASE(CONCAT(STR(?title), " ", STR(?desc))), LCASE("{esc(a.keyword)}")))')
    q = P + f"""SELECT ?r ?type ?date ?title ?desc (GROUP_CONCAT(DISTINCT STRAFTER(STR(?rel), "/dataset/"); separator=", ") AS ?rels)
      (GROUP_CONCAT(DISTINCT ?ref; separator=", ") AS ?refs) ?status ?repl WHERE {{
      ?r a prov:Entity ; dcterms:type ?type ; dcterms:date ?date ; dcterms:title ?title ; dcterms:description ?desc .
      OPTIONAL {{ ?r dcterms:relation ?rel }} OPTIONAL {{ ?r dcterms:references ?ref }}
      OPTIONAL {{ ?r skos:editorialNote ?status }} OPTIONAL {{ ?r dcterms:isReplacedBy ?repl }}
      {' '.join(f)} }} GROUP BY ?r ?type ?date ?title ?desc ?status ?repl ORDER BY DESC(?date) ?r"""
    rows = list(st.query(q))
    for b in rows:
        g = lambda k: b[k].value if b[k] is not None else ""
        print(f"{g('r').split('/')[-1]} [{g('type')}{'/' + g('status') if g('status') else ''}] {g('date')} {g('title')}")
        print(f"    이유: {g('desc')}")
        if g("rels"): print(f"    버전: {g('rels')}")
        if g("refs"): print(f"    참조: {g('refs')}")
        if g("repl"): print(f"    대체: {g('repl').split('/')[-1]}")
    print(f"({len(rows)}건)")

def shacl(files):
    """model/context-memory.tbox.ttl + shapes로 SHACL 검증. 레지스트리를 함께 읽어 dcterms:relation 대상을 확인한다."""
    import rdflib, pyshacl
    g = rdflib.Graph()
    for f in ["model/repo.tbox.ttl", "model/context-memory.tbox.ttl", "model/version/dataset-registry.ttl"] + files:
        g.parse(os.path.join(ROOT, f), publicID=BASE)
    sg = rdflib.Graph().parse(os.path.join(ROOT, "model/context-memory.shapes.ttl"))
    _, rg, _ = pyshacl.validate(g, shacl_graph=sg)
    SH = rdflib.Namespace("http://www.w3.org/ns/shacl#")
    return sorted({f"{rg.value(r, SH.focusNode)} {rg.value(r, SH.resultPath) or ''} {rg.value(r, SH.resultMessage)}" for r in rg.subjects(SH.focusNode, None)})

def check(a):
    if a.selftest:
        v = shacl(["model/fixtures/context-memory-invalid.ttl"])
        bad = ["CM-1", "CM-20261203-90", "CM-20261203-91", "CM-20261203-92"]
        miss = [b for b in bad if not any(b + " " in x for x in v)]
        print(f"context-memory selftest: 위반 {len(v)}건, 기대 {len(bad)}개 중 누락 {len(miss)} {miss}"); sys.exit(1 if miss else 0)
    bad = shacl(["context-memory/records.ttl"])
    print(f"context-memory 점검(SHACL): 위반 {len(bad)}건"); [print(" ", x) for x in bad]; sys.exit(1 if bad else 0)

def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("add"); p.add_argument("--type", required=True, choices=["decision", "change", "issue"])
    p.add_argument("--title", required=True); p.add_argument("--reason", required=True)
    p.add_argument("--dataset", nargs="*", help="관련 버전 데이터셋 (예시: sitemap-v0.1.0 build-v0.1.0)"); p.add_argument("--ref", nargs="*")
    p = sp.add_parser("search"); p.add_argument("--dataset"); p.add_argument("--keyword"); p.add_argument("--type"); p.add_argument("--open", action="store_true")
    p = sp.add_parser("check"); p.add_argument("--selftest", action="store_true")
    a = ap.parse_args(); {"add": add, "search": search, "check": check}[a.cmd](a)

if __name__ == "__main__":
    main()
