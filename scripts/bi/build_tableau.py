"""Build the Tableau workbook (.twb) and packaged workbook (.twbx) for the selected fleet profile.

Inputs : tableau/data/tb_*.csv (from build_tableau_data.py)
Outputs: tableau/<Stem>.twb   -> text connections to C:/Users/user/Documents/ChatGPT/8 Portfolio/<project>/tableau/data
         tableau/<Stem>.twbx  -> zip: <Stem>.twb + Data/tableau_data/*.csv (relative paths)   (Stem = config file_stem)
         tableau/interactivity_report.txt     -> which sheets each quick filter / filter action reaches
Validate with: python3 scripts/bi/validate_tableau.py <path to twb_2026.x.xsd>  and  python3 scripts/bi/audit_tableau.py
Written in the Tableau 2024.2 file format (version 18.1) so it opens in 2024.2 and later Desktop builds.
The sheet catalogue, narratives and fixed colours come from scripts/profiles/<profile>_tableau.py.
SYNTHETIC DATA - all companies are fictional.
"""
import csv
import importlib
import json
import os
import re
import uuid
import sys
import zipfile
from xml.sax.saxutils import quoteattr, escape

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TDATA = os.path.join(ROOT, "tableau", "data")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import config as CFG  # noqa: E402
STEM = CFG.P["file_stem"]                        # FLEET_PROFILE=mixed -> Option C names
WIN_DIR = f"C:/Users/user/Documents/ChatGPT/8 Portfolio/{CFG.P['project_slug']}/tableau/data"
PKG_DIR = "Data/tableau_data"
NS = uuid.UUID("6c0d7a52-3f8e-4b1a-9d2e-56656c746172")
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import (PLUM, SKY, PALE_BLUE, LAVENDER, VIOLET, TINT_LAVENDER, TINT_LILAC, TINT_SKY,  # noqa: E402
                     PAGE_BG, CARD_BG, BORDER, TEXT, MUTED, GREY_BAR, WHITE, RADIUS, CATEGORICAL, SEQ_PLUM, SEQ_SKY)
NAVY, TEAL, GOLD, RED, SLATE, LIGHT = PLUM, SKY, VIOLET, VIOLET, MUTED, PAGE_BG

_F = json.load(open(os.path.join(ROOT, "reports", "findings.json")))
TPX = importlib.import_module(f"profiles.{CFG.PROFILE_NAME}_tableau")
FOOTER = TPX.FOOTER


def pct(x, d=0):
    return f"{x * 100:.{d}f}%"


def uid(*p):
    return "{" + str(uuid.uuid5(NS, "|".join(p))).upper() + "}"


def A(v):
    return quoteattr(str(v))


# ============================================================ data sources
PCT = "p0.0%"
PCT2 = "p0.00%"
GBP = 'c"£"#,##0;-"£"#,##0'
N0 = "n#,##0;-#,##0"
N1 = "n#,##0.0;-#,##0.0"
N2 = "n#,##0.00;-#,##0.00"

