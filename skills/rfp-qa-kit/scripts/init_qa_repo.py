"""새 서비스용 QA 저장소를 rfp-qa-kit 템플릿으로 만든다.

사용: python3 init_qa_repo.py <대상 폴더> --code ACME --name "애크미" --ns https://example.com/acme/qa \
        --repo-url https://github.com/<계정>/acme-qa --site-url https://admin.example.com
- code: 파일명·식별자에 쓰는 영문 코드(대문자). 소문자는 tbox 파일명에 쓴다.
- name: 문서에 보이는 한국어 서비스 이름.
- ns: RDF 네임스페이스 기준 IRI(끝에 / 없이).
- repo-url: 저장소 주소(아직 없으면 예정 주소). site-url: 점검할 관리자 화면 주소.
--venv: 저장소 안에 .venv를 만들고 requirements.txt를 설치해 그 Python으로 점검한다. --browser를 더하면 Playwright Chromium도 설치한다(TC 실행용).
템플릿(시작용 abox 포함)을 복사하며 자리표시자를 바꾸고, git 저장소·훅을 켠 뒤 첫 빌드와 점검을 돌린다. 커밋은 하지 않는다.
"""
import argparse, datetime, os, subprocess, sys

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("dest")
    for o in ("--code", "--name", "--ns", "--repo-url", "--site-url"): ap.add_argument(o, required=True)
    ap.add_argument("--venv", action="store_true", help="저장소 안에 .venv를 만들고 의존성을 설치한다")
    ap.add_argument("--browser", action="store_true", help="--venv와 함께: Playwright Chromium 설치")
    a = ap.parse_args()
    dest = os.path.abspath(a.dest)
    if os.path.exists(dest) and os.listdir(dest): sys.exit(f"대상 폴더가 비어 있지 않다: {dest}")
    subs = {"__REPO_URL__": a.repo_url.rstrip("/"), "__SITE_URL__": a.site_url.rstrip("/"), "__NS__": a.ns.rstrip("/"),
            "__SVC__": a.code.upper(), "__svc__": a.code.lower(), "__NAME__": a.name, "__DATE__": datetime.date.today().isoformat()}
    fill = lambda s: [s := s.replace(k, v) for k, v in subs.items()][-1]
    src = os.path.join(KIT, "template")
    for d, _, fs in os.walk(src):
        out = os.path.join(dest, fill(os.path.relpath(d, src))); os.makedirs(out, exist_ok=True)
        for f in fs:
            data = open(os.path.join(d, f), "rb").read()
            try: data = fill(data.decode("utf-8")).encode("utf-8")
            except UnicodeDecodeError: pass
            target = os.path.join(out, fill(f)); open(target, "wb").write(data)
            os.chmod(target, os.stat(os.path.join(d, f)).st_mode)
    run = lambda *c: subprocess.run(c, cwd=dest, check=True)
    run("git", "init", "-q", "-b", "main"); run("git", "config", "core.hooksPath", ".githooks")
    py = sys.executable
    if a.venv:
        run(sys.executable, "-m", "venv", ".venv"); py = os.path.join(dest, ".venv", "bin", "python3")
        run(py, "-m", "pip", "install", "-q", "--upgrade", "pip"); run(py, "-m", "pip", "install", "-q", "-r", "requirements.txt")
        if a.browser: run(py, "-m", "playwright", "install", "chromium")
    run(py, "script/build_qa.py")  # 검증(validate) 포함
    run(py, "script/brief.py")
    run(py, "script/validate.py", "--selftest")
    run("sh", ".githooks/pre-commit")  # 구조·모델·저장소 관리 데이터·기록 점검
    print(f"완료: {dest}. 커밋은 하지 않았다." + (" 가상환경: source .venv/bin/activate." if a.venv else "") + " 다음: .env.example을 .env로 복사해 계정을 넣고, SKILL.md 순서대로 RFP부터 채운다.")

if __name__ == "__main__":
    main()
