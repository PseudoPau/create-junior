"""A small local warehouse for leftovers the user chooses to keep.

It is deliberately separate from project geometry: project material plans are
estimates, not physical inventory. The user decides what to add.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from uuid import uuid4

from app.workbench.models import now

PATH = Path(__file__).resolve().parents[2] / ".data" / "warehouse.json"


def _read() -> list[dict]:
    try:
        data = json.loads(PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def list_items() -> list[dict]:
    return _read()


def add_item(payload: dict) -> dict:
    name = str(payload.get("name") or "").strip()
    spec = str(payload.get("spec") or "").strip()
    dims = str(payload.get("dims") or "").strip()
    note = str(payload.get("note") or "").strip()[:500]
    kind = str(payload.get("kind") or "sheet").strip()
    if not name:
        raise ValueError("仓库条目需要名称。")
    if kind not in {"sheet", "offcut", "profile", "hardware", "consumable"}:
        raise ValueError("仓库条目类型必须是 sheet、offcut、profile、hardware 或 consumable。")
    try:
        quantity = int(1 if payload.get("quantity") is None else payload.get("quantity"))
    except (TypeError, ValueError):
        raise ValueError("数量必须是整数。") from None
    if quantity < 1 or quantity > 10000:
        raise ValueError("数量必须在 1 到 10000 之间。")
    material_kind = payload.get("material_kind")
    if material_kind not in {None, "solid_wood", "panel"}:
        raise ValueError("板材类型必须是 solid_wood 或 panel。")
    grain_axis = str(payload.get("grain_axis") or "unknown")
    if grain_axis not in {"x", "z", "unknown"}:
        raise ValueError("木纹方向必须是 x、z 或 unknown。")
    color = str(payload.get("color") or "").strip()
    if color and not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ValueError("材质颜色必须使用六位十六进制色值。")
    stock = payload.get("stock_dimensions_mm")
    if stock is not None:
        try:
            stock = [float(value) for value in stock]
        except (TypeError, ValueError):
            raise ValueError("板材规格需要三个数字。") from None
        if len(stock) != 3 or any(value <= 0 or value > 20000 for value in stock):
            raise ValueError("板材规格需要三个 0–20000 mm 的正数。")
    item = {"id": str(uuid4()), "name": name, "kind": kind, "spec": spec,
            "dims": dims, "quantity": quantity, "note": note, "created_at": now()}
    if material_kind:
        item.update({"material_kind": material_kind, "grain_axis": grain_axis,
                     "color": color or "#bda77f", "stock_dimensions_mm": stock})
    items = _read()
    items.append(item)
    PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(PATH)
    return item


def set_quantity(item_id: str, quantity: int) -> list[dict]:
    """Set an item quantity; zero removes it from the warehouse."""
    try:
        quantity = int(quantity)
    except (TypeError, ValueError):
        raise ValueError("数量必须是整数。") from None
    if quantity < 0 or quantity > 10000:
        raise ValueError("数量必须在 0 到 10000 之间。")
    items = _read()
    item = next((entry for entry in items if entry.get("id") == item_id), None)
    if item is None:
        raise ValueError("仓库条目不存在。")
    if quantity == 0:
        items = [entry for entry in items if entry.get("id") != item_id]
    else:
        item["quantity"] = quantity
    PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(PATH)
    return items


def delete_item(item_id: str) -> list[dict]:
    items = [item for item in _read() if item.get("id") != item_id]
    PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = PATH.with_suffix(".tmp")
    temporary.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.chmod(0o600)
    temporary.replace(PATH)
    return items
