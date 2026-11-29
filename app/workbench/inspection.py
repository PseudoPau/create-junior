"""Read-only inspection projection for dimensions and machining annotations.

The projection is derived exclusively from the persisted ``Project``.  It is a
stable-reference view for future inspection tooling; it never writes a model
field and it never replaces a missing measurement with a world-axis-aligned
bounding box.

Contract
--------
* All lengths are millimetres and all returned points/normals are in world
  space.  ``size_mm`` and ``rotation_deg`` remain the part-local source values.
* A part's stable reference is its model ``id``.  Face references are
  ``"<part_id>:face:<face>"`` and feature references are
  ``"<part_id>:feature:<feature_id>"``.
  The composite form keeps face/feature references unambiguous even though the
  model stores those names inside a part.
* Rotations use the engine's Three.js-compatible Euler XYZ matrix
  (``R = Rx Ry Rz``), so viewport, drawings and inspection share one convention.
* ``capability`` is ``supported``, ``unknown`` or ``unsupported``.  An
  ``unknown`` result means the source does not provide enough information for a
  reliable derivation; ``unsupported`` means the current geometry class
  (``outline_mm`` or ``plane_cuts``) is outside the rectangular-face contract.
  In either case the affected values are ``None`` rather than guessed.
* Features are validated with the existing engine checks before an entry point
  or axis is exposed.  ``axis_world`` is the inward drilling direction.  For a
  slot, whose persisted U/V is the rectangle minimum corner, the projected
  entry point is the centre of the slot footprint.  Joints keep the raw
  ``feature_ids`` contract and add resolved composite references where
  ownership is unambiguous.
* Face normals point outward.  ``None`` is used for any value that cannot be
  stated reliably under the current geometry class or feature contract.

The projection deliberately has no world-size/bounds/extent field: a rotated or
non-rectangular board cannot truthfully be reduced to its world AABB.
"""
from __future__ import annotations

from typing import Any

from app.workbench.engine import FACE_AXES, _feature_error, _hole_segment, _rotate, _rotation
from app.workbench.hardware import resolve_hardware
from app.workbench.models import Project

SUPPORTED = "supported"
UNKNOWN = "unknown"
UNSUPPORTED = "unsupported"

_FACES = ("top", "bottom", "left", "right", "front", "back")
_POSITIVE_FACES = frozenset({"top", "right", "front"})


def _data(value: Any) -> dict:
    return value.model_dump(mode="json") if hasattr(value, "model_dump") else value


def _face_center_local(size: tuple[float, float, float] | list[float], face: str) -> list[float]:
    """Return the nominal rectangular face centre in centred part-local space."""
    center = [0.0, 0.0, 0.0]
    normal_axis = FACE_AXES[face][2]
    center[normal_axis] = size[normal_axis] / 2 * (1 if face in _POSITIVE_FACES else -1)
    return center


def _face_normal_local(face: str) -> list[float]:
    """Outward unit normal of a nominal face in centred part-local space."""
    normal = [0.0, 0.0, 0.0]
    normal[FACE_AXES[face][2]] = 1.0 if face in _POSITIVE_FACES else -1.0
    return normal


def _world_point(part: dict, local: list[float]) -> list[float]:
    rotated = _rotate(_rotation(part), local)
    return [rotated[i] + part["position_mm"][i] for i in range(3)]


def _world_direction(part: dict, local: list[float]) -> list[float]:
    return _rotate(_rotation(part), local)


def _part_shape(part: dict) -> str:
    outline, cuts = bool(part.get("outline_mm")), bool(part.get("plane_cuts"))
    if outline and cuts:
        return "outline+plane_cuts"
    if outline:
        return "outline"
    if cuts:
        return "plane_cuts"
    return "rectangular"


def _part_status(part: dict) -> tuple[str, str]:
    shape = _part_shape(part)
    if shape == "rectangular":
        return SUPPORTED, "矩形板件的局部尺寸、面中心和法向可由板件变换直接推导。"
    if shape == "outline":
        return UNSUPPORTED, "存在 outline_mm：实际外形不是矩形，不能用世界 AABB 代替尺寸或面中心。"
    if shape == "plane_cuts":
        return UNSUPPORTED, "存在 plane_cuts：斜切可能去掉毛坯面，不能用世界 AABB 推断面中心和外形尺寸。"
    return UNSUPPORTED, "同时存在 outline_mm 与 plane_cuts：异形斜切板件超出矩形面投影契约。"


