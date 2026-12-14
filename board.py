import calendar
import importlib
import os
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont


@lru_cache
def font(size, bold):
    name = (
        ("arialbd" if bold else "arial")
        if os.name == "nt"
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans" + ("-Bold" if bold else "")
    )
    return ImageFont.truetype(name + ".ttf", size)


def draw(t, events, w, flight=None, status="Tracking off"):
    im = Image.new("L", (800, 480), 255)
    d = ImageDraw.Draw(im)

    def put(x, y, s, size=18, b=False, anchor="lm", width=790, color=0):
        f = font(size, b)
        s = str(s).replace("\n", " ")
        if f.getlength(s) > width:
            while s and f.getlength(s + "…") > width:
                s = s[:-1]
            s += "…"
        d.text((x, y), s, font=f, fill=color, anchor=anchor)

    def val(k, unit=""):
        return f"{w[k]:g}" + unit if k in w else "—"

    for y in (76, 306, 441):
        d.line((12, y, 788, y), 0, 2)
    d.line((449, 77, 449, 305), 0, 2)
    put(21, 23, t.strftime("%A").upper(), 26, True)
    put(21, 55, t.strftime("%B %d, %Y"), 21)
    put(778, 31, val("tempf", "°F"), 39, True, "rm")
    put(778, 61, "ECOWITT  /  OUTDOOR" if w else "STATION OFFLINE", 14, True, "rm")
    put(229, 99, t.strftime("%B %Y").upper(), 19, True, "mm")
    weeks = calendar.Calendar(6).monthdayscalendar(t.year, t.month)
    for i, label in enumerate("Su Mo Tu We Th Fr Sa".split()):
        x = 47 + i * 61
        put(x, 128, label, 16, True, "mm")
        for j, week in enumerate(weeks):
            n = week[i]
            if n:
                y = 154 + int(j * 144 / len(weeks))
                active = n == t.day
                if active:
                    d.rounded_rectangle((x - 21, y - 11, x + 21, y + 11), 5, fill=0)
                put(x, y, n, 17, active, "mm", color=255 if active else 0)
                if any(e["start"].date() == t.date().replace(day=n) for e in events):
                    d.ellipse((x + 23, y - 2, x + 27, y + 2), fill=0)
    put(475, 99, "LOCAL WEATHER", 19, True)
    direction = (
        "N NE E SE S SW W NW".split()[int((w.get("winddir", 0) + 22.5) // 45) % 8]
        if "winddir" in w
        else ""
    )
    for i, (label, k, u) in enumerate(
        [
            ("Humidity", "humidity", "%"),
            ("Wind", "windspeedmph", " mph " + direction),
            ("Rain today", "dailyrainin", " in"),
        ]
    ):
        put(475, 128 + i * 26, label)
        put(777, 128 + i * 26, val(k, u), 18, True, "rm")
    d.line((449, 200, 788, 200), 0, 2)
    put(475, 220, "LAST FLYOVER", 16, True)
    if flight:
        put(777, 220, flight["when"], 14, False, "rm", 155)
        if flight.get("route"):
            put(475, 251, flight["flight"], 20, True, width=140)
            put(777, 251, flight["route"], 18, True, "rm", 160)
        else:
            put(475, 251, flight["flight"], 22, True, width=189)
            put(777, 251, flight["model"], 17, True, "rm", 105)
        speed = f"{flight['mph']} mph" if flight["mph"] is not None else "—"
        put(475, 282, f"{flight['feet']:,} ft", 16)
        put(633, 282, speed, 16, False, "mm")
        put(777, 282, f"{flight['miles']:.1f} mi", 16, True, "rm")
    else:
        put(
            475,
            259,
            status
            if status in ("Tracking off", "Receiver offline", "Starting")
            else "No flyovers in 24 hours",
            17,
        )
    put(21, 327, "UPCOMING EVENTS", 17, True)
    if not events:
        put(21, 377, "No upcoming events")
    for i, e in enumerate(events[:3]):
        y = 358 + i * 30
        a = e["start"]
        days = (a.date() - t.date()).days
        put(
            21,
            y,
            "Ongoing"
            if days < 0
            else "Today"
            if not days
            else "Tomorrow"
            if days == 1
            else a.strftime("%a %b %d"),
            17,
            True,
        )
        put(164, y, "All day" if e["day"] else a.strftime("%I:%M %p").lstrip("0"), 17)
        put(284, y, e["who"], 17, True, width=105)
        put(408, y, e["title"], 18, width=365)
    put(21, 461, t.strftime("Updated %I:%M %p"), 16)
    put(778, 461, "Indoor   " + val("tempinf", "°F"), 17, True, "rm")
    if os.getenv("PANEL") == "V1":
        im = im.resize((640, 384), Image.Resampling.LANCZOS)
    return im.convert("1", dither=Image.Dither.NONE)


def display(image):
    driver = "epd7in5_V2" if os.environ["PANEL"] == "V2" else "epd7in5"
    panel = importlib.import_module("waveshare_epd." + driver).EPD()
    panel.init()
    try:
        panel.display(panel.getbuffer(image))
    finally:
        panel.sleep()
