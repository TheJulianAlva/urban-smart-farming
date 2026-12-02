"""Entorno de pruebas: variables ficticias y un Supabase en memoria."""

import os
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

os.environ.update(
    SUPABASE_URL="http://localhost:1", SUPABASE_KEY="a.b.c", SUPABASE_SERVICE_KEY="a.b.c",
    GEMINI_API_KEY="test", SIMULATOR_ENABLED="false", MQTT_BROKER_HOST="",
)


class Query:
    def __init__(self, rows):
        self.rows, self.filters, self.op, self.payload = rows, [], "select", None
        self.sort, self.window, self.single = None, None, False

    def select(self, *_):
        return self

    def insert(self, payload):
        self.op, self.payload = "insert", payload
        return self

    def update(self, payload):
        self.op, self.payload = "update", payload
        return self

    def delete(self):
        self.op = "delete"
        return self

    def eq(self, column, value):
        self.filters.append(lambda r: r.get(column) == value)
        return self

    def in_(self, column, values):
        self.filters.append(lambda r: r.get(column) in values)
        return self

    def gte(self, column, value):
        self.filters.append(lambda r: r[column] >= value)
        return self

    def order(self, column, desc=False):
        self.sort = (column, desc)
        return self

    def limit(self, n):
        self.window = (0, n)
        return self

    def range(self, start, end):
        self.window = (start, end + 1)
        return self

    def maybe_single(self):
        self.single = True
        return self

    def execute(self):
        if self.op == "insert":
            now = datetime.now(timezone.utc).isoformat()
            row = {"id": str(uuid.uuid4()), "recorded_at": now, "started_at": now, **self.payload}
            self.rows.append(row)
            return SimpleNamespace(data=[row])
        found = [r for r in self.rows if all(f(r) for f in self.filters)]
        if self.op == "update":
            for r in found:
                r.update(self.payload)
        if self.op == "delete":
            for r in found:
                self.rows.remove(r)
        if self.sort:
            found.sort(key=lambda r: r[self.sort[0]], reverse=self.sort[1])
        if self.window:
            found = found[slice(*self.window)]
        if self.single:
            # Igual que supabase-py: None cuando no hay filas
            return SimpleNamespace(data=found[0]) if found else None
        return SimpleNamespace(data=found)


class FakeSupabase:
    def __init__(self):
        self.tables = {}

    def table(self, name):
        return Query(self.tables.setdefault(name, []))


USER = {"sub": "user-1", "email": "demo@example.com"}
CROP = "11111111-1111-1111-1111-111111111111"
DEVICE = "22222222-2222-2222-2222-222222222222"


@pytest.fixture
def db(monkeypatch):
    fake = FakeSupabase()
    from app.main import app  # noqa: F401  (carga todos los módulos)
    import sys

    for name, module in list(sys.modules.items()):
        if name.startswith("app.") and hasattr(module, "supabase_client"):
            monkeypatch.setattr(module, "supabase_client", fake)

    fake.tables.update(
        Crop=[{"id": CROP, "user_id": USER["sub"], "profile_id": "p1", "custom_name": "Albahaca"}],
        CropProfile=[{"id": "p1", "min_moisture": 50, "max_moisture": 70, "min_light_percentage": 15}],
        Device=[{"id": DEVICE, "crop_id": CROP, "mac_address": "SIM-ABC123"}],
    )
    from app.services.simulator import simulator

    simulator._pots.clear()
    return fake


@pytest.fixture
def client(db):
    from fastapi.testclient import TestClient

    from app.core.security import get_current_user
    from app.main import app

    app.dependency_overrides[get_current_user] = lambda: USER
    yield TestClient(app)
    app.dependency_overrides.clear()