def _face_ref(part_id: str, face: str) -> str:
    return f"{part_id}:face:{face}"


def _feature_ref(part_id: str, feature_id: str) -> str:
    return f"{part_id}:feature:{feature_id}"


def _part_axes(part: dict) -> dict[str, list[float]]:
    matrix = _rotation(part)
    return {
        "x": _rotate(matrix, [1.0, 0.0, 0.0]),
        "y": _rotate(matrix, [0.0, 1.0, 0.0]),
        "z": _rotate(matrix, [0.0, 0.0, 1.0]),
    }


def _feature_projection(part: dict, feature: dict) -> dict:
    part_id, feature_id = part["id"], feature["id"]
    name = feature.get("kind")
    item = {
        "id": _feature_ref(part_id, feature_id),
        "feature_id": feature_id,
        "part_id": part_id,
        "face": feature.get("face"),
        "face_ref": _face_ref(part_id, feature.get("face", "")),
        "kind": name,
        "role": feature.get("role", "connection"),
        "entry_world_mm": None,
        "axis_world": None,
        "capability": UNKNOWN,
        "reason": "",
    }
    error = _feature_error(part, feature)
    if error:
        item["reason"] = error
        return item
    # _hole_segment is the single feature convention used by hardware and
    # drawings.  A slot's persisted U/V is its rectangle minimum corner; the
    # inspection entry is the centre of that rectangle so annotations do not
    # appear on an arbitrary corner.
    anchor = feature
    if name == "slot":
        anchor = {
            **feature,
            "u_mm": feature["u_mm"] + feature["width_mm"] / 2,
            "v_mm": feature["v_mm"] + feature["length_mm"] / 2,
        }
    entry, direction, _ = _hole_segment(part, anchor)
    item.update(
        entry_world_mm=entry,
        axis_world=direction,
        capability=SUPPORTED,
        reason="入口点和轴向由局部孔槽位置、显式轴向（若有）及板件变换推导，并通过现有孔槽检查。",
    )
    return item


def _hardware_summary(joint: dict, resolved: list[dict]) -> tuple[list[dict], dict]:
    items = []
    for raw in joint.get("hardware", []):
        geometry = raw.get("geometry") or {}
        instance_ids = {instance.get("id") for instance in raw.get("instances", [])}
        matching = [
            instance for instance in resolved
            if instance.get("joint_id") == joint["id"]
            and instance.get("id") in instance_ids
        ]
        items.append({
            "name": raw.get("name", ""),
            "spec": raw.get("spec", ""),
            "quantity": raw.get("quantity"),
            "kind": geometry.get("kind"),
            "instance_ids": [instance["id"] for instance in matching],
            "resolved_instance_count": len(matching),
        })
    summary = {
        "item_count": len(items),
        "total_quantity": sum(item["quantity"] or 0 for item in items),
        "resolved_instance_count": sum(item["resolved_instance_count"] for item in items),
        "kinds": sorted({item["kind"] for item in items if item["kind"]}),
        # "complete" means every declared hardware item has a resolved
        # placement.  A joint that declares no hardware is not incomplete.
        "complete": all(
            item["resolved_instance_count"] == item["quantity"] for item in items
        ),
    }
    return items, summary


def _joint_projection(
    joint: dict,
    known_part_ids: set[str],
    feature_index: dict[str, list[tuple[str, str]]],
    resolved: list[dict],
) -> dict:
    refs, unresolved = [], []
    joint_part_ids = list(joint.get("part_ids", []))
    missing_part_ids = [part_id for part_id in joint_part_ids if part_id not in known_part_ids]
    joint_scope = set(joint_part_ids).intersection(known_part_ids)
    for feature_id in joint.get("feature_ids", []):
        owners = [ref for owner, ref in feature_index.get(feature_id, [])
                  if owner in joint_scope]
        if len(owners) == 1:
            refs.append(owners[0])
        else:
            unresolved.append(feature_id)
    hardware, summary = _hardware_summary(joint, resolved)
    problems = []
    if missing_part_ids:
        problems.append("以下 part_ids 不存在：" + "、".join(missing_part_ids))
    if unresolved:
        problems.append("以下 feature_ids 无法在所连接的板件中唯一解析：" + "、".join(unresolved))
    if problems:
        capability = UNKNOWN
        reason = "；".join(problems)
    else:
        capability = SUPPORTED
        reason = "part_ids、feature_ids 与五金摘要均来自当前 Project。"
    return {
        "id": joint["id"],
        "name": joint.get("name", ""),
        "part_ids": joint_part_ids,
        "missing_part_ids": missing_part_ids,
        "feature_ids": list(joint.get("feature_ids", [])),
        "feature_refs": refs,
        "unresolved_feature_ids": unresolved,
        "kind": joint.get("kind"),
        "confirmed": bool(joint.get("confirmed")),
        "hardware": hardware,
        "hardware_summary": summary,
        "capability": capability,
        "reason": reason,
    }