# calculated fields per data source: (caption, formula with [Field]/[Calc caption] refs, format)
PRE, PILOT, POST = '"Pre-change (v1.0)"', '"Pilot window"', '"Post-change (v2.0)"'
POST_START = "#" + CFG.P["rule_change_date"] + "#"
CALCS = {
    "tb_alerts_monthly": [
        ("Alerts Raised", "SUM([Alerts])", N0),
        ("Alerts Reviewed", "SUM([Reviewed])", N0),
        ("FP Rate %", "SUM([False Positives]) / SUM([Reviewed])", PCT),
        ("SLA Met %", "SUM([Sla Met Count]) / SUM([Sla Eligible])", PCT),
        ("Genuine Breaches", "SUM([Genuine])", N0),
        ("Escalated to LM", "SUM([Escalated])", N0),
        ("Avg Hours to Triage", "SUM([Triage Hours Total]) / SUM([Reviewed])", N1),
        ("Days in View", "DATEDIFF('day', MIN([Month]), DATEADD('month', 1, MAX([Month])))", N0),
        ("Alerts per Day", "SUM([Alerts]) / [Days in View]", N0),
        ("Genuine per Day", "SUM([Genuine]) / [Days in View]", N1),
        ("FP Rate Pre", f"SUM(IF [Rule Period] = {PRE} THEN [False Positives] END) / SUM(IF [Rule Period] = {PRE} THEN [Reviewed] END)", PCT),
        ("FP Rate Post", f"SUM(IF [Rule Period] = {POST} THEN [False Positives] END) / SUM(IF [Rule Period] = {POST} THEN [Reviewed] END)", PCT),
        ("Days Pre", f"DATEDIFF('day', MIN(IF [Rule Period] = {PRE} THEN [Month] END), DATEADD('month', 1, MAX(IF [Rule Period] = {PRE} THEN [Month] END)))", N0),
        ("Days Post", f"DATEDIFF('day', MAX({POST_START}, MIN(IF [Rule Period] = {POST} THEN [Month] END)), "
                      f"DATEADD('month', 1, MAX(IF [Rule Period] = {POST} THEN [Month] END)))", N0),
        ("Alerts per Day Post", f"SUM(IF [Rule Period] = {POST} THEN [Alerts] END) / [Days Post]", N0),
        ("Genuine per Day Pre", f"SUM(IF [Rule Period] = {PRE} THEN [Genuine] END) / [Days Pre]", N1),
        ("Genuine per Day Post", f"SUM(IF [Rule Period] = {POST} THEN [Genuine] END) / [Days Post]", N1),
        ("Genuine Retained %", "[Genuine per Day Post] / [Genuine per Day Pre]", PCT),
        ("Analyst Hours Saved per Month", f"(SUM(IF [Rule Period] = {PRE} THEN [Needs Review] END) / [Days Pre] - "
                                          f"SUM(IF [Rule Period] = {POST} THEN [Needs Review] END) / [Days Post]) * 30.44 * 2.5 / 60", N0),
        ("False Positives (noise)", "IF SUM([False Positives]) > 0 THEN SUM([False Positives]) END", N0),
    ],
    "tb_sla_weekday": [
        ("SLA Met % (post-change)", f"SUM(IF [Rule Period] = {POST} THEN [Sla Met Count] END) / SUM(IF [Rule Period] = {POST} THEN [Sla Eligible] END)", PCT),
    ],
    "tb_triage_funnel": [("Alerts at Stage", "SUM([Stage Alerts])", N0)],
    "tb_queue_weekly": [
        ("Weekly Alerts", "SUM([Alerts Raised])", N0),
        ("Backlog (week end)", "SUM([Backlog End Of Week])", N0),
        ("Backlog (latest week)", "SUM(IF [Week] = {FIXED : MAX([Week])} THEN [Backlog End Of Week] END)", N0),
        ("SLA Breaches (weekly)", "SUM([Sla Breaches])", N0),
    ],
    "tb_alert_locations": [
        ("Alerts at Location", "SUM([Location Alerts])", N0),
        ("Location FP Rate %", "SUM([Location False Positives]) / SUM([Location Reviewed])", PCT),
    ],
    "tb_location_top": [
        ("Alerts (top locations)", "SUM([Top Location Alerts])", N0),
        ("FP Rate (top locations)", "SUM([Top Location False Positives]) / SUM([Top Location Reviewed])", PCT),
    ],
    "tb_whatif_curve": [("Alerts per Month at Threshold", "SUM([Alerts Per Month At Or Above])", N0)],
    # what-if at fixed thresholds (no parameter anywhere in the workbook)
    "tb_whatif_fixed": [
        ("What-if Alerts / Month", "SUM([Whatif Alerts Pm])", N0),
        ("What-if FP Rate", "1 - SUM([Whatif Genuine Pm]) / SUM([Whatif Alerts Pm])", PCT),
        ("What-if Genuine Capture", "SUM([Whatif Genuine Pm]) / SUM([Whatif Genuine Base Pm])", PCT),
        ("What-if vs Live", "SUM([Whatif Alerts Pm]) / SUM([Whatif Live Pm]) - 1", PCT),
    ],
    "tb_whatif_summary": [],
    "tb_trips_monthly": [
        ("Fleet in Service (latest day)", "SUM(IF [Month] = {FIXED : MAX([Month])} THEN [Vehicles Last Day] END)", N0),
        ("Utilisation %", "SUM([Working Active Days]) / SUM([Working Vehicle Days])", PCT),
        ("Miles Driven", "SUM([Miles])", N0),
        ("CO2e Tonnes", "SUM([Co2 Kg]) / 1000", N0),
        ("Idle Cost", "SUM([Idle Cost Gbp])", GBP),
        ("Idle Share %", "SUM([Idle Minutes]) / (SUM([Idle Minutes]) + SUM([Drive Minutes]))", PCT),
        ("Diesel MPG", "SUM([Diesel Miles]) / (SUM([Diesel Litres]) / 4.54609)", N1),
        ("GPS Completeness %", "SUM([Gps Received]) / SUM([Gps Expected])", PCT2),
        ("GPS Gap Hours", "SUM([Gps Gap Minutes]) / 60", N0),
        ("Gap Min per 100 Drive Hours", "SUM([Gps Gap Minutes]) / (SUM([Drive Minutes]) / 60) * 100", N1),
        ("Duplicate Record %", "SUM([Duplicate Records]) / SUM([Gps Received])", PCT2),
        ("Late Record %", "SUM([Late Records]) / SUM([Gps Received])", PCT2),
        ("Unassigned Driver %", "SUM([Unassigned Active Days]) / SUM([Active Days])", PCT),
        ("Data Quality Score", "100 * (0.55 * [GPS Completeness %] + 0.15 * (1 - [Duplicate Record %]) + 0.15 * (1 - [Late Record %]) "
                               "+ 0.15 * (1 - [Unassigned Driver %]))", N1),
    ],
    "tb_safety_monthly": [
        ("Safety Score", "MAX(0, 100 - 12 * SUM([Genuine Weighted Events]) / (SUM([Driver Miles]) / 1000))", N1),
        ("Raw Alert Score", "MAX(0, 100 - 12 * SUM([Raw Weighted Events]) / (SUM([Driver Miles]) / 1000))", N1),
        ("Genuine per 1k mi", "SUM([Genuine Driver Events]) / SUM([Driver Miles]) * 1000", N2),
        ("Speeding per 1k mi", "SUM([Speeding Events]) / SUM([Driver Miles]) * 1000", N2),
        ("Harsh Braking per 1k mi", "SUM([Harsh Braking Events]) / SUM([Driver Miles]) * 1000", N2),
        ("Seatbelt per 1k mi", "SUM([Seatbelt Events]) / SUM([Driver Miles]) * 1000", "n#,##0.000;-#,##0.000"),
    ],
    "tb_safety_events_long": [("Events per 1k mi", "SUM([Safety Events]) / SUM([Exposure Miles]) * 1000", "n#,##0.000;-#,##0.000")],
    "tb_score_basis": [("Score (basis)", "MAX(0, 100 - 12 * SUM([Weighted Events]) / (SUM([Basis Miles]) / 1000))", N1)],
    "tb_driver_scorecard": [
        ("Driver Safety Score", "MAX(0, 100 - 12 * SUM([Scorecard Genuine Weighted]) / (SUM([Scorecard Miles]) / 1000))", N1),
        ("Driver Raw Alert Score", "MAX(0, 100 - 12 * SUM([Scorecard Raw Weighted]) / (SUM([Scorecard Miles]) / 1000))", N1),
        ("Drivers Scored", "COUNTD([Driver])", N0),
        ("High-Risk Drivers (validated)", "SUM(IF [Risk Band] = \"High risk (< 70)\" THEN 1 ELSE 0 END)", N0),
        ("High-Risk Drivers (raw alerts)", "SUM(IF [Raw Risk Band] = \"High risk (< 70)\" THEN 1 ELSE 0 END)", N0),
    ],
    "tb_driver_bottom": [("Bottom Driver Score", "MAX(0, 100 - 12 * SUM([Bottom Genuine Weighted]) / (SUM([Bottom Miles]) / 1000))", N1),
                         ("Miles Scored (bottom)", "SUM([Bottom Miles])", N0)],
    "tb_dq_monthly": [
        ("DQ Issues", "SUM([Dq Issues])", N0),
        ("Hours Affected (sum)", "SUM([Hours Affected])", N0),
    ],
    "tb_device_top": [("Issues per Device", "SUM([Device Issues])", N0), ("Offline Hours (device)", "SUM([Device Offline Hours])", N0)],
    "tb_privacy_controls": [],
    "tb_fleet_health_monthly": [
        ("Vehicle-Years", "SUM([Exposure Vehicle Days]) / 365.25", N1),
        ("DTC Events", "SUM([Fleet Dtc Events])", N0),
        ("HC DTC per 100 Vehicle-Years", "SUM([Fleet Hc Dtc Events]) / [Vehicle-Years] * 100", N1),
    ],
    "tb_dtc_monthly": [("DTC Count", "SUM([Dtc Events])", N0)],
    "tb_maintenance": [
        ("Inspection Items (sum)", "SUM([Inspection Items])", N0),
        ("Overdue Inspections", "SUM([Overdue Items])", N0),
        ("Overdue (non-zero)", "IF SUM([Overdue Items]) > 0 THEN SUM([Overdue Items]) END", N0),
        ("Inspection Compliance %", "1 - SUM([Overdue Items]) / SUM([Inspection Items])", PCT),
    ],
}

CAPTIONS = {
    "tb_alerts_monthly": "Alerts (monthly)", "tb_sla_weekday": "SLA by day raised", "tb_triage_funnel": "Triage funnel (long)",
    "tb_queue_weekly": "Alert queue (weekly)", "tb_alert_locations": "Alert locations (map)", "tb_location_top": "Top 12 alert locations",
    "tb_whatif_curve": "Replay curve (post-change)", "tb_whatif_fixed": "What-if by rule at 0.8x/1.0x/1.2x live", "tb_whatif_summary": "What-if summary (fixed thresholds)", "tb_trips_monthly": "Trips & operations (monthly)",
    "tb_safety_monthly": "Driver safety (monthly)", "tb_safety_events_long": "Safety events by type (long)",
    "tb_score_basis": "Safety score basis (long)", "tb_driver_scorecard": "Driver scorecard", "tb_driver_bottom": "Lowest 12 drivers",
    "tb_dq_monthly": "Data-quality issues (monthly)", "tb_device_top": "Top 12 devices by issues", "tb_privacy_controls": "Privacy controls",
    "tb_fleet_health_monthly": "Fleet health exposure (monthly)", "tb_dtc_monthly": "DTC codes (monthly)", "tb_maintenance": "Inspections snapshot",
}

# profile-specific data sources / calcs (empty for the logistics profile)
for _t, _c in getattr(TPX, "EXTRA_CALCS", {}).items():
    CALCS.setdefault(_t, []).extend(_c)
CAPTIONS.update(getattr(TPX, "EXTRA_CAPTIONS", {}))

DIM_NUMERIC = {"Year", "Threshold Pct", "Control Order"}

AGG_STRING = set()
STRING_CALCS = set()
BOOL_CALCS = set()   # boolean calcs (none at present)
MONTH_TABLES = ["tb_alerts_monthly", "tb_sla_weekday", "tb_triage_funnel", "tb_queue_weekly", "tb_alert_locations", "tb_trips_monthly",
                "tb_safety_monthly", "tb_safety_events_long", "tb_score_basis", "tb_dq_monthly", "tb_fleet_health_monthly", "tb_dtc_monthly"]
MONTH_TABLES += list(getattr(TPX, "EXTRA_MONTH_TABLES", []))
for _t in MONTH_TABLES:
    CALCS[_t].append(("Month", "DATE([Year Month] + \"-01\")", None))


def cap_is_agg_string(cap):
    return cap in AGG_STRING


