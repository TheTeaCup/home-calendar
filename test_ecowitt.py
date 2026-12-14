import unittest
import ecowitt

SAMPLE = {
    "common_list": [
        {"id": "0x02", "val": "45.9", "unit": "F"},
        {"id": "0x07", "val": "98%"},
        {"id": "3", "val": "45.9", "unit": "F"},
        {"id": "0x03", "val": "45.3", "unit": "F"},
        {"id": "0x0B", "val": "0.00 mph"},
        {"id": "0x0C", "val": "2.24 mph"},
        {"id": "0x19", "val": "6.93 mph"},
        {"id": "0x17", "val": "0"},
        {"id": "0x0A", "val": "257"},
    ],
    "piezoRain": [
        {"id": "0x7D", "val": "0.02 in"},
        {"id": "0x10", "val": "0.04 in"},
        {"id": "0x13", "val": "2.94 in"},
    ],
    "wh25": [{"intemp": "68.5", "unit": "F", "inhumi": "50%"}],
}


class GatewayTests(unittest.TestCase):
    def test_live_values(self):
        self.assertEqual(
            ecowitt.parse(SAMPLE),
            dict(
                tempf=45.9,
                humidity=98,
                feelslike=45.9,
                windspeedmph=0,
                windgustmph=2.24,
                winddir=257,
                uv=0,
                dailyrainin=0.04,
                tempinf=68.5,
            ),
        )

    def test_metric(self):
        self.assertEqual(
            ecowitt.parse(
                {
                    "common_list": [
                        {"id": "0x02", "val": "0", "unit": "C"},
                        {"id": "0x0B", "val": "1 m/s"},
                    ],
                    "piezoRain": [{"id": "0x10", "val": "25.4 mm"}],
                }
            ),
            dict(tempf=32, windspeedmph=2.24, dailyrainin=1),
        )

    def test_invalid(self):
        for ip in ("localhost", "127.0.0.1", "8.8.8.8", "10.0.0.1/path"):
            with self.assertRaises(ValueError):
                ecowitt.address(ip)
        with self.assertRaises(ValueError):
            ecowitt.parse({"common_list": []})
