import csv
from pathlib import Path

root = Path(__file__).resolve().parents[1]
rows = list(csv.DictReader((root / "input/data/sunset-2026.csv").open(encoding="utf8")))
want = {
    ("shanghai", "2026-01-01"), ("shanghai", "2026-06-21"), ("shanghai", "2026-11-29"),
    ("shanghai", "2026-12-05"), ("shanghai", "2026-12-08"), ("shanghai", "2026-12-21"),
    ("shanghai", "2026-07-08"), ("harbin", "2026-06-21"), ("harbin", "2026-12-21"),
    ("harbin", "2026-12-07"), ("sanya", "2026-06-21"), ("sanya", "2026-12-21"),
    ("sanya", "2026-11-18"),
}
for r in rows:
    if (r["city"], r["date"]) in want:
        print(r["city"], r["date"], r["sunrise"], r["sunset"], r["solar_noon"],
              r["day_length_minutes"], r["equation_of_time_minutes"], r["declination_deg"])
print("--- ranges ---")
for c in ["shanghai", "harbin", "sanya"]:
    sub = [r for r in rows if r["city"] == c]
    print(c, "sunrise", min(r["sunrise"] for r in sub), max(r["sunrise"] for r in sub),
          "sunset", min(r["sunset"] for r in sub), max(r["sunset"] for r in sub),
          "noon", min(r["solar_noon"] for r in sub), max(r["solar_noon"] for r in sub),
          "eot", min(float(r["equation_of_time_minutes"]) for r in sub),
          max(float(r["equation_of_time_minutes"]) for r in sub),
          "decl", min(float(r["declination_deg"]) for r in sub),
          max(float(r["declination_deg"]) for r in sub))