class DS:
    def __init__(self, table):
        self.table = table
        self.name = "federated." + uuid.uuid5(NS, table).hex[:28]
        self.conn = "textscan." + uuid.uuid5(NS, table + "conn").hex[:28]
        self.caption = CAPTIONS[table]
        path = os.path.join(TDATA, table + ".csv")
        with open(path, newline="", encoding="utf-8") as fh:
            rd = csv.reader(fh)
            self.header = next(rd)
            sample = [r for _, r in zip(range(3000), rd)]
        self.types = {}
        for i, h in enumerate(self.header):
            vals = [r[i] for r in sample if r[i] != ""]
            self.types[h] = self.infer(h, vals)
        self.calcs = []
        for j, (cap, formula, fmt) in enumerate(CALCS[table]):
            cid = "Calculation_" + str(int(uuid.uuid5(NS, table + cap).hex[:15], 16))[:18]
            self.calcs.append({"caption": cap, "id": cid, "formula": formula, "fmt": fmt})
        clash = [c["caption"] for c in self.calcs if c["caption"] in self.header]
        if clash:
            raise ValueError(f"{table}: calculated field caption(s) {clash} equal a CSV column name - rename them")
        cap2id = {c["caption"]: c["id"] for c in self.calcs}
        for c in self.calcs:   # replace references to other calcs by their internal names
            f = c["formula"]
            for cap, cid in sorted(cap2id.items(), key=lambda x: -len(x[0])):
                f = f.replace(f"[{cap}]", f"[{cid}]")
            c["formula_xml"] = f
            c["agg_string"] = cap_is_agg_string(c["caption"])
            c["is_lod"] = f.strip().startswith("{")
            c["is_string"] = (f.strip().startswith("IF") and "THEN \"" in f) or c["caption"] in STRING_CALCS
            c["is_date"] = f.strip().startswith("DATE(")
            c["is_bool"] = c["caption"] in BOOL_CALCS
            refs = set(re.findall(r"\[([^\]]+)\]", f))
            for r in refs:
                if not (r in self.types or r.startswith("Calculation_") or r in ("Parameters", "Parameter 1")):
                    raise ValueError(f"{table}: calc {c['caption']} references unknown field [{r}]")

    @staticmethod
    def infer(h, vals):
        if not vals:
            return "string"
        if all(re.fullmatch(r"-?\d+", v) for v in vals):
            return "integer"
        if all(re.fullmatch(r"-?\d+(\.\d+)?([eE]-?\d+)?", v) for v in vals):
            return "real"
        if all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) for v in vals):
            return "date"
        return "string"

    def role(self, h):
        t = self.types[h]
        if t in ("string", "date") or h in DIM_NUMERIC:
            return "dimension", ("ordinal" if t in ("integer", "date") else "nominal")
        return "measure", "quantitative"

    def field(self, caption):
        """Return (internal name, is_calc) for a caption/column."""
        for c in self.calcs:
            if c["caption"] == caption:
                return c["id"], c
        if caption not in self.types:
            raise KeyError(f"{self.table}: unknown field {caption}")
        return caption, None

    def column_xml(self, h, indent):
        dt = self.types[h]
        role, typ = self.role(h)
        extra = ""
        if h == "Latitude":
            extra = " semantic-role='[Geographical].[Latitude]'"
        elif h == "Longitude":
            extra = " semantic-role='[Geographical].[Longitude]'"
        agg = "" if role == "dimension" else ""
        return f"{indent}<column datatype={A(dt)} name={A('[' + h + ']')} role={A(role)}{extra} type={A(typ)}{agg} />"

    def calc_xml(self, c, indent):
        if c["agg_string"]:
            dt, role, typ = "string", "measure", "nominal"
        elif c.get("is_bool"):
            dt, role, typ = "boolean", "dimension", "nominal"
        elif c["is_string"]:
            dt, role, typ = "string", "dimension", "nominal"
        elif c["is_date"]:
            dt, role, typ = "date", "dimension", "ordinal"
        else:
            dt, role, typ = "real", "measure", "quantitative"
        fmt = f" default-format={A(c['fmt'])}" if c["fmt"] else ""
        return (f"{indent}<column caption={A(c['caption'])} datatype={A(dt)}{fmt} name={A('[' + c['id'] + ']')} role={A(role)} type={A(typ)}>\n"
                f"{indent}  <calculation class='tableau' formula={A(c['formula_xml'])} />\n{indent}</column>")

    def xml(self, directory):
        cols = "\n".join(f"              <column datatype={A(self.types[h])} name={A(h)} ordinal={A(i)} />" for i, h in enumerate(self.header))
        L = [f"    <datasource caption={A(self.caption)} inline='true' name={A(self.name)} version='18.1'>",
             "      <connection class='federated'>",
             "        <named-connections>",
             f"          <named-connection caption={A(self.table)} name={A(self.conn)}>",
             f"            <connection class='textscan' directory={A(directory)} filename={A(self.table + '.csv')} password='' server='' />",
             "          </named-connection>",
             "        </named-connections>",
             f"        <relation connection={A(self.conn)} name={A(self.table + '.csv')} table={A('[' + self.table + '#csv]')} type='table'>",
             "          <columns character-set='UTF-8' header='yes' locale='en_GB' separator=','>",
             cols,
             "          </columns>",
             "        </relation>",
             "      </connection>",
             "      <aliases enabled='yes' />"]
        for h in self.header:
            L.append(self.column_xml(h, "      "))
        for c in self.calcs:
            L.append(self.calc_xml(c, "      "))
        L.append("    </datasource>")
        return "\n".join(L)