def inspection_projection(project: Project) -> dict:
    """Return a stable, read-only inspection projection for ``project``.

    The function never mutates ``project``.  Callers must treat all world-space
    values as derived annotations; the Project remains the single source of
    truth for model, drawings and bills of materials.
    """
    data = _data(project)
    parts: list[dict] = []
    features: list[dict] = []
    faces: list[dict] = []
    feature_index: dict[str, list[tuple[str, str]]] = {}

    for part in data.get("parts", []):
        part_id = part["id"]
        part_capability, part_reason = _part_status(part)
        part_axes = _part_axes(part)
        feature_refs = []
        for feature in part.get("features", []):
            projected = _feature_projection(part, feature)
            features.append(projected)
            feature_refs.append(projected["id"])
            feature_index.setdefault(feature["id"], []).append((part_id, projected["id"]))

        face_refs = {}
        for face in _FACES:
            ref = _face_ref(part_id, face)
            face_refs[face] = ref
            if part_capability == SUPPORTED:
                face_item = {
                    "id": ref,
                    "face": face,
                    "part_id": part_id,
                    "center_world_mm": _world_point(part, _face_center_local(part["size_mm"], face)),
                    "normal_world": _world_direction(part, _face_normal_local(face)),
                    "capability": SUPPORTED,
                    "reason": "矩形毛坯面；中心和法向由局部面与板件变换推导。",
                }
            else:
                face_item = {
                    "id": ref,
                    "face": face,
                    "part_id": part_id,
                    "center_world_mm": None,
                    "normal_world": None,
                    "capability": part_capability,
                    "reason": part_reason,
                }
            faces.append(face_item)

        parts.append({
            "id": part_id,
            "name": part.get("name", ""),
            "kind": part.get("kind"),
            "material_id": part.get("material_id"),
            "size_mm": list(part["size_mm"]),
            "position_mm": list(part.get("position_mm", [0, 0, 0])),
            "rotation_deg": list(part.get("rotation_deg", [0, 0, 0])),
            "axes_world": part_axes,
            "shape": _part_shape(part),
            "face_refs": face_refs,
            "feature_refs": feature_refs,
            "capability": part_capability,
            "reason": part_reason,
        })

    resolved = resolve_hardware(data)
    part_id_set = {part["id"] for part in data.get("parts", [])}
    joints = [
        _joint_projection(joint, part_id_set, feature_index, resolved)
        for joint in data.get("joints", [])
    ]

    if not parts:
        capability = UNKNOWN
        reason = "尚无已采用的零件设计，无法建立尺寸检查投影。"
    else:
        statuses = [part["capability"] for part in parts]
        statuses += [feature["capability"] for feature in features]
        statuses += [joint["capability"] for joint in joints]
        if UNSUPPORTED in statuses:
            capability = UNSUPPORTED
        elif UNKNOWN in statuses:
            capability = UNKNOWN
        else:
            capability = SUPPORTED

        reasons = []
        for item in (*parts, *features, *joints):
            if item["capability"] != SUPPORTED and item["reason"]:
                if item["reason"] not in reasons:
                    reasons.append(item["reason"])
        if capability == SUPPORTED:
            reason = "局部尺寸、世界面中心/法向与孔槽入口均由 Project 变换推导，未使用世界 AABB。"
        else:
            reason = "；".join(reasons) or "存在无法可靠推导的检查结果。"

    return {
        "project_id": data.get("id"),
        "revision": data.get("revision"),
        "units": "mm",
        "rotation_convention": "Euler XYZ, R = Rx Ry Rz",
        "capability": capability,
        "reason": reason,
        "parts": parts,
        "faces": faces,
        "features": features,
        "joints": joints,
    }
