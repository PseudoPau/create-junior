"""Explicit sample experience. Never interprets user references as this model."""
import json
from pathlib import Path
from uuid import uuid4
from app.workbench.proposals import build_proposal
from app.workbench.models import Project


def cafe_candidate(project):
    root = Path(__file__).resolve().parents[2] / "examples"
    base = json.loads((root / "cafe-chair-manufacturing-proposal.json").read_text(encoding="utf-8"))["patch"]
    base.update(json.loads((root / "cafe-chair-session-proposal.json").read_text(encoding="utf-8"))["patch"])
    base["name"] = "CAFE CHAIR · 改制样例"
    base["evidence"] = [{"statement": "本次加载仓库内改制样例，不是对当前参考的识别。官方原版宽350 mm、直角切割、黑色螺钉；本样例宽400 mm、24 mm板厚及斜切/螺栓连接属于演示方案。", "status": "adopted", "source_ids": []}]
    base["requirements"] = {"environment": "indoor", "notes": "改制样例仅用于编辑、联动和加工资料体验。"}
    base["fabrication_mode"] = "shop"
    base["modules"] = [{
        "id": "sitting-support",
        "kind": "support",
        "name": "坐姿支撑",
        "purpose": "支持成人坐姿使用，并保持座面与靠背的主要比例。",
        "occupant": "成人",
        "posture": "坐姿",
        "anthropometry": {"user_group": "adult"},
        "target": {"seat_width_mm": 400, "seat_depth_mm": 215, "seat_height_mm": 450, "back_angle_deg": 10},
        "constraints": [],
        "source_ids": [],
        "status": "target",
        "affected_part_ids": ["seat", "back", "side_left", "side_right", "foot_left", "foot_right"],
        "notes": "模块目标来自样例流程输入；人体工学范围需要按实际使用者和专业依据复核。"
    }]
    proposal = build_proposal(project, "CAFE CHAIR 改制样例：6 块板、400 mm 座宽、24 mm 桦木海洋板。", base, purpose="manufacturing")
    proposal["source"] = "demo"
    proposal["provider"] = "demo"
    return proposal


def studio_chair():
    """Original 17-part slatted chair, with explicit paired dowel bores.

    A manufacturing-data example, not a measured branded product or a load test.
    """
    parts, joints = [], []

    def board(id, name, size, position, kind="board"):
        part = {"id": id, "name": name, "kind": kind, "material_id": "oak",
                "size_mm": size, "position_mm": position, "rotation_deg": [0, 0, 0], "features": []}
        parts.append(part)
        return part

    def join(id, first, face_a, uv_a, second, face_b, uv_b):
        features = []
        for index, (part, face, uv) in enumerate(((first, face_a, uv_a), (second, face_b, uv_b))):
            fid = f"{id}_{index}"
            part["features"].append({"id": fid, "kind": "hole", "face": face,
                "u_mm": uv[0], "v_mm": uv[1], "diameter_mm": 8, "depth_mm": 16})
            features.append(fid)
        joints.append({"id": id, "name": f"{first['name']} / {second['name']}", "kind": "dowel",
            "part_ids": [first["id"], second["id"]], "feature_ids": features,
            "hardware": [{"name": "木圆榫", "spec": "Ø8 × 30 mm", "quantity": 1}],
            "confirmed": False, "assembly_note": "按图中基准钻 Ø8、深 16 mm 定位孔，使用 Ø8 × 30 mm 木圆榫。先干拼检查孔位、方正与配合；胶合和承载方案由加工者复核。"})

    seat = board("studio_seat", "整板座面", [480, 24, 420], [0, 438, 0], "seat_board")
    legs = {}
    for side, x in (("left", -200), ("right", 200)):
        for end, z in (("front", 160), ("rear", -160)):
            leg = board(f"leg_{side}_{end}", ("左" if x < 0 else "右") + ("前腿" if z > 0 else "后腿"), [40, 426, 40], [x, 213, z])
            legs[side, end] = leg
            join(f"seat_{side}_{end}", seat, "bottom", (x + 240, z + 210), leg, "top", (20, 20))
    posts = {}
    for side, x in (("left", -200), ("right", 200)):
        post = board(f"post_{side}", ("左" if x < 0 else "右") + "靠背立柱", [40, 360, 32], [x, 630, -194])
        posts[side] = post
        join(f"post_seat_{side}", seat, "top", (x + 240, 16), post, "bottom", (20, 16))
    for i in range(5):
        y = 498 + 62 * i
        slat = board(f"back_slat_{i+1}", f"靠背横条 {i+1}", [360, 34, 18], [0, y, -194], "back_board")
        join(f"slat_{i+1}_left", slat, "left", (9, 17), posts["left"], "right", (16, y - 450))
        join(f"slat_{i+1}_right", slat, "right", (9, 17), posts["right"], "left", (16, y - 450))
    cap = board("top_cap", "靠背顶梁", [480, 28, 40], [0, 824, -194])
    for side, x in (("left", -200), ("right", 200)):
        join(f"cap_{side}", cap, "bottom", (x + 240, 20), posts[side], "top", (20, 16))
    for end, z in (("front", 160), ("rear", -160)):
        rail = board(f"rail_{end}", ("前" if z > 0 else "后") + "横撑", [360, 40, 24], [0, 180, z])
        join(f"rail_{end}_left", rail, "left", (12, 20), legs["left", end], "right", (20, 180))
        join(f"rail_{end}_right", rail, "right", (12, 20), legs["right", end], "left", (20, 180))
    for side, x in (("left", -200), ("right", 200)):
        rail = board(f"rail_{side}", ("左" if x < 0 else "右") + "纵撑", [24, 40, 280], [x, 220, 0])
        join(f"rail_{side}_front", rail, "front", (12, 20), legs[side, "front"], "back", (20, 220))
        join(f"rail_{side}_rear", rail, "back", (12, 20), legs[side, "rear"], "front", (20, 220))
    return Project.model_validate({"name": "Junior Studio Chair · 榫接木椅", "scope": "supported",
        "scope_reason": "原创矩形木作案例，展示 17 个板件、26 组连接与 52 个定位孔；不是实物测绘或承载验证。",
        "design_intent": "redesign", "fabrication_mode": "shop",
        "scale": {"kind": "target", "confirmed": True, "length_mm": 450, "note": "原创案例目标座高 450 mm，制造前复核。"},
        "materials": {"oak": {"name": "白橡木 · 示例", "kind": "solid_wood", "grain_axis": "z",
            "properties": {"color": "#bda786"}, "price_note": "未填报价，按实际供料核对。"}},
        "parts": parts, "joints": joints,
        "references": [{"id": str(uuid4()), "kind": "note", "name": "Junior 原创案例", "text": "目标座高 450 mm；17 个矩形木作部件，前后横撑与侧撑分层设置，木圆榫定位孔按同一世界坐标配对。"}],
        "evidence": [{"statement": "Junior 原创结构演示，全部尺寸为设计目标。定位孔与木圆榫用于展示资料联动；连接强度、胶合、耐久和稳定性未验证。", "status": "adopted"}],
        "assumptions": ["木料尺寸为净料尺寸。", "案例用于建模和资料体验，胶合及承载方案需加工者复核。"]})
