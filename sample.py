from datetime import datetime

from board import draw

t = datetime(2026, 12, 13, 14, 35)
events = [
    dict(start=t.replace(day=d, hour=h, minute=0), who=w, title=s, day=False)
    for d, h, w, s in [
        (13, 15, "Alex", "Dinner with family"),
        (14, 9, "Jamie", "Busy"),
        (15, 18, "Home", "Take out recycling"),
    ]
]
draw(
    t,
    events,
    dict(
        tempf=72,
        tempinf=70,
        feelslike=74,
        humidity=64,
        windspeedmph=5,
        winddir=45,
        windgustmph=12,
        dailyrainin=0.12,
        uv=3,
    ),
    dict(flight="EXM123", model="B738", when="2:28 PM", mph=321, feet=12450, miles=1.2),
).save("sample.png")
