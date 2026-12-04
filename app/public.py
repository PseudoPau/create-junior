"""Stateless, sample-only public app. Each request restores only its own browser data.

No local project directory, AI configuration or remote-reference endpoint is exposed.
The existing domain routers execute inside a temporary, context-local store.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import UUID
import zlib

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from starlette.middleware.gzip import GZipMiddleware

from app.workbench import api, exports
from app.workbench.domain_flow import create_domain_router
from app.workbench.model_import import router as import_router
from app.workbench.models import FitSuggestion, Project
from app.workbench.review_api import create_review_router
from app.workbench.runtime import request_data, request_store
from app.workbench.store import WorkbenchStore

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
MAX_BYTES = 3 * 1024 * 1024
UUID_PATTERN = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
FILE_PATTERN = re.compile(
    rf"(?:warehouse\.json|workbench/(?:context\.json|profile\.json|{UUID_PATTERN}/"
    rf"(?:project\.json|proposal\.json|versions/[1-9][0-9]*\.json|proposals/{UUID_PATTERN}\.json|exports/[1-9][0-9]*/manifest\.json)))"
)
PROJECT_PATH = rf"/projects/{UUID_PATTERN}"
READ_PATHS = re.compile(
    rf"(?:/projects|/profile|/context|/warehouse|{PROJECT_PATH}(?:/(?:motion|review|package|checks|inspection|baseline|proposal|versions|design-runs|exports(?:/[1-9][0-9]*(?:/(?:download|pdf))?)?|modules/[a-zA-Z0-9_.-]+/comparison))?)"
)
WRITE_PATHS = re.compile(
    rf"(?:/projects|/projects/import|/demos/(?:cafe-chair|ps2026|ps2026-folding|studio-chair)|/warehouse(?:/{UUID_PATTERN})?|/context|"
    rf"{PROJECT_PATH}(?:/(?:motion-design|baseline|profile|confirm|interaction|restore/[1-9][0-9]*|demo-fit|exports|"
    rf"review/(?:start|confirm|prepare-production|accept-current)|review/boards/[a-zA-Z0-9_.-]+/edit-preview|"
    rf"proposal/(?:accept|dismiss)|proposal/{UUID_PATTERN}/redesign|"
    rf"modules/[a-zA-Z0-9_.-]+/(?:edit-preview|batch-edit-preview|fit-preview|fit-apply)|"
    rf"joints/[a-zA-Z0-9_.-]+/(?:accept|pair-preview)))?)"
)

domain_app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
domain_app.include_router(api.router)
domain_app.include_router(exports.router)
domain_app.include_router(import_router)
domain_app.include_router(create_domain_router(lambda: api.workbench_store))
domain_app.include_router(create_review_router(lambda: api.workbench_store))

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
if (PUBLIC / "static").exists():
    app.mount("/static", StaticFiles(directory=PUBLIC / "static"), name="static")


@app.get("/")
def index():
    return FileResponse(PUBLIC / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/editor")
def editor():
    return FileResponse(PUBLIC / "editor.html", headers={"Cache-Control": "no-cache"})


@app.get("/api/health")
def health():
    return {"status": "ok", "mode": "public-demo", "storage": "browser", "live_ai": False}


def check_complexity(value):
    if not isinstance(value, dict):
        return
    for project in (value, value.get("patch", {})):
        if not isinstance(project, dict):
            continue
        parts = project.get("parts", [])
        if not isinstance(parts, list) or len(parts) > 48:
            raise HTTPException(413, "在线体验最多支持 48 个板件，请导出后在本地继续。")
        if sum(len(part.get("features", [])) for part in parts if isinstance(part, dict)) > 240:
            raise HTTPException(413, "在线体验的加工特征过多，请导出后在本地继续。")
        if any(len(part.get("outline_mm") or []) > 64 or len(part.get("plane_cuts") or []) > 8
               for part in parts if isinstance(part, dict)):
            raise HTTPException(413, "在线体验的轮廓过于复杂，请在本地继续。")


def restore_files(root, snapshot):
    if not isinstance(snapshot, dict) or len(snapshot) > 180:
        raise HTTPException(413, "在线项目资料过多，请下载模型后在本地继续。")
    for name, value in snapshot.items():
        if not isinstance(name, str) or FILE_PATTERN.fullmatch(name) is None:
            raise HTTPException(422, "项目文件不符合在线体验格式。")
        check_complexity(value)
        if name.endswith("/project.json") or "/versions/" in name:
            project = Project.model_validate(value)
            if project.id != name.split("/")[1]:
                raise HTTPException(422, "项目编号与资料不一致。")
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def collect_files(root):
    snapshot = {}
    for path in root.rglob("*.json"):
        name = path.relative_to(root).as_posix()
        if FILE_PATTERN.fullmatch(name) is None:
            continue
        value = json.loads(path.read_text(encoding="utf-8"))
        # The same deterministic projections are rebuilt from the frozen revision.
        if name.endswith("/manifest.json"):
            value.pop("package_snapshot", None)
        if name.endswith("proposal.json") or "/proposals/" in name:
            value.pop("package_preview", None)
        snapshot[name] = value
    return snapshot


def restore_projections(store, path):
    match = re.fullmatch(rf"/projects/({UUID_PATTERN})/exports/([1-9][0-9]*)(?:/(download|pdf))?", path)
    if match:
        project_id, revision, binary = match.groups()
        directory = store.directory(project_id)
        manifest = directory / "exports" / revision / "manifest.json"
        if not manifest.exists():
            return
        frozen = Project.model_validate_json((directory / "versions" / f"{revision}.json").read_bytes())
        project = frozen.model_dump(mode="json")
        package = api.build_package({**project, "export_revision": frozen.revision})
        package["status"] = "ready"
        record = json.loads(manifest.read_bytes())
        record["package_snapshot"] = package
        store.atomic_json(manifest, record)
        if binary:
            from app.workbench.vector_pdf import drawing_pdf
            pdf = drawing_pdf(project, package)
            exports.atomic_bytes(manifest.parent / "drawings.pdf", pdf)
            if binary == "download":
                document = exports.package_html(project, package)
                exports.atomic_bytes(manifest.parent / "package.zip", exports.archive_bytes(project, package, pdf, document))
    match = re.fullmatch(rf"/projects/({UUID_PATTERN})/proposal", path)
    if match:
        project_id = match.group(1)
        proposal_file = store.directory(project_id) / "proposal.json"
        if proposal_file.exists():
            proposal = json.loads(proposal_file.read_bytes())
            project = store.load(project_id).model_dump(mode="json")
            proposal["package_preview"] = api.build_package({**project, **proposal.get("patch", {})})
            store.atomic_json(proposal_file, proposal)


def demo_fit(store, project_id, body):
    from app.workbench.store import RevisionConflict
    project = store.load(project_id)
    if body.get("expected_revision") != project.revision:
        raise RevisionConflict("设计已更新，请重新读取当前版本。")
    modules = project.model_dump(mode="json")["modules"]
    if not modules:
        return project.model_dump(mode="json")
    # A clearly labelled recorded scenario, never represented as live AI inference.
    module = modules[0]
    six_board = {"seat", "back", "side_left", "side_right", "foot_left", "foot_right"}
    if {part.id for part in project.parts} == six_board:
        module["suggestions"] = [FitSuggestion(
            key=key, value=value, reason="案例预设调整，用于体验预览与部分采用；不是对身体数据的实时 AI 分析。",
            anthropometry=module["anthropometry"], source="demo",
        ).model_dump(mode="json") for key, value in (("seat_height_mm", 430), ("seat_width_mm", 420))]
    module["notes"] = "公开案例使用预设建议；连接自己的 AI 后可进行个性化分析。"
    return store.change(project_id, project.revision, {"modules": modules}).model_dump(mode="json")


async def dispatch(client, store, action):
    if not isinstance(action, dict):
        raise HTTPException(422, "无效操作。")
    path, method = action.get("path", ""), action.get("method", "GET")
    if not isinstance(path, str) or len(path) > 600 or not isinstance(method, str):
        raise HTTPException(422, "无效操作地址。")
    parsed = urlsplit(path)
    if parsed.scheme or parsed.netloc or parsed.fragment or ".." in parsed.path or "%" in parsed.path:
        raise HTTPException(422, "无效操作地址。")
    path = parsed.path
    if method == "GET" and path == "/ai/status":
        return {"status": 200, "data": {"public_demo": True, "mode": "none", "provider": "none", "ready": False,
            "label": "公开案例 · 使用预置结果", "configured": {}, "model": "", "base_url": ""}}
    allowed = READ_PATHS if method == "GET" else WRITE_PATHS
    if method not in {"GET", "POST", "PUT", "PATCH", "DELETE"} or allowed.fullmatch(path) is None:
        return {"status": 403, "data": {"detail": "公开版提供案例体验。上传自己的参考或连接 AI，请下载后在本地继续。"}}
    body = action.get("body")
    check_complexity(body)
    if path.endswith("/design-runs"):
        return {"status": 200, "data": {"runs": [], "active": None}}
    if path.endswith("/demo-fit"):
        return {"status": 200, "data": demo_fit(store, path.split("/")[2], body or {})}
    if method == "POST" and path.endswith("/exports"):
        current = store.load(path.split("/")[2])
        restore_projections(store, path + "/" + str(current.revision))
    restore_projections(store, path)
    response = await client.request(method, "/api/workbench" + action["path"], json=body) if body is not None else await client.request(method, "/api/workbench" + action["path"])
    media = response.headers.get("content-type", "application/json")
    if "application/json" in media:
        data = response.json()
        # Never expose a server's data directory through an error or status field.
        return {"status": response.status_code, "data": data}
    return {"status": response.status_code, "binary": base64.b64encode(response.content).decode("ascii"), "media": media}


@app.post("/api/demo")
async def demo(request: Request):
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_BYTES:
            raise HTTPException(413, "在线项目过大，请下载模型后在本地继续。")
    if request.headers.get("content-encoding") == "gzip":
        try:
            decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
            raw = decoder.decompress(raw, MAX_BYTES + 1)
            if len(raw) > MAX_BYTES or decoder.unconsumed_tail or not decoder.eof:
                raise ValueError()
        except (zlib.error, ValueError):
            raise HTTPException(413, "在线项目过大或格式无效。") from None
    try:
        envelope = json.loads(raw)
        if not isinstance(envelope, dict):
            raise ValueError()
        actions = envelope.get("actions", [])
        if not isinstance(actions, list) or not 1 <= len(actions) <= 12:
            raise ValueError()
        with TemporaryDirectory(prefix="junior-demo-") as folder:
            root = Path(folder)
            restore_files(root, envelope.get("snapshot", {}))
            store = WorkbenchStore(root / "workbench")
            store_token, data_token = request_store.set(store), request_data.set(root)
            try:
                responses = []
                async with AsyncClient(transport=ASGITransport(app=domain_app), base_url="http://junior.internal") as client:
                    for action in actions:
                        try:
                            responses.append(await dispatch(client, store, action))
                        except HTTPException as error:
                            responses.append({"status": error.status_code, "data": {"detail": error.detail}})
                        except FileNotFoundError:
                            responses.append({"status": 404, "data": {"detail": "找不到这个浏览器保存的项目或版本。"}})
                        except (ValueError, ValidationError):
                            responses.append({"status": 422, "data": {"detail": "项目或操作不符合当前模型定义，请刷新后重试。"}})
                mutated = any(action.get("method", "GET") != "GET" for action in actions)
                result = {"responses": responses}
                if mutated:
                    updated = collect_files(root)
                    if len(updated) > 180 or len(json.dumps(updated, ensure_ascii=False).encode()) > MAX_BYTES - 20000:
                        raise HTTPException(413, "在线项目记录已达到容量上限，本次修改没有保存。请导出模型后在本地继续。")
                    result["snapshot"] = updated
                return JSONResponse(result, headers={"Cache-Control": "no-store"})
            finally:
                request_store.reset(store_token)
                request_data.reset(data_token)
    except HTTPException:
        raise
    except (ValueError, ValidationError, TypeError, KeyError):
        raise HTTPException(422, "在线项目格式无效，请导出已有模型后重新打开案例。") from None
