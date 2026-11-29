"""Inspection projection contract, geometry transforms and read-only API.

These tests are also ordinary ``unittest`` cases so the focused file can be run
without pytest while remaining discoverable by the repository's pytest setup.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from app.main import app
from app.workbench import api as workbench_api
from app.workbench.demo import cafe_candidate
from app.workbench.inspection import inspection_projection
from app.workbench.models import Project
from app.workbench.store import WorkbenchStore


def cafe_project() -> Project:
    base = Project(references=[{
        "id": "source", "kind": "note", "name": "Reference",
        "text": "Explicit sample reference",
    }])
    return Project.model_validate({
        **base.model_dump(mode="json"),
        **cafe_candidate(base)["patch"],
    })


def board(part_id: str = "board", **overrides) -> dict:
    part = {
        "id": part_id,
        "name": "Board",
        "kind": "board",
        "material_id": "ply",
        "size_mm": [400.0, 24.0, 215.0],
        "position_mm": [0.0, 0.0, 0.0],
        "rotation_deg": [0.0, 0.0, 0.0],
        "features": [],
    }
    part.update(overrides)
    return part


def project_with(*parts: dict) -> Project:
    return Project(name="Inspection fixture", parts=list(parts))


def vector(test: unittest.TestCase, actual, expected, places: int = 6):
    test.assertEqual(len(actual), len(expected))
    for value, target in zip(actual, expected):
        test.assertAlmostEqual(value, target, places=places)


def assert_no_world_bounds(test: unittest.TestCase, value) -> None:
    """No projection key may smuggle a world AABB back into the contract."""
    if isinstance(value, dict):
        for key, item in value.items():
            lowered = key.lower()
            test.assertNotIn("aabb", lowered)
            test.assertNotIn("bounds", lowered)
            test.assertNotIn("world_size", lowered)
            assert_no_world_bounds(test, item)
    elif isinstance(value, list):
        for item in value:
            assert_no_world_bounds(test, item)


def feature(projection: dict, reference: str) -> dict:
    return next(item for item in projection["features"] if item["id"] == reference)


class CafeProjectionTest(unittest.TestCase):
    def test_cafe_chair_projection_has_stable_references_and_face_sets(self):
        project = cafe_project()
        projection = inspection_projection(project)

        self.assertEqual(projection["revision"], project.revision)
        self.assertEqual(projection["project_id"], project.id)
        self.assertEqual(projection["units"], "mm")
        self.assertEqual(len(projection["parts"]), 6)
        self.assertEqual(len(projection["faces"]), 6 * 6)
        self.assertEqual(len(projection["features"]), sum(len(part.features) for part in project.parts))
        self.assertEqual(len(projection["joints"]), len(project.joints))

        for source, projected in zip(project.parts, projection["parts"]):
            self.assertEqual(projected["id"], source.id)
            self.assertEqual(projected["name"], source.name)
            self.assertEqual(projected["size_mm"], list(source.size_mm))
            self.assertEqual(projected["position_mm"], list(source.position_mm))
            self.assertEqual(projected["rotation_deg"], list(source.rotation_deg))
            self.assertEqual(set(projected["axes_world"]), {"x", "y", "z"})
            self.assertEqual(set(projected["face_refs"]), {"top", "bottom", "left", "right", "front", "back"})

        part_ids = {part["id"] for part in projection["parts"]}
        face_ids = {face["id"] for face in projection["faces"]}
        feature_ids = {item["id"] for item in projection["features"]}
        self.assertEqual(len(face_ids), len(projection["faces"]))
        self.assertEqual(len(feature_ids), len(projection["features"]))
        self.assertTrue(all(face["part_id"] in part_ids for face in projection["faces"]))
        self.assertTrue(all(item["part_id"] in part_ids for item in projection["features"]))

        # The session sample contains a seat plane cut; the projection must say
        # so at the top level rather than pretending all faces are inspectable.
        seat = next(part for part in projection["parts"] if part["id"] == "seat")
        self.assertEqual(seat["shape"], "plane_cuts")
        self.assertEqual(seat["capability"], "unsupported")
        self.assertEqual(projection["capability"], "unsupported")
        self.assertIn("AABB", projection["reason"])

        for joint in projection["joints"]:
            source = next(item for item in project.joints if item.id == joint["id"])
            self.assertEqual(joint["name"], source.name)
            self.assertEqual(joint["confirmed"], source.confirmed)
            self.assertEqual(len(joint["feature_refs"]), len(joint["feature_ids"]))
            self.assertEqual(joint["unresolved_feature_ids"], [])
            self.assertEqual(joint["capability"], "supported")
            self.assertEqual(set(joint["hardware_summary"]),
                             {"item_count", "total_quantity", "resolved_instance_count", "kinds", "complete"})


class TransformProjectionTest(unittest.TestCase):
    def test_rotation_preserves_local_size_and_rotates_axes_and_faces(self):
        project = project_with(board(
            position_mm=[10.0, 20.0, 30.0],
            rotation_deg=[90.0, 0.0, 0.0],
        ))
        projection = inspection_projection(project)
        part = projection["parts"][0]

        self.assertEqual(part["size_mm"], [400.0, 24.0, 215.0])
        self.assertEqual(part["position_mm"], [10.0, 20.0, 30.0])
        self.assertEqual(part["rotation_deg"], [90.0, 0.0, 0.0])
        vector(self, part["axes_world"]["x"], [1.0, 0.0, 0.0])
        vector(self, part["axes_world"]["y"], [0.0, 0.0, 1.0])
        vector(self, part["axes_world"]["z"], [0.0, -1.0, 0.0])

        faces = {face["face"]: face for face in projection["faces"]}
        vector(self, faces["top"]["center_world_mm"], [10.0, 20.0, 42.0])
        vector(self, faces["top"]["normal_world"], [0.0, 0.0, 1.0])
        vector(self, faces["bottom"]["center_world_mm"], [10.0, 20.0, 18.0])
        vector(self, faces["bottom"]["normal_world"], [0.0, 0.0, -1.0])
        vector(self, faces["left"]["center_world_mm"], [-190.0, 20.0, 30.0])
        vector(self, faces["left"]["normal_world"], [-1.0, 0.0, 0.0])
        vector(self, faces["back"]["center_world_mm"], [10.0, 127.5, 30.0])
        vector(self, faces["back"]["normal_world"], [0.0, 1.0, 0.0])
        vector(self, faces["front"]["center_world_mm"], [10.0, -87.5, 30.0])
        vector(self, faces["front"]["normal_world"], [0.0, -1.0, 0.0])
        self.assertTrue(all(face["capability"] == "supported" for face in faces.values()))

    def test_hole_entry_and_axis_follow_part_rotation(self):
        part = board(
            position_mm=[10.0, 20.0, 30.0],
            rotation_deg=[0.0, 0.0, 90.0],
            features=[
                {
                    "id": "straight_hole", "kind": "hole", "role": "connection",
                    "face": "top", "u_mm": 100.0, "v_mm": 50.0,
                    "diameter_mm": 6.5, "depth_mm": 24.0,
                },
                {
                    "id": "angled_hole", "kind": "hole", "role": "hardware_access",
                    "face": "top", "u_mm": 250.0, "v_mm": 107.5,
                    "diameter_mm": 6.5, "depth_mm": 20.0,
                    "entry_mm": [50.0, 12.0, 0.0],
                    "direction_local": [0.6, -0.8, 0.0],
                },
            ],
        )
        projection = inspection_projection(project_with(part))

        straight = feature(projection, "board:feature:straight_hole")
        self.assertEqual(straight["capability"], "supported")
        vector(self, straight["entry_world_mm"], [-2.0, -80.0, -27.5])
        vector(self, straight["axis_world"], [1.0, 0.0, 0.0])
        self.assertEqual(straight["face_ref"], "board:face:top")

        angled = feature(projection, "board:feature:angled_hole")
        self.assertEqual(angled["capability"], "supported")
        vector(self, angled["entry_world_mm"], [-2.0, 70.0, 30.0])
        vector(self, angled["axis_world"], [0.8, 0.6, 0.0])

    def test_slot_entry_uses_the_rectangle_centre_not_an_arbitrary_corner(self):
        part = board(
            position_mm=[10.0, 20.0, 30.0],
            rotation_deg=[0.0, 0.0, 90.0],
            features=[{
                "id": "slot", "kind": "slot", "role": "connection",
                "face": "top", "u_mm": 100.0, "v_mm": 50.0,
                "width_mm": 20.0, "length_mm": 40.0, "depth_mm": 10.0,
            }],
        )
        projection = inspection_projection(project_with(part))
        slot = feature(projection, "board:feature:slot")

        self.assertEqual(slot["kind"], "slot")
        self.assertEqual(slot["capability"], "supported")
        vector(self, slot["entry_world_mm"], [-2.0, -70.0, -7.5])
        vector(self, slot["axis_world"], [1.0, 0.0, 0.0])


class UnsupportedGeometryTest(unittest.TestCase):
    def test_outline_part_does_not_fall_back_to_world_aabb(self):
        project = project_with(board(
            rotation_deg=[0.0, 0.0, 45.0],
            outline_mm=[[0.0, 0.0], [400.0, 0.0], [200.0, 215.0]],
        ))
        projection = inspection_projection(project)
        part = projection["parts"][0]

        self.assertEqual(part["size_mm"], [400.0, 24.0, 215.0])
        self.assertEqual(part["shape"], "outline")
        self.assertEqual(part["capability"], "unsupported")
        self.assertEqual(projection["capability"], "unsupported")
        self.assertTrue(part["reason"])
        self.assertTrue(all(face["center_world_mm"] is None for face in projection["faces"]))
        self.assertTrue(all(face["normal_world"] is None for face in projection["faces"]))
        assert_no_world_bounds(self, projection)

    def test_plane_cut_part_does_not_fall_back_to_world_aabb(self):
        project = project_with(board(
            rotation_deg=[0.0, 0.0, 30.0],
            plane_cuts=[{"normal_local": [0.0, 1.0, 0.0], "offset_mm": 0.0}],
        ))
        projection = inspection_projection(project)
        part = projection["parts"][0]

        self.assertEqual(part["size_mm"], [400.0, 24.0, 215.0])
        self.assertEqual(part["shape"], "plane_cuts")
        self.assertEqual(part["capability"], "unsupported")
        self.assertEqual(projection["capability"], "unsupported")
        self.assertTrue(all(face["center_world_mm"] is None for face in projection["faces"]))
        assert_no_world_bounds(self, projection)

    def test_missing_feature_dimension_is_unknown_not_guessed(self):
        project = project_with(board(features=[{
            "id": "undimensioned", "kind": "hole", "role": "connection",
            "face": "top", "u_mm": 100.0, "v_mm": 50.0, "depth_mm": 24.0,
        }]))
        projection = inspection_projection(project)
        item = feature(projection, "board:feature:undimensioned")

        self.assertEqual(item["capability"], "unknown")
        self.assertIsNone(item["entry_world_mm"])
        self.assertIsNone(item["axis_world"])
        self.assertTrue(item["reason"])
        self.assertEqual(projection["capability"], "unknown")
        # The rectangular faces themselves remain derivable even though the
        # feature lacks a diameter.
        self.assertTrue(all(face["capability"] == "supported" for face in projection["faces"]))


class PurityTest(unittest.TestCase):
    def test_projection_does_not_modify_input_project(self):
        project = cafe_project()
        before = deepcopy(project.model_dump(mode="json"))
        projection = inspection_projection(project)

        self.assertEqual(project.model_dump(mode="json"), before)
        projection["parts"][0]["size_mm"][0] = -1
        projection["faces"][0]["center_world_mm"] = [999.0, 999.0, 999.0]
        self.assertEqual(project.model_dump(mode="json"), before)


class JointProjectionTest(unittest.TestCase):
    def test_feature_reference_must_belong_to_the_joint_parts(self):
        unrelated = board("c", features=[{
            "id": "c_hole", "kind": "hole", "role": "connection",
            "face": "top", "u_mm": 100.0, "v_mm": 50.0,
            "diameter_mm": 6.0, "depth_mm": 12.0,
        }])
        project = Project(
            name="Joint scope",
            parts=[board("a"), board("b"), unrelated],
            joints=[{
                "id": "ab", "kind": "dowel", "part_ids": ["a", "b"],
                "feature_ids": ["c_hole"], "hardware": [],
            }],
        )

        joint = inspection_projection(project)["joints"][0]

        self.assertEqual(joint["capability"], "unknown")
        self.assertEqual(joint["feature_refs"], [])
        self.assertEqual(joint["unresolved_feature_ids"], ["c_hole"])
        self.assertIn("所连接的板件", joint["reason"])

    def test_joint_without_declared_hardware_is_complete(self):
        project = Project(
            name="Wood joint",
            parts=[board("a"), board("b")],
            joints=[{
                "id": "lap", "kind": "half_lap", "part_ids": ["a", "b"],
                "feature_ids": [], "hardware": [],
            }],
        )

        summary = inspection_projection(project)["joints"][0]["hardware_summary"]

        self.assertEqual(summary["item_count"], 0)
        self.assertTrue(summary["complete"])


class InspectionApiTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.previous_store = workbench_api.workbench_store
        workbench_api.workbench_store = WorkbenchStore(Path(self.temporary.name))
        self.client = TestClient(app)

    def tearDown(self):
        workbench_api.workbench_store = self.previous_store
        self.temporary.cleanup()

    def test_api_returns_current_revision_and_changes_with_project(self):
        created = self.client.post("/api/workbench/projects", json={"name": "Inspection API"})
        self.assertEqual(created.status_code, 200)
        project = created.json()
        url = f"/api/workbench/projects/{project['id']}"

        initial = self.client.get(url + "/inspection")
        self.assertEqual(initial.status_code, 200)
        self.assertEqual(initial.json()["revision"], 1)
        self.assertEqual(initial.json()["capability"], "unknown")
        self.assertEqual(initial.json()["parts"], [])

        patch = {"parts": [board()]}
        updated = self.client.put(url, json={"expected_revision": 1, "patch": patch})
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["revision"], 2)
        inspection = self.client.get(url + "/inspection").json()
        self.assertEqual(inspection["revision"], 2)
        self.assertEqual(inspection["parts"][0]["size_mm"], [400.0, 24.0, 215.0])

        resized = deepcopy(patch)
        resized["parts"][0]["size_mm"] = [420.0, 24.0, 215.0]
        changed = self.client.put(url, json={"expected_revision": 2, "patch": resized})
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.json()["revision"], 3)
        current = self.client.get(url + "/inspection").json()
        self.assertEqual(current["revision"], 3)
        self.assertEqual(current["parts"][0]["size_mm"], [420.0, 24.0, 215.0])


if __name__ == "__main__":
    unittest.main()
