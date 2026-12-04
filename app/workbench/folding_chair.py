"""Reference reconstruction, NOT an IKEA production drawing or validated chair."""
import math
from app.workbench.models import Project
from app.workbench.kinematics import state

SOURCE = "https://www.ikea.com/us/en/p/ikea-ps-2026-folding-chair-birch-blue-black-red-10617894/"


def folding_chair(seat_width_mm=380, seat_depth_mm=350, seat_height_mm=460):
    seat_y = seat_height_mm-16
    a, b = [0, seat_y, 45], [0, seat_y+176, -35]
    top = seat_height_mm+300
    hinge_y = b[1]
    frame_angle = math.degrees(math.atan2(b[2]-a[2], b[1]-a[1]))
    m = dict(kind="planar_pin_slot", name="座面转动 / 后架转动 / 横销槽内滑动",
             ground_ids=[], driver_ids=[], follower_ids=[], pin_ids=[],
             drive_pivot_mm=a, follower_pivot_mm=b, pin_radius_mm=seat_depth_mm*135/350,
             closed_angle_deg=frame_angle-90, slot_limits_mm=[1, 1000], progress=0,
             reference_note="IKEA PS 2026 folding chair，106.178.94。公开外形尺寸与照片近似重建；轴距、槽长和五金未实测。运动闭环可计算，不代表原厂精确机构、无碰撞或可制造。")
    parts = []
    lengths = [state(m, t/100)["slider_mm"] for t in range(101)]
    m["slot_limits_mm"] = [math.floor(min(lengths)-4), math.ceil(max(lengths)+6)]
    half = seat_width_mm/2

    def part(id, name, size, pos, material, body, angle=0):
        parts.append(dict(id=id, name=name, size_mm=size, position_mm=pos,
                          rotation_deg=[angle, 0, 0], material_id=material, features=[]))
        m[body+"_ids"].append(id)

    def front_z(y):
        return a[2]+(y-a[1])*math.tan(math.radians(frame_angle))

    for side, x in (("l", -half-20), ("r", half+20)):
        part("front_"+side, "前架 / 靠背立柱 "+side, [30, top/math.cos(math.radians(frame_angle)), 30],
             [x, top/2, front_z(top/2)], "birch", "ground", frame_angle)
        part("hinge_"+side, "后架转轴 "+side, [22, 32, 32], [x, b[1], b[2]], "black", "ground", frame_angle)
        part("seat_hinge_"+side, "座面转轴 "+side, [22, 14, 14], [x, a[1], a[2]], "pin", "ground")
    part("back", "红色靠背", [seat_width_mm+10, 90, 22], [0, top-50, front_z(top-50)], "red", "ground", frame_angle)
    part("front_brace", "前架横撑", [seat_width_mm+10, 26, 26], [0, 125, front_z(125)], "birch", "ground", frame_angle)
    center_z = a[2]+seat_depth_mm/2-m["pin_radius_mm"]
    part("seat", "蓝色座板", [seat_width_mm, 12, seat_depth_mm], [0, seat_height_mm-6, center_z], "blue", "driver")
    for side, x in (("l", -half+13), ("r", half-13)):
        part("seat_rail_"+side, "座框侧梁 "+side, [24, 30, seat_depth_mm], [x, seat_y-11, center_z], "blue", "driver")
    rear_angle = state(m, 0)["follower_angle_deg"]
    slope = math.tan(math.radians(rear_angle))
    for side, x in (("l", -half+10), ("r", half-10)):
        part("rear_"+side, "后架导槽腿 "+side, [24, hinge_y/math.cos(math.radians(rear_angle)), 28],
             [x, hinge_y/2, b[2]-hinge_y/2*slope], "black", "follower", rear_angle)
        # A visible inset represents the guide. Exact machining is deliberately not issued.
        distance = sum(m["slot_limits_mm"])/2
        rad = math.radians(rear_angle)
        part("guide_"+side, "导槽轨迹 "+side, [2, m["slot_limits_mm"][1]-m["slot_limits_mm"][0], 10],
             [x+(13 if x > 0 else -13), b[1]-distance*math.cos(rad), b[2]-distance*math.sin(rad)],
             "guide", "follower", rear_angle)
    part("rear_brace", "后架横撑", [seat_width_mm-20, 25, 25], [0, 140, b[2]-(hinge_y-140)*slope], "black", "follower", rear_angle)
    pin = state(m, 0)["pin_mm"]
    part("slider_axle", "座后横销 / 滑块", [seat_width_mm+10, 12, 12], pin, "pin", "pin")
    for side, x in (("l", -half-7), ("r", half+7)):
        part("slider_"+side, "槽内滑销 "+side, [10, 18, 18], [x, pin[1], pin[2]], "pin", "pin")
    materials = {key: dict(name=name, kind="solid_wood", properties={"color": color}) for key, name, color in (
        ("birch", "桦木 · 外形参考", "#dbc69c"), ("blue", "蓝色座面 · 外形参考", "#4a94bd"),
        ("red", "红色靠背 · 外形参考", "#c43544"), ("black", "后架 · 外形参考", "#252b31"),
        ("guide", "导槽标记 · 非加工槽图", "#58636b"), ("pin", "滑销 / 转轴标记", "#1945ff"))}
    return Project(name="IKEA PS 2026 · 折叠椅机构参考", parts=parts, materials=materials, mechanism=m,
                   scope="unsupported", scope_reason="支持机构编辑与运动预览；尚未验证折叠家具制造。",
                   reconstruction=True, references=[dict(id="ikea-folding", name="IKEA PS 2026 folding chair · 106.178.94", kind="link", url=SOURCE)],
                   assumptions=[m["reference_note"]])
