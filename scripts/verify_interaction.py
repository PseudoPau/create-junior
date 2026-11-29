"""Task-level interaction smoke test for the chair-scope editor.

Run against a live local server:
    .venv/bin/python scripts/verify_interaction.py

It uses two projects on purpose:
- CAFE CHAIR exercises the editable path (size/undo/drag/hole/check/cut).
- PS 2026 is a reference reconstruction and also exercises the honest refusal
  when a dimension has no verified association, plus docs/package/delivery.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request

BASE = os.getenv("CREATE_JUNIOR_VERIFY_BASE", "http://127.0.0.1:8000")


def post(path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else b""
    headers = {"content-type": "application/json"} if body is not None else {}
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def create_cafe() -> str:
    demo = post("/api/workbench/demos/cafe-chair")
    project = demo["project"]
    post(f"/api/workbench/projects/{project['id']}/proposal/accept",
         {"expected_revision": project["revision"], "proposal_id": demo["proposal"]["id"], "accept_connections": False})
    return project["id"]


def create_ps() -> str:
    return post("/api/workbench/demos/ps2026")["id"]


def main() -> int:
    from playwright.sync_api import sync_playwright

    cafe_id = create_cafe()
    ps_id = create_ps()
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
            page.on("pageerror", lambda error: errors.append(str(error)))

            def open_project(project_id: str) -> None:
                page.goto(f"{BASE}/editor?project={project_id}", wait_until="networkidle")
                page.wait_for_selector("#viewport canvas")
                time.sleep(1.5)

            def revision() -> str:
                return page.inner_text("#project-meta").split("·")[0].strip()

            def size_inputs():
                return page.locator("#right-body .property-input[data-axis]")

            # ---- CAFE: editable happy path -------------------------------------
            open_project(cafe_id)
            expect(page.title().startswith("Junior"), "编辑器页能打开")
            expect(page.locator("#tree .row").count() >= 7, "对象树有分组后的板件和连接")
            start = revision()
            view_before = page.evaluate("() => window.__editorViewport.captureView()")
            page.locator("#tree .row").filter(has_text="座板").first.click(); time.sleep(0.4)
            expect(page.inner_text("#right-title") == "属性", "选中座板出现属性面板")
            expect(size_inputs().count() == 3, "尺寸有长/宽/厚三个输入")
            view_after = page.evaluate("() => window.__editorViewport.captureView()")
            expect(view_before == view_after, "单击选择不跳镜头")
            selection = page.evaluate("""() => {
              const viewport = window.__editorViewport;
              const selected = viewport.meshes.find(mesh => mesh.userData.partId === viewport.selectedId);
              const other = viewport.meshes.find(mesh => mesh.userData.partId !== viewport.selectedId);
              return {selected: selected.material.opacity, other: other.material.opacity};
            }""")
            expect(selection["selected"] == 1 and selection["other"] < 1, "选中板件完整高亮，其他板件弱化")

            original_part_count = int(page.inner_text("#left-count").split()[0])
            page.locator('[data-tool="advanced"]').click(); time.sleep(0.3)
            page.get_by_role("button", name="复制选中").click(); time.sleep(0.5)
            expect(page.inner_text("#right-title") == "预览修改", "复制板件先进入预览")
            expect("标记为改款" in page.inner_text("#right-body"), "结构改动明确说明改款语义")
            page.get_by_role("button", name="采用修改").click(); time.sleep(1.5)
            expect(int(page.inner_text("#left-count").split()[0]) == original_part_count + 1, "采用后复制板件写入新版本")
            expect("_copy" in page.evaluate("() => window.__editorViewport.selectedId"), "复制后选中新板件")
            page.locator('[data-action="delete"]').click(); time.sleep(0.4)
            page.get_by_role("button", name="采用修改").click(); time.sleep(1.5)
            expect(int(page.inner_text("#left-count").split()[0]) == original_part_count, "删除复制件后恢复板件数量")
            start = revision()
            page.locator("#tree .row").filter(has_text="座板").first.click(); time.sleep(0.4)

            size_inputs().nth(1).fill(str(float(size_inputs().nth(1).input_value()) + 2))
            size_inputs().nth(1).press("Enter"); time.sleep(1.5)
            expect(page.inner_text("#right-title") == "预览修改", "尺寸修改先进入预览")
            expect(revision() == start, "预览不改变版本")
            page.get_by_role("button", name="取消").click(); time.sleep(0.6)
            expect(revision() == start, "取消后版本不变")
            page.get_by_label("宽", exact=True).wait_for()

            width_input = page.get_by_label("宽", exact=True)
            width_input.fill(str(float(width_input.input_value()) + 2))
            width_input.press("Enter"); time.sleep(1.5)
            page.get_by_role("button", name="采用修改").click(); time.sleep(1.5)
            adopted = revision()
            expect(adopted != start, "采用尺寸后版本递增")
            page.locator("#undo-button").click(); time.sleep(1.5)
            expect(revision() != adopted, "撤销会生成恢复版本")
            page.locator("#redo-button").click(); time.sleep(1.5)
            expect(revision() not in (start, adopted), "重做继续生成版本")

            page.locator("#tree .row").filter(has_text="座板").first.click(); time.sleep(0.4)
            page.locator('[data-tool="translate"]').click(); time.sleep(0.3)
            page.evaluate("""() => {
              const viewport = window.__editorViewport;
              viewport.setSelection('seat'); viewport.setTool('translate');
              viewport.transform.object.position.x += 8; viewport.commitTransform();
            }""")
            time.sleep(1.2)
            expect(page.inner_text("#right-title") == "预览修改", "拖拽后先进入预览")
            expect("拖动到" in page.inner_text("#right-body"), "拖拽预览显示位置")
            page.get_by_role("button", name="取消").click(); time.sleep(0.6)

            page.locator("#tree .row").filter(has_text="座板").first.click(); time.sleep(0.4)
            feature_details = page.locator("#right-body details.inspector-disclosure").filter(has_text="孔槽 / 加工特征")
            feature_details.locator(":scope > summary").click()
            feature_details.locator("details > summary").first.click()
            hole = feature_details.locator("[data-hole][data-hole-field='u_mm']").first
            hole.wait_for(state="visible")
            hole.fill(str(float(hole.input_value()) + 1))
            page.get_by_role("button", name="预览孔槽参数").click(); time.sleep(1.2)
            expect(page.inner_text("#right-title") == "预览修改", "孔位修改先进入预览")
            page.get_by_role("button", name="取消").click(); time.sleep(0.6)

            page.locator("#tree .row").filter(has_text="侧立板").first.click(); time.sleep(0.5)
            expect(page.inner_text("#right-sub") == "2 个对象", "对称板件分组选中并进入多选面板")
            expect(page.evaluate("() => window.__editorViewport.highlightIds.size") == 2, "视口同时高亮对称板件")

            page.locator("#tree .row").filter(has_text="座板—侧立板").click(); time.sleep(0.6)
            expect(page.get_by_role("button", name="整体", exact=True).count() == 1, "连接面板有整体/局部/拆开三态")
            expect(page.evaluate("() => window.__editorViewport.hardwareData.length") > 0, "编辑器视口已接入真实五金实例")
            page.get_by_role("button", name="局部", exact=True).click(); time.sleep(0.7)
            expect(page.evaluate("() => window.__editorViewport.jointGroup.mode") == "local", "局部模式聚焦当前连接")
            expect(page.evaluate("() => window.__editorViewport.hardwareObjects.filter(item => item.visible).length") > 0, "局部模式显示对应五金")
            page.get_by_role("button", name="拆开", exact=True).click(); time.sleep(0.7)
            expect(page.evaluate("() => window.__editorViewport.exploded"), "拆开模式分离板件与五金")

            expect(page.locator('[data-tool="measure"]').count() == 0, "不再暴露不可靠的自由测量")
            page.locator('[data-tool="inspect"]').click(); time.sleep(0.3)
            page.locator("#tree .row").filter(has_text="座板").first.click(); time.sleep(0.5)
            expect(page.inner_text("#right-title") == "检查", "检查工具进入只读尺寸检查")
            expect(page.evaluate("() => window.__editorInspection?.parts?.length > 0"), "尺寸检查读取后端投影")
            expect("可靠尺寸" in page.inner_text("#right-body"), "板件检查显示可靠局部尺寸")
            expect("斜切面距离暂不显示" in page.inner_text("#right-body"), "斜切板件明确隐藏不可靠距离")
            expect("局部尺寸" in page.inner_text("#measure-hud"), "视口提示尺寸来自局部几何")
            page.keyboard.press("Escape"); time.sleep(0.3)
            expect(not page.locator("#measure-hud").is_visible(), "Esc 退出检查工具")

            page.locator('[data-action="check"]').click(); time.sleep(1.5)
            expect(page.inner_text("#right-title") == "检查", "检查按钮打开检查面板")
            expect("structural_coverage" in page.inner_text("#right-body"), "检查包含覆盖边界")
            page.locator("#cut-button").click(); time.sleep(1.5)
            expect(page.inner_text("#right-title") == "开料", "开料按钮打开整板排板")
            expect(page.locator("#right-body svg").count() >= 1, "开料页有整板 SVG")

            # ---- PS: honest refusal + package path -----------------------------
            open_project(ps_id)
            page.locator("#tree .row").filter(has_text="座板").first.click(); time.sleep(0.4)
            width_input = page.get_by_label("宽", exact=True)
            width_input.fill(str(float(width_input.input_value()) + 2))
            width_input.press("Enter"); time.sleep(1.5)
            expect("尚无已验证的尺寸关联" in page.inner_text("#right-body"), "无关联尺寸给出可行动的错误，不假装预览")
            expect(revision() == "v1", "拒绝修改时不写版本")

            page.locator('[data-action="check"]').click(); time.sleep(1.5)
            expect(page.inner_text("#right-title") == "检查", "PS 参考模型可运行检查")
            page.locator("#docs-button").click(); time.sleep(1.2)
            expect(page.inner_text("#right-title") == "文档", "文档按钮打开版本列表")
            page.get_by_role("button", name="生成当前版本加工包").click(); time.sleep(4)
            expect(page.locator("#right-body a").count() >= 2, "生成后出现 PDF / ZIP 链接")

            page.reload(wait_until="networkidle"); page.wait_for_selector("#viewport canvas"); time.sleep(1.2)
            delivery = page.locator("#right-body select[aria-label='交付方式']")
            delivery.select_option("kit")
            time.sleep(1.5)
            expect(delivery.input_value() == "kit", "交付方式切到 kit 并保持")
            expect(revision() != "v1", "交付方式写入新版本")

            expect(not errors, "浏览器无脚本异常")
            browser.close()
    except Exception as error:
        print(f"\nFAIL  {error}")
        return 1

    print(f"\nPASS  {checks} interaction checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
