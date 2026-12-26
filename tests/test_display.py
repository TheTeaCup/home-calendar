"""Run from the repository root with python -m unittest discover -s tests."""
import os
import secrets
import tempfile
import unittest
from unittest.mock import patch


class DisplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.token = secrets.token_hex(32)
        env = patch.dict(os.environ, HOUSE_DATA=directory.name, PANEL="ESP32",
                         DISPLAY_TOKEN=cls.token, HOUSE_HTTP_HOST="192.168.0.3",
                         HOUSE_PORT="18743", HOUSE_NET="192.168.0.0/24")
        env.start()
        cls.addClassCleanup(env.stop)
        import app
        cls.server = app
        cls.client = app.app.test_client()

    def get(self, path="/api/display.bin", token=None, ip="192.168.0.57"):
        return self.client.get(
            path, base_url="http://192.168.0.3:18743",
            headers={"Authorization": "Bearer " + (self.token if token is None else token)},
            environ_overrides={"REMOTE_ADDR": ip},
        )

    def test_access(self):
        self.assertEqual(self.get(token="wrong").status_code, 403)
        self.assertEqual(self.get(ip="10.0.0.1").status_code, 403)
        self.assertEqual(self.get("/board.png").status_code, 403)
        with patch.object(self.server, "remote_panel", False):
            self.assertEqual(self.get().status_code, 403)

    def test_frame(self):
        frame = self.get()
        self.assertEqual(frame.status_code, 200)
        self.assertEqual(frame.content_type, "application/octet-stream")
        self.assertEqual(len(frame.data), 48000)
        self.assertNotIn("Set-Cookie", frame.headers)
        self.assertEqual(self.get().status_code, 204)
