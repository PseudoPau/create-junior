from fastapi.testclient import TestClient

from app.main import app


def test_workshop_shell_and_static_assets_are_served():
    client = TestClient(app)

    page = client.get("/")
    css = client.get("/static/studio.css")
    js = client.get("/static/studio.js")

    assert page.status_code == 200
    assert all(f'id="{view}"' in page.text for view in (
        "studio", "stage-nav", "step-body", "step-actions", "viewport", "drawing-view"
    ))
    assert 'type="module" src="/static/studio.js' in page.text
    assert 'src="/static/app.js' not in page.text
    assert 'role="alert"' in page.text
    assert css.status_code == 200 and "text/css" in css.headers["content-type"]
    assert js.status_code == 200 and "api/workbench" in js.text
    assert "点选两点测量距离" not in js.text
    assert "measure-readout" not in js.text
    assert "FLOW_STAGES=['复原','适己','怎么做','加工包']" in js.text
    assert "PRODUCTION_STAGES" not in js.text
    assert "batch-edit-preview" in js.text
    assert "review/prepare-production" in js.text
    assert "继续准备生产" in js.text
    assert 'class="workspace-mode-switch"' in page.text
    assert "AI 准备间" in page.text


def test_editor_shell_and_assets_are_served():
    client = TestClient(app)

    page = client.get("/editor")
    css = client.get("/static/editor.css")
    js = client.get("/static/editor.js")

    assert page.status_code == 200
    assert all(f'id="{element}"' in page.text for element in (
        "editor", "tree", "viewport", "right-body", "toolbar", "empty"
    ))
    assert 'type="module" src="/static/editor.js' in page.text
    assert css.status_code == 200 and "text/css" in css.headers["content-type"]
    assert js.status_code == 200 and "WorkshopViewport" in js.text and "api/workbench" in js.text
    assert 'data-tool="inspect"' in page.text
    assert 'data-tool="measure"' not in page.text
    assert "/inspection" in js.text and "__editorInspection" in js.text
    assert "新建板件" in js.text and "复制选中" in js.text
    assert "当前版本不会把任意表面点击当作制造尺寸" in js.text
    assert "让 AI 调整" in page.text
    assert "source: 'editor'" in js.text
    assert 'class="workspace-mode-switch"' in page.text
    assert "experience_checks" in js.text and "pass: '通过'" in js.text and "pending: '待补充'" in js.text
    assert "常用材质" in js.text and "应用到选中板件" in js.text


def test_both_workspaces_share_settings_and_editor_has_collapsible_inspector():
    client = TestClient(app)
    studio = client.get("/").text
    editor = client.get("/editor").text
    settings = client.get("/static/settings-panel.js")
    settings_css = client.get("/static/settings-panel.css")
    assert all("/static/settings-panel.css" in page for page in (studio, editor))
    assert settings.status_code == 200
    assert "createSettingsPanel" in settings.text
    assert settings_css.status_code == 200
    assert 'id="inspector-toggle"' in editor
