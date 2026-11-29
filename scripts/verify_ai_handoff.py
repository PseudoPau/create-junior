"""Browser acceptance for the AI preparation room and editor handoff.

Run against a live local server:
    CREATE_JUNIOR_VERIFY_BASE=http://127.0.0.1:8000 uv run python scripts/verify_ai_handoff.py
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request


BASE = os.getenv("CREATE_JUNIOR_VERIFY_BASE", "http://127.0.0.1:8000")


def request(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"content-type": "application/json"} if body is not None else {}
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


def fit_project() -> dict:
    demo = request("POST", "/api/workbench/demos/cafe-chair")
    project = request("POST", f"/api/workbench/projects/{demo['project']['id']}/proposal/accept", {
        "expected_revision": demo["project"]["revision"],
        "proposal_id": demo["proposal"]["id"],
        "accept_connections": False,
    })
    project = request("POST", f"/api/workbench/projects/{project['id']}/baseline", {
        "expected_revision": project["revision"],
    })
    modules = project["modules"]
    support = next(module for module in modules if module["kind"] == "support")
    body = support["anthropometry"]
    source_ids = [project["references"][0]["id"]]
    support["suggestions"] = [
        {"key": "seat_height_mm", "value": 430, "reason": "让双脚更自然落地",
         "source_ids": source_ids, "anthropometry": body},
        {"key": "seat_width_mm", "value": 430, "reason": "为坐姿保留活动余量",
         "source_ids": source_ids, "anthropometry": body},
    ]
    return request("PUT", f"/api/workbench/projects/{project['id']}", {
        "expected_revision": project["revision"], "patch": {"modules": modules},
    })


def main() -> int:
    from playwright.sync_api import sync_playwright

    project = fit_project()
    errors: list[str] = []
    checks = 0

    def expect(condition: bool, message: str) -> None:
        nonlocal checks
        checks += 1
        if not condition:
            raise AssertionError(message)
        print(f"  ok {checks:02d}  {message}")

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            cdp = page.context.new_cdp_session(page)
            cdp.send("Runtime.enable")
            cdp.on("Runtime.exceptionThrown", lambda event: errors.append(
                "cdp " + json.dumps(event, ensure_ascii=False)))
            page.on("pageerror", lambda error: errors.append(
                f"{error}\n{getattr(error, 'stack', '')}"))
            page.on("console", lambda message: errors.append(
                f"console {message.type}: {message.text} @ {message.location}")
                if message.type == "error" else None)
            page.goto(f"{BASE}/#step=F3&project={project['id']}", wait_until="networkidle")
            page.wait_for_selector("#viewport canvas", timeout=5000)

            expect(page.inner_text("#step-title") == "这些地方更适合你", "适己直接展示整批建议")
            expect(page.locator(".fit-row").count() == 2, "两项建议在同一列表中")
            expect(page.locator(".fit-row input:checked").count() == 1, "安全项默认采用，改款项默认保留原值")
            expect(page.locator(".stage-option").count() == 2, "AI 准备间只有复原和适己")

            page.locator(".fit-row").filter(has_text="座宽").locator("input").check()
            expect(page.locator(".fit-row input:checked").count() == 2, "用户可以主动加入改款建议")
            page.get_by_role("button", name="预览 2 项调整").click()
            page.wait_for_selector(".fit-preview-list")
            expect(page.inner_text("#step-title") == "先看整体，再决定采用", "整批变化先进入一次预览")
            expect(page.locator(".fit-preview-list .data-row").count() == 2, "预览保留每项前后值")
            expect("改款" in page.inner_text("#step-body"), "超出保型范围的批量预览明确标记改款")

            page.get_by_role("button", name="采用 2 项", exact=True).click()
            page.wait_for_selector(".handoff-paths")
            expect(page.inner_text("#step-title") == "这版设计准备好了", "适己完成后先明确选择下一条路径")
            expect(page.locator(".handoff-path").count() == 2, "同时保留编辑与直接生产两条出口")
            page.get_by_role("button", name="进入编辑器").click()
            page.wait_for_url("**/editor?project=**")
            page.wait_for_selector("#viewport canvas")
            expect(page.url.endswith("project=" + project["id"]), "采用后进入同一项目的编辑器")
            expect("v5" in page.inner_text("#project-meta"), "整批适己只生成一个采用版本")

            page.locator("#tree .row").filter(has_text="座板").first.click()
            page.get_by_role("link", name="让 AI 调整所选").click()
            page.wait_for_url("**/#step=R5&project=**")
            page.wait_for_selector("#step-title")
            expect(page.inner_text("#step-title") == "让 AI 调整当前设计", "编辑器可以回到 AI 调整当前版本")
            expect("座板" in page.inner_text(".target-context"), "编辑器选中对象被带回 AI 上下文")
            expect("source=editor" in page.url, "AI 调整保留返回编辑器语义")

            page.goto(f"{BASE}/#step=F8&project={project['id']}", wait_until="networkidle")
            page.wait_for_selector(".handoff-paths")
            page.get_by_role("button", name="继续准备生产").click()
            page.wait_for_function("""() => document.querySelector('#step-title')?.textContent === 'AI 已整理好第一版做法'
                || !document.querySelector('#step-error')?.hidden""", timeout=30000)
            production_title = page.inner_text("#step-title")
            production_error = page.inner_text("#step-error") if page.locator("#step-error").is_visible() else ""
            expect(production_title == "AI 已整理好第一版做法",
                   f"认可 AI 结果后可以继续怎么做（当前：{production_title}；{production_error}）")
            expect(page.inner_text("#stage-nav .stage-name") == "怎么做", "生产准备使用独立的怎么做/加工包层级")
            expect("v6" in page.inner_text("#save-status"), "进入生产准备时一次接受当前整批尺寸")
            expect(not errors, "浏览器无脚本异常")
            browser.close()
    except Exception as error:
        print(f"\nFAIL  {error}")
        if errors:
            print("Browser errors:")
            for message in errors:
                print(f"  - {message}")
        return 1

    print(f"\nPASS  {checks} AI handoff checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