# ============================================================ worksheets
class Sheet:
    """Small worksheet spec -> XML.
    Shelf items are captions; prefix 'd:' dimension (discrete), 'q:' continuous dimension, 'sum:'/'avg:' aggregation of a column,
    no prefix = calculated field (aggregate or string dimension)."""

    def __init__(self, name, ds, rows=(), cols=(), mark="Automatic", color=None, size=None, text=None, lod=(), title=None,
                 sort=None, mark_color=None, label=False, ban=None, nonnull=None, tooltip=(), legend=None, legend_w=None, axis_max=None,
                 top=None, font=9, member_filter=None):
        self.__dict__.update(locals())
        del self.__dict__["self"]

    def inst(self, item):
        ds = self.ds
        if ":" in item and item.split(":", 1)[0] in ("yr", "qr", "mn"):
            kind, cap = item.split(":", 1)
            internal, _ = ds.field(cap)
            deriv = {"yr": "Year", "qr": "Quarter", "mn": "Month"}[kind]
            return f"[{kind}:{internal}:ok]", internal, deriv, "ordinal"
        if ":" in item and item.split(":", 1)[0] in ("d", "q", "sum", "avg"):
            kind, cap = item.split(":", 1)
        else:
            kind, cap = "calc", item
        internal, calc = ds.field(cap)
        if kind == "calc" and calc and calc["agg_string"]:
            return f"[usr:{internal}:nk]", internal, "User", "nominal"
        if kind == "d" or (kind == "calc" and calc and (calc["is_string"] or calc.get("is_bool"))):
            dt = ds.types.get(internal)
            t = "ordinal" if dt in ("integer", "date") else "nominal"
            suffix = "ok" if t == "ordinal" else "nk"
            return f"[none:{internal}:{suffix}]", internal, "None", t
        if kind == "q":
            return f"[none:{internal}:qk]", internal, "None", "quantitative"
        if kind == "sum":
            return f"[sum:{internal}:qk]", internal, "Sum", "quantitative"
        if kind == "avg":
            return f"[avg:{internal}:qk]", internal, "Avg", "quantitative"
        if calc and calc["is_lod"]:
            return f"[min:{internal}:qk]", internal, "Min", "quantitative"
        return f"[usr:{internal}:qk]", internal, "User", "quantitative"

    def table_style(self):
        """Worksheet-level formatting: centred BAN cells; light gridlines; muted axis/header text."""
        rules = []
        if self.ban:
            rules.append("          <style-rule element='cell'>\n            <format attr='text-align' value='center' />\n"
                         "            <format attr='vertical-align' value='center' />\n          </style-rule>")
        # hide 'Weather ..' / 'DTC ..' field-label headers; size discrete row headers to their longest member
        rules.append("          <style-rule element='worksheet'>\n"
                     "            <format attr='display-field-labels' scope='rows' value='false' />\n"
                     "            <format attr='display-field-labels' scope='cols' value='false' />\n          </style-rule>")
        widths = []
        for r in self.rows:
            inst = self.inst(r)
            if inst[3] == "quantitative":
                continue
            if inst[1] in self.ds.types:
                longest = max((len(v) for v in _members(self.ds, inst[1])), default=8)
            else:
                longest = 12
            # width from the same glyph estimate the audit uses (pt * 1.333 * 0.55 px per char) + 20 px padding
            px = max(60, min(230, int(longest * self.font * 1.333 * 0.55 + 0.999) + 20))
            widths.append(f"            <format attr='width' field={A(self.ref(r))} value='{px}' />")
        widths.append(f"            <format attr='font-size' value='{self.font}' />")
        widths.append(f"            <format attr='color' value='{TEXT}' />")
        rules.append("          <style-rule element='header'>\n" + "\n".join(widths) + "\n          </style-rule>")
        rules.append(f"          <style-rule element='gridline'>\n            <format attr='stroke-color' value='{BORDER}' />\n          </style-rule>")
        axis_enc = ""
        if self.axis_max:
            fld, mx = self.axis_max
            scope = "cols" if fld in self.cols else "rows"
            axis_enc = (f"            <encoding attr='space' class='0' field={A(self.ref(fld))} field-type='quantitative' "
                        f"max='{mx}' min='0' range-type='fixed' scope='{scope}' type='space' />\n")
        if self.color and self.inst(self.color)[3] != "quantitative":
            rules.append("          <style-rule element='mark'>\n" + palette_encoding(self.ref(self.color), cat_map(self), "            ")
                         + "\n          </style-rule>")
        rules.append(f"          <style-rule element='axis'>\n{axis_enc}            <format attr='color' value='{MUTED}' />\n          </style-rule>")
        return "        <style>\n" + "\n".join(rules) + "\n        </style>\n"

    def legend_field(self):
        """Full field reference for a categorical colour legend (None for measures / fixed single colours)."""
        if not self.color or self.ban:
            return None
        if self.legend is False:
            return None
        inst = self.inst(self.color)
        if inst[3] == "quantitative" and self.legend is not True:
            return None
        return self.ref(self.color)

    def ref(self, item):
        return f"[{self.ds.name}].{self.inst(item)[0]}"

    @property
    def is_map(self):
        return "avg:Latitude" in self.rows and "avg:Longitude" in self.cols

    def uses_param(self):
        items = list(self.rows) + list(self.cols) + [x for x in (self.color, self.size, self.text) if x] + list(self.tooltip)
        items += [it for it, _ in (self.member_filter or [])]
        if self.sort:
            items.append(self.sort[1])
        for it in items:
            internal = self.inst(it)[1]
            calc = next((c for c in self.ds.calcs if c["id"] == internal), None)
            if calc and self._calc_uses_param(calc):
                return True
        return False

    def _calc_uses_param(self, calc, depth=0):
        if "[Parameters]" in calc["formula_xml"]:
            return True
        if depth > 4:
            return False
        for r in re.findall(r"\[([^\]]+)\]", calc["formula_xml"]):
            sub = next((c for c in self.ds.calcs if c["id"] == r), None)
            if sub and self._calc_uses_param(sub, depth + 1):
                return True
        return False

    def xml(self):
        ds = self.ds
        items = list(self.rows) + list(self.cols) + [x for x in (self.color, self.size, self.text) if x] + list(self.lod) + list(self.tooltip)
        if self.sort:
            items.append(self.sort[1])
        nn = [self.nonnull] if isinstance(self.nonnull, str) else list(self.nonnull or [])
        items += nn
        flt = getattr(self, "filters", [])
        items += [f["item"] for f in flt]
        items += [it for it, _ in (self.member_filter or [])]
        deps_cols, deps_inst, seen_c, seen_i = [], [], set(), set()
        for it in items:
            iname, internal, deriv, typ = self.inst(it)
            if internal not in seen_c:
                seen_c.add(internal)
                calc = next((c for c in ds.calcs if c["id"] == internal), None)
                if calc:
                    # include every referenced column / calc, recursively (dependencies before dependants)
                    def walk(cc, depth=0):
                        for r in re.findall(r"\[([^\]]+)\]", cc["formula_xml"]):
                            if r in seen_c:
                                continue
                            if r in ds.types:
                                seen_c.add(r)
                                deps_cols.append(ds.column_xml(r, "            "))
                                continue
                            sub = next((c for c in ds.calcs if c["id"] == r), None)
                            if sub and depth < 8:
                                seen_c.add(r)
                                walk(sub, depth + 1)
                                deps_cols.append(ds.calc_xml(sub, "            "))
                    walk(calc)
                    deps_cols.append(ds.calc_xml(calc, "            "))
                else:
                    deps_cols.append(ds.column_xml(internal, "            "))
            if iname not in seen_i:
                seen_i.add(iname)
                deps_inst.append(f"            <column-instance column={A('[' + internal + ']')} derivation={A(deriv)} name={A(iname)} pivot='key' type={A(typ)} />")
        title = ""
        if self.title:
            title = ("      <layout-options>\n        <title>\n          <formatted-text>\n"
                     f"            <run bold='true' fontcolor='{PLUM}' fontname='Segoe UI Semibold' fontsize='10'>{escape(self.title)}</run>\n"
                     "          </formatted-text>\n        </title>\n      </layout-options>\n")
        filt = ""
        slices = ""
        refs = [self.ref(x) for x in nn]
        filt = "".join(f"          <filter class='quantitative' column={A(r)} included-values='non-null' />\n" for r in refs)
        for f in flt:
            r = self.ref(f["item"])
            refs.append(r)
            if f["kind"] == "range":
                # Month range (continuous date). context='true' so 'latest month' FIXED calcs follow the selected range
                filt += (f"          <filter class='quantitative' column={A(r)} context='true' filter-group='{f['group']}' included-values='in-range'>\n"
                         f"            <min>#{f['min']}#</min>\n            <max>#{f['max']}#</max>\n          </filter>\n")
            else:
                lvl = self.inst(f["item"])[0]
                filt += (f"          <filter class='categorical' column={A(r)} filter-group='{f['group']}'>\n"
                         f"            <groupfilter function='level-members' level={A(lvl)} user:ui-enumeration='all' user:ui-marker='enumerate' />\n"
                         "          </filter>\n")
        for it, members in (self.member_filter or []):
            # Filters-shelf member filter, written as Tableau does for a ticked value (boolean -> true, strings quoted)
            r = self.ref(it)
            lvl = self.inst(it)[0]
            refs.append(r)
            mv = [m if m in ("true", "false") else f'"{m}"' for m in members]
            if len(mv) == 1:
                filt += (f"          <filter class='categorical' column={A(r)}>\n"
                         f"            <groupfilter function='member' level={A(lvl)} member={A(mv[0])} user:ui-domain='database' "
                         "user:ui-enumeration='inclusive' user:ui-marker='enumerate' />\n          </filter>\n")
            else:
                filt += (f"          <filter class='categorical' column={A(r)}>\n"
                         "            <groupfilter function='union' user:ui-domain='database' user:ui-enumeration='inclusive' user:ui-marker='enumerate'>\n"
                         + "".join(f"              <groupfilter function='member' level={A(lvl)} member={A(m)} />\n" for m in mv)
                         + "            </groupfilter>\n          </filter>\n")
        if self.top:
            # Top-N on the (single) row dimension by the sort measure, written exactly as Tableau's Filter > Top tab does
            dim = self.rows[0]
            r = self.ref(dim)
            lvl = self.inst(dim)[0]
            calc = next((c for c in ds.calcs if c["id"] == self.inst(self.sort[1])[1]), None)
            expr = calc["formula_xml"] if calc else f"SUM([{self.inst(self.sort[1])[1]}])"
            refs.append(r)
            filt += (f"          <filter class='categorical' column={A(r)}>\n"
                     f"            <groupfilter count='{int(self.top)}' end='top' function='end' units='records' user:ui-marker='end' user:ui-top-by-field='true'>\n"
                     f"              <groupfilter direction='DESC' expression={A(expr)} function='order' user:ui-marker='order'>\n"
                     f"                <groupfilter function='level-members' level={A(lvl)} user:ui-enumeration='all' user:ui-marker='enumerate' />\n"
                     "              </groupfilter>\n            </groupfilter>\n          </filter>\n")
        if refs:
            slices = "          <slices>\n" + "".join(f"            <column>{escape(r)}</column>\n" for r in refs) + "          </slices>\n"
        sort = ""
        if self.sort:
            direction, using, dim = self.sort[0], self.sort[1], self.sort[2]
            sort = f"          <sort class='computed' column={A(self.ref(dim))} direction={A(direction)} using={A(self.ref(using))} />\n"
        enc = []
        for tag, it in (("color", self.color), ("size", self.size), ("text", self.text)):
            if it:
                enc.append(f"              <{tag} column={A(self.ref(it))} />")
        for it in self.lod:
            enc.append(f"              <lod column={A(self.ref(it))} />")
        for it in self.tooltip:
            if self.inst(it)[3] != "quantitative":
                # a plain dimension on the Tooltip shelf made the whole sheet fail to render in Tableau 2026.3
                raise ValueError(f"{self.name}: dimension {it} on tooltip - use a measure or remove it")
            enc.append(f"              <tooltip column={A(self.ref(it))} />")
        enc_xml = ("            <encodings>\n" + "\n".join(enc) + "\n            </encodings>\n") if enc else ""
        label_xml = ""
        if self.ban:
            label_xml = ("            <customized-label>\n              <formatted-text>\n"
                         f"                <run fontcolor='{MUTED}' fontname='Segoe UI' fontsize='9'>{escape(self.ban)}</run>\n"
                         "                <run>Æ&#10;</run>\n"
                         f"                <run bold='true' fontcolor='{PLUM}' fontname='Segoe UI Semibold' fontsize='20'>&lt;{escape(self.ref(self.text))}&gt;</run>\n"
                         "              </formatted-text>\n            </customized-label>\n")
        style_rules = []
        if self.label or self.ban:
            style_rules.append("                <format attr='mark-labels-show' value='true' />")
        if self.label and not self.ban:
            style_rules.append(f"                <format attr='font-size' value='{max(7, self.font - 1)}' />")
        if self.ban:
            style_rules.append("                <format attr='text-align' value='center' />")
            style_rules.append("                <format attr='vertical-align' value='center' />")
        if self.mark_color:
            style_rules.append(f"                <format attr='mark-color' value='{self.mark_color}' />")
        pane_style = ""
        if style_rules:
            pane_style = ("            <style>\n              <style-rule element='mark'>\n" + "\n".join(style_rules) +
                          "\n              </style-rule>\n            </style>\n")
        rmeas = [self.inst(r)[3] == "quantitative" and not r.startswith("q:") for r in self.rows]
        sep = " + " if rmeas and all(rmeas) else " / "
        rows = sep.join(self.ref(r) for r in self.rows) if len(self.rows) > 1 else (self.ref(self.rows[0]) if self.rows else "")
        cols = ""
        if self.cols:
            meas = [self.inst(c)[3] == "quantitative" and not c.startswith("q:") for c in self.cols]
            if len(self.cols) > 1 and all(meas):
                cols = "(" + " + ".join(self.ref(c) for c in self.cols) + ")"
            else:
                cols = " / ".join(self.ref(c) for c in self.cols)
        if len(self.rows) > 1 and sep == " + ":
            rows = "(" + rows + ")"
        rows_xml = f"        <rows>{escape(rows)}</rows>\n" if rows else "        <rows />\n"
        cols_xml = f"        <cols>{escape(cols)}</cols>\n" if cols else "        <cols />\n"
        return (f"    <worksheet name={A(self.name)}>\n{title}"
                "      <table>\n        <view>\n          <datasources>\n"
                + ("            <datasource name='Parameters' />\n" if self.uses_param() else "") +
                f"            <datasource caption={A(ds.caption)} name={A(ds.name)} />\n"
                "          </datasources>\n"
                + ("          <mapsources>\n            <mapsource name='Tableau' />\n          </mapsources>\n" if self.is_map else "")
                + ("          <datasource-dependencies datasource='Parameters'>\n"
                   + "\n".join("            " + ln for ln in PARAM_COL.split("\n")) + "\n          </datasource-dependencies>\n"
                   if self.uses_param() else "") +
                f"          <datasource-dependencies datasource={A(ds.name)}>\n" + "\n".join(deps_cols + deps_inst) + "\n"
                "          </datasource-dependencies>\n"
                + filt + sort + slices +
                "          <aggregation value='true' />\n        </view>\n" + self.table_style() +
                "        <panes>\n          <pane selection-relaxation-option='selection-relaxation-allow'>\n"
                "            <view>\n              <breakdown value='auto' />\n            </view>\n"
                f"            <mark class={A(self.mark)} />\n" + enc_xml + label_xml + pane_style +
                "          </pane>\n        </panes>\n" + rows_xml + cols_xml +
                "      </table>\n"
                f"      <simple-id uuid={A(uid('ws', self.name))} />\n    </worksheet>")


