"""Walk the built public app without mocking any backend response."""
from pathlib import Path
import os
import json
import time

from playwright.sync_api import sync_playwright


def wait_for_state(page, expression):
    # Poll through the browser protocol; wait_for_function uses eval, blocked by
    # the production Content Security Policy.
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if page.evaluate(expression):
            return
        page.wait_for_timeout(100)
    raise TimeoutError(f"Page state did not become ready: {expression}")


def main():
    base = os.getenv("CREATE_JUNIOR_VERIFY_BASE", "http://127.0.0.1:8032")
    output = Path(os.getenv("CREATE_JUNIOR_QA_DIR", "/private/tmp/junior-release-qa"))
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.getenv("CREATE_JUNIOR_BROWSER_CHANNEL") or None)
        page = browser.new_page(viewport={"width": 1440, "height": 960}, accept_downloads=True)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(60000)
        page.goto(base + "/?sample=cafe-chair&ready=1")
        page.get_by_role("button", name="预览尺寸修改", exact=True).wait_for()
        assert page.locator('.workspace-mode-switch [aria-current="page"]').inner_text() == 'AI'
        assert page.get_by_role("button", name="采用这版，进入适己", exact=True).count() == 0
        from urllib.parse import parse_qs, urlsplit
        ready_id = parse_qs(urlsplit(page.url).fragment)["project"][0]
        quick_width = page.get_by_label("宽 · mm", exact=True)
        edited_width = float(quick_width.input_value()) + 2
        quick_width.fill(str(edited_width))
        page.get_by_role("button", name="预览尺寸修改", exact=True).click()
        page.wait_for_timeout(500)
        if page.get_by_role("button", name="作为改款预览", exact=True).count():
            page.get_by_role("button", name="作为改款预览", exact=True).click()
        page.get_by_role("button", name="采用修改", exact=True).click()
        wait_for_state(page, "document.getElementById('viewport').dataset.revision==='3'")
        page.goto(base + "/#step=R4&project=" + ready_id)
        page.get_by_role("button", name="预览尺寸修改", exact=True).wait_for()
        assert float(page.get_by_label("宽 · mm", exact=True).input_value()) == edited_width
        print("CAFE ready entry: AI mode → direct edit → preview/adopt → reload passed", flush=True)
        page.goto(base + "/?sample=cafe-chair")
        page.get_by_role("button", name="采用这版，进入适己", exact=True).click()
        page.get_by_role("button", name="查看示例适己建议", exact=True).click()
        page.wait_for_selector(".fit-row")
        assert page.locator(".fit-row").count() == 2
        width = page.locator(".fit-row").filter(has_text="座宽").locator("input")
        width.check()
        width.uncheck()
        page.get_by_role("button", name="预览 1 项调整", exact=True).click()
        page.get_by_role("button", name="采用 1 项", exact=True).click()
        page.get_by_role("button", name="进入编辑器", exact=False).click()
        wait_for_state(page, "window.__editorViewport?.meshes.length===6")
        project_url = page.url
        page.locator("#tree .row").filter(has_text="座板").first.click()
        page.wait_for_selector("#right-body .property-input[data-axis]")
        dimension = page.locator("#right-body .property-input[data-axis]").first
        before = dimension.input_value()
        dimension.fill(str(float(before) + 5))
        dimension.press("Enter")
        wait_for_state(page, "['预览修改','需要决定'].includes(document.getElementById('right-title')?.textContent)")
        if page.locator("#right-title").inner_text() == "需要决定":
            page.get_by_role("button", name="作为改款预览", exact=True).click()
        page.get_by_role("button", name="取消", exact=True).click()
        page.wait_for_timeout(250)
        page.reload()
        wait_for_state(page, "window.__editorViewport?.meshes.length===6")
        page.locator("#tree .row").filter(has_text="座板").first.click()
        assert float(page.locator("#right-body .property-input[data-axis]").first.input_value()) == float(before)
        page.get_by_role("button", name="生成加工包", exact=True).click()
        page.get_by_role("button", name="以当前设计生成加工包", exact=True).click()
        link = page.get_by_role("link", name="下载 ZIP", exact=True).first
        link.wait_for(state="visible")
        with page.expect_download(timeout=90000) as download:
            link.click()
        download.value.save_as(output / "cafe-online.zip")
        with page.expect_download(timeout=90000) as download:
            page.get_by_role("link", name="PDF", exact=True).first.click()
        download.value.save_as(output / "cafe-online.pdf")
        page.screenshot(path=str(output / "cafe-editor.png"))
        print("CAFE: sample → partial fit → editor → preview/cancel → reload → PDF/ZIP passed", flush=True)

        page.goto(base + "/editor?sample=studio-chair")
        wait_for_state(page, "window.__editorViewport?.meshes.length===17")
        page.screenshot(path=str(output / "studio-chair-editor.png"))
        page.get_by_role("button", name="生成加工包", exact=True).click()
        page.get_by_role("button", name="以当前设计生成加工包", exact=True).click()
        page.get_by_role("link", name="下载 ZIP", exact=True).first.wait_for(state="visible")
        with page.expect_download(timeout=90000) as download:
            page.get_by_role("link", name="PDF", exact=True).first.click()
        download.value.save_as(output / "studio-online.pdf")
        page.reload()
        wait_for_state(page, "window.__editorViewport?.meshes.length===17")
        page.locator("#mode-ai").click()
        page.wait_for_selector("#step-body")
        assert "找不到" not in page.locator("#step-error").inner_text()
        assert not errors, errors
        print(json.dumps({"passed": True, "cafe_project": project_url, "screenshots_and_downloads": str(output), "page_errors": errors}, ensure_ascii=False))
        browser.close()


if __name__ == "__main__":
    main()
