"""The warehouse is user-managed local stock, not a project material plan."""
import json

import pytest

from app.workbench import warehouse


def test_warehouse_add_list_delete(tmp_path, monkeypatch):
    monkeypatch.setattr(warehouse, "PATH", tmp_path / "warehouse.json")
    assert warehouse.list_items() == []
    item = warehouse.add_item({"name": "余料", "kind": "sheet", "dims": "300 × 400 mm", "quantity": 1})
    assert item["name"] == "余料"
    assert warehouse.list_items()[0]["id"] == item["id"]
    assert oct((tmp_path / "warehouse.json").stat().st_mode & 0o777) == "0o600"
    warehouse.delete_item(item["id"])
    assert warehouse.list_items() == []


def test_warehouse_rejects_bad_entries(tmp_path, monkeypatch):
    monkeypatch.setattr(warehouse, "PATH", tmp_path / "warehouse.json")
    with pytest.raises(ValueError):
        warehouse.add_item({"name": "", "kind": "sheet"})
    with pytest.raises(ValueError):
        warehouse.add_item({"name": "x", "kind": "nope"})
    with pytest.raises(ValueError):
        warehouse.add_item({"name": "x", "quantity": 0})


def test_warehouse_quantity_updates_and_removes_at_zero(tmp_path, monkeypatch):
    monkeypatch.setattr(warehouse, "PATH", tmp_path / "warehouse.json")
    item = warehouse.add_item({"name": "五金", "kind": "hardware", "quantity": 1})
    items = warehouse.set_quantity(item["id"], 3)
    assert items[0]["quantity"] == 3
    items = warehouse.set_quantity(item["id"], 2)
    assert items[0]["quantity"] == 2
    items = warehouse.set_quantity(item["id"], 0)
    assert items == []
    with pytest.raises(ValueError):
        warehouse.set_quantity(item["id"], 1)


def test_warehouse_accepts_user_recorded_offcuts(tmp_path, monkeypatch):
    monkeypatch.setattr(warehouse, "PATH", tmp_path / "warehouse.json")
    item = warehouse.add_item({
        "name": "桦木板余料",
        "kind": "offcut",
        "dims": "320 × 180 mm",
        "quantity": 2,
        "note": "用户手动入库",
    })
    assert item["kind"] == "offcut"
    assert item["quantity"] == 2
    assert warehouse.list_items() == [item]


def test_warehouse_preserves_structured_material_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(warehouse, "PATH", tmp_path / "warehouse.json")
    item = warehouse.add_item({
        "name": "白蜡木实木板", "kind": "sheet", "quantity": 1,
        "dims": "2000 × 600 × 24 mm", "material_kind": "solid_wood",
        "grain_axis": "x", "color": "#c4aa78",
        "stock_dimensions_mm": [2000, 600, 24],
    })
    assert item["material_kind"] == "solid_wood"
    assert item["grain_axis"] == "x"
    assert item["stock_dimensions_mm"] == [2000.0, 600.0, 24.0]
    assert warehouse.list_items() == [item]


def test_warehouse_rejects_invalid_material_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(warehouse, "PATH", tmp_path / "warehouse.json")
    with pytest.raises(ValueError):
        warehouse.add_item({"name": "bad", "material_kind": "steel"})
    with pytest.raises(ValueError):
        warehouse.add_item({"name": "bad", "material_kind": "panel", "color": "red"})