# ============================================================ sheet catalogue (profile-specific)
TP = importlib.import_module(f"profiles.{CFG.PROFILE_NAME}_tableau")


def build_sheets(D):
    return TP.build_sheets(D, sys.modules[__name__])


NARRATIVE, SUBTITLE, PARAM_DASH = TP.NARRATIVE, TP.SUBTITLE, TP.PARAM_DASH
DASH_ORDER = list(SUBTITLE)


# ============================================================ interactivity (quick filters, filter actions, drill paths)
# Pre-aggregated top-N snapshots: filtering them would silently re-rank a list that was cut BEFORE the filter,
# so they are left unaffected by quick filters and actions.
SNAPSHOT_TABLES = {"tb_location_top", "tb_device_top", "tb_driver_bottom", "tb_whatif_curve", "tb_whatif_fixed", "tb_whatif_summary",
                   "tb_privacy_controls"}
SNAPSHOT_TABLES |= set(getattr(TPX, "EXTRA_SNAPSHOT_TABLES", ()))
DRILL_PATHS = TP.DRILL_PATHS
MONTH_RANGE = (CFG.P["start"][:7] + "-01", CFG.P["end"][:7] + "-01")
QUICK_FILTERS, FILTER_ACTIONS = TP.QUICK_FILTERS, TP.FILTER_ACTIONS


def _has(sh, field):
    if sh.ds.table in SNAPSHOT_TABLES:
        return False
    if field == "Month":
        return sh.ds.table in MONTH_TABLES
    return field in sh.ds.types


def plan_quick_filters(sheets):
    """One primary data source per dashboard carries every quick filter, so the filter strip behaves consistently:
    the source that supports the most filter fields (then covers the most sheets / charts) wins. Sheets on other data
    sources are left unaffected by the quick filters (no blending) but still respond to the click-to-filter actions."""
    plan, group = {}, [100]
    for d in DASH_ORDER:
        ds_sheets = [s for s in sheets if s.dash == d]
        plan[d] = []
        by = {}
        for sh in ds_sheets:
            if sh.ds.table not in SNAPSHOT_TABLES:
                by.setdefault(sh.ds.table, []).append(sh)
        if not by:
            continue
        best = max(by.values(), key=lambda L: (sum(_has(L[0], lab) for lab, _, _ in QUICK_FILTERS), len(L),
                                               sum(x.kind == "chart" for x in L)))
        for label, item, kind in QUICK_FILTERS:
            if not _has(best[0], label):
                continue
            group[0] += 1
            for sh in best:
                f = {"item": item, "kind": kind, "group": group[0]}
                if kind == "range":
                    f["min"], f["max"] = MONTH_RANGE
                sh.filters.append(f)
            host = next((x for x in best if x.kind == "chart"), best[0])
            skipped = [x.name for x in ds_sheets if x not in best]
            plan[d].append({"label": label, "item": item, "kind": kind, "host": host, "ref": host.ref(item), "sheets": best,
                            "skipped": skipped, "ds": host.ds})
    return plan


