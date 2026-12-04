"""Analytical planar hinge / pin-slot solver. Millimetres, right-handed XYZ.

The follower angle and slider displacement are solved from loop closure, not
independently animated. Stored parts always describe the open design geometry.
"""
from copy import deepcopy
import math


def rotate_x(point, angle):
    c, s = math.cos(angle), math.sin(angle)
    x, y, z = point
    return [x, c*y-s*z, s*y+c*z]


def state(mechanism, progress):
    if not math.isfinite(progress) or not 0 <= progress <= 1:
        raise ValueError("折叠进度必须在 0 到 1 之间")
    a, b = mechanism["drive_pivot_mm"], mechanism["follower_pivot_mm"]
    angle = math.radians(mechanism["closed_angle_deg"] * progress)
    offset = rotate_x([0, 0, -mechanism["pin_radius_mm"]], angle)
    pin = [a[i]+offset[i] for i in range(3)]
    dy, dz = pin[1]-b[1], pin[2]-b[2]
    distance = math.hypot(dy, dz)
    if distance < 1:
        raise ValueError("滑销不能与后架转轴重合")
    follower = math.atan2(-dz, -dy)
    return {"progress": progress, "driver_angle_deg": math.degrees(angle),
            "follower_angle_deg": math.degrees(follower), "slider_mm": distance,
            "pin_mm": pin}


def validate_mechanism(m):
    a, b = m["drive_pivot_mm"], m["follower_pivot_mm"]
    values = [*a, *b, m["pin_radius_mm"], m["closed_angle_deg"], *m["slot_limits_mm"], m["progress"]]
    if any(not math.isfinite(v) or abs(v) > 10000 for v in values):
        raise ValueError("机构参数必须是范围内的有限数值")
    if abs(a[0]-b[0]) > 1e-6:
        raise ValueError("平面机构的两转轴基准必须处于同一 X 平面")
    lo, hi = m["slot_limits_mm"]
    if lo < 1 or hi <= lo or hi > 2000:
        raise ValueError("导槽范围无效")
    # Distance extrema occur where d(P-B)^2/dθ = 0, plus interval endpoints.
    end = math.radians(m["closed_angle_deg"])
    candidates = [0, end]
    root = math.atan2(-(a[1]-b[1]), a[2]-b[2])
    for k in range(-3, 4):
        angle = root + k*math.pi
        if end <= angle <= 0:
            candidates.append(angle)
    for angle in candidates:
        pose = state(m, angle/end)
        if not lo-1e-7 <= pose["slider_mm"] <= hi+1e-7:
            raise ValueError("运动范围超出导槽；请调整折叠角度、轴距或导槽限位")


def project_pose(project, progress=None):
    data = project.model_dump(mode="json") if hasattr(project, "model_dump") else project
    m = data.get("mechanism")
    if not m:
        raise ValueError("当前项目没有机构定义")
    validate_mechanism(m)
    pose = state(m, m["progress"] if progress is None else progress)
    base = state(m, 0)
    driver, follower, pins = set(m["driver_ids"]), set(m["follower_ids"]), set(m["pin_ids"])
    parts = deepcopy(data["parts"])
    for part in parts:
        pid = part["id"]
        if pid in pins:
            part["position_mm"] = [part["position_mm"][i]+pose["pin_mm"][i]-base["pin_mm"][i] for i in range(3)]
        elif pid in driver or pid in follower:
            pivot = m["drive_pivot_mm"] if pid in driver else m["follower_pivot_mm"]
            degrees = pose["driver_angle_deg"] if pid in driver else pose["follower_angle_deg"]-base["follower_angle_deg"]
            offset = rotate_x([part["position_mm"][i]-pivot[i] for i in range(3)], math.radians(degrees))
            part["position_mm"] = [pivot[i]+offset[i] for i in range(3)]
            part["rotation_deg"][0] += degrees
    return {"revision": data["revision"], "state": pose, "parts": parts,
            "slider_travel_mm": pose["slider_mm"]-base["slider_mm"],
            "scope": "平面刚体运动关系；未验证碰撞、强度、锁止与制造公差"}
