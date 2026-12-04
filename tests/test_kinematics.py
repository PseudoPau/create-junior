"""Motion closure, rigid distances, limits, revisions and public isolation."""
import json
import math
from pathlib import Path
import subprocess

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from app.main import app
from app.workbench import api
from app.workbench.engine import build_checks
from app.workbench.folding_chair import folding_chair
from app.workbench.kinematics import project_pose, rotate_x
from app.workbench.models import Project
from app.workbench.store import WorkbenchStore


def test_complete_cycle_closes_slot_and_preserves_rigid_bodies():
    project = folding_chair()
    m = project.mechanism
    original = project.model_dump(mode="json")
    for step in range(201):
        result = project_pose(project, step/200)
        pose = result["state"]
        # Independent forward calculation of the guide's world point.
        local = [0, -pose["slider_mm"], 0]
        offset = rotate_x(local, math.radians(pose["follower_angle_deg"]))
        guide_point = [m.follower_pivot_mm[i]+offset[i] for i in range(3)]
        assert math.dist(guide_point, pose["pin_mm"]) < 1e-9
        assert m.slot_limits_mm[0] <= pose["slider_mm"] <= m.slot_limits_mm[1]
        posed = {p["id"]: p for p in result["parts"]}
        for ids in (m.ground_ids, m.driver_ids, m.follower_ids, m.pin_ids):
            first = next(p for p in project.parts if p.id == ids[0])
            for id in ids[1:]:
                other = next(p for p in project.parts if p.id == id)
                before = math.dist(first.position_mm, other.position_mm)
                after = math.dist(posed[first.id]["position_mm"], posed[id]["position_mm"])
                assert after == pytest.approx(before, abs=1e-8)
    assert project.model_dump(mode="json") == original
    assert project_pose(project, 1)["slider_travel_mm"] > 140
    assert project_pose(project, 1)["state"]["follower_angle_deg"] == pytest.approx(m.closed_angle_deg+90)


@pytest.mark.parametrize("patch", [{"slot_limits_mm": [200, 210]}, {"pin_radius_mm": 0},
    {"closed_angle_deg": float("nan")}, {"progress": 1.1}, {"ground_ids": ["absent"]},
    {"drive_pivot_mm": [0, 620, -170], "follower_pivot_mm": [0, 620, -35]}])
def test_invalid_mechanisms_do_not_enter_project(patch):
    data = folding_chair().model_dump(mode="json")
    data["mechanism"].update(patch)
    with pytest.raises((ValidationError, ValueError)):
        Project.model_validate(data)


def test_browser_solver_matches_authoritative_server(tmp_path):
    project = folding_chair()
    module = (Path(__file__).resolve().parents[1]/"web/kinematics.js").as_uri()
    script = f"import {{mechanismPose}} from '{module}';let s='';for await(const c of process.stdin)s+=c;const p=JSON.parse(s);console.log(JSON.stringify(Array.from({{length:21}},(_,i)=>mechanismPose(p,i/20))));"
    output = subprocess.run(["node", "--input-type=module", "-e", script], input=project.model_dump_json(), text=True, check=True, capture_output=True)
    browser = json.loads(output.stdout)
    for i, pose in enumerate(browser):
        server = project_pose(project, i/20)
        assert pose["slider"] == pytest.approx(server["state"]["slider_mm"])
        for first, second in zip(pose["parts"], server["parts"]):
            assert first["position_mm"] == pytest.approx(second["position_mm"])
            assert first["rotation_deg"] == pytest.approx(second["rotation_deg"])


def test_motion_design_and_pose_are_versioned_and_manufacturing_is_blocked(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "workbench_store", WorkbenchStore(tmp_path))
    client = TestClient(app)
    project = client.post("/api/workbench/demos/ps2026-folding").json()
    url = "/api/workbench/projects/"+project["id"]
    preview = client.get(url+"/motion?progress=1")
    assert preview.status_code == 200
    assert client.get(url).json()["revision"] == 1
    mechanism = {**project["mechanism"], "progress": .75}
    saved = client.put(url, json={"expected_revision": 1, "patch": {"mechanism": mechanism}})
    assert saved.status_code == 200
    assert client.get(url).json()["mechanism"]["progress"] == .75
    assert client.put(url, json={"expected_revision": 1, "patch": {"mechanism": mechanism}}).status_code == 409
    changed = client.post(url+"/motion-design", json={"expected_revision": 2, "seat_width_mm":420, "seat_depth_mm":400, "seat_height_mm":480})
    assert changed.status_code == 200, changed.text
    assert changed.json()["mechanism"]["progress"] == .75
    seat = next(p for p in changed.json()["parts"] if p["id"] == "seat")
    assert seat["size_mm"] == [420, 12, 400]
    assert changed.json()["mechanism"]["drive_pivot_mm"][1] == 464
    assert client.post(url+"/exports", json={"expected_revision":3}).status_code == 409
    assert any(c["code"] == "mechanism_fabrication_unverified" for c in build_checks(changed.json()))
    # Immutable open design and motion state survive serialization / restore.
    restored = client.post(url+"/restore/1", json={"expected_revision":3})
    assert restored.status_code == 200
    assert restored.json()["mechanism"]["progress"] == 0


def test_public_case_motion_and_edit_roundtrip():
    from app.public import app as public_app
    client = TestClient(public_app)
    snapshot = {}
    def call(path, method="GET", body=None):
        nonlocal snapshot
        action = dict(path=path, method=method)
        if body is not None: action["body"] = body
        response = client.post("/api/demo", json={"snapshot":snapshot, "actions":[action]})
        assert response.status_code == 200, response.text
        result=response.json();snapshot=result.get("snapshot", snapshot)
        return result["responses"][0]
    created = call("/demos/ps2026-folding", "POST")
    assert created["status"] == 200, created
    p=created["data"];url="/projects/"+p["id"]
    assert call(url+"/motion?progress=.5")["data"]["state"]["progress"] == .5
    changed=call(url+"/motion-design", "POST", dict(expected_revision=1,seat_width_mm=400,seat_depth_mm=360,seat_height_mm=470))
    assert changed["status"] == 200, changed
    assert call(url)["data"]["revision"] == 2