def actions_xml(sheets):
    """Dashboard filter actions written the way Tableau writes 'Selected fields' actions: a <link> whose expression maps
    the target field to the source field (tsl:<target>?[ds].[Field]~s0=<[srcds].[Field]~na>) + tsc:tsl-filter.
    One action per target data source; sheets that lack the field (or are top-N snapshots) are excluded."""
    from urllib.parse import quote
    out, report = [], []
    n = 0
    for d, src_name, field in FILTER_ACTIONS:
        on = [s for s in sheets if s.dash == d]
        src = next(s for s in on if s.name == src_name)
        targets = {}
        for sh in on:
            if sh is not src and _has(sh, field):
                targets.setdefault(sh.ds.name, []).append(sh)
        for dsn, tl in targets.items():
            n += 1
            name = f"[Action{n}_{uuid.uuid5(NS, d + src_name + field + dsn).hex.upper()}]"
            cap = f"Filter {d} by {field} (select on {src_name}) -> {tl[0].ds.caption}"
            excl = ",".join(s.name for s in on if s not in tl)
            expr = (f"tsl:{quote(d, safe='')}?{quote('[' + dsn + '].[' + field + ']', safe='.')}"
                    f"~s0=<[{src.ds.name}].[{field}]~na>")
            out.append(f"    <action caption={A(cap)} name={A(name)}>\n"
                       "      <activation auto-clear='true' type='on-select' />\n"
                       f"      <source dashboard={A(d)} type='sheet' worksheet={A(src_name)} />\n"
                       f"      <link caption={A(cap)} delimiter=',' escape='\\' expression={A(expr)} include-null='true' multi-select='true' url-escape='true' />\n"
                       "      <command command='tsc:tsl-filter'>\n"
                       f"        <param name='exclude' value={A(excl)} />\n"
                       f"        <param name='target' value={A(d)} />\n"
                       "      </command>\n    </action>")
            report.append((d, src_name, field, [s.name for s in tl]))
    return ("  <actions>\n" + "\n".join(out) + "\n  </actions>\n") if out else "", report


def drill_xml(table):
    paths = DRILL_PATHS.get(table)
    if not paths:
        return ""
    body = "".join(f"        <drill-path name={A(nm)}>\n" + "".join(f"          <field>[{f}]</field>\n" for f in flds)
                   + "        </drill-path>\n" for nm, flds in paths)
    return "      <drill-paths>\n" + body + "      </drill-paths>"


# ============================================================ dashboards
def zone_style(margin=4, border=False, bg=CARD_BG, padding=None):
    b = (f"            <format attr='border-color' value='{BORDER}' />\n            <format attr='border-style' value='solid' />\n"
         "            <format attr='border-width' value='1' />\n"
         "") if border else \
        "            <format attr='border-style' value='none' />\n            <format attr='border-width' value='0' />\n"
    pad = f"            <format attr='padding' value='{padding}' />\n" if padding is not None else ""
    bgx = f"            <format attr='background-color' value='{bg}' />\n" if bg else ""
    return ("          <zone-style>\n" + b + f"            <format attr='margin' value='{margin}' />\n" + pad + bgx + "          </zone-style>\n")


def text_zone(zid, x, y, w, h, runs, bg=None, card=False):
    rs = "\n".join(f"              <run{''.join(f' {k}={A(v)}' for k, v in attrs.items())}>{escape(t)}</run>" for t, attrs in runs)
    style = zone_style(6, border=card, bg=(CARD_BG if card else bg), padding=(10 if card else None))
    return (f"          <zone h='{h}' id='{zid}' type-v2='text' w='{w}' x='{x}' y='{y}'>\n"
            f"            <formatted-text>\n{rs}\n            </formatted-text>\n" + style.replace("          <zone-style>", "            <zone-style>", 1) +
            "          </zone>\n")


def sheet_zone(zid, name, x, y, w, h, show_title=True, margin=6, padding=6, border=True):
    return (f"          <zone h='{h}' id='{zid}' name={A(name)} show-title={A('true' if show_title else 'false')} w='{w}' x='{x}' y='{y}'>\n"
            + zone_style(margin, border=border, padding=padding) + "          </zone>\n")


def legend_zone(zid, sheet, param, x, y, w, h):
    """Colour legend for a worksheet (Tableau 2024.2-era zone: type-v2='color' + param)."""
    return (f"          <zone h='{h}' id='{zid}' name={A(sheet)} param={A(param)} type-v2='color' w='{w}' x='{x}' y='{y}'>\n"
            + zone_style(6, border=True, padding=4) + "          </zone>\n")


def filter_zone(zid, f, x, y, w, h):
    mode = "" if f["kind"] == "range" else " mode='checkdropdown'"
    return (f"          <zone h='{h}' id='{zid}'{mode} name={A(f['host'].name)} param={A(f['ref'])} show-title='true' type-v2='filter' w='{w}' x='{x}' y='{y}'>\n"
            + zone_style(6, border=True, padding=4) + "          </zone>\n")


def dashboard_deps(filters, with_param=False):
    by = {}
    for f in filters:
        ds = f["ds"]
        e = by.setdefault(ds.name, (ds, []))
        e[1].append(f)
    if not by and not with_param:
        return ""
    x = ("      <datasources>\n" + ("        <datasource name='Parameters' />\n" if with_param else "")
         + "".join(f"        <datasource caption={A(ds.caption)} name={A(n)} />\n" for n, (ds, _) in by.items()) + "      </datasources>\n")
    if with_param:
        x += ("      <datasource-dependencies datasource='Parameters'>\n" + "\n".join("        " + ln for ln in PARAM_COL.split("\n"))
              + "\n      </datasource-dependencies>\n")
    for n, (ds, fl) in by.items():
        x += f"      <datasource-dependencies datasource={A(n)}>\n"
        done = set()
        for f in fl:
            sh = f["host"]
            iname, internal, deriv, typ = sh.inst(f["item"])
            if internal not in done:
                done.add(internal)
                calc = next((c for c in ds.calcs if c["id"] == internal), None)
                if calc:
                    for r in re.findall(r"\[([^\]]+)\]", calc["formula_xml"]):
                        if r in ds.types and r not in done:
                            done.add(r)
                            x += ds.column_xml(r, "        ") + "\n"
                    x += ds.calc_xml(calc, "        ") + "\n"
                else:
                    x += ds.column_xml(internal, "        ") + "\n"
            x += f"        <column-instance column={A('[' + internal + ']')} derivation={A(deriv)} name={A(iname)} pivot='key' type={A(typ)} />\n"
        x += "      </datasource-dependencies>\n"
    return x


