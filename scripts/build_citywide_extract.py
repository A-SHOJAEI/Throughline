# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""V2 — build the committed second calibration extract from NYC Open Data 'Capital Projects Dashboard —
Citywide Budget and Schedule' (fb86-vt7u): per completed project, planned_days (start → original forecast
completion) and actual_days (start → actual construction end). A DISTINCT dataset/methodology from source #1
(2xh6-psuq, phase-level), so the backtest rests on two independent public capital-program datasets. Public
domain (NYC Open Data) → committable. Re-run to refresh: python scripts/build_citywide_extract.py."""
from __future__ import annotations

import csv
import datetime as dt
import io
import pathlib
import urllib.request
from collections import defaultdict

OUT = (pathlib.Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "committed"
       / "nyc-citywide-schedule-extract.csv")
SRC = "https://data.cityofnewyork.us/resource/fb86-vt7u.csv?$limit=50000"


def _d(s):
    s = (s or "").strip()
    try:
        return dt.date.fromisoformat(s[:10]) if s else None
    except ValueError:
        return None


def derive(rows) -> list[tuple[float, float]]:
    by_proj = defaultdict(list)
    for r in rows:
        key = r.get("fms_id") or r.get("pid")
        if key:
            by_proj[key].append(r)
    out = []
    for snaps in by_proj.values():
        snaps.sort(key=lambda r: r.get("reporting_period", ""))
        start = (next((_d(r["actual_design_start"]) for r in snaps if _d(r.get("actual_design_start"))), None)
                 or next((_d(r["actual_construction_start"]) for r in snaps
                          if _d(r.get("actual_construction_start"))), None))
        actual_end = next((_d(r["actual_construction_end"]) for r in reversed(snaps)
                           if _d(r.get("actual_construction_end"))), None)
        planned_end = next((_d(r["forecast_completion"]) for r in snaps if _d(r.get("forecast_completion"))),
                           None)
        if start and actual_end and planned_end and actual_end > start and planned_end > start:
            pd, ad = (planned_end - start).days, (actual_end - start).days
            if pd > 0 and ad > 0:
                out.append((float(pd), float(ad)))
    return out


def main() -> int:
    raw = urllib.request.urlopen(urllib.request.Request(SRC, headers={"User-Agent": "Mozilla/5.0"}),
                                 timeout=120).read().decode("utf-8", "replace")
    pairs = derive(list(csv.DictReader(io.StringIO(raw))))
    OUT.write_text("planned_days,actual_days\n" + "\n".join(f"{p},{a}" for p, a in pairs) + "\n",
                   encoding="utf-8")
    print(f"citywide extract -> {OUT} ({len(pairs)} completed projects)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
