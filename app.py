import calendar
import hmac
import ipaddress
import json
import logging
import os
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener
from zoneinfo import ZoneInfo

import recurring_ical_events
from flask import (
    Flask,
    Response,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
)
from icalendar import Calendar
from werkzeug.security import check_password_hash, generate_password_hash

import ecowitt
import flights
from board import draw

app = Flask(__name__)
root = Path(os.getenv("HOUSE_DATA", Path(__file__).parent / "instance"))
root.mkdir(mode=0o700, parents=True, exist_ok=True)
key = root / "secret"
if not key.exists():
    key.write_bytes(secrets.token_bytes(32))
app.config.update(
    SECRET_KEY=key.read_bytes(),
    SESSION_COOKIE_SAMESITE="Strict",
    SESSION_COOKIE_SECURE=os.getenv("HTTPS") == "1",
    MAX_CONTENT_LENGTH=16384,
)
tz = ZoneInfo(os.getenv("HOUSE_TZ", "America/New_York"))
now = lambda: datetime.now(tz)


def db():
    c = sqlite3.connect(root / "home.db", isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("pragma foreign_keys=on")
    return c


with closing(db()) as c:
    c.executescript(flights.SCHEMA)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT UNIQUE COLLATE NOCASE,pw TEXT,admin INT);
    CREATE TABLE IF NOT EXISTS feeds(id INTEGER PRIMARY KEY AUTOINCREMENT,owner REFERENCES users ON DELETE CASCADE,label TEXT,url TEXT,mode TEXT,cache TEXT DEFAULT '[]',status TEXT DEFAULT 'Waiting');
    CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,owner REFERENCES users ON DELETE SET NULL,title TEXT,start TEXT,finish TEXT);
    CREATE TABLE IF NOT EXISTS screen(id INTEGER PRIMARY KEY,minutes INTEGER);
    CREATE TABLE IF NOT EXISTS gateway(id INTEGER PRIMARY KEY,ip TEXT);
    CREATE TABLE IF NOT EXISTS weather(id INTEGER PRIMARY KEY,data TEXT,stamp REAL);
    """)

    if "all_day" not in {row["name"] for row in c.execute("pragma table_info(events)")}:
        c.execute("alter table events add column all_day integer not null default 0")


@app.cli.command("setup")
def setup():
    import getpass

    name = input("Admin name: ").strip()
    pw = getpass.getpass("Password (12+ characters): ")
    with closing(db()) as c:
        if (
            not name
            or len(name) > 24
            or len(pw) < 12
            or c.execute("select 1 from users").fetchone()
        ):
            raise SystemExit("Check name/password or existing setup.")
        c.execute(
            "insert into users values(NULL,?,?,1)", (name, generate_password_hash(pw))
        )


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def validate(url):
    p = urlsplit(url)
    host = p.netloc.lower()
    if p.scheme != "https" or not (
        host
        in (
            "calendar.google.com",
            "outlook.live.com",
            "outlook.office365.com",
            "outlook.office.com",
            "outlook.office365.us",
            "icloud.com",
        )
        or host.endswith(".icloud.com")
        and host.split(".")[0].isalnum()
        and host.count(".") == 2
    ):
        raise ValueError


def local(d):
    if not isinstance(d, datetime):
        d = datetime.combine(d, datetime.min.time())
    return d.astimezone(tz) if d.tzinfo else d.replace(tzinfo=tz)


def parse(data, mode):
    today = now().date()
    rows = []
    for e in recurring_ical_events.of(Calendar.from_ical(data)).between(
        today - timedelta(days=1), today + timedelta(days=62)
    ):
        if e.get("status") == "CANCELLED":
            continue
        start = e.decoded("dtstart")
        end = e.decoded("dtend") if "DTEND" in e else start + timedelta(hours=1)
        title = (
            str(e.get("summary", "Event"))[:100]
            if mode == "details" and e.get("class", "PUBLIC") == "PUBLIC"
            else "Busy"
        )
        rows.append(
            [
                local(start).isoformat(),
                local(end).isoformat(),
                title,
                not isinstance(start, datetime),
            ]
        )
    return json.dumps(rows)


weather_changed = threading.Event()


def gateway(c):
    row = c.execute("select ip from gateway where id=1").fetchone()
    return row[0] if row else os.getenv("ECOWITT_IP", "")


def poll_weather():
    with closing(db()) as c:
        ip = gateway(c)
        if not ip:
            return
        data = ecowitt.read(ip)
        c.execute("BEGIN IMMEDIATE")
        if gateway(c) == ip:
            c.execute(
                "replace into weather values(1,?,?)", (json.dumps(data), time.time())
            )
        c.commit()


def weather_worker():
    while True:
        weather_changed.clear()
        try:
            poll_weather()
        except Exception as error:
            logging.warning(
                "Ecowitt unavailable (%s). Retrying in 60 seconds.",
                type(error).__name__,
            )
        finally:
            first_poll.set()
        weather_changed.wait(60)


first_poll = threading.Event()
refresh = threading.Event()


def sync():
    with closing(db()) as c:
        for f in c.execute("select * from feeds where mode!='hidden'").fetchall():
            try:
                validate(f["url"])
                with build_opener(NoRedirect).open(f["url"], timeout=12) as r:
                    data = r.read(5000001)
                if len(data) > 5000000:
                    raise ValueError
                cache = parse(data, f["mode"])
                status = now().strftime("Synced %b %d %H:%M")
            except Exception:
                cache = f["cache"]
                status = "Sync failed · using last saved events"
            c.execute(
                "update feeds set cache=?,status=? where id=? and mode=?",
                (cache, status, f["id"], f["mode"]),
            )


def snapshot(c, include_past=False):
    t = now()
    rows = []

    def add(a, b, title, who, day=False, ident=None):
        a, b = map(datetime.fromisoformat, (a, b))
        if include_past or b > t or a >= t:
            rows.append(
                dict(start=a, finish=b, title=title, who=who, day=day, id=ident)
            )

    for e in c.execute(
        "SELECT events.*, users.name AS creator FROM events "
        "LEFT JOIN users ON users.id = events.owner"
    ):
        add(
            e["start"],
            e["finish"],
            e["title"],
            e["creator"] or "Shared",
            day=bool(e["all_day"]),
            ident=e["id"],
        )
    for f in c.execute(
        "select cache,name from feeds join users on owner=users.id where mode!='hidden'"
    ):
        for a, b, title, day in json.loads(f["cache"]):
            add(a, b, title, f["name"], day)
    w = c.execute("select * from weather").fetchone()
    return (
        t,
        sorted(rows, key=lambda x: x["start"]),
        json.loads(w["data"]) if w and time.time() - w["stamp"] < 1800 else {},
    )


started = time.monotonic()
intervals = (5, 10, 15, 30, 60)
panel_enabled = os.getenv("PANEL") in ("V1", "V2")
remote_panel = os.getenv("PANEL") == "ESP32"
device_token = os.getenv("DISPLAY_TOKEN", "")
if remote_panel and (len(device_token) != 64 or
                     any(c not in "0123456789abcdefABCDEF" for c in device_token)):
    raise RuntimeError("Set DISPLAY_TOKEN to a random 64-character hex string")
panel_state = "Waiting for ESP32" if remote_panel else ("Starting" if panel_enabled else "Preview only")
frame_lock = threading.Lock()
last_frame = None
last_success = None
wake = threading.Event()
manual = threading.Event()
network = (
    ipaddress.ip_network(os.environ["HOUSE_NET"]) if os.getenv("HOUSE_NET") else None
)


def minutes(c):
    row = c.execute("select minutes from screen where id=1").fetchone()
    return row[0] if row and row[0] in intervals else 5


def remaining(last, interval, requested):
    if last is None:
        return 0
    # A manual request cannot bypass the panel's minimum refresh interval.
    return max(0, last + (180 if requested else 60 * interval) - time.monotonic())


def paint():
    global last_success, panel_state
    from board import display

    first_poll.wait(8)
    flights.ready.wait(7)
    last = None
    while True:
        wake.clear()
        try:
            with closing(db()) as c:
                delay = remaining(last, minutes(c), manual.is_set())
                if not delay:
                    manual.clear()
                    image = render_board(c)
            if delay:
                wake.wait(delay)
                continue
            panel_state = "Refreshing"
            last = time.monotonic()
            display(image)
            last_success = now().strftime("%a %I:%M:%S %p")
            panel_state = "Ready"
        except Exception:
            last = time.monotonic()
            panel_state = "Refresh failed"
            logging.exception("Panel refresh failed")


def health(c):
    row = c.execute("select stamp from weather where id=1").fetchone()
    age = max(0, int(time.time() - row[0])) if row else None
    elapsed = int(time.monotonic() - started)
    return dict(
        panel="Queued" if manual.is_set() else panel_state,
        last=last_success or "No refresh yet",
        weather=f"{age // 60} min ago" if age is not None and age < 1800 else "Offline",
        aircraft=flights.status if flights.settings(c)[0] else "Off",
        uptime=f"{elapsed // 3600}h {elapsed // 60 % 60}m",
    )


@app.get("/status.json")
def status():
    if not g.u:
        abort(403)
    return health(g.c)


@app.before_request
def before():
    host = os.getenv("HOUSE_HTTP_HOST")
    if host and request.headers.get("Host") not in (host, f"{host}:{os.getenv('HOUSE_PORT', '80')}"):
        abort(400)
    if network and ipaddress.ip_address(request.remote_addr) not in network:
        abort(403)
    if request.endpoint == "device_frame":
        if not remote_panel or not hmac.compare_digest(
            request.headers.get("Authorization", "").encode(), b"Bearer " + device_token.encode()
        ):
            abort(403)
        return
    g.c = db()
    g.u = g.c.execute(
        "select * from users where id=?", (session.get("uid"),)
    ).fetchone()
    g.token = session.setdefault("csrf", secrets.token_hex(24))
    if request.method == "POST" and request.form.get("csrf") != g.token:
        abort(403)


@app.teardown_request
def close(error):
    if "c" in g:
        g.c.close()


@app.after_request
def headers(r):
    r.headers["Cache-Control"] = "no-store"
    r.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; form-action 'self'"
    )
    return r


def render_board(c):
    t, events, w = snapshot(c)
    recent = flights.history(c, t)
    return draw(
        t,
        events,
        w,
        recent[0] if recent else None,
        flights.status if flights.settings(c)[0] else "Tracking off",
    )


@app.get("/api/display.bin")
def device_frame():
    global last_frame, last_success, panel_state
    if request.method == "HEAD":
        return Response(status=405)
    with frame_lock, closing(db()) as c:
        # The ESP32 polls five minutes after drawing. Allow for clock drift.
        if remaining(last_frame, minutes(c), manual.is_set()) > 1:
            return Response(status=204)
        image = render_board(c)
        if image.mode != "1" or image.size != (800, 480):
            abort(500)
        payload = image.tobytes()
        last_frame = time.monotonic()
        last_success = now().strftime("%a %I:%M:%S %p")
        panel_state = "ESP32 frame requested"
        manual.clear()
        return Response(payload, mimetype="application/octet-stream")


@app.get("/board.png")
def png():
    if not g.u:
        abort(403)
    import io

    out = io.BytesIO()
    render_board(g.c).save(out, "PNG")
    return Response(out.getvalue(), mimetype="image/png")


def month_view(t, rows):
    today = t.date()
    try:
        selected = date.fromisoformat(request.args.get("day", today.isoformat()))
        if not 1900 <= selected.year <= 9998:
            raise ValueError
    except ValueError:
        selected = today
    first = selected.replace(day=1)
    after = (first + timedelta(days=32)).replace(day=1)
    days = list(calendar.Calendar(6).itermonthdates(selected.year, selected.month))
    occupied = set()
    agenda = []
    for event in rows:
        start = local(event["start"]).date()
        end = local(event["finish"] - timedelta(microseconds=1)).date()
        end = max(start, end)
        if start <= selected <= end:
            agenda.append(event)
        if start <= days[-1] and end >= days[0]:
            occupied.update(day for day in days if start <= day <= end)
    hour = t.hour + 1 if selected == today else 9
    begin = local(selected) + timedelta(
        hours=min(23, hour), minutes=t.minute if hour == 24 else 0
    )
    return dict(
        selected=selected,
        today=today,
        days=days,
        occupied=occupied,
        agenda=agenda,
        previous=(first - timedelta(days=1)).replace(day=1),
        following=after,
        begin=begin.strftime("%Y-%m-%dT%H:%M"),
        end=(begin + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M"),
    )


@app.get("/")
def index():
    if not g.u:
        return render_template("home.html")
    t, rows, w = snapshot(g.c, include_past=True)
    return render_template(
        "home.html",
        events=[e for e in rows if e["finish"] > t or e["start"] >= t],
        month=month_view(t, rows),
        minimum=t.strftime("%Y-%m-%dT%H:%M"),
        feeds=g.c.execute("select * from feeds where owner=?", (g.u["id"],)),
        users=g.c.execute("select id,name,admin from users"),
        zone=str(tz),
        gateway_ip=gateway(g.c) if g.u["admin"] else "",
        has_weather=bool(w),
        state=health(g.c),
        intervals=intervals,
        minutes=minutes(g.c),
        panel_enabled=panel_enabled or remote_panel,
        remote_panel=remote_panel,
        radar=flights.settings(g.c) if g.u["admin"] else None,
        routes_enabled=flights.routes_enabled(g.c),
        flight_log=flights.history(g.c, t),
        flight_status=flights.status,
    )


@app.post("/<action>")
def change(action):
    f = request.form
    q = g.c.execute
    name = f.get("name", "").strip()
    pw = f.get("password", "")
    if action == "login":
        u = q("select * from users where name=?", (name,)).fetchone()
        if u and check_password_hash(u["pw"], pw):
            session.clear()
            session["uid"] = u["id"]
        else:
            flash("Check your username and password.")
        return redirect("/")
    if not g.u:
        abort(403)
    uid = g.u["id"]
    ident = f.get("id")
    try:
        if action in ("interval", "refresh"):
            if not g.u["admin"]:
                abort(403)
            if action == "interval":
                value = int(f["minutes"])
                if value not in intervals:
                    abort(400)
                q("replace into screen values(1,?)", (value,))
                flash(f"Screen refresh set to every {value} minutes.")
            elif remote_panel:
                manual.set()
                flash("Queued for the next ESP32 poll after the three-minute minimum.")
            elif panel_enabled:
                manual.set()
                flash(
                    "Refresh queued. The screen waits at least three minutes between updates."
                )
            else:
                flash("Preview only. No physical panel configured.")
            wake.set()
        elif action == "radar":
            if not g.u["admin"]:
                abort(403)
            try:
                flights.configure(
                    g.c,
                    f["ip"].strip(),
                    float(f["radius"]),
                    int(f["ceiling"]),
                    f.get("routes") == "1",
                )
            except ValueError:
                flash("Use a private IPv4 address, 0.1–100 miles and 1,000–65,000 ft.")
            else:
                flash("Flight settings saved. Reload for new sightings.")
        elif action == "gateway":
            if not g.u["admin"]:
                abort(403)
            ip = f.get("ip", "").strip()
            if ip:
                try:
                    ip = ecowitt.address(ip)
                except ValueError:
                    flash(
                        "Enter a private IPv4 address or leave it blank to disable polling."
                    )
                    return redirect("/")
            g.c.execute("BEGIN IMMEDIATE")
            if ip != gateway(g.c):
                q("delete from weather")
            q("replace into gateway values(1,?)", (ip,))
            g.c.commit()
            weather_changed.set()
            flash("Gateway saved. Reload in a few seconds to check readings.")
        elif action == "logout":
            session.clear()
        elif (
            action == "invite"
            and g.u["admin"]
            and 0 < len(name) <= 24
            and len(pw) >= 12
        ):
            q(
                "insert into users values(NULL,?,?,0)",
                (name, generate_password_hash(pw)),
            )
        elif action == "remove" and g.u["admin"]:
            q("delete from users where id=? and admin=0", (ident,))
        elif action == "username":
            if not check_password_hash(g.u["pw"], pw):
                flash("Your current password was incorrect.")
            elif not 1 <= len(name) <= 24 or not name.isprintable():
                flash("Choose a username with 1 to 24 printable characters.")
            else:
                try:
                    q("UPDATE users SET name=? WHERE id=?", (name, uid))
                except sqlite3.IntegrityError:
                    flash("That username is already taken.")
                else:
                    flash(f"Username saved. Sign in as {name} next time.", "saved")
            return redirect("/")
        elif (
            action == "password"
            and len(pw) >= 12
            and check_password_hash(g.u["pw"], f["old"])
        ):
            q("update users set pw=? where id=?", (generate_password_hash(pw), uid))
        elif action == "event":
            all_day = f.get("all_day") == "1"
            try:
                if not 0 < len(name) <= 100:
                    raise ValueError
                if all_day:
                    a = local(date.fromisoformat(f["start"][:10]))
                    b = a + timedelta(days=1)
                else:
                    a, b = (
                        local(datetime.fromisoformat(f[key]))
                        for key in ("start", "finish")
                    )
                    for dt in (a, b):
                        if datetime.fromtimestamp(dt.timestamp(), tz) != dt:
                            raise ValueError
                if b <= a or not 1900 <= a.year <= 9998:
                    raise ValueError
            except (ValueError, OverflowError, OSError):
                flash(
                    "Enter a title and valid local times. End time must be after start time."
                )
                return redirect("/#new")
            q(
                "insert into events(owner,title,start,finish,all_day) values(?,?,?,?,?)",
                (uid, name, a.isoformat(), b.isoformat(), int(all_day)),
            )
            flash("Added to the shared household calendar.", "saved")
            return redirect(f"/?day={a.date()}#new")
        elif action == "cancel":
            q("delete from events where id=?", (ident,))
        elif action == "detach":
            q("delete from feeds where id=? and owner=?", (ident, uid))
        elif action in ("attach", "privacy") and f["mode"] in (
            "busy",
            "details",
            "hidden",
        ):
            if action == "attach" and 0 < len(name) <= 40:
                url = f["url"].strip().replace("webcal://", "https://", 1)
                validate(url)
                q(
                    "insert into feeds(owner,label,url,mode) values(?,?,?,?)",
                    (uid, name, url, f["mode"]),
                )
            elif action == "privacy":
                q(
                    "update feeds set mode=?,cache='[]',status='Waiting' where owner=? and id=?",
                    (f["mode"], uid, ident),
                )
            else:
                raise ValueError
            refresh.set()
        else:
            raise ValueError
    except (ValueError, sqlite3.IntegrityError):
        flash(
            "Check your entries, calendar provider, time range or duplicate username."
        )
    return redirect("/")


station = Flask("station")
station.config["MAX_CONTENT_LENGTH"] = 32768


@station.post("/weather")
def receive():
    secret = os.getenv("STATION_KEY", "")
    if not secret or not hmac.compare_digest(
        request.form.get("PASSKEY", "").encode(), secret.encode()
    ):
        abort(403)
    try:
        data = {
            k: round(float(request.form[k]), 2)
            for k in "tempf tempinf feelslike humidity windspeedmph windgustmph winddir dailyrainin uv".split()
            if k in request.form
        }
        import math

        if "tempf" not in data or not all(
            math.isfinite(v) and abs(v) < 10000 for v in data.values()
        ):
            abort(400)
    except ValueError:
        abort(400)
    with closing(db()) as c:
        c.execute("replace into weather values(1,?,?)", (json.dumps(data), time.time()))
    return "success"


def start_workers():
    from waitress import serve

    host = os.getenv("HOUSE_BIND", "127.0.0.1")
    if not any(
        ipaddress.IPv4Address(host) in ipaddress.ip_network(net)
        for net in ("127.0.0.0/8", "192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")
    ):
        raise SystemExit("Use localhost or your private Wi-Fi IPv4 address")

    def worker():
        while True:
            refresh.clear()
            try:
                sync()
            except Exception:
                logging.exception("Sync interrupted")
            refresh.wait(900)

    threading.Thread(target=flights.route_worker, args=(db,), daemon=True).start()
    threading.Thread(target=flights.worker, args=(db,), daemon=True).start()
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=weather_worker, daemon=True).start()
    if os.getenv("STATION_KEY"):
        threading.Thread(
            target=serve,
            args=(station,),
            kwargs=dict(host=host, port=8081),
            daemon=True,
        ).start()
    if panel_enabled:
        threading.Thread(target=paint, daemon=True).start()
    return host


if __name__ == "__main__":
    from waitress import serve

    serve(app, host=start_workers(), port=8080)