def dashboard_xml(dname, sheets, filters=()):
    zid = [2]

    def nid():
        zid[0] += 1
        return zid[0]

    Z = []
    U = 100000
    # vertical bands (units of 1/100000 of 900 px):
    # header 0-6600 | KPI cards 6600-17800 | filter strip 17900-24900 | charts 25000-96000 | footer 96000-100000
    HDR, KPI_TOP, KPI_H, top, bottom = 6600, 6600, 11200, 25000, 96000
    STRIP_Y, STRIP_H = 17900, 7000
    Z.append(text_zone(nid(), 0, 0, U, HDR, [
        (dname, {"bold": "true", "fontcolor": PLUM, "fontname": "Segoe UI Semibold", "fontsize": "15"}),
        ("   |   " + TPX.DASH_TITLE + "  -  " + SUBTITLE[dname], {"fontcolor": MUTED, "fontsize": "9"})]))
    bans = [s for s in sheets if s.kind == "ban"]
    charts = [s for s in sheets if s.kind == "chart"]
    if bans:
        w = U // len(bans)
        for i, s in enumerate(bans):
            # card = zone border/background; title hidden (label is inside the customized mark label)
            Z.append(sheet_zone(nid(), s.name, i * w, KPI_TOP, w if i < len(bans) - 1 else U - i * w, KPI_H,
                                show_title=False, margin=6, padding=2))
    # compact filter strip: Month range | Model | Nation cards (white, bordered) + a one-line hint on interactions
    fx = 0
    widths = {"range": 24000, "list": 14000}
    for f in filters:
        w = widths[f["kind"]]
        Z.append(filter_zone(nid(), f, fx, STRIP_Y, w, STRIP_H))
        fx += w
    if dname in PARAM_DASH:
        Z.append(f"          <zone h='{STRIP_H}' id='{nid()}' mode='slider' param='[Parameters].[Parameter 1]' type-v2='paramctrl' w='18000' x='{fx}' y='{STRIP_Y}'>\n"
                 + zone_style(6, border=True, padding=4) + "          </zone>\n")
        fx += 18000
    if U - fx >= 12000:
        hint = ("Click a highlighted chart to filter this page (click again to clear).  "
                "Use + on Year/Quarter or System/Nation headers to drill down.")
        if filters:
            cov = {}
            for f in filters:
                cov.setdefault(f["ds"].caption.split(" (")[0], []).append(f["label"])
            hint = "Filters: " + "; ".join(f"{' & '.join(v)} \u2192 {k} charts" for k, v in cov.items()) + ".   " + hint
        Z.append(text_zone(nid(), fx, STRIP_Y, U - fx, STRIP_H, [(hint, {"fontcolor": MUTED, "fontsize": "8"})]))
    narrative = NARRATIVE.get(dname)
    width = U
    if narrative:
        width = 78000
        nh = (bottom - top) // len(narrative)
        for i, (hdr, body) in enumerate(narrative):
            Z.append(text_zone(nid(), width, top + i * nh, U - width, nh, [
                (hdr, {"bold": "true", "fontcolor": (VIOLET if hdr == "ACTION" else PLUM), "fontsize": "11"}), ("Æ", {}),
                (body, {"fontcolor": TEXT, "fontsize": "10"})], card=True))
    n = len(charts)
    ncols = getattr(TP, "DASH_COLS", {}).get(dname) or (3 if n > 4 else 2)
    nrows = (n + ncols - 1) // ncols
    ch = (bottom - top) // nrows
    for i, s in enumerate(charts):
        r, cidx = divmod(i, ncols)
        in_row = min(ncols, n - r * ncols)
        cw = width // in_row
        x = cidx * cw
        tw = cw if cidx < in_row - 1 else width - x
        y = top + r * ch
        lf = s.legend_field()
        if lf:
            fld = s.inst(s.color)[1]
            mem = _members(s.ds, fld) if fld in s.ds.types else ["xxxxxxxxxxxxxxxxxxxx"] * 3
            longest = max(len(m) for m in mem)
            # width from the longest entry (~7.5 px/char + swatch/padding); height from the number of entries
            lw = int(min(0.45 * tw, (longest * 7.5 + 60) / 1600 * U))
            if s.legend_w:
                lw = int(tw * s.legend_w)
            lh = int(min(ch, (len(mem) * 21 + 44) / 900 * U))
            Z.append(sheet_zone(nid(), s.name, x, y, tw - lw, ch))
            Z.append(legend_zone(nid(), s.name, lf, x + tw - lw, y, lw, lh))
        else:
            Z.append(sheet_zone(nid(), s.name, x, y, tw, ch))
    Z.append(text_zone(nid(), 0, bottom, U, U - bottom, [(FOOTER, {"fontcolor": MUTED, "fontsize": "8", "italic": "true"})]))
    inner = "".join(Z).replace("Æ", "\u00c6")
    # 'Æ' runs are line breaks
    inner = inner.replace(">\u00c6</run>", ">\n</run>").replace("<run>\n</run>", "<run>Æ&#10;</run>")
    return (f"    <dashboard name={A(dname)}>\n      <style>\n        <style-rule element='table'>\n"
            f"          <format attr='background-color' value='{PAGE_BG}' />\n        </style-rule>\n      </style>\n"
            "      <size maxheight='900' maxwidth='1600' minheight='900' minwidth='1600' sizing-mode='fixed' />\n"
            + dashboard_deps(filters, dname in PARAM_DASH) +
            "      <zones>\n"
            f"        <zone h='100000' id='2' type-v2='layout-basic' w='100000' x='0' y='0'>\n{inner}"
            + zone_style(0, bg=PAGE_BG).replace("          <zone-style>", "          <zone-style>", 1) +
            "        </zone>\n      </zones>\n"
            f"      <simple-id uuid={A(uid('dash', dname))} />\n    </dashboard>")


CARDS = ("      <cards>\n        <edge name='left'>\n          <strip size='160'>\n            <card type='pages' />\n"
         "            <card type='filters' />\n            <card type='marks' />\n          </strip>\n        </edge>\n"
         "        <edge name='top'>\n          <strip size='2147483647'>\n            <card type='columns' />\n          </strip>\n"
         "          <strip size='2147483647'>\n            <card type='rows' />\n          </strip>\n"
         "          <strip size='31'>\n            <card type='title' />\n          </strip>\n        </edge>\n      </cards>\n")

def _palette_xml(name, typ, colours, indent="    "):
    cs = "\n".join(f"{indent}  <color>{c}</color>" for c in colours)
    return f"{indent}<color-palette name={A(name)} type={A(typ)}>\n{cs}\n{indent}</color-palette>\n"


TAB_CAT = [PLUM, SKY, VIOLET, LAVENDER, PALE_BLUE, TINT_LAVENDER, TINT_SKY, MUTED, GREY_BAR, TINT_LILAC]
CAT_PALETTE = TPX.PALETTE_NAME
PREFS = ("  <preferences>\n"
         + _palette_xml(CAT_PALETTE, "regular", TAB_CAT)
         + _palette_xml(TPX.PALETTE_PREFIX + " Plum Sequential", "ordered-sequential", SEQ_PLUM)
         + _palette_xml(TPX.PALETTE_PREFIX + " Sky Sequential", "ordered-sequential", SEQ_SKY)
         + _palette_xml(TPX.PALETTE_PREFIX + " Highlight vs Grey", "regular", [VIOLET, GREY_BAR, PLUM])
         + "  </preferences>\n")

STYLE = f"""  <style>
    <style-rule element='all'>
      <format attr='font-family' value='Segoe UI' />
      <format attr='color' value='{TEXT}' />
    </style-rule>
    <style-rule element='worksheet'>
      <format attr='font-family' value='Segoe UI' />
      <format attr='color' value='{TEXT}' />
    </style-rule>
    <style-rule element='header'>
      <format attr='color' value='{MUTED}' />
    </style-rule>
    <style-rule element='axis'>
      <format attr='color' value='{MUTED}' />
    </style-rule>
    <style-rule element='gridline'>
      <format attr='stroke-color' value='{BORDER}' />
    </style-rule>
    <style-rule element='title'>
      <format attr='color' value='{PLUM}' />
    </style-rule>
    <style-rule element='dash-title'>
      <format attr='font-family' value='Segoe UI Semibold' />
      <format attr='color' value='{PLUM}' />
    </style-rule>
  </style>
"""

PARAMS = """    <datasource hasconnection='false' inline='true' name='Parameters' version='18.1'>
      <aliases enabled='yes' />
      <column caption='What-if threshold (% of live v2.0)' datatype='integer' name='[Parameter 1]' param-domain-type='range' role='measure' type='quantitative' value='100'>
        <calculation class='tableau' formula='100' />
        <range granularity='5' max='200' min='50' />
      </column>
    </datasource>"""
PARAM_COL = ("<column caption='What-if threshold (% of live v2.0)' datatype='integer' name='[Parameter 1]' "
             "param-domain-type='range' role='measure' type='quantitative' value='100'>\n"
             "  <calculation class='tableau' formula='100' />\n  <range granularity='5' max='200' min='50' />\n</column>")


