import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.routers import christmas as event, christmas_admin as admin


class ChristmasAdminTest(unittest.TestCase):
    def test_permissions_reset_and_revote(self):
        app = FastAPI()
        for router in (event.router, admin.router):
            app.include_router(router, prefix="/api/v1")
        api = "/api/v1/christmas"
        panel = api + "-admin"
        with tempfile.TemporaryDirectory() as folder, patch.object(event, "DATA", Path(folder)), \
                patch.object(event, "DEADLINE", 4102444800), TestClient(app, base_url="https://testserver") as client:
            root = Path(folder)
            (root / "names.txt").write_text("A\nB", encoding="utf8")
            (root / "photos").mkdir()
            entries = []
            for prefix, _ in event.GROUPS.values():
                (root / "photos" / f"{prefix}01-1800.jpg").touch()
                entries.append(dict(code=prefix+"01", name="C"))
            (root / "entries.json").write_text(json.dumps(entries), encoding="utf8")
            self.assertEqual(client.get(panel).status_code, 401)
            role = SimpleNamespace(is_active=True, permissions=[])
            app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role=role, display_name="Admin")
            self.assertEqual(client.get(panel).status_code, 403)
            self.assertEqual(client.post(panel+"/reset", json={}).status_code, 403)
            role.permissions.append(SimpleNamespace(code="system.users.manage"))
            for name in ("B", "A"):
                client.cookies.clear()
                client.post(api+"/enter", json={"name": name}).raise_for_status()
                for category in event.GROUPS:
                    client.post(api+"/vote", json=dict(category=category, photo=1)).raise_for_status()
            def snapshot():
                return client.get(panel).raise_for_status().json()
            body = dict(name="A", scope="team", revision=snapshot()["people"][0]["revision"])
            self.assertEqual(client.post(panel+"/reset", json=body).json(), {"removed": 1})
            self.assertEqual(sum(w["votes"] for w in snapshot()["works"]), 5)
            client.post(api+"/vote", json=dict(category="team", photo=1)).raise_for_status()
            self.assertEqual(client.post(panel+"/reset", json=body).status_code, 409)
            body.update(scope="all", revision=snapshot()["people"][0]["revision"])
            self.assertEqual(client.post(panel+"/reset", json=body).json(), {"removed": 3})
            data = snapshot()
            self.assertEqual([p["count"] for p in data["people"]], [0, 3])
            self.assertEqual(len(data["history"]), 2)
            self.assertEqual(client.get(api+"/voters").json(), ["B"])
