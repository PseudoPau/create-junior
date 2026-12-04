"""All user data can live outside the installed application directory."""
import os
import subprocess
import sys

from app.workbench.paths import data_dir
from app.workbench.store import WorkbenchStore


def test_default_data_directory_is_independent_of_cwd(tmp_path, monkeypatch):
    monkeypatch.delenv("CREATE_JUNIOR_DATA_DIR", raising=False)
    before = data_dir()
    monkeypatch.chdir(tmp_path)
    assert data_dir() == before
    assert WorkbenchStore().root == before / "workbench"


def test_configured_data_directory_is_shared(tmp_path):
    location = tmp_path / "junior data"
    env = {**os.environ, "CREATE_JUNIOR_DATA_DIR": str(location)}
    code = """
from app.workbench import ai, warehouse
from app.workbench.store import WorkbenchStore
assert ai.CONFIG_PATH == WorkbenchStore().root.parent / 'ai-config.json'
assert warehouse.PATH == WorkbenchStore().root.parent / 'warehouse.json'
ai.save_ai_config('none', '', '', 'test-secret')
warehouse.add_item({'name': '测试板材'})
assert ai.CONFIG_PATH.exists() and warehouse.PATH.exists()
"""
    subprocess.run([sys.executable, "-c", code], env=env, check=True)
    assert (location / "ai-config.json").exists()
    assert (location / "warehouse.json").exists()
