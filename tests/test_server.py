"""Integration tests for FastAPI static client serving and WebSocket endpoint."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from src.main import STARTER_WORLD_FILE, create_app


class ServerIntegrationTests(unittest.TestCase):
    """Verify static client assets and WebSocket gameplay flow."""

    def test_static_assets_and_websocket_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            app = create_app(
                world_file=STARTER_WORLD_FILE,
                db_path=Path(tmpdir) / "test_server.db",
                tick_interval=10.0,
            )

            with TestClient(app) as client:
                self.assertEqual(client.get("/health").json(), {"status": "ok"})

                html_res = client.get("/")
                self.assertEqual(html_res.status_code, 200)
                self.assertIn("id=\"screen-connect\"", html_res.text)
                self.assertIn("id=\"panel-options\"", html_res.text)
                self.assertIn("id=\"opt-audio\"", html_res.text)
                self.assertIn("id=\"screen-character\"", html_res.text)
                self.assertIn("id=\"screen-world\"", html_res.text)
                self.assertIn("id=\"map-panel\"", html_res.text)
                self.assertIn("id=\"char-hud\"", html_res.text)
                self.assertIn("id=\"event-log\"", html_res.text)
                self.assertIn("id=\"location-banner\"", html_res.text)

                self.assertEqual(client.get("/css/style.css").status_code, 200)
                self.assertEqual(client.get("/js/client.js").status_code, 200)
                self.assertEqual(client.get("/js/audio.js").status_code, 200)

                with client.websocket_connect("/ws?name=Tester") as ws:
                    char_event = ws.receive_json()
                    self.assertEqual(char_event["type"], "character")
                    self.assertEqual(char_event["character"]["name"], "Tester")

                    initial = ws.receive_json()
                    self.assertEqual(initial["type"], "room")
                    self.assertEqual(initial["room_id"], "starter:square")
                    self.assertIn("map", initial)
                    self.assertEqual(initial["map"]["player_x"], 5)
                    self.assertEqual(initial["map"]["player_y"], 6)
                    self.assertEqual(initial["map"]["width"], 16)
                    self.assertEqual(initial["map"]["height"], 12)
                    self.assertEqual(len(initial["map"]["tiles"]), 192)

                    ws.send_json({"command": "stats"})
                    stats_ev = ws.receive_json()
                    self.assertEqual(stats_ev["type"], "info")
                    self.assertIn("Tester", stats_ev["text"])

                    ws.send_json({"command": "e"})
                    moved = ws.receive_json()
                    self.assertEqual(moved["type"], "room")
                    self.assertEqual(moved["x"], 6)
                    self.assertEqual(moved["y"], 6)

                    ws.send_json({"command": "say Hello tavern!"})
                    said = ws.receive_json()
                    self.assertEqual(said["type"], "say")
                    self.assertEqual(said["text"], "Tester says: Hello tavern!")
