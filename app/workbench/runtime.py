"""Request-local stores for the stateless public demo; local work stays unchanged."""
from contextvars import ContextVar
from pathlib import Path

from app.workbench.store import WorkbenchStore

request_store: ContextVar[WorkbenchStore | None] = ContextVar("junior_request_store", default=None)
request_data: ContextVar[Path | None] = ContextVar("junior_request_data", default=None)


class StoreProxy:
    def __init__(self, default: WorkbenchStore):
        self.default = default

    def __getattr__(self, name):
        active = request_store.get()
        return getattr(active if active is not None else self.default, name)
