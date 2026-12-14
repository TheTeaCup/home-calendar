"""Local, read-only Ecowitt gateway client."""

import ipaddress
import json
import math
import re
from http.client import HTTPConnection


def address(value):
    ip = ipaddress.IPv4Address(value)
    if not any(
        ip in ipaddress.ip_network(net)
        for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    ):
        raise ValueError("Expected a private IPv4 address")
    return str(ip)


def read(host):
    conn = HTTPConnection(address(host), timeout=5)
    try:
        conn.request("GET", "/get_livedata_info")
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(f"Gateway HTTP {response.status}")
        return parse(json.loads(response.read(131072)))
    finally:
        conn.close()


def parse(payload):
    result = {}

    def add(key, entry, field="val"):
        match = re.fullmatch(
            r"([+-]?\d+(?:\.\d+)?)\s*(.*)", str(entry.get(field, "")).strip()
        )
        if not match:
            return
        n = float(match[1])
        unit = (match[2] or str(entry.get("unit", ""))).lower().strip().replace("°", "")
        if key in ("tempf", "tempinf", "feelslike"):
            if unit == "c":
                n = n * 1.8 + 32
            elif unit != "f":
                return
        elif key in ("windspeedmph", "windgustmph"):
            factor = {
                "mph": 1,
                "km/h": 1 / 1.609344,
                "m/s": 2.236936,
                "knots": 1.15078,
                "knot": 1.15078,
            }.get(unit)
            if factor is None:
                return
            n *= factor
        elif key == "dailyrainin":
            if unit == "mm":
                n /= 25.4
            elif unit != "in":
                return
        lo, hi = {
            "humidity": (0, 100),
            "winddir": (0, 360),
            "uv": (0, 50),
            "windspeedmph": (0, 500),
            "windgustmph": (0, 500),
            "dailyrainin": (0, 500),
        }.get(key, (-150, 200))
        if math.isfinite(n) and lo <= n <= hi:
            result[key] = round(n, 2)

    names = {
        "0x02": "tempf",
        "3": "feelslike",
        "0x07": "humidity",
        "0x0b": "windspeedmph",
        "0x0c": "windgustmph",
        "0x0a": "winddir",
        "0x17": "uv",
    }
    for item in payload.get("common_list", []):
        key = names.get(str(item.get("id")).lower())
        if key:
            add(key, item)
    for item in payload.get("wh25", []):
        add("tempinf", item, "intemp")
    for item in payload.get("piezoRain", []):
        if item.get("id") == "0x10":
            add("dailyrainin", item)
    if "tempf" not in result:
        raise ValueError("No valid outdoor temperature")
    return result


if __name__ == "__main__":
    import sys

    print(json.dumps(read(sys.argv[1]), indent=2))
