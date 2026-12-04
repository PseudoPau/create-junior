"""Browser acceptance for the real workbench's parametric pin-slot mechanism."""
import json
import os
from pathlib import Path
import time
from playwright.sync_api import sync_playwright


def ready(page, expression):
    deadline=time.monotonic()+60
    while time.monotonic()<deadline:
        if page.evaluate(expression): return
        page.wait_for_timeout(100)
    raise AssertionError(expression)


def main():
    base=os.getenv("CREATE_JUNIOR_VERIFY_BASE", "http://127.0.0.1:8033")
    output=Path(os.getenv("CREATE_JUNIOR_QA_DIR", "/private/tmp/junior-motion-qa"));output.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(channel="chrome")
        page=browser.new_page(viewport={"width":1440,"height":960})
        errors=[];page.on("pageerror",lambda error:errors.append(str(error)))
        page.goto(base+"/editor?sample=ps2026-folding")
        page.wait_for_selector("#motion-progress",timeout=60000)
        ready(page,"window.__editorMotion?.parts.length===19")
        page.screenshot(path=str(output/"folding-open.png"))
        start=page.evaluate("window.__editorMotion")
        # Actual pointer interaction with the displayed range, not a scene mutation.
        box=page.locator("#motion-progress").bounding_box()
        page.mouse.move(box["x"]+5,box["y"]+box["height"]/2);page.mouse.down()
        page.mouse.move(box["x"]+box["width"]*.5,box["y"]+box["height"]/2,steps=15);page.mouse.up()
        mid=page.evaluate("window.__editorMotion")
        assert .4<mid["progress"]<.6 and mid["travel"]>90
        assert mid["parts"]!=start["parts"]
        page.screenshot(path=str(output/"folding-mid.png"))
        page.get_by_role("button",name="收合",exact=True).click()
        end=page.evaluate("window.__editorMotion")
        assert end["progress"]==1 and end["travel"]>140
        page.screenshot(path=str(output/"folding-closed.png"))
        page.get_by_role("button",name="保存姿态",exact=True).click()
        ready(page,"document.getElementById('save-status').textContent.includes('v2')")
        url=page.url;page.reload();page.wait_for_selector("#motion-progress")
        ready(page,"window.__editorMotion?.progress===1")
        page.get_by_role("button",name="展开",exact=True).click()
        page.get_by_role("button",name="播放",exact=True).click();page.wait_for_timeout(1200)
        assert 0<page.evaluate("window.__editorMotion.progress")<1
        page.get_by_role("button",name="暂停",exact=True).click()
        page.get_by_role("button",name="展开",exact=True).click()
        page.get_by_label("机构座宽",exact=True).fill("420")
        page.get_by_label("机构座深",exact=True).fill("400")
        page.get_by_label("机构座高",exact=True).fill("480")
        page.get_by_role("button",name="更新构造并保存",exact=True).click()
        ready(page,"document.getElementById('save-status').textContent.includes('v3')")
        ready(page,"window.__editorMotion.parts.find(p=>p.id==='seat').size_mm[0]===420")
        page.get_by_label("导槽上限",exact=True).fill("200")
        page.get_by_role("button",name="保存机构参数",exact=True).click()
        page.get_by_text("运动范围超出导槽",exact=False).first.wait_for()
        assert "v3" in page.locator("#save-status").inner_text()
        page.get_by_label("导槽上限",exact=True).fill("380")
        page.get_by_role("button",name="保存机构参数",exact=True).click()
        ready(page,"document.getElementById('save-status').textContent.includes('v4')")
        page.get_by_role("button",name="收合",exact=True).click()
        page.get_by_role("button",name="保存姿态",exact=True).click()
        ready(page,"document.getElementById('save-status').textContent.includes('v5')")
        page.reload();page.wait_for_selector("#motion-progress")
        ready(page,"window.__editorMotion?.progress===1")
        assert page.evaluate("window.__editorMotion.parts.find(p=>p.id==='seat').size_mm[2]")==400
        page.get_by_role("button",name="生成加工包",exact=True).click()
        assert page.get_by_role("button",name="机构制造条件尚未验证",exact=True).is_disabled()
        assert not errors, errors
        (output/"result.json").write_text(json.dumps(dict(base=base,project_url=url,errors=errors,checks=["pointer drag","closed-loop movement","play/pause","pose reload","parametric regeneration","slot limits rejection","version persistence","manufacturing gate"]),ensure_ascii=False,indent=2))
        browser.close()
    print("Motion acceptance passed: drag, folding/sliding, playback, edits, reload, limit rejection, manufacturing gate")


if __name__=="__main__":main()
