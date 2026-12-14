"""Local readsb polling. Coordinates stay in memory."""

import json
import logging
import math
import threading
import time
from contextlib import closing
from datetime import datetime
from http.client import HTTPConnection

from ecowitt import address

SCHEMA = """
CREATE TABLE IF NOT EXISTS radar(id INTEGER PRIMARY KEY,ip TEXT,radius REAL,ceiling INTEGER);
CREATE TABLE IF NOT EXISTS passes(id INTEGER PRIMARY KEY,hex TEXT,last REAL,details TEXT);
"""
changed = threading.Event()
ready = threading.Event()
status = "Starting"


def settings(c):
    row = c.execute("SELECT ip,radius,ceiling FROM radar WHERE id=1").fetchone()
    if row:
        return tuple(row)
    import os

    return os.getenv("ADSB_IP", ""), 5.0, 35000


def configure(c, ip, radius, ceiling):
    if ip:
        address(ip)
    if not 0.1 <= radius <= 100 or not 1000 <= ceiling <= 65000:
        raise ValueError
    c.execute("BEGIN IMMEDIATE")
    if settings(c) != (ip, radius, ceiling):
        c.execute("DELETE FROM passes")
    c.execute("REPLACE INTO radar VALUES(1,?,?,?)", (ip, radius, ceiling))
    c.commit()
    changed.set()


def fetch(ip, name):
    conn = HTTPConnection(address(ip), 8507, timeout=3)
    try:
        conn.request("GET", f"/data/{name}.json")
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"HTTP {response.status}")
        return json.loads(response.read(4000000))
    finally:
        conn.close()


def coords(item):
    lat, lon = float(item["lat"]), float(item["lon"])
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError
    return math.radians(lat), math.radians(lon)


def nearby(receiver, feed, radius, ceiling, now):
    lat, lon = coords(receiver)
    stamp = float(feed["now"])
    if not -15 <= now - stamp <= 60 or not isinstance(feed["aircraft"], list):
        raise ValueError("Stale or invalid feed")
    found = []
    for a in feed["aircraft"]:
        try:
            y, x = coords(a)
            height = float(a.get("alt_baro", a.get("alt_geom")))
            age = float(a.get("seen_pos", a.get("seen", 0)))
            if not (
                0 <= age <= 30 and now - stamp + age <= 60 and 0 < height <= ceiling
            ):
                continue
            h = (
                math.sin((y - lat) / 2) ** 2
                + math.cos(lat) * math.cos(y) * math.sin((x - lon) / 2) ** 2
            )
            miles = 2 * 3958.76 * math.asin(math.sqrt(min(1, h)))
            if miles > radius:
                continue
            ident = a["hex"].strip().upper()
            if not ident:
                continue
            speed = a.get("gs")
            mph = (
                round(speed * 1.15077945)
                if isinstance(speed, (int, float)) and 0 <= speed < 3000
                else None
            )
            found.append(
                dict(
                    hex=ident,
                    flight=str(a.get("flight") or "").strip()[:12] or ident,
                    model=str(a.get("t") or "")[:8],
                    feet=round(height),
                    mph=mph,
                    miles=miles,
                    stamp=stamp - age,
                )
            )
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
            continue
    return sorted(found, key=lambda f: f["miles"])


def record(c, tracks, now):
    # Merge consecutive observations and retain the closest sampled point.
    c.execute("DELETE FROM passes WHERE last<?", (now - 86400,))
    for track in tracks:
        prev = c.execute(
            "SELECT * FROM passes WHERE hex=? ORDER BY last DESC LIMIT 1",
            (track["hex"],),
        ).fetchone()
        stamp = track["stamp"]
        if prev and stamp <= prev["last"]:
            continue
        if prev and stamp - prev["last"] < 300:
            best = min((json.loads(prev["details"]), track), key=lambda f: f["miles"])
            c.execute(
                "UPDATE passes SET last=?,details=? WHERE id=?",
                (stamp, json.dumps(best), prev["id"]),
            )
        else:
            c.execute(
                "INSERT INTO passes VALUES(NULL,?,?,?)",
                (track["hex"], stamp, json.dumps(track)),
            )


def history(c, t):
    rows = c.execute(
        "SELECT details FROM passes WHERE last>=? ORDER BY last DESC,json_extract(details,'$.miles') ASC LIMIT 100",
        (t.timestamp() - 86400,),
    )
    result = []
    for row in rows:
        f = json.loads(row[0])
        dt = datetime.fromtimestamp(f["stamp"], t.tzinfo)
        f["when"] = ("" if dt.date() == t.date() else "Yesterday ") + dt.strftime(
            "%I:%M %p"
        ).lstrip("0")
        result.append(f)
    return result


def worker(db):
    global status
    receiver = None
    while True:
        changed.clear()
        try:
            with closing(db()) as c:
                config = settings(c)
                ip, radius, ceiling = config
                if ip:
                    if not receiver or ip != source or time.monotonic() >= expires:
                        receiver = fetch(ip, "receiver")
                        source = ip
                        expires = time.monotonic() + 600
                    tracks = nearby(
                        receiver, fetch(ip, "aircraft"), radius, ceiling, time.time()
                    )
                    c.execute("BEGIN IMMEDIATE")
                    if settings(c) == config:
                        record(c, tracks, time.time())
                        status = f"{len(tracks)} nearby"
                    c.commit()
                else:
                    status = "Tracking off"
        except Exception as exc:
            if status != "Receiver offline":
                logging.warning("Aircraft polling failed: %s", exc)
            status = "Receiver offline"
            receiver = None
        finally:
            ready.set()
        changed.wait(10)
