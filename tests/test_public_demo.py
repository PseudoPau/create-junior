"""Public sessions never share files, configuration or server-side projects."""
import base64
from concurrent.futures import ThreadPoolExecutor
import gzip
from io import BytesIO
import json
from zipfile import ZipFile

from fastapi.testclient import TestClient
import pytest

from app.public import app


class Browser:
    def __init__(self):
        self.client = TestClient(app)
        self.snapshot = {}

    def call(self, path, method="GET", body=None):
        action = {"path": path, "method": method}
        if body is not None:
            action["body"] = body
        response = self.client.post("/api/demo", json={"snapshot": self.snapshot, "actions": [action]})
        assert response.status_code == 200, response.text
        envelope = response.json()
        self.snapshot = envelope.get("snapshot", self.snapshot)
        return envelope["responses"][0]

    def cafe(self):
        result = self.call("/demos/cafe-chair", "POST")["data"]
        project, proposal = result["project"], result["proposal"]
        response = self.call(f"/projects/{project['id']}/proposal/accept", "POST", {
            "expected_revision": project["revision"], "proposal_id": proposal["id"], "accept_connections": False})
        assert response["status"] == 200, response
        return response["data"]


def test_retired_easy_chair_case_is_not_available():
    browser = Browser()
    assert browser.call("/demos/ps2026", "POST")["status"] == 403


def test_public_clients_cannot_see_each_others_projects_or_inventory():
    first, second = Browser(), Browser()
    project = first.cafe()
    assert len(first.call("/projects")["data"]) == 1
    assert second.call("/projects")["data"] == []
    assert second.call(f"/projects/{project['id']}")["status"] == 404
    assert first.call("/warehouse", "POST", {"name": "我的板材"})["status"] == 200
    assert len(first.call("/warehouse")["data"]["items"]) == 1
    assert second.call("/warehouse")["data"]["items"] == []


def test_concurrent_public_requests_keep_their_own_store():
    def run(name):
        browser = Browser()
        project = browser.call("/projects", "POST", {"name": name})["data"]
        browser.call("/warehouse", "POST", {"name": name})
        assert browser.call("/projects")["data"][0]["name"] == name
        assert browser.call("/warehouse")["data"]["items"][0]["name"] == name
        return project["id"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = list(pool.map(run, ["A", "B", "C", "D"]))
    assert len(set(ids)) == 4


@pytest.mark.parametrize("path,method", [("/ai/config", "PUT"), ("/ai/test", "POST"),
    ("/projects/123/references/item", "POST"), ("https://example.com", "GET"),
    ("/projects/../../.env", "GET")])
def test_public_never_exposes_local_configuration_or_remote_fetch(path, method):
    browser = Browser()
    assert browser.call(path, method, {"base_url": "http://127.0.0.1:1"})["status"] in {403, 422}
    assert browser.client.put("/api/workbench/ai/config", json={}).status_code == 404
    assert "config_path" not in browser.call("/ai/status")["data"]


def test_public_rejects_path_traversal_and_compression_bombs():
    client = TestClient(app)
    response = client.post("/api/demo", json={"snapshot": {"../leak.json": {}}, "actions": [{"path": "/projects"}]})
    assert response.status_code == 422
    body = gzip.compress(b" " * (4 * 1024 * 1024))
    assert client.post("/api/demo", content=body, headers={"content-encoding": "gzip"}).status_code == 413


def test_public_fit_is_labelled_demo_and_never_uses_live_ai():
    browser = Browser()
    project = browser.cafe()
    path = f"/projects/{project['id']}"
    profile = {"expected_revision": project["revision"], "module_id": "sitting-support", "height_mm": 1700,
               "sitting_height_mm": 880, "hip_width_mm": 380, "posture": "upright"}
    project = browser.call(path + "/profile", "POST", profile)["data"]
    result = browser.call(path + "/demo-fit", "POST", {"expected_revision": project["revision"]})
    assert result["status"] == 200, result
    project = result["data"]
    assert project["parts"] == browser.call(path)["data"]["parts"]
    assert all(item["source"] == "demo" for item in project["modules"][0]["suggestions"])
    comparison = browser.call(path + "/modules/sitting-support/comparison?canonical=true")["data"]
    assert any("案例预设" in item["reason"] for item in comparison["items"])


def test_public_advanced_case_has_real_paired_geometry_and_exports_revision_bound_zip():
    browser = Browser()
    project = browser.call("/demos/studio-chair", "POST")["data"]
    assert len(project["parts"]) == 17
    assert len(project["joints"]) == 26
    assert sum(len(part["features"]) for part in project["parts"]) == 52
    from app.workbench.engine import _holes_match
    parts = {part['id']: part for part in project['parts']}
    for joint in project['joints']:
        a, b = [parts[part_id] for part_id in joint['part_ids']]
        fa, fb = [next(feature for feature in part['features'] if feature['id'] in joint['feature_ids']) for part in (a, b)]
        assert _holes_match(a, fa, b, fb, True), joint['id']
    path = f"/projects/{project['id']}"
    accepted = browser.call(path + "/review/accept-current", "POST", {"expected_revision": project["revision"]})
    assert accepted["status"] == 200, accepted
    project = browser.call(path)["data"]
    revision = project["revision"]
    result = browser.call(path + "/exports", "POST", {"expected_revision": revision})
    assert result["status"] == 200, result
    assert result["data"]["package_snapshot"]["status"] == "ready"
    assert not any("package_snapshot" in value for name, value in browser.snapshot.items() if name.endswith("manifest.json"))
    metadata = browser.call(path + f"/exports/{revision}")
    assert metadata["data"]["package_snapshot"]["revision"] == revision
    exported = browser.call(path + f"/exports/{revision}/download")
    assert exported["status"] == 200, exported
    with ZipFile(BytesIO(base64.b64decode(exported["binary"]))) as archive:
        assert archive.read("drawings.pdf").startswith(b"%PDF")
        frozen = json.loads(archive.read("model/design.json"))
        assert frozen["revision"] == revision
        assert frozen["parts"] == project["parts"]
        assert len([name for name in archive.namelist() if name.endswith(".svg")]) >= 17
