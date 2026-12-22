import csv
from pathlib import Path

root = Path(__file__).resolve().parents[1]
rows = list(csv.DictReader((root / "input/data/sunset-2026.csv").open(encoding="utf8")))
for c in ["shanghai", "harbin", "sanya"]:
    sub = [r for r in rows if r["city"] == c]
    def m(v):
        return int(v[:2]) * 60 + int(v[3:])
    for field in ["sunset", "day_length_minutes"]:
        vals = [m(r[field]) if ":" in r[field] else int(r[field]) for r in sub]
        lo, hi = min(vals), max(vals)
        for label, target in [("min", lo), ("max", hi)]:
            ds = [r["date"] for r, v in zip(sub, vals) if v == target]
            print(c, field, label, target, ds[0], "->", ds[-1], f"({len(ds)} days)")
    print()
