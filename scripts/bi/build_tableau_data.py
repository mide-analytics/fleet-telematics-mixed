"""Pre-aggregate Tableau-friendly, denormalised CSVs (Title Case headers) from data/processed.

Output: tableau/data/tb_*.csv (small enough to package inside the .twbx).
Each Tableau data source is one flat table, so every worksheet uses exactly one data source (no joins or blends).
Shared field names (Year Month, Depot, Vehicle Class, Rule, Rule Period ...) let quick filters and filter actions
work across data sources.  Profile-specific tables come from tableau_extra() in scripts/profiles/<profile>.py.
SYNTHETIC DATA - all companies are fictional.
"""
import os
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import config as C  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
P = os.path.join(ROOT, "data", "processed")
OUT = os.path.join(ROOT, "tableau", "data")
os.makedirs(OUT, exist_ok=True)
L_PER_GAL = 4.54609


# ---- short display labels (Tableau bar charts get ~20 px per row and ~200 px of header: keep every label <= ~30 chars)
ABBR = [("Diesel particulate filter", "DPF"), ("Exhaust gas recirculation", "EGR"), ("Aftertreatment", "AT"),
        ("efficiency", "eff."), ("conversion", "conv."), ("temperature", "temp"), ("communication", "comms"),
        ("pressure", "press."), ("differential", "diff."), ("accumulation", "build-up"), ("insufficient", "low"),
        ("below threshold", "low"), ("below regulating temperature", "below temp"), ("below regulating temp", "below temp"),
        ("deterioration", "wear"), ("examination", "exam"), ("inspection", "insp."), ("Traction battery pack", "Traction battery"),
        ("High-voltage", "HV"), ("potential (voltage)", "voltage"), ("module", "mod."), ("circuit", "circ."),
        ("calibration", "calib."), ("Lost comms with", "Lost comms:"), ("Engine control mod.", "ECM")]


