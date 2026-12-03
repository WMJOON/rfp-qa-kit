"""SERVICE TC 스모크 실행 (화면 모드, 읽기 전용). v0.1.0 이후 TC 형식(정책 ID 열)을 실행한다.

입력: test-case/<빌드>/items/03-1_POLICY-<빌드>-<생성일>.csv(기능 TC), 회사별 기대값은 sitemap abox(model/queries/company-menus.rq) (가장 최근 빌드 또는 --tc)
      화면 요소 locator: model/version/sitemap abox (model/queries/ui-elements.rq)
출력: 같은 폴더에 03_TEST-RESULT-<빌드>-<실행일>.csv, runs/tc-<시각>/ 스크린샷

점검 방식이 '스모크'인 TC만 실행한다.
- 화면 TC: 해당 화면 모드로 경로에 들어가 sitemap abox의 화면 요소가 모두 있는지, 오류 응답이 없는지 본다.
  동작(필터 결과, 계산 값)은 바꾸지 않고 보기만 하므로, 요소 확인만 한 TC는 비고에 '요소 확인'을 적는다.
- 일부 TC는 정책 내용을 직접 확인한다(TC_CHECKS). 저장·삭제·업로드 같은 쓰기 동작은 하지 않는다.
"""
import argparse, csv, glob, os, re, sys, time
from collections import Counter, defaultdict
from datetime import datetime
import pyoxigraph as ox
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from smoke import load_env, launch_browser
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IGNORE = re.compile(r"cloudflareinsights", re.I)
MENU_JS = """()=>{const nav=document.querySelector('aside,nav,[class*=sidebar],[class*=side]');const r=[];let sec='';
nav.querySelectorAll('*').forEach(e=>{if(e.children.length)return;const t=e.textContent&&e.textContent.trim();if(!t)return;
 const a=e.closest('a');if(a)r.push({section:sec,name:t,href:a.getAttribute('href')});else if(!e.closest('button'))sec=t;});return r}"""

def abox_store():
    """tbox + 종류별 최신 abox(requirements·entity·sitemap)를 읽은 그래프. 여러 버전을 섞지 않는다."""
    st = ox.Store(); st.load(path=os.path.join(ROOT, "model/service-qa.tbox.ttl"), format=ox.RdfFormat.TURTLE)
    for k in ("requirements", "entity", "sitemap"):
        fs = glob.glob(os.path.join(ROOT, f"model/version/{k}/SERVICE-qa-abox-{k}-v*.ttl"))
        st.load(path=max(fs, key=lambda p: [int(x) for x in re.findall(r"-v(\d+(?:\.\d+)*)-", p)[0].split(".")]), format=ox.RdfFormat.TURTLE)
    return st

def company_expect():
    """회사별 기대값(메뉴 열림·막힘, 헤더 이름, 과금 목록, 데이터 범위)을 sitemap abox에서 만든다."""
    ck = []
    def item(code, comp, k, path, exp): ck.append({"항목 ID": f"C-{len(ck)+1:03d}", "회사": comp, "회사 코드": code, "점검 항목": k, "경로": path, "기대 결과": exp})
    by = defaultdict(list)
    for b in abox_store().query(open(os.path.join(ROOT, "model/queries/company-menus.rq")).read()):
        by[(b["code"].value, b["company"].value)].append({"screenLabel": b["screenLabel"].value, "path": b["path"].value, "allowed": b["allowed"].value})
    for (code, comp), scrs in sorted(by.items()):
        for s_ in scrs: item(code, comp, f"메뉴: {s_['screenLabel']}", s_["path"], "메뉴에 보이고 화면이 오류 없이 열린다" if s_["allowed"] == "true" else "메뉴에 없고, 주소로 들어가도 막힌다")
        item(code, comp, "헤더 회사 이름", "header", f"헤더에 '{comp}'이(가) 보인다")
        bill = any(s_["path"] == "/billing/" and s_["allowed"] == "true" for s_ in scrs)
        item(code, comp, "과금 회사 목록", "/billing/", "운영자 과금 화면의 회사 목록에 있다" if bill else "운영자 과금 화면의 회사 목록에 없다(의도 확인 필요)")
        for s_ in scrs:
            if s_["allowed"] == "true" and s_["path"] in ("/data-learn/", "/chat/"): item(code, comp, f"데이터 범위: {s_['screenLabel']}", s_["path"], "자기 회사만")
    return ck

