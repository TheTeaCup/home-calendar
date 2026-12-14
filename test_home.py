import os
import tempfile
import unittest

tmp = tempfile.TemporaryDirectory()
os.environ["HOUSE_DATA"] = tmp.name
os.environ["STATION_KEY"] = "demo"
from app import *


class Home(unittest.TestCase):
    def test_flow(self):
        app.testing = True
        a, b = app.test_client(), app.test_client()
        pw = "long-test-password"
        with closing(db()) as c:
            c.execute(
                "insert into users values(NULL,'A',?,1)", (generate_password_hash(pw),)
            )

        def post(client, path, **data):
            client.get("/")
            with client.session_transaction() as s:
                data["csrf"] = s["csrf"]
            return client.post("/" + path, data=data, follow_redirects=True)

        self.assertEqual(a.get("/board.png").status_code, 403)
        post(a, "login", name="A", password=pw)
        from unittest.mock import patch
        from test_ecowitt import SAMPLE
        import app as home

        post(a, "gateway", ip="192.168.1.10")
        with patch.object(
            home.ecowitt, "read", return_value=home.ecowitt.parse(SAMPLE)
        ):
            home.poll_weather()
        with patch.object(home.ecowitt, "read", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                home.poll_weather()
        with closing(db()) as c:
            self.assertEqual(home.snapshot(c)[2]["tempf"], 45.9)
            c.execute("update weather set stamp=0")
            self.assertFalse(home.snapshot(c)[2])
        self.assertIn(
            b"Aircraft receiver",
            post(a, "radar", ip="192.168.1.10", radius="5", ceiling="35000").data,
        )
        post(a, "invite", name="B", password=pw)
        post(b, "login", name="B", password=pw)
        self.assertEqual(post(b, "gateway", ip="").status_code, 403)
        self.assertEqual(
            post(b, "radar", ip="", radius="5", ceiling="35000").status_code, 403
        )
        post(b, "invite", name="C", password=pw)
        post(
            a,
            "attach",
            name="Secret",
            url="https://calendar.google.com/demo.ics",
            mode="busy",
        )
        page = post(b, "detach", id=1)
        self.assertNotIn(b"Secret", page.data)
        with closing(db()) as c:
            self.assertEqual(c.execute("select count(*) from users").fetchone()[0], 2)
            self.assertEqual(c.execute("select count(*) from feeds").fetchone()[0], 1)
        post(
            b,
            "event",
            name="Dinner",
            start="2099-01-01T19:00",
            finish="2099-01-01T20:00",
        )
        self.assertIn(b"Dinner", a.get("/").data)
        self.assertEqual(b.post("/cancel", data={"id": 1}).status_code, 403)
        self.assertEqual(
            station.test_client()
            .post("/weather", data={"tempf": "71", "PASSKEY": "demo"})
            .status_code,
            200,
        )
        self.assertEqual(a.get("/board.png").mimetype, "image/png")

    def test_repeat(self):
        date = now().strftime("%Y%m%d")
        data = f"""BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:abc
DTSTART:{date}T120000
DTEND:{date}T130000
SUMMARY:Private appointment
RRULE:FREQ=DAILY;COUNT=3
END:VEVENT
END:VCALENDAR"""
        self.assertEqual(len(json.loads(parse(data, "busy"))), 3)
        self.assertNotIn("Private", parse(data, "busy"))
        self.assertIn("Private", parse(data, "details"))
