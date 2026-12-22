import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "input"))
import generate as g

for city in g.CITIES:
    vals = []
    for day in range(1, 366):
        d = g.date(g.YEAR, 1, 1) + g.timedelta(days=day - 1)
        eot, decl, noon = g.solar_noon_parameters(d.year, d.month, d.day, city["lon"], city["tz"])
        lat = g.math.radians(city["lat"])
        dr = g.math.radians(decl)
        cosha = g.math.cos(g.math.radians(g.SUNRISE_ZENITH)) / (g.math.cos(lat) * g.math.cos(dr)) - g.math.tan(lat) * g.math.tan(dr)
        ha = g.math.degrees(g.math.acos(max(-1, min(1, cosha))))
        vals.append((day, d, noon - 4 * ha, noon + 4 * ha, 8 * ha))
    lo = min(vals, key=lambda x: x[3])
    hi = max(vals, key=lambda x: x[3])
    lday = max(vals, key=lambda x: x[4])
    sday = min(vals, key=lambda x: x[4])
    print(city["id"], "earliest sunset", lo[1], f"{lo[3]:.2f}", "latest", hi[1], f"{hi[3]:.2f}",
          "longest", lday[1], f"{lday[4]:.2f}", "shortest", sday[1], f"{sday[4]:.2f}")