def _abbr(t):
    for a, b in ABBR:
        t = re.sub(re.escape(a), b, t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip()


def _cut(t, n):
    if len(t) <= n:
        return t
    w = t[:n - 1].rsplit(" ", 1)[0].rstrip(" -/,(")
    return w + "\u2026"


def short_labels(values, fn, n=28):
    """Map each distinct value to a short label <= n chars; falls back to the longer form if two collide."""
    out, seen = {}, {}
    for v in sorted(set(values)):
        s = _cut(fn(v), n)
        out[v] = s
        seen.setdefault(s, []).append(v)
    for s, vs in seen.items():
        if len(vs) > 1:
            for i, v in enumerate(vs):
                out[v] = _cut(fn(v), n - 3) + f" #{i + 1}"
    return out


def _depot_short(v):
    return re.sub(r"\s*\([^)]*\)", "", str(v)).strip()


def _location_short(v):
    t = str(v)
    t = re.sub(r"\s+-\s+depot (gate|yard).*$", " depot gate", t).replace(" hub ", " ")
    m = re.search(r"\((\d+) mi\)", t)
    t = re.sub(r"\s*\([^)]*\)", "", t)
    t = t.replace("delivery area", "area").replace("work area", "area")
    if m:
        t += f" {m.group(1)}mi"
    return t.strip()


def _text_short(v):
    t = _abbr(str(v))
    return t if len(t) <= 30 else _abbr(re.sub(r"\s*\([^)]*\)", "", str(v)))


def _fault_short(v):
    t = str(v)
    t = re.sub(r"^SPN (\d+) FMI (\d+)", r"SPN\1/\2", t)
    return _abbr(t)


def rd(name, **kw):
    return pd.read_csv(os.path.join(P, name + ".csv"), **kw)


DEPOT_SHORT = {}


def save(df, name):
    if "Depot" in df.columns:
        # 'Manchester (Trafford Park)' -> 'Manchester' (same map in every table so filter actions still match by value)
        for v in df["Depot"].dropna().unique():
            DEPOT_SHORT.setdefault(v, _depot_short(v))
        if len(set(DEPOT_SHORT.values())) == len(DEPOT_SHORT):
            df = df.assign(Depot=df["Depot"].map(lambda x: DEPOT_SHORT.get(x, x)))
    for col in ("Noise Source", "Inspection Type"):
        if col in df.columns:
            df = df.assign(**{col: df[col].map(short_labels(df[col].dropna(), _text_short, 30))})
    df.to_csv(os.path.join(OUT, name + ".csv"), index=False, float_format="%.4f")
    print(f"{name:28s} {len(df):>8,d} rows  {os.path.getsize(os.path.join(OUT, name + '.csv')) / 1e6:6.2f} MB")


date = rd("dim_date", usecols=["date", "year", "year_month", "week_start", "day_of_week", "day_of_week_num", "is_working_day",
                               "rule_period", "rule_period_order"])
depot = rd("dim_depot", usecols=["depot_id", "depot_name", "pilot_label"])
veh = rd("dim_vehicle", usecols=["vehicle_id", "vehicle_class", "class_group", "powertrain", "device_serial", "firmware_current"],
         dtype={"firmware_current": str})
drv = rd("dim_driver")
rule = rd("dim_rule", usecols=["rule_id", "rule_label", "category"])
REN = {"year_month": "Year Month", "year": "Year", "rule_period": "Rule Period", "depot_name": "Depot", "pilot_label": "Depot Group",
       "vehicle_class": "Vehicle Class", "class_group": "Vehicle Group", "rule_id": "Rule", "rule_label": "Rule Name",
       "category": "Rule Category", "severity": "Severity", "outcome_group": "Outcome", "noise_source": "Noise Source",
       "employment_type": "Employment", "tenure_band": "Tenure", "powertrain": "Powertrain", "firmware_version": "Firmware"}


def enrich(df, date_col="date"):
    df = df.merge(date, left_on=date_col, right_on="date", how="left", suffixes=("", "_d"))
    df = df.merge(depot, on="depot_id", how="left")
    if "vehicle_id" in df:
        df = df.merge(veh[["vehicle_id", "vehicle_class", "class_group", "powertrain"]], on="vehicle_id", how="left")
    return df


# 1 alerts monthly ------------------------------------------------------------------------------------------------
ex = rd("fact_exception", usecols=["rule_id", "vehicle_id", "driver_key", "location_id", "severity", "date", "depot_id", "is_auto_closed",
                                   "is_reviewed", "is_open", "is_false_positive", "is_genuine", "is_escalated", "triage_hours", "sla_met",
                                   "noise_source", "genuine_weight", "raw_weight", "review_minutes", "outcome_group", "day_of_week" if False else "hour_of_day"])
ex = enrich(ex).merge(rule, on="rule_id", how="left")
ex["sla_elig"] = ex["sla_met"].notna().astype(int)
ex["sla_ok"] = ex["sla_met"].fillna(0).astype(int)
ex["th"] = ex["triage_hours"].fillna(0)
ex["needs_review"] = 1 - ex["is_auto_closed"]
keys = ["year_month", "year", "rule_period", "rule_period_order", "depot_name", "pilot_label", "vehicle_class", "rule_id", "rule_label", "category",
        "severity", "outcome_group", "noise_source"]
am = ex.groupby(keys, as_index=False).agg(
    a=("rule_id", "size"), ac=("is_auto_closed", "sum"), nr=("needs_review", "sum"), rv=("is_reviewed", "sum"),
    fp=("is_false_positive", "sum"), gn=("is_genuine", "sum"), es=("is_escalated", "sum"), op=("is_open", "sum"),
    se=("sla_elig", "sum"), so=("sla_ok", "sum"), th=("th", "sum"), rm=("review_minutes", "sum"))
am = am.rename(columns={**REN, "rule_period_order": "Rule Period Order", "a": "Alerts", "ac": "Auto Closed", "nr": "Needs Review", "rv": "Reviewed", "fp": "False Positives",
                        "gn": "Genuine", "es": "Escalated", "op": "Open", "se": "Sla Eligible", "so": "Sla Met Count",
                        "th": "Triage Hours Total", "rm": "Review Minutes"})
save(am, "tb_alerts_monthly")

# 2 SLA by weekday raised -----------------------------------------------------------------------------------------
ex["Day Raised"] = ex["day_of_week_num"].astype(int).astype(str) + " " + ex["day_of_week"].str[:3]
sw = ex[ex.sla_elig == 1].groupby(["year_month", "year", "rule_period", "depot_name", "vehicle_class", "rule_id", "severity", "Day Raised"],
                                  as_index=False).agg(se=("sla_elig", "sum"), so=("sla_ok", "sum"))
sw = sw.rename(columns={**REN, "se": "Sla Eligible", "so": "Sla Met Count"})
save(sw, "tb_sla_weekday")

# 3 triage funnel (long) -----------------------------------------------------------------------------------------
fk = ["year_month", "year", "rule_period", "depot_name", "vehicle_class", "rule_id"]
fg = ex.groupby(fk, as_index=False).agg(s1=("rule_id", "size"), s2=("needs_review", "sum"), s3=("is_reviewed", "sum"),
                                        s4=("is_genuine", "sum"), s5=("is_escalated", "sum"))
st = {"s1": "1. Raised", "s2": "2. Needs review", "s3": "3. Reviewed", "s4": "4. Genuine breach", "s5": "5. Escalated to LM"}
fu = fg.melt(id_vars=fk, value_vars=list(st), var_name="Stage", value_name="Stage Alerts")
fu["Stage"] = fu["Stage"].map(st)
save(fu.rename(columns=REN), "tb_triage_funnel")

# 4 queue weekly (backlog at week end) ------------------------------------------------------------------------------
q = rd("fact_queue_daily")
q = q.merge(date[["date", "week_start", "rule_period", "year"]], on="date").merge(depot, on="depot_id")
last = q.groupby("week_start")["date"].transform("max")
q["bl"] = np.where(q["date"] == last, q["backlog_eod"], 0)
qw = q.groupby(["week_start", "depot_name", "rule_id"], as_index=False).agg(
    a=("alerts_raised", "sum"), nr=("needs_review", "sum"), rv=("reviewed", "sum"), sb=("sla_breaches", "sum"), bl=("bl", "sum"),
    rp=("rule_period", "last"), yr=("year", "last"))
qw["Year Month"] = qw["week_start"].str[:7]
qw = qw.rename(columns={"week_start": "Week", "depot_name": "Depot", "rule_id": "Rule", "a": "Alerts Raised", "nr": "Queue Needs Review",
                        "rv": "Queue Reviewed", "sb": "Sla Breaches", "bl": "Backlog End Of Week", "rp": "Rule Period", "yr": "Year"})
save(qw, "tb_queue_weekly")

# 5 alert locations (map) -------------------------------------------------------------------------------------------
loc = rd("dim_location", usecols=["location_id", "location_name", "location_type", "latitude", "longitude"])
lx = ex.merge(loc, on="location_id", how="inner")
lx = lx[lx.location_id != "L-PRIVATE"]
lg = lx.groupby(["year_month", "year", "rule_period", "depot_name", "vehicle_class", "rule_id", "location_name", "location_type",
                 "latitude", "longitude"], as_index=False).agg(a=("rule_id", "size"), fp=("is_false_positive", "sum"),
                                                                gn=("is_genuine", "sum"), rv=("is_reviewed", "sum"))
lg = lg.rename(columns={**REN, "location_name": "Location", "location_type": "Location Type", "latitude": "Latitude",
                        "longitude": "Longitude", "a": "Location Alerts", "fp": "Location False Positives", "gn": "Location Genuine",
                        "rv": "Location Reviewed"})
save(lg, "tb_alert_locations")

# top-12 location worklist (snapshot, whole period): the 7 noisiest (tune the rule / geofence) + the 5 with most genuine
# events among low-FP locations (investigate drivers), so both actions always appear in the legend
lt = lx.groupby(["location_name", "location_type"], as_index=False).agg(a=("rule_id", "size"), fp=("is_false_positive", "sum"),
                                                                         rv=("is_reviewed", "sum"), gn=("is_genuine", "sum"))
lt["fpr"] = lt["fp"] / lt["rv"].where(lt["rv"] > 0)
tune = lt[lt["fpr"] >= 0.6].sort_values("fp", ascending=False).head(7)
inv = lt[(lt["fpr"] < 0.6) & ~lt.location_name.isin(tune.location_name)].sort_values("gn", ascending=False).head(12 - len(tune))
lt = pd.concat([tune.assign(Action="Tune rule (noise)"), inv.assign(Action="Investigate (genuine)")])
lt["location_name"] = lt["location_name"].map(short_labels(lt["location_name"], _location_short, 26))
save(lt.rename(columns={"location_name": "Location", "location_type": "Location Type", "a": "Top Location Alerts",
                        "fp": "Top Location False Positives", "rv": "Top Location Reviewed", "gn": "Top Location Genuine",
                        "fpr": "Top Location Fp Share"}), "tb_location_top")

# 6 what-if replay -----------------------------------------------------------------------------------------------------
wf = rd("fact_rule_whatif")
wg = wf.groupby(["month_start", "rule_id", "ratio_bucket", "is_genuine"], as_index=False)["candidates"].sum()
wg["Year Month"] = wg["month_start"].str[:7]
wg["Status"] = np.where(wg["is_genuine"] == 1, "Genuine", "False positive")
wg = wg.drop(columns=["month_start", "is_genuine"]).rename(columns={"rule_id": "Rule", "ratio_bucket": "Ratio Bucket",
                                                                     "candidates": "Candidates"})
save(wg, "tb_whatif")
# replay curve: candidates per month at or above each threshold (cumulative from the right), per rule
months = wf["month_start"].nunique()
cv = wf.groupby(["rule_id", "ratio_bucket", "is_genuine"], as_index=False)["candidates"].sum()
grid = pd.MultiIndex.from_product([cv.rule_id.unique(), np.round(np.arange(0.5, 3.0001, 0.05), 2), [0, 1]],
                                  names=["rule_id", "ratio_bucket", "is_genuine"]).to_frame(index=False)
cv["ratio_bucket"] = cv["ratio_bucket"].round(2)
cv = grid.merge(cv, how="left").fillna({"candidates": 0}).sort_values(["rule_id", "is_genuine", "ratio_bucket"], ascending=[True, True, False])
cv["cum"] = cv.groupby(["rule_id", "is_genuine"])["candidates"].cumsum() / months
cv = cv[cv.ratio_bucket <= 2.0]
cv["Threshold Pct"] = (cv["ratio_bucket"] * 100).round().astype(int)
cv["Status"] = np.where(cv["is_genuine"] == 1, "Genuine", "False positive")
save(cv[["rule_id", "Threshold Pct", "Status", "cum"]].rename(columns={"rule_id": "Rule", "cum": "Alerts Per Month At Or Above"}),
     "tb_whatif_curve")
# what-if at fixed thresholds (Tableau; no parameter): one row per rule x {80, 100, 120 % of live}, numbers pre-computed
wr = cv.pivot_table(index=["rule_id", "Threshold Pct"], columns="is_genuine", values="cum", aggfunc="sum", fill_value=0).reset_index()
wr.columns = ["Rule", "Threshold Pct", "fp", "gn"]
wr["Whatif Alerts Pm"] = wr["fp"] + wr["gn"]
wr["Whatif Genuine Pm"] = wr["gn"]
wr["Whatif Genuine Base Pm"] = wr.groupby("Rule")["gn"].transform(lambda x: x[wr.loc[x.index, "Threshold Pct"] == 50].sum())
wr["Whatif Live Pm"] = wr.groupby("Rule")["Whatif Alerts Pm"].transform(lambda x: x[wr.loc[x.index, "Threshold Pct"] == 100].sum())
wx = wr[wr["Threshold Pct"].isin([80, 100, 120])].drop(columns=["fp", "gn"]).copy()
wx["Threshold Label"] = wx["Threshold Pct"].map({80: "0.8x live", 100: "1.0x live", 120: "1.2x live"})
save(wx.drop(columns=["Threshold Pct"]), "tb_whatif_fixed")
# fleet-level summary as pre-formatted text (rows = threshold, columns = metric) for the what-if KPI table
sm = wx.groupby("Threshold Label", as_index=False)[["Whatif Alerts Pm", "Whatif Genuine Pm", "Whatif Genuine Base Pm", "Whatif Live Pm"]].sum()
rows_ = []
for _, r_ in sm.iterrows():
    for met, val in (("Alerts / month", f"{r_['Whatif Alerts Pm']:,.0f}"),
                     ("FP rate", f"{1 - r_['Whatif Genuine Pm'] / r_['Whatif Alerts Pm']:.1%}"),
                     ("Genuine capture", f"{r_['Whatif Genuine Pm'] / r_['Whatif Genuine Base Pm']:.1%}"),
                     ("vs live", f"{r_['Whatif Alerts Pm'] / r_['Whatif Live Pm'] - 1:+.1%}")):
        rows_.append({"Threshold Label": r_["Threshold Label"], "Metric": met, "Value Text": val})
save(pd.DataFrame(rows_), "tb_whatif_summary")

# 7 trips monthly (operations + data quality) ------------------------------------------------------------------------------
tr = rd("fact_trip_daily", dtype={"firmware_version": str})
tr = enrich(tr)
tr["wd"] = tr["is_working_day"].astype(str).str.lower().isin(["true", "1"]).astype(int)
tr["wd_days"] = tr["wd"]
tr["wd_active"] = tr["wd"] * tr["is_active"]
mlast = tr.groupby("year_month")["date"].transform("max")
tr["last_day"] = (tr["date"] == mlast).astype(int)
fwv = rd("dim_vehicle", usecols=["vehicle_id", "firmware_at_start", "firmware_current", "firmware_upgraded_on"], dtype=str)
tr = tr.merge(fwv, on="vehicle_id", how="left")
fw_on_day = np.where(tr["firmware_upgraded_on"].notna() & (tr["date"] >= tr["firmware_upgraded_on"].fillna("9999")),
                     tr["firmware_current"], tr["firmware_at_start"])
tr["firmware_version"] = tr["firmware_version"].fillna(pd.Series(fw_on_day, index=tr.index)).fillna("(unknown)")
tr["diesel_mi"] = np.where(tr["powertrain"] == "Diesel", tr["distance_mi"], 0)
tr["diesel_l"] = np.where(tr["powertrain"] == "Diesel", tr["fuel_l"], 0)
tr["unassigned"] = ((tr["driver_key"] == "UNASSIGNED") & (tr["is_active"] == 1)).astype(int)
tk = ["year_month", "year", "rule_period", "depot_name", "vehicle_class", "class_group", "powertrain", "firmware_version"]
tm = tr.groupby(tk, as_index=False).agg(
    vd=("vehicle_id", "size"), ad=("is_active", "sum"), wdd=("wd_days", "sum"), wda=("wd_active", "sum"), vl=("last_day", "sum"),
    mi=("distance_mi", "sum"), trips=("trips", "sum"), stops=("stops", "sum"), dm=("drive_min", "sum"), im=("idle_min", "sum"),
    fl=("fuel_l", "sum"), kwh=("energy_kwh", "sum"), ifl=("idle_fuel_l", "sum"), ic=("idle_cost_gbp", "sum"), fc=("fuel_cost_gbp", "sum"),
    co2=("co2_kg", "sum"), ge=("gps_records_expected", "sum"), gr=("gps_records_received", "sum"), gg=("gps_gap_min", "sum"),
    dup=("duplicate_records", "sum"), late=("late_records", "sum"), pm=("private_mode_trips", "sum"), dmi=("diesel_mi", "sum"),
    dl=("diesel_l", "sum"), un=("unassigned", "sum"))
tm = tm.rename(columns={**REN, "vd": "Vehicle Days", "ad": "Active Days", "wdd": "Working Vehicle Days", "wda": "Working Active Days",
                        "vl": "Vehicles Last Day", "mi": "Miles", "trips": "Trips", "stops": "Stops", "dm": "Drive Minutes",
                        "im": "Idle Minutes", "fl": "Fuel Litres", "kwh": "Energy Kwh", "ifl": "Idle Fuel Litres", "ic": "Idle Cost Gbp",
                        "fc": "Fuel Cost Gbp", "co2": "Co2 Kg", "ge": "Gps Expected", "gr": "Gps Received", "gg": "Gps Gap Minutes",
                        "dup": "Duplicate Records", "late": "Late Records", "pm": "Private Mode Trips", "dmi": "Diesel Miles",
                        "dl": "Diesel Litres", "un": "Unassigned Active Days"})
save(tm, "tb_trips_monthly")

# 8 safety (validated vs raw) by month x depot x class x driver profile -----------------------------------------------------
drv2 = drv[["driver_key", "employment_type", "tenure_band"]]
tmi = tr[tr.driver_key != "UNASSIGNED"].merge(drv2, on="driver_key", how="left")
sk = ["year_month", "year", "rule_period", "depot_name", "vehicle_class", "employment_type", "tenure_band"]
smi = tmi.groupby(sk, as_index=False)["distance_mi"].sum()
exs = ex[ex.driver_key != "UNASSIGNED"].merge(drv2, on="driver_key", how="left")
SE = C.SCEN.SAFETY_EVENTS       # (rule id, column caption, event-type label) for each scored safety rule
for rid, _, _ in SE:
    exs[rid] = ((exs.rule_id == rid) & (exs.is_genuine == 1)).astype(int)
sev = exs.groupby(sk, as_index=False).agg(gw=("genuine_weight", "sum"), rw=("raw_weight", "sum"), gn=("is_genuine", "sum"),
                                          **{rid: (rid, "sum") for rid, _, _ in SE})
sm = smi.merge(sev, on=sk, how="outer").fillna(0)
sm = sm.rename(columns={**REN, "distance_mi": "Driver Miles", "gw": "Genuine Weighted Events", "rw": "Raw Weighted Events",
                        "gn": "Genuine Driver Events", **{rid: cap for rid, cap, _ in SE}})
save(sm, "tb_safety_monthly")
# long: event type (complete grid so the per-type miles denominator is always present)
ET = {cap: lab for _, cap, lab in SE}
idc = ["Year Month", "Year", "Rule Period", "Depot", "Vehicle Class", "Employment", "Tenure", "Driver Miles"]
sl = sm.melt(id_vars=idc, value_vars=list(ET), var_name="Event Type", value_name="Safety Events")
sl["Event Type"] = sl["Event Type"].map(ET)
save(sl.rename(columns={"Driver Miles": "Exposure Miles"}), "tb_safety_events_long")
# long: score basis (validated vs raw)
sb = sm.melt(id_vars=idc, value_vars=["Genuine Weighted Events", "Raw Weighted Events"], var_name="Score Basis", value_name="Weighted Events")
sb["Score Basis"] = sb["Score Basis"].map({"Genuine Weighted Events": "Validated breaches", "Raw Weighted Events": "Raw alerts (untriaged)"})
save(sb.rename(columns={"Driver Miles": "Basis Miles"}), "tb_score_basis")

# 9 driver scorecard (whole period, drivers >= 1,000 mi) -------------------------------------------------------------------
dm = tr[tr.driver_key != "UNASSIGNED"].groupby("driver_key", as_index=False)["distance_mi"].sum()
de = ex[ex.driver_key != "UNASSIGNED"].groupby("driver_key", as_index=False).agg(gw=("genuine_weight", "sum"), rw=("raw_weight", "sum"),
                                                                                gn=("is_genuine", "sum"), a=("rule_id", "size"))
ds_ = dm.merge(de, on="driver_key", how="left").fillna(0).merge(drv, on="driver_key", how="left").merge(
    depot[["depot_id", "depot_name"]], on="depot_id", how="left")
ds_ = ds_[ds_.distance_mi >= 1000].copy()
ds_["score"] = (100 - C.SAFETY_K * ds_["gw"] / (ds_["distance_mi"] / 1000)).clip(lower=0) if hasattr(C, "SAFETY_K") else \
    (100 - 12 * ds_["gw"] / (ds_["distance_mi"] / 1000)).clip(lower=0)
ds_["raw"] = (100 - 12 * ds_["rw"] / (ds_["distance_mi"] / 1000)).clip(lower=0)
ds_["Risk Band"] = np.where(ds_["score"] < 70, "High risk (< 70)", np.where(ds_["score"] < 85, "Watch (70-85)", "OK (>= 85)"))
ds_["Raw Risk Band"] = np.where(ds_["raw"] < 70, "High risk (< 70)", "Not high risk")
save(ds_[["driver_key", "depot_name", "employment_type", "tenure_band", "Risk Band", "Raw Risk Band", "distance_mi", "gn", "a", "gw", "rw"]]
     .rename(columns={"driver_key": "Driver", "depot_name": "Depot", "employment_type": "Employment", "tenure_band": "Tenure",
                      "distance_mi": "Scorecard Miles", "gn": "Scorecard Genuine Events", "a": "Scorecard Raw Alerts",
                      "gw": "Scorecard Genuine Weighted", "rw": "Scorecard Raw Weighted"}), "tb_driver_scorecard")

bt = ds_.assign(score_=ds_["score"]).sort_values("score_").head(12).copy()
bt["Driver Label"] = bt["driver_key"]          # short pseudonymous ID only; employment -> colour, miles -> tooltip measure
save(bt[["Driver Label", "depot_name", "employment_type", "distance_mi", "gw"]].rename(columns={
    "depot_name": "Depot", "employment_type": "Employment", "distance_mi": "Bottom Miles", "gw": "Bottom Genuine Weighted"}), "tb_driver_bottom")

# 10 data-quality issues monthly + device worklist ------------------------------------------------------------------------
dq = rd("fact_dq_issue", dtype={"firmware_version": str})
dq = enrich(dq)
dq["firmware_version"] = dq["firmware_version"].fillna("(unknown)")
dg = dq.groupby(["year_month", "year", "rule_period", "depot_name", "vehicle_class", "firmware_version", "issue_type", "source"],
                as_index=False).agg(n=("issue_id", "size"), h=("hours_affected", "sum"), r=("records_affected", "sum"),
                                    v=("vehicle_id", "nunique"))
save(dg.rename(columns={**REN, "issue_type": "Issue Type", "source": "Issue Source", "n": "Dq Issues", "h": "Hours Affected",
                        "r": "Records Affected", "v": "Vehicles Affected"}), "tb_dq_monthly")
dv = dq.groupby("vehicle_id", as_index=False).agg(n=("issue_id", "size"),
                                                  off=("hours_affected", lambda s: s[dq.loc[s.index, "issue_type"].str.startswith("Device not")].sum()))
dv = dv.merge(veh, on="vehicle_id").merge(rd("dim_vehicle", usecols=["vehicle_id", "depot_id"]), on="vehicle_id").merge(
    depot[["depot_id", "depot_name"]], on="depot_id")
dv = dv.sort_values("n", ascending=False).head(12)
dv["Device"] = dv["vehicle_id"]                # short ID only; firmware -> colour, serial stays in the CSV
dv["Device Firmware"] = "fw " + dv["firmware_current"].astype(str)
save(dv[["Device", "Device Firmware", "device_serial", "depot_name", "vehicle_class", "n", "off"]].rename(columns={
    "device_serial": "Device Serial", "depot_name": "Depot", "vehicle_class": "Vehicle Class",
                                                                               "n": "Device Issues", "off": "Device Offline Hours"}), "tb_device_top")
pc = rd("ref_privacy_controls")
save(pc.rename(columns={"control_order": "Control Order", "control": "Control", "description": "Description", "status": "Control Status",
                        "evidence": "Evidence"}), "tb_privacy_controls")

# 11 fleet health (exposure + DTC) and DTC codes ----------------------------------------------------------------------------
ft = rd("fact_fault")
ft = enrich(ft)
dtc = rd("dim_dtc")
ft = ft.drop(columns=["severity", "system"]).merge(dtc[["dtc_code", "description", "system", "severity"]], on="dtc_code", how="left")
ft["hc"] = ft["severity"].isin(["High", "Critical"]).astype(int)
hk = ["year_month", "year", "rule_period", "depot_name", "vehicle_class", "class_group"]
ex_ = tr.groupby(hk, as_index=False)["vehicle_id"].size().rename(columns={"size": "vd"})
fh = ft.groupby(hk, as_index=False).agg(n=("dtc_code", "size"), hc=("hc", "sum"))
fh = ex_.merge(fh, on=hk, how="left").fillna({"n": 0, "hc": 0})
save(fh.rename(columns={**REN, "vd": "Exposure Vehicle Days", "n": "Fleet Dtc Events", "hc": "Fleet Hc Dtc Events"}), "tb_fleet_health_monthly")
dc = ft.groupby(hk + ["system", "dtc_code", "description", "severity"], as_index=False).agg(n=("dtc_code", "size"))
dc["Quarter"] = dc["year_month"].str[:4] + " Q" + ((dc["year_month"].str[5:7].astype(int) + 2) // 3).astype(str)
dc["Fault"] = dc["dtc_code"] + " " + dc["description"]
dc["Fault"] = dc["Fault"].map(short_labels(dc["Fault"], _fault_short, 30))     # 'P2002 DPF eff. low'; full text in Dtc Description
save(dc.rename(columns={**REN, "system": "System", "dtc_code": "Dtc Code", "description": "Dtc Description", "severity": "Dtc Severity",
                        "n": "Dtc Events"}), "tb_dtc_monthly")

# 12 maintenance snapshot ----------------------------------------------------------------------------------------------------
mt = rd("fact_maintenance").merge(depot, on="depot_id").merge(veh[["vehicle_id", "vehicle_class"]], on="vehicle_id")
mg = mt.groupby(["depot_name", "vehicle_class", "inspection_type", "due_status"], as_index=False).agg(n=("vehicle_id", "size"),
                                                                                                   o=("is_overdue", "sum"))
save(mg.rename(columns={**REN, "inspection_type": "Inspection Type", "due_status": "Due Status", "n": "Inspection Items",
                        "o": "Overdue Items"}), "tb_maintenance")

# 13 profile-specific tables (e.g. fleet mix / EV / BIK for the mixed fleet) ----------------------------------------------
if hasattr(C.SCEN, "tableau_extra"):
    C.SCEN.tableau_extra(sys.modules[__name__])
