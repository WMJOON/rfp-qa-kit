"""SERVICE 사이트맵 조사 (화면 모드): 운영자 화면 + 회사 관리자 화면(회사별) 사이드바·헤더 구조 수집."""
import os, sys, json, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # service-qa 루트
from smoke import load_env, launch_browser
from playwright.sync_api import sync_playwright
load_env(); base=os.environ["SERVICE_URL"].rstrip("/"); gap=float(os.environ.get("QA_INTERVAL",7))
out="runs/sitemap"; os.makedirs(out, exist_ok=True)
JS="""()=>{const nav=document.querySelector('aside,nav,[class*=sidebar],[class*=side]')||document.body;
const items=[];let sec='';
nav.querySelectorAll('*').forEach(e=>{if(e.children.length)return;const t=e.innerText&&e.innerText.trim();if(!t)return;
 const a=e.closest('a');if(a){items.push({section:sec,name:t,href:a.getAttribute('href')});}
 else if(!e.closest('button'))sec=t;});
const hdr=document.querySelector('header,[class*=header],[class*=topbar]');
return {url:location.pathname,title:document.title,items,
 header:hdr?hdr.innerText.replace(/\\s+/g,' ').slice(0,300):'',
 headerHtml:hdr?hdr.outerHTML.slice(0,1500):''}}"""
res={}
def login(pg):
    pg.goto(f"{base}/signin/", wait_until="networkidle")
    pg.fill("input[type=text]",os.environ["SERVICE_ID"]); pg.fill("input[type=password]",os.environ["SERVICE_PW"])
    pg.click("button[type=submit]"); pg.wait_for_url(lambda u:"/signin" not in u); pg.wait_for_load_state("networkidle")
with sync_playwright() as p:
    b,ctx=launch_browser(p); pg=ctx.new_page()
    login(pg)
    res["운영자"]=pg.evaluate(JS); pg.screenshot(path=f"{out}/operator.png")
    opts=pg.locator("#view-pick").evaluate("s=>[...s.options].filter(o=>o.value).map(o=>[o.value,o.text])")
    for v,t in opts:
        time.sleep(gap)
        if not pg.locator("#view-pick").is_visible():
            # 회사 화면에서는 로그아웃해야 운영자 화면으로 돌아간다
            pg.click("#profile"); pg.click("#logout"); pg.wait_for_url(lambda u:"/signin" in u)
            time.sleep(gap); login(pg)
        if not pg.locator("#view-pick").is_visible():
            res[f"{t}:복귀실패"]=pg.evaluate(JS); pg.screenshot(path=f"{out}/stuck_{v}.png"); break
        pg.select_option("#view-pick", v); pg.wait_for_timeout(2500); pg.wait_for_load_state("networkidle")
        res[t]=pg.evaluate(JS); pg.screenshot(path=f"{out}/company_{v}.png")
        # 운영자 화면으로 돌아가는 컨트롤 탐색
        res[t]["back_controls"]=pg.locator("button, a").evaluate_all("els=>els.map(e=>e.innerText.trim()).filter(t=>/운영자|돌아|복귀|나가기|해제/.test(t))")
    b.close()
json.dump(res, open(f"{out}/sitemap.json","w"), ensure_ascii=False, indent=1)
for k,v in res.items():
    print("==",k,v["url"],"| header:",v["header"][:150], "| back:",v.get("back_controls"))
    for i in v["items"]: print("   ",i["section"],"/",i["name"],i["href"])