FIXED_COLOURS, SKY_SEQUENTIAL = TP.FIXED_COLOURS, TP.SKY_SEQUENTIAL


def _members(ds, col):
    with open(os.path.join(TDATA, ds.table + ".csv"), newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        return sorted({r[col] for r in rd if r[col] != ""})


def cat_map(sh):
    """member -> colour for a categorical Color-shelf field (fixed semantic maps first, else TAB_CAT in sorted order)."""
    inst, internal, deriv, typ = sh.inst(sh.color)
    cap = sh.color.split(":", 1)[1] if sh.color.startswith(("d:", "q:")) else sh.color
    m = FIXED_COLOURS.get(cap)
    if not m:
        m = {v: TAB_CAT[i % len(TAB_CAT)] for i, v in enumerate(_members(sh.ds, internal))}
    return m


def palette_encoding(field, m, indent="          "):
    """Exactly how Tableau writes a custom discrete palette: field = column-instance, type='palette', lower-case hex,
    bucket = quoted member (&quot;Camera&quot;); palette= names the workbook's custom palette for any unmapped member."""
    b = "\n".join(f"{indent}  <map to='{col.lower()}'>\n{indent}    <bucket>&quot;{escape(v)}&quot;</bucket>\n{indent}  </map>"
                  for v, col in m.items())
    return f"{indent}<encoding attr='color' field={A(field)} palette={A(CAT_PALETTE)} type='palette'>\n{b}\n{indent}</encoding>"


def colour_maps(D, sheets):
    """Colour encodings stored on each data source (<style><style-rule element='mark'><encoding attr='color' .../>):
    categorical fields get explicit member->colour maps in the Plum & Sky order, measures get a custom sequential ramp."""
    enc = {}
    for sh in sheets:
        if not sh.color:
            continue
        inst, internal, deriv, typ = sh.inst(sh.color)
        key = (sh.ds.table, inst)
        if key in enc:
            continue
        cap = sh.color.split(":", 1)[1] if sh.color.startswith(("d:", "q:")) else sh.color
        if typ == "quantitative":
            ramp = SEQ_SKY if cap in SKY_SEQUENTIAL else SEQ_PLUM
            cs = "\n".join(f"              <color>{c}</color>" for c in ramp)
            enc[key] = (f"          <encoding attr='color' field={A(inst)} type='interpolated'>\n"
                        f"            <color-palette custom='true' name='' type='ordered-sequential'>\n{cs}\n"
                        "            </color-palette>\n          </encoding>")
        else:
            enc[key] = palette_encoding(inst, cat_map(sh))
    out = {}
    for (t, _), x in enc.items():
        out.setdefault(t, []).append(x)
    return {t: "      <style>\n        <style-rule element='mark'>\n" + "\n".join(v) + "\n        </style-rule>\n      </style>"
            for t, v in out.items()}


def workbook_xml(directory):
    D = {t: DS(t) for t in CALCS}
    sheets = build_sheets(D)
    used = []
    for s in sheets:
        if s.ds.table not in used:
            used.append(s.ds.table)
    cmaps = colour_maps(D, sheets)
    qplan = plan_quick_filters(sheets)
    act_xml, act_report = actions_xml(sheets)
    # the Parameters data source is written only if a sheet actually uses a parameter (none since the what-if went fixed)
    ds_xml = [PARAMS] if any(s.uses_param() for s in sheets) else []
    for t in used:
        x = D[t].xml(directory)
        if drill_xml(t):
            x = x.replace("\n    </datasource>", "\n" + drill_xml(t) + "\n    </datasource>")
        if t in cmaps:
            x = x.replace("\n    </datasource>", "\n" + cmaps[t] + "\n    </datasource>")
        ds_xml.append(x)
    ws_xml = [s.xml() for s in sheets]
    by_dash = {d: [s for s in sheets if s.dash == d] for d in DASH_ORDER}
    db_xml = [dashboard_xml(d, by_dash[d], qplan[d]) for d in DASH_ORDER]
    win = []
    for d in DASH_ORDER:
        vps = "\n".join(f"        <viewpoint name={A(s.name)}>\n          <zoom type='entire-view' />\n        </viewpoint>" for s in by_dash[d])
        win.append(f"    <window class='dashboard'{' maximized=' + A('true') if d == DASH_ORDER[0] else ''} name={A(d)}>\n"
                   f"      <viewpoints>\n{vps}\n      </viewpoints>\n      <active id='-1' />\n"
                   f"      <simple-id uuid={A(uid('win', d))} />\n    </window>")
    for s in sheets:
        win.append(f"    <window class='worksheet' hidden='true' name={A(s.name)}>\n{CARDS}"
                   "      <viewpoint>\n        <zoom type='entire-view' />\n      </viewpoint>\n"
                   f"      <simple-id uuid={A(uid('win', s.name))} />\n    </window>")
    xml = ("<?xml version='1.0' encoding='utf-8' ?>\n\n"
           "<!-- " + TPX.DASH_TITLE + " - SYNTHETIC DATA. Generated by scripts/bi/build_tableau.py -->\n"
           "<workbook original-version='18.1' source-build='2024.2.0 (20242.24.0613.0835)' source-platform='win' version='18.1' "
           "xmlns:user='http://www.tableausoftware.com/xml/user'>\n"
           "  <document-format-change-manifest>\n    <_.fcp.MarkAnimation.true...MarkAnimation />\n"
           "    <_.fcp.ObjectModelEncapsulateLegacy.true...ObjectModelEncapsulateLegacy />\n"
           "    <_.fcp.ObjectModelTableType.true...ObjectModelTableType />\n    <_.fcp.SchemaViewerObjectModel.true...SchemaViewerObjectModel />\n"
           "    <SheetIdentifierTracking />\n    <WindowsPersistSimpleIdentifiers />\n  </document-format-change-manifest>\n"
           + PREFS + STYLE +
           "  <datasources>\n" + "\n".join(ds_xml) + "\n  </datasources>\n"
           + ("  <mapsources>\n    <mapsource name='Tableau' />\n  </mapsources>\n" if any(sh.is_map for sh in sheets) else "")
           + act_xml +
           "  <worksheets>\n" + "\n".join(ws_xml) + "\n  </worksheets>\n"
           "  <dashboards>\n" + "\n".join(db_xml) + "\n  </dashboards>\n"
           "  <windows source-height='30'>\n" + "\n".join(win) + "\n  </windows>\n"
           "</workbook>\n")
    workbook_xml.report = (qplan, act_report)
    return xml, D, sheets, used


def main():
    out_dir = os.path.join(ROOT, "tableau")
    twb, D, sheets, used = workbook_xml(WIN_DIR)
    qplan, act_report = workbook_xml.report
    with open(os.path.join(out_dir, "interactivity_report.txt"), "w", encoding="utf-8") as fh:
        for d in DASH_ORDER:
            fh.write(f"## {d}\n")
            for f in qplan[d]:
                fh.write(f"  quick filter {f['label']:6s} on '{f['ds'].caption}': {', '.join(s.name for s in f['sheets'])}\n"
                         f"      not affected: {', '.join(f['skipped']) or '-'}\n")
            for dd, src, fld, tl in act_report:
                if dd == d:
                    fh.write(f"  action {src} -> {fld}: {', '.join(tl)}\n")
    with open(os.path.join(out_dir, STEM + ".twb"), "w", encoding="utf-8") as fh:
        fh.write(twb)
    twb_pkg, *_ = workbook_xml(PKG_DIR)
    twbx = os.path.join(out_dir, STEM + ".twbx")
    with zipfile.ZipFile(twbx, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr(STEM + ".twb", twb_pkg)
        for t in used:
            z.write(os.path.join(TDATA, t + ".csv"), f"{PKG_DIR}/{t}.csv")
    print(f"datasources={len(used)} worksheets={len(sheets)} dashboards={len(DASH_ORDER)} "
          f"calcs={sum(len(D[t].calcs) for t in used)} twbx={os.path.getsize(twbx)/1e6:.1f} MB")


if __name__ == "__main__":
    main()
