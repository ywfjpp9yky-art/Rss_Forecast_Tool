
from __future__ import annotations
import re
from dataclasses import dataclass
from typing import Dict, List, Tuple
import pandas as pd
from openpyxl import load_workbook

MONTH_SHEET_RE = re.compile(r"^RSS[_ -](Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)", re.I)

@dataclass
class ParsedSheet:
    hotel_name: str
    month_sheet: str
    month: int
    year: int
    daily: pd.DataFrame

def _date_map(ws) -> Dict[int, pd.Timestamp]:
    dates = {}
    for c in range(1, ws.max_column+1):
        v = ws.cell(row=2, column=c).value
        if hasattr(v, "year"):
            ts = pd.to_datetime(v)
            dates[c] = ts.normalize()
    return dates

def _find_label_rows(ws) -> Dict[str, int]:
    labels = {}
    for r in range(1, ws.max_row+1):
        v = ws.cell(row=r, column=4).value
        if isinstance(v, str) and v.strip():
            labels[v.strip()] = r
    return labels

def _series_for(ws, dates: Dict[int, pd.Timestamp], labels: Dict[str,int], label: str):
    r = labels.get(label)
    if not r:
        return None
    idx, vals = [], []
    for c, d in dates.items():
        v = ws.cell(row=r, column=c).value
        if isinstance(v, (int, float)):
            idx.append(d)
            vals.append(float(v))
    if not idx:
        return None
    return pd.Series(vals, index=pd.to_datetime(idx)).sort_index()

def parse_month_sheet(ws):
    dates = _date_map(ws)
    if not dates:
        return None
    labels = _find_label_rows(ws)
    hotel_name = str(ws.cell(row=1, column=1).value or "").strip()
    first_date = list(dates.values())[0]
    month, year = int(first_date.month), int(first_date.year)

    overnight_rev = _series_for(ws, dates, labels, "Total Overnight Revenue")
    daily_rev = _series_for(ws, dates, labels, "Total Daily Revenue ")
    overnight_veh = _series_for(ws, dates, labels, "Total Overnight Vehicles")
    daily_veh = _series_for(ws, dates, labels, "Total Daily Vehicles")
    grand_veh = _series_for(ws, dates, labels, "Grand Total Vehicles")
    occ_rooms = _series_for(ws, dates, labels, "Occupied Rooms Actuals")
    budget = _series_for(ws, dates, labels, "Total Budget Revenue (External)")

    df = pd.DataFrame({"date": pd.to_datetime(list(dates.values()))}).set_index("date")
    for name, s in [("overnight_rev", overnight_rev), ("daily_rev", daily_rev),
                    ("overnight_vehicles", overnight_veh), ("daily_vehicles", daily_veh),
                    ("grand_total_vehicles", grand_veh), ("occupied_rooms", occ_rooms),
                    ("budget", budget)]:
        df[name] = s if s is not None else 0.0
    df["total_rev"] = df.get("overnight_rev", 0) + df.get("daily_rev", 0)
    return ParsedSheet(hotel_name=hotel_name, month_sheet=ws.title, month=month, year=year, daily=df.reset_index().sort_values("date"))

def parse_all_files(files: List[Tuple[str, bytes]]):
    out = {}
    for fname, content in files:
        import tempfile
        with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
            tmp.write(content)
            tmp_path = tmp.name
        wb = load_workbook(tmp_path, data_only=True)
        for name in wb.sheetnames:
            if MONTH_SHEET_RE.match(name):
                ps = parse_month_sheet(wb[name])
                if ps is None:
                    continue
                out.setdefault(ps.hotel_name or "Hotel", {})[name] = ps
    return out
