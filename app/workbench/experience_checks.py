"""Three user-facing checks derived from the adopted project version.

These results deliberately separate a failed rule from missing evidence.  The
raw manufacturing checks remain available for exports and debugging, while the
editor gets a stable collision / load / comfort contract.
"""
from __future__ import annotations

from itertools import combinations

from app.workbench.engine import _bounds, build_checks
from app.workbench.measurements import dimension_items
from app.workbench.models import Project


def _result(key: str, label: str, status: str, summary: str,
            suggestions: list[str] | None = None, part_ids: list[str] | None = None,
            coverage: str = "") -> dict:
    return {
        "key": key, "label": label, "status": status, "summary": summary,
        "suggestions": suggestions or [], "part_ids": sorted(set(part_ids or [])),
        "coverage": coverage,
    }


def _overlap(a: dict, b: dict, tolerance: float = .5) -> bool:
    a_min, a_max = _bounds(a)
    b_min, b_max = _bounds(b)
    return all(min(a_max[axis], b_max[axis]) - max(a_min[axis], b_min[axis]) > tolerance
               for axis in range(3))


def _collision(project: Project) -> dict:
    data = project.model_dump(mode="json")
    parts = data["parts"]
    if not parts:
        return _result("collision", "碰撞检查", "pending", "还没有可检查的板件。",
                       ["先形成或导入可编辑模型。"])
    joined = {frozenset((a, b)) for joint in data["joints"]
              for a, b in combinations(joint.get("part_ids", []), 2)}
    collisions = []
    for first, second in combinations(parts, 2):
        pair = frozenset((first["id"], second["id"]))
        if pair in joined:
            continue
        try:
            if _overlap(first, second):
                collisions.append((first, second))
        except (KeyError, TypeError, ValueError):
            return _result("collision", "碰撞检查", "pending", "部分板件缺少可靠几何，暂时无法检查。",
                           ["补齐板件尺寸、位置和旋转后重新检查。"], [first.get("id", "")])
    if collisions:
        names = [f'{a.get("name") or a["id"]} 与 {b.get("name") or b["id"]}' for a, b in collisions]
        ids = [part["id"] for pair in collisions for part in pair]
        return _result("collision", "碰撞检查", "fail", "发现非连接板件发生实体包围重叠。",
                       [f"调整 {name} 的位置、角度或尺寸。" for name in names[:3]], ids,
                       "检查变换后的板件包围体；已声明连接的接触面不作为碰撞。")
    return _result("collision", "碰撞检查", "pass", "未发现非连接板件的明显重叠。",
                   coverage="检查变换后的板件包围体；斜切和孔槽去料使用保守包围。")


def _load(project: Project) -> dict:
    data = project.model_dump(mode="json")
    raw = build_checks(data)
    structural_codes = {
        "parts_missing", "part_geometry_invalid", "material_missing", "joints_missing",
        "joint_parts_invalid", "joint_parts_separated", "assembly_disconnected",
        "joint_features_missing", "joint_features_incomplete", "joint_holes_misaligned",
        "hardware_missing", "hardware_invalid",
    }
    failures = [item for item in raw if item["severity"] == "blocker" and item["code"] in structural_codes]
    if failures:
        return _result("load", "受力检查", "fail", "承力路径或连接定义存在明确问题。",
                       [item["message"] for item in failures[:3]],
                       [part_id for item in failures for part_id in item.get("part_ids", [])],
                       "当前只检查承力路径所需的几何、连接和五金完整性。")
    if project.requirements.load_kg is None:
        return _result("load", "受力检查", "pending", "尚未填写设计载荷，不能给出受力结论。",
                       ["填写预期承载重量。", "补充木材等级、含水率和连接件强度后再做工程校核。"],
                       coverage="不以外观完整代替强度计算。")
    materials_ready = all(
        material.properties.get("bending_strength_mpa") and material.properties.get("elastic_modulus_mpa")
        for material in project.materials.values()
    )
    if not materials_ready:
        return _result("load", "受力检查", "pending", f"已记录 {project.requirements.load_kg:g} kg 载荷，但材料力学参数不足。",
                       ["为所用木材补充抗弯强度与弹性模量。", "由加工方或结构专业人员复核连接强度与侧向稳定性。"],
                       coverage="已检查连接图；尚未计算挠度、连接强度、倾覆和疲劳。")
    return _result("load", "受力检查", "pending", "材料参数已具备，但当前版本尚未接入结构求解器。",
                   ["完成梁/板挠度、连接承载和侧向稳定性计算后才能给出通过结论。"],
                   coverage="绝不把规则完整性伪装成工程安全结论。")


def _comfort(project: Project) -> dict:
    profile = project.profile_snapshot
    module = next((item for item in project.modules if item.kind == "support"), None)
    if profile is None or module is None:
        return _result("comfort", "舒适性检查", "pending", "缺少身体数据或坐姿支撑定义。",
                       ["在适己阶段填写身高、坐高、臀宽和常用坐姿。"])
    measured = {item["key"]: item for item in dimension_items(project, module.id)}
    required = ("seat_height_mm", "seat_width_mm", "seat_depth_mm", "seat_tilt_deg", "seat_back_angle_deg")
    missing = [measured[key]["label"] for key in required if measured[key]["current_value"] is None]
    if missing:
        return _result("comfort", "舒适性检查", "pending", "部分人体相关尺寸无法从模型可靠测得。",
                       ["补齐或明确以下模型基准：" + "、".join(missing)],
                       [part_id for key in required for part_id in measured[key].get("part_ids", [])],
                       "只使用模型中可追溯的座面与靠背尺寸。")
    values = {key: float(measured[key]["current_value"]) for key in required}
    ranges = {
        "seat_height_mm": (profile.height_mm * .25 - 30, profile.height_mm * .25 + 30),
        "seat_width_mm": (profile.hip_width_mm + 40, profile.hip_width_mm + 160),
        "seat_depth_mm": (profile.sitting_height_mm * .25 - 35, profile.sitting_height_mm * .25 + 35),
        "seat_tilt_deg": (-5, 5),
        "seat_back_angle_deg": (95, 110),
    }
    suggestions = []
    for key in required:
        low, high = ranges[key]
        value = values[key]
        if not low <= value <= high:
            unit = measured[key]["unit"]
            suggestions.append(f'{measured[key]["label"]}当前为 {value:g} {unit}，建议落在 {low:.0f}–{high:.0f} {unit}。')
    part_ids = [part_id for key in required for part_id in measured[key].get("part_ids", [])]
    if suggestions:
        return _result("comfort", "舒适性检查", "fail", "当前尺寸与个人身体数据存在不匹配。",
                       suggestions, part_ids,
                       "按个人身高、坐高和臀宽做首轮规则检查，不代替长期试坐。")
    return _result("comfort", "舒适性检查", "pass", "五项坐姿尺寸处于个人建议范围内。",
                   part_ids=part_ids,
                   coverage="按个人身高、坐高和臀宽做首轮规则检查，不代替长期试坐。")


def experience_checks(project: Project) -> list[dict]:
    return [_collision(project), _load(project), _comfort(project)]
