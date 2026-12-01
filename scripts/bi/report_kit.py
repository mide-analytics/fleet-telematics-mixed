"""Report layout kit (helpers, grid, slicers, KPI bands) shared by every profile's Power BI page spec.

Canvas 1920 x 1080. Grid: 24 px margins, 16 px gutters, header 72 px, slicer row, KPI band 120 px.
Field helpers:  C(table, column, label)  -> column,  Me(measure, label) -> measure in _Measures.
Monthly trends use the dim_date drill hierarchy Year > Quarter > Month (month level shown; drill up/down with the visual header).
Map: scatter on longitude/latitude (no Azure Maps / Bing dependency) - see powerbi/README.md.
Page definitions live in scripts/profiles/<profile>_report.py.  SYNTHETIC DATA - all companies are fictional.
"""
import os
import sys

from palette import (PLUM, SKY, PALE_BLUE, LAVENDER, VIOLET, TINT_LAVENDER, TINT_LILAC, TINT_SKY,  # noqa: F401
                     PAGE_BG, CARD_BG, BORDER, TEXT, MUTED, GREY_BAR, WHITE)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import config as CFG  # noqa: E402

NAVY, TEAL, GOLD, RED, SLATE, LIGHT = PLUM, SKY, VIOLET, VIOLET, MUTED, PAGE_BG
W, H = 1920, 1080
MARGIN, GUT = 24, 16
FOOTER = CFG.P["pbi_footer"]


def C(table, column, label=None, inactive=False):
    return {"kind": "Column", "entity": table, "prop": column, "label": label, "inactive": inactive}


def Me(measure, label=None):
    return {"kind": "Measure", "entity": "_Measures", "prop": measure, "label": label}


def V(vtype, x, y, w, h, title=None, subtitle=None, roles=None, sort=None, objects=None, **kw):
    d = {"type": vtype, "x": x, "y": y, "w": w, "h": h, "title": title, "subtitle": subtitle,
         "roles": roles or {}, "sort": sort, "objects": objects or {}}
    d.update(kw)
    return d


TOP_KPI = 168
KPI_H = 120
ROW1 = TOP_KPI + KPI_H + GUT          # 304
CONTENT_H = 1020 - ROW1
ROW_H = (CONTENT_H - GUT) // 2
ROW2 = ROW1 + ROW_H + GUT
# drill hierarchy for monthly trends: Year > Quarter > Month (month_start is a date -> chronological axis)
MONTH = [C("dim_date", "year", "Year", inactive=True), C("dim_date", "year_quarter", "Quarter", inactive=True),
         C("dim_date", "month_start", "Month")]
WEEK = [C("dim_date", "year", "Year", inactive=True), C("dim_date", "year_quarter", "Quarter", inactive=True),
        C("dim_date", "month_start", "Month", inactive=True), C("dim_date", "week_start", "Week")]


def cols(n, x0=MARGIN, width=W - 2 * MARGIN):
    w = (width - GUT * (n - 1)) / n
    return [(round(x0 + i * (w + GUT)), round(w)) for i in range(n)]


def header(title, subtitle):
    return [
        V("textbox", 0, 0, W, 72, text=[(title, "20pt", "bold", PLUM), (subtitle, "11pt", "normal", MUTED)], bg=None, name="header"),
        V("textbox", 0, H - 48, W, 40, text=[(FOOTER, "9pt", "normal", SLATE)], bg=None, name="footer"),
    ]


GLOBAL_SLICERS = [
    (C("dim_date", "rule_period", "Rule period"), "sync_period"),
    (C("dim_date", "year", "Year"), "sync_year"),
    (C("dim_depot", "depot_name", "Depot"), "sync_depot"),
    (C("dim_vehicle", "vehicle_class", "Vehicle class"), "sync_class"),
]


def slicer_row(extra=(), skip=()):
    items = [s for s in GLOBAL_SLICERS if s[1] not in skip] + list(extra)
    out, x = [], MARGIN
    for f, grp in items:
        out.append(V("slicer", x, 84, 260, 68, roles={"Values": [f]}, sync=grp, name="slicer_" + grp.replace("sync_", "")))
        x += 260 + GUT
    return out


def kpi_band(kpis):
    out = []
    for i, ((x, w), (title, meas, delta)) in enumerate(zip(cols(len(kpis)), kpis)):
        out.append(V("card", x, TOP_KPI, w, KPI_H, title=title, roles={"Values": [Me(meas)]}, name=f"kpi{i + 1}", card_font=26))
        if delta:
            pw = min(w - 24, 270)
            out.append(V("card", x + 12, TOP_KPI + KPI_H - 36, pw, 28, roles={"Values": [Me(delta)]}, name=f"kpi{i + 1}_delta",
                         card_font=10, card_color=WHITE, pill=True))
    return out


def story(x, y, w, h, items, prefix="story"):
    out = []
    n = len(items)
    hh = (h - GUT * (n - 1)) // n
    for i, (hdr, body) in enumerate(items):
        out.append(V("textbox", x, y + i * (hh + GUT), w, hh, name=f"{prefix}{i + 1}", bg=WHITE,
                     text=[(hdr, "9pt", "bold", VIOLET if hdr == "ACTION" else PLUM), (body, "10pt", "normal", TEXT)]))
    return out


def asc(f):
    return [(f, "Ascending")]


def desc(f):
    return [(f, "Descending")]


def gradient(measure, lo=TINT_SKY, hi=PLUM, prop="backColor", container="values"):
    return {"_cf_gradient": {"measure": measure, "lo": lo, "hi": hi, "prop": prop, "container": container}}


def measure_colour(measure, container="dataPoint", prop="fill", metadata=None, extra=()):
    rules = [{"measure": measure, "container": container, "prop": prop, "metadata": metadata}]
    for m2, prop2 in extra:
        rules.append({"measure": m2, "container": container, "prop": prop2, "metadata": metadata})
    return {"_cf_measure": rules}


def pct(x, d=0):
    return f"{x * 100:.{d}f}%"