def ui_elements():
    """sitemap abox의 화면 요소: {경로: [(id, 이름, locator 정보, 화면 모드 목록)]}"""
    st = abox_store()
    out = defaultdict(list)
    for b in st.query(open(os.path.join(ROOT, "model/queries/ui-elements.rq")).read()):
        g = lambda k: b[k].value if b[k] is not None else ""
        out[g("path")].append((g("id"), g("label"), g("role"), g("name"), g("css"), g("views")))
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tc"); a = ap.parse_args()
    os.chdir(ROOT); load_env()
    tc = a.tc or sorted((f for f in glob.glob("test-case/v*/items/03-1_POLICY-v*.csv")),
                        key=lambda p: [int(x) for x in re.findall(r"\d+", os.path.basename(os.path.dirname(os.path.dirname(p))))])[-1]
    OUT = os.path.dirname(os.path.dirname(os.path.abspath(tc)))  # 결과는 버전 폴더 바로 아래
    rows = list(csv.DictReader(open(tc, encoding="utf-8-sig")))
    # 영향 TC(03-3_IMPACT-TC)는 모두 수동이지만 결과 파일에는 함께 남겨 수동 결과를 적을 수 있게 한다
    for f_ in glob.glob(os.path.join(os.path.dirname(tc), "03-3_IMPACT-TC-*.csv")):
        rows += list(csv.DictReader(open(f_, encoding="utf-8-sig")))
    rows.sort(key=lambda r: r["TC ID"])
    if "정책 ID" not in rows[0]: raise SystemExit(f"{tc}는 v0.0.0 형식이다. script/run_tc_v0.py를 쓴다.")
    smoke = {r["TC ID"]: r for r in rows if r["점검 방식"] == "스모크"}
    T = {r["정책 ID"]: r["TC ID"] for r in rows if r["유형"] == "기능"}  # 정책 ID → 기능 TC ID
    ck = company_expect()  # 회사별 기대값(sitemap abox). 결과는 회사별로 TC 실제 결과에 나온다
    ckres = {}  # 항목 ID -> (결과, 실제 결과)
    login_res = {}  # 계정 ID -> 로그인 결과
    def setc(it, ok, act): ckres[it["항목 ID"]] = ("PASS" if ok else "FAIL", act)
    UI = ui_elements()
    base = os.environ["SERVICE_URL"].rstrip("/"); gap = float(os.environ.get("QA_INTERVAL", 7))
    today = datetime.now().strftime("%Y-%m-%d"); out = f"runs/tc-{datetime.now():%Y%m%d-%H%M%S}"; os.makedirs(out)
    res = {}; seen = {}  # seen[(모드, 경로)] = 방문 결과
    all_errors = []

    def setr(tid, ok, actual, note=""):
        if tid and tid in smoke: res[tid] = ("PASS" if ok else "FAIL", actual, note)

    with sync_playwright() as p:
        b, ctx = launch_browser(p); pg = ctx.new_page()
        net = {"http": [], "console": [], "req": []}
        pg.on("response", lambda r: r.status >= 400 and net["http"].append(f"{r.status} {r.url.replace(base, '')}"))
        pg.on("console", lambda m: m.type == "error" and not IGNORE.search(m.text) and net["console"].append(m.text[:150]))
        pg.on("request", lambda r: net["req"].append(r.url.replace(base, "")))

        def go(path):
            time.sleep(gap); [v.clear() for v in net.values()]
            pg.goto(base + path, wait_until="networkidle", timeout=30000); pg.wait_for_timeout(1200)

        def loc(role, name, css):
            return pg.get_by_role(role, name=name, exact=True) if name else pg.locator(css)

        def check_elements(path, view):
            """화면 요소 존재 확인. 반환 (확인 수, 없는 요소 목록)"""
            els = [e for e in UI.get(path, []) if view in e[5]]
            missing = [f"{e[1]}({e[0]})" for e in els if loc(e[2], e[3], e[4]).count() == 0]
            return len(els), missing

        def visit(view, path, tag):
            try: go(path)
            except Exception as e: seen[(view, path)] = {"err": f"로드 실패 {str(e)[:80]}"}; return seen[(view, path)]
            pg.screenshot(path=f"{out}/{tag}{path.strip('/').replace('/', '_') or 'home'}.png", full_page=True)
            n, miss = check_elements(path, view)
            r = {"n": n, "miss": miss, "http": list(dict.fromkeys(net["http"])), "console": list(dict.fromkeys(net["console"])),
                 "req": list(net["req"]), "signin": "/signin" in pg.url}
            all_errors.extend(f"[{view}] {path} {x}" for x in r["http"] + r["console"])
            seen[(view, path)] = r; return r

        def login(uid=None, pw=None):
            pg.goto(f"{base}/signin/", wait_until="networkidle")
            pg.fill("input[type=text]", uid or os.environ["SERVICE_ID"]); pg.fill("input[type=password]", pw or os.environ["SERVICE_PW"])
            pg.click("button[type=submit]")
            try: pg.wait_for_url(lambda u: "/signin" not in u, timeout=15000); pg.wait_for_load_state("networkidle"); return True
            except Exception: return False

        def logout():
            pg.goto(f"{base}/dashboard/", wait_until="networkidle")
            try: pg.click("#profile", timeout=5000); pg.click("#logout", timeout=5000); pg.wait_for_url(lambda u: "/signin" in u, timeout=10000)
            except Exception: ctx.clear_cookies()

        def menus():
            return [m for m in pg.evaluate(MENU_JS) if m["section"] and m["href"] and m["href"].startswith("/")]

        # ---- 인증·보안: 로그인 전 ----
        anon = b.new_context(); ap_ = anon.new_page(); time.sleep(gap)
        ap_.goto(base + "/data-learn/", wait_until="networkidle"); ap_.wait_for_timeout(1000)
        to_signin = "/signin" in ap_.url
        setr(T.get("POL-007-1"), to_signin, f"로그인 없이 /data-learn/ 열기 → {ap_.url.replace(base, '')}")
        pw_type = ap_.locator("input[type=password]").count() > 0 if to_signin else False
        setr(T.get("POL-009-1"), base.startswith("https://") and pw_type, f"주소 {'HTTPS' if base.startswith('https://') else 'HTTPS 아님'}, 로그인 비밀번호 입력란 {'가려짐(type=password)' if pw_type else '확인 못 함'}")
        anon.close()

        # ---- 서비스 운영자 화면 ----
        ok = login()
        setr(T.get("POL-001-1"), ok and "/dashboard" in pg.url, f"로그인 후 {pg.url.replace(base, '')}" if ok else "로그인 실패")
        login_res["operator01"] = "성공" if ok else "실패"
        if not ok: raise SystemExit("로그인 실패")
        OP = "서비스 운영자 화면"
        companies = pg.locator("#view-pick").evaluate("s=>[...s.options].filter(o=>o.value).map(o=>[o.value,o.text.trim()])")
        hdr_n, hdr_miss = check_elements("header", OP)
        setr(T.get("POL-004-2"), pg.locator("#guide").count() > 0, "이용가이드 버튼 있음" if pg.locator("#guide").count() else "이용가이드 버튼 없음", "요소 확인")
        # 사이드바 접기: 좁은 창에서 메뉴 열기 버튼으로 메뉴가 보이는지
        burger = pg.locator("#burger")
        if burger.count() and burger.is_visible():
            burger.click(); pg.wait_for_timeout(800)
            vis = pg.locator("#drawer a[href], aside a[href], nav a[href]").filter(has_text=re.compile(r"\S")).first.is_visible()
            setr(T.get("POL-005-1"), vis, "메뉴 열기 버튼으로 사이드바 메뉴가 보임" if vis else "메뉴 열기 후에도 메뉴가 보이지 않음")
            pg.keyboard.press("Escape"); pg.wait_for_timeout(500)
            if pg.locator("#drawer").count() and pg.locator("#drawer").is_visible(): pg.goto(base + "/dashboard/", wait_until="networkidle")  # 서랍 닫기
        else:
            vis = pg.locator("aside a[href], nav a[href]").first.is_visible()
            setr(T.get("POL-005-1"), vis, "창이 넓어 사이드바가 펼쳐져 있음(접힘 동작은 확인 못 함)", "창 폭 의존")
        op_menus = menus()
        cnt = Counter(m["section"] for m in op_menus)
        exp_text = smoke.get(T.get("POL-010-1"), {}).get("기대 결과", "")
        exp_n = len(re.findall(r"\d+개", exp_text))
        okm = len(cnt) == exp_n and all(f"{s} {n}개" in exp_text for s, n in cnt.items())
        setr(T.get("POL-010-1"), okm, "메뉴 " + ", ".join(f"{s} {n}개" for s, n in cnt.items()))
        live = {n for _, n in companies}; listed = {x["회사"] for x in ck}
        new_c, gone_c = sorted(live - listed), sorted(listed - live)  # 회사 생성·삭제 감지
        drift = (f" / sitemap abox에 없는 회사(생성?): {', '.join(new_c)}" if new_c else "") + (f" / 목록에서 사라진 회사(삭제?): {', '.join(gone_c)}" if gone_c else "")
        setr(T.get("POL-011-1"), len(companies) > 0 and not drift, f"회사 선택 목록 {len(companies)}개: " + ", ".join(n for _, n in companies) + (drift or " (sitemap abox와 일치)"),
             "회사가 생기거나 없어지면 sitemap abox(View·availableIn)를 패치한다")

        op_paths = sorted({r["경로"] for r in smoke.values() if r["경로"].startswith("/") and "운영자" in r["화면"] and r["경로"] != "/signin/"})
        for path in op_paths: visit(OP, path, "op_")
        billing = seen.get((OP, "/billing/"), {})
        if T.get("POL-070-2") in smoke:
            pre = [u for u in billing.get("req", []) if "/api/billing" in u]
            setr(T.get("POL-070-2"), not pre, "회사 선택 전 과금 요청 없음" if not pre else f"회사 선택 전 요청 {pre[0]} ({', '.join(x for x in billing.get('http', []) if 'billing' in x) or '응답 정상'})")
        go("/billing/")
        cb = pg.get_by_role("combobox", name="회사", exact=True)
        bill_names = cb.evaluate("s=>[...s.options].filter(o=>o.value).map(o=>o.text.trim())") if cb.count() else []
        wrong = []
        for it in [x for x in ck if x["점검 항목"] == "과금 회사 목록"]:
            want = "없다" not in it["기대 결과"]; got = it["회사"] in bill_names
            setc(it, want == got, f"과금 회사 목록에 {'있음' if got else '없음'}"); wrong += [] if want == got else [it["회사"]]
        setr(T.get("POL-070-1"), not wrong, f"과금 회사 목록: {', '.join(bill_names)}" + (f" / abox와 다름: {', '.join(wrong)}" if wrong else " (abox와 일치)"))
        logout()

        # ---- 회사 관리자 화면: 모든 회사를 순회하며 회사별 기대값(sitemap abox)으로 TC를 판정 ----
        brand_menu = {}; first = True; agg = defaultdict(list)  # agg[TC ID] = [(회사, ok, 실제)]
        brand_paths = sorted({r["경로"] for r in smoke.values() if r["경로"].startswith("/") and "워크플레이스 관리자" in r["화면"]})
        for code, name in companies:
            time.sleep(gap)
            if not login(): continue
            pg.select_option("#view-pick", code); pg.wait_for_timeout(2500); pg.wait_for_load_state("networkidle")
            V = f"워크플레이스 관리자 화면: {name}"; mine = [x for x in ck if x["회사 코드"] == code]
            ms = menus(); brand_menu[name] = [m["name"] for m in ms]; hrefs = {m["href"] for m in ms}
            hdr = " ".join(pg.locator("header").inner_text().split())
            agg[T.get("POL-013-1")].append((name, name in hdr, f"헤더 {'표시' if name in hdr else '없음'}"))
            for it in [x for x in mine if x["점검 항목"] == "헤더 회사 이름"]: setc(it, name in hdr, f"헤더: {hdr[:30]}")
            if first:
                # 화면 모드 유지: 다른 메뉴로 옮기고 새로고침해도 같은 회사 메뉴가 유지되는지
                before = sorted(brand_menu[name]); other = next((m["href"] for m in ms if m["href"] != "/data-learn/"), "/data-learn/")
                go(other); pg.reload(wait_until="networkidle"); pg.wait_for_timeout(1000)
                after = sorted(m["name"] for m in menus()); still = not pg.locator("#view-pick").is_visible()
                setr(T.get("POL-012-2"), before == after and still, f"{name}: {other} 이동·새로고침 후 메뉴 {'유지' if before == after else f'바뀜 {after}'}, 화면 모드 {'유지' if still else '운영자로 돌아감'}")
                pg.screenshot(path=f"{out}/brand_header_{code}.png"); first = False
            for it in [x for x in mine if x["점검 항목"].startswith("메뉴: ")]:
                path = it["경로"]; want = "막힌다" not in it["기대 결과"]
                r_ = visit(V, path, f"{code}_")
                opened = not r_.get("err") and not r_.get("signin") and pg.url.replace(base, "").split("?")[0].rstrip("/") == path.rstrip("/") and not any(x.startswith(("403", "404")) for x in r_.get("http", []))
                if want:
                    ok_ = path in hrefs and opened and not r_["http"] and not r_["console"]
                    setc(it, ok_, f"메뉴 {'있음' if path in hrefs else '없음'}, 화면 {'열림' if opened else '안 열림'}" + (f", 오류 {'; '.join((r_['http'] + r_['console'])[:2])}" if r_.get("http") or r_.get("console") else ""))
                else:
                    ok_ = path not in hrefs and not opened
                    setc(it, ok_, f"메뉴 {'있음' if path in hrefs else '없음'}, 주소 접근 {'열림' if opened else '막힘'} ({pg.url.replace(base, '')})")
                agg[T.get("POL-014-1")].append((name, ok_, f"{it['점검 항목']} {'일치' if ok_ else '불일치'}"))
                if want and path == "/data-learn/":
                    bad = [t for t in ("FAQ등록", "데이터 업로드", "삭제") if pg.get_by_role("button", name=t, exact=True).count()]
                    sel = pg.get_by_role("combobox", name="워크플레이스", exact=True)
                    sel = sel if sel.count() else pg.locator("main select, [class*=content] select").first
                    opts = sel.evaluate("s=>[...s.options].filter(o=>o.value).map(o=>o.text.trim())") if sel.count() else []
                    ok_ = not bad and opts == [name]
                    for x in [x for x in mine if x["점검 항목"].startswith("데이터 범위") and x["경로"] == path]: setc(x, ok_, f"쓰기 버튼 {bad or '없음'}, 회사 선택 목록 {opts or '없음'}")
                    agg[T.get("POL-023-1")].append((name, ok_, f"쓰기 버튼 {bad or '없음'}, 목록 {opts or '없음'}"))
                if want and path == "/chat/":
                    c = pg.get_by_role("combobox", name="고객사", exact=True)
                    n = c.evaluate("s=>[...s.options].filter(o=>o.value).map(o=>o.text.trim())") if c.count() else []
                    ok_ = n == [name]
                    for x in [x for x in mine if x["점검 항목"].startswith("데이터 범위") and x["경로"] == path]: setc(x, ok_, f"고객사 목록 {n or '없음'}")
            logout()
        # ---- 워크플레이스 관리자 계정: 전환 없음, 운영자 전용 메뉴·주소 막힘, 권한 있는 워크플레이스만 ----
        wid, wpw = os.environ.get("SERVICE_WP_ID", ""), os.environ.get("SERVICE_WP_PW", "")
        brand_ok = {x["경로"] for x in ck if x["점검 항목"].startswith("메뉴: ") and "막힌다" not in x["기대 결과"]}
        op_only = sorted({m["href"] for m in op_menus} - brand_ok)  # 어느 회사에도 허용되지 않은 운영자 전용 메뉴
        all_names = {n for _, n in companies}
        if not (wid and wpw):
            for k in ("POL-015-1", "POL-015-2", "POL-015-3"):
                if T.get(k) in smoke: res[T[k]] = ("미실행", "워크플레이스 관리자 계정 정보 없음(.env SERVICE_WP_ID·SERVICE_WP_PW)", "")
            login_res["workplace_admin01"] = "미실행(.env 미등록)"
        else:
            time.sleep(gap); WA = "워크플레이스 관리자"
            wok = login(wid, wpw); login_res["workplace_admin01"] = "성공" if wok else "실패"
            if not wok:
                for k in ("POL-015-1", "POL-015-2", "POL-015-3"): setr(T.get(k), False, "워크플레이스 관리자 로그인 실패")
            else:
                pg.screenshot(path=f"{out}/wa_dashboard.png", full_page=True)
                pick = pg.locator("#view-pick"); can_switch = pick.count() > 0 and pick.is_visible()
                hrefs = {m["href"] for m in menus()}; leak = sorted(hrefs & set(op_only))
                setr(T.get("POL-015-1"), not can_switch and not leak, f"회사 전환 {'있음' if can_switch else '없음'}, 운영자 전용 메뉴 {leak or '없음'}, 보이는 메뉴 {sorted(hrefs)}")
                opened = []
                for path in op_only[:3]:  # 샘플 3개
                    r_ = visit(WA, path, "wa_")
                    if not r_.get("err") and not r_.get("signin") and pg.url.replace(base, "").split("?")[0].rstrip("/") == path.rstrip("/") and not any(x.startswith(("403", "404")) for x in r_.get("http", [])): opened.append(path)
                setr(T.get("POL-015-2"), not opened, f"운영자 전용 주소 {len(op_only[:3])}개 시도: " + (f"열림 {opened}" if opened else "모두 막힘"))
                lists = {}
                if "/data-learn/" in hrefs:
                    go("/data-learn/"); s_ = pg.get_by_role("combobox", name="워크플레이스", exact=True)
                    s_ = s_ if s_.count() else pg.locator("main select, [class*=content] select").first
                    lists["데이터 학습"] = s_.evaluate("s=>[...s.options].filter(o=>o.value).map(o=>o.text.trim())") if s_.count() else []
                if "/chat/" in hrefs:
                    go("/chat/"); c_ = pg.get_by_role("combobox", name="고객사", exact=True)
                    lists["채팅 테스트"] = c_.evaluate("s=>[...s.options].filter(o=>o.value).map(o=>o.text.trim())") if c_.count() else []
                bad = {k: v for k, v in lists.items() if not v or not set(v) <= all_names or (len(all_names) > 1 and set(v) == all_names)}
                setr(T.get("POL-015-3"), bool(lists) and not bad, "; ".join(f"{k} {v or '없음'}" for k, v in lists.items()) or "데이터 학습·채팅 테스트 메뉴 없음",
                     "권한 워크플레이스 목록은 개발 측 확인 필요. 운영자 목록의 일부이고 전체가 아닌지만 판정")
                logout()
        for tid, lst in agg.items():
            fails = [f"{c}: {a}" for c, o, a in lst if not o]
            setr(tid, not fails, f"{len(lst)}건 모두 일치({len({c for c, _, _ in lst})}개 회사)" if not fails else " / ".join(fails[:4]))
        b.close()

    # ---- 화면 TC: 요소·오류 판정 ----
    special = set(res)
    for tid, r in smoke.items():
        if tid in special or not r["경로"].startswith("/"): continue
        views = ([OP] if "운영자" in r["화면"] else []) + ([v for (v, p) in seen if v != OP and p == r["경로"] and not (seen[(v, p)].get("signin") or seen[(v, p)].get("err"))] if "워크플레이스 관리자" in r["화면"] else [])
        parts, ok = [], True
        for v in views:
            s = seen.get((v, r["경로"]))
            if not s: parts.append(f"{v} 미방문"); ok = False; continue
            if s.get("err") or s.get("signin"): parts.append(f"{v}: {s.get('err') or '로그인 화면으로 이동'}"); ok = False; continue
            e = s["http"] + s["console"]; ok &= not s["miss"] and not e
            parts.append(f"{v.replace('워크플레이스 관리자 화면', '워크플레이스')}: 요소 {s['n'] - len(s['miss'])}/{s['n']}" + (f", 없음 {', '.join(s['miss'][:3])}" if s["miss"] else "") + (f", 오류 {'; '.join(e[:2])}" if e else ""))
        setr(tid, ok, " / ".join(parts), "요소 확인(동작은 수동)")
    if T.get("POL-006-1") in smoke:
        u = list(dict.fromkeys(x for x in all_errors if not x.startswith("[워크플레이스 관리자]")))  # 막힌 주소 접근의 403 등은 기대 동작이라 제외
        setr(T.get("POL-006-1"), not u, "방문한 모든 화면에서 오류 응답·스크립트 오류 없음(Cloudflare Insights 제외)" if not u else "; ".join(u[:4]))

    ver = rows[0]["TC 버전"]; dst = os.path.join(OUT, f"03_TEST-RESULT-{ver}-{today}.csv")
    with open(dst, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader()
        for r in rows:
            k, act, note = res.get(r["TC ID"], ("미실행", "수동 점검 대상" if r["점검 방식"] == "수동" else "자동 점검 미구현", ""))
            r["결과"], r["실제 결과"] = k, act
            if note: r["비고"] = note
            if k != "미실행": r["점검일"] = today
            w.writerow(r)
    # 테스트 계정 목록(02_ACCOUNT): 빌드가 만든 목록에 로그인 결과·점검일을 채운다
    af = sorted(glob.glob(os.path.join(OUT, f"02_ACCOUNT-{ver}-*.csv")))
    if af:
        acc = list(csv.DictReader(open(af[-1], encoding="utf-8-sig")))
        for a_ in acc:
            if a_["계정 ID"] in login_res: a_["로그인 결과"], a_["점검일"] = login_res[a_["계정 ID"]], today
        with open(af[-1], "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(acc[0].keys())); w.writeheader(); w.writerows(acc)
        print(af[-1], {a_["계정 ID"]: a_["로그인 결과"] or "미실행" for a_ in acc})
    fails = [(k, v) for k, v in ckres.items() if v[0] == "FAIL"]
    print(f"회사별 기대값 {len(ck)}건 중 불일치 {len(fails)}건")
    for k, (s_, act) in fails: print(" ", next(x["회사"] + " " + x["점검 항목"] for x in ck if x["항목 ID"] == k), act)

if __name__ == "__main__":
    main()
