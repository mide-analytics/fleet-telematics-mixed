"""Compute the headline findings quoted in the dashboards / README and draw the exploratory figures.

Outputs: reports/findings.json, reports/figures/*.png.  Re-run after any change to the generator.
Profile-specific findings come from findings_extra() in scripts/profiles/<profile>.py.
SYNTHETIC DATA - all companies are fictional.
"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "bi"))
import config as C  # noqa: E402
from palette import PLUM, SKY, PALE_BLUE, LAVENDER, VIOLET, MUTED, BORDER, TEXT, GREY_BAR  # noqa: E402

P = C.P
SC = C.SCEN
X = sys.modules[__name__]        # context handed to the profile hook
rd = lambda n, **k: pd.read_csv(os.path.join(C.PROC, n + ".csv"), **k)  # noqa: E731
FIG = os.path.join(C.REPORTS, "figures")
os.makedirs(FIG, exist_ok=True)
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.edgecolor": BORDER, "axes.labelcolor": MUTED, "xtick.color": MUTED,
                     "ytick.color": MUTED, "axes.titlecolor": PLUM, "axes.titleweight": "bold", "axes.titlesize": 12,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": BORDER})

dd = rd("dim_date", parse_dates=["date", "month_start", "week_start"])
ex = rd("fact_exception", parse_dates=["raised_ts", "date", "reviewed_ts"]).merge(dd[["date", "rule_period", "month_start", "is_weekend", "day_of_week_num"]], on="date")
tr = rd("fact_trip_daily", parse_dates=["date"]).merge(dd[["date", "rule_period", "month_start", "is_working_day"]], on="date")
dep = rd("dim_depot")
veh = rd("dim_vehicle")
drv = rd("dim_driver")
q = rd("fact_queue_daily", parse_dates=["date"])
fault = rd("fact_fault")
mt = rd("fact_maintenance")
wf = rd("fact_rule_whatif")
PRE, PILOT, POST = "Pre-change (v1.0)", "Pilot window", "Post-change (v2.0)"
ndays = dd.groupby("rule_period").size()
F = {}


def per(period):
    e = ex[ex.rule_period == period]
    return {"days": int(ndays[period]), "alerts": len(e), "alerts_per_day": len(e) / ndays[period],
            "reviews_per_day": (e.is_auto_closed == 0).sum() / ndays[period],
            "fp_rate": e.is_false_positive.sum() / e.is_reviewed.sum(), "genuine_per_day": e.is_genuine.sum() / ndays[period],
            "sla_met": e.sla_met.mean(), "median_h": e.triage_hours.median(), "p90_h": e.triage_hours.quantile(0.9),
            "auto_closed_share": e.is_auto_closed.mean(), "escalated": int(e.is_escalated.sum())}


F["pre"], F["pilot"], F["post"] = per(PRE), per(PILOT), per(POST)
F["alert_volume_change"] = F["post"]["alerts_per_day"] / F["pre"]["alerts_per_day"] - 1
F["fp_change_pp"] = (F["post"]["fp_rate"] - F["pre"]["fp_rate"]) * 100
F["genuine_retained"] = F["post"]["genuine_per_day"] / F["pre"]["genuine_per_day"]
F["hours_saved_month"] = (F["pre"]["reviews_per_day"] - F["post"]["reviews_per_day"]) * 30.44 * C.ANALYST_MIN_PER_REVIEW / 60
F["fte_released"] = F["hours_saved_month"] / (37.5 * 52 / 12)
# backlog
bl = q.groupby("date").backlog_eod.sum().reindex(dd.date, fill_value=0)
F["peak_backlog"] = int(bl.max())
F["peak_backlog_date"] = str(bl.idxmax().date())
F["backlog_end"] = int(bl.iloc[-1])
F["backlog_post_avg"] = float(bl[bl.index >= pd.Timestamp(P["rule_change_date"]) + pd.Timedelta(days=30)].mean())
post = ex[ex.rule_period == POST]
F["post_sla_weekday"] = post[~post.is_weekend].sla_met.mean()
F["post_sla_weekend"] = post[post.is_weekend].sla_met.mean()
F["post_high_sla_weekend"] = post[post.is_weekend & (post.severity == "High")].sla_met.mean()
pre = ex[ex.rule_period == PRE]
F["pre_low_p90_days"] = pre[pre.severity == "Low"].triage_hours.quantile(0.9) / 24
# noise
fp_pre = pre[pre.is_false_positive == 1].noise_source.value_counts()
F["top_noise_pre"] = {k: int(v) for k, v in fp_pre.head(8).items()}
F["top3_noise_share_pre"] = float(fp_pre.head(3).sum() / fp_pre.sum())
fp_post = post[post.is_false_positive == 1].noise_source.value_counts()
F["top_noise_post"] = {k: int(v) for k, v in fp_post.head(6).items()}
byrule = ex[ex.rule_period.isin([PRE, POST])].groupby(["rule_id", "rule_period"]).apply(
    lambda g: g.is_false_positive.sum() / max(g.is_reviewed.sum(), 1), include_groups=False).unstack()
F["fp_by_rule"] = {r: {"pre": float(byrule.loc[r, PRE]), "post": float(byrule.loc[r, POST])} for r in byrule.index}
# pilot
pw = ex[ex.rule_period == PILOT].merge(dep[["depot_id", "is_pilot_depot"]], on="depot_id")
F["pilot_fp_pilot_depots"] = pw[pw.is_pilot_depot].is_false_positive.sum() / pw[pw.is_pilot_depot].is_reviewed.sum()
F["pilot_fp_other_depots"] = pw[~pw.is_pilot_depot].is_false_positive.sum() / pw[~pw.is_pilot_depot].is_reviewed.sum()
# what-if
wf_tot = wf.candidates.sum()
months = wf.month_start.nunique()
for mlt in (0.8, 1.0, 1.2):
    sel = wf[wf.ratio_bucket >= mlt - 1e-4]
    g_all = wf[wf.is_genuine == 1].candidates.sum()
    F[f"whatif_{int(mlt * 100)}"] = {"alerts_per_month": float(sel.candidates.sum() / months),
                                     "fp_rate": float(1 - sel[sel.is_genuine == 1].candidates.sum() / sel.candidates.sum()),
                                     "genuine_capture": float(sel[sel.is_genuine == 1].candidates.sum() / g_all)}
# safety
mi_d = tr.groupby("driver_key").distance_mi.sum()
g = ex.groupby("driver_key")[["genuine_weight", "raw_weight"]].sum().join(mi_d, how="right").fillna(0)
g = g[(g.index != "UNASSIGNED") & (g.distance_mi >= 1000)]
g["score"] = (100 - 12 * g.genuine_weight / g.distance_mi * 1000).clip(lower=0)
g["raw"] = (100 - 12 * g.raw_weight / g.distance_mi * 1000).clip(lower=0)
F["fleet_safety_score"] = float(100 - 12 * ex.genuine_weight.sum() / tr.distance_mi.sum() * 1000)
F["fleet_raw_score"] = float(100 - 12 * ex.raw_weight.sum() / tr.distance_mi.sum() * 1000)
F["drivers_scored"] = int(len(g))
F["high_risk_validated"] = int((g.score < 70).sum())
F["high_risk_raw"] = int((g.raw < 70).sum())
F["misflagged"] = int(((g.raw < 70) & (g.score >= 70)).sum())
gd = g.join(drv.set_index("driver_key"))
F["score_by_employment"] = gd.groupby("employment_type").score.mean().round(1).to_dict()
F["score_by_tenure"] = gd.groupby("tenure_band").score.mean().round(1).to_dict()
# ops
act = tr[tr.is_active == 1]
F["miles"] = float(tr.distance_mi.sum())
F["co2_t"] = float(tr.co2_kg.sum() / 1000)
F["idle_cost"] = float(tr.idle_cost_gbp.sum())
F["idle_share"] = float(tr.idle_min.sum() / (tr.idle_min.sum() + tr.drive_min.sum()))
F["utilisation"] = float(tr[tr.is_working_day].is_active.mean())
F["fleet_latest"] = int((tr.date == tr.date.max()).sum())
win = tr.month_start.dt.month.isin([12, 1, 2])
F["idle_cost_winter_share"] = float(tr[win].idle_cost_gbp.sum() / tr.idle_cost_gbp.sum())
F["diesel_mpg"] = float(tr.merge(veh[["vehicle_id", "powertrain"]], on="vehicle_id").query("powertrain == 'Diesel'").pipe(
    lambda x: x.distance_mi.sum() / (x.fuel_l.sum() / C.L_PER_UK_GALLON)))
# data quality
tq = act.copy()
F["gps_completeness"] = float(tq.gps_records_received.sum() / tq.gps_records_expected.sum())
fw = tq.groupby("firmware_version").apply(lambda x: x.gps_gap_min.sum() / (x.drive_min.sum() / 60) * 100, include_groups=False)
F["gap_per_100h_by_fw"] = fw.round(1).to_dict()
fwc = tq.groupby("firmware_version").apply(lambda x: x.gps_records_received.sum() / x.gps_records_expected.sum(), include_groups=False)
F["completeness_by_fw"] = fwc.round(4).to_dict()
cm = tq.groupby("month_start").apply(lambda x: x.gps_records_received.sum() / x.gps_records_expected.sum(), include_groups=False)
F["completeness_first_month"], F["completeness_last_month"] = float(cm.iloc[0]), float(cm.iloc[-1])
dg = tq.groupby("depot_id").apply(lambda x: x.gps_gap_min.sum() / (x.drive_min.sum() / 60) * 100, include_groups=False).sort_values(ascending=False)
F["gap_by_depot_top"] = dg.head(3).round(1).to_dict()
F["unassigned_share"] = float((tq.driver_key == "UNASSIGNED").mean())
F["private_mode_alerts"] = int(ex.location_suppressed.sum())
# vehicle health
fault = fault.merge(veh[["vehicle_id", "make_model", "class_group", "powertrain"]], on="vehicle_id")
F["dtc_events"] = int(len(fault))
F["hc_dtc_per_100vy"] = float(fault.is_high_critical.sum() / (len(tr) / 365.25) * 100)
F["top_dtc"] = fault.dtc_code.value_counts().head(5).to_dict()
F["overdue_items"] = int(mt.is_overdue.sum())
F["inspection_items"] = int(len(mt))
F["overdue_by_depot"] = mt.groupby("depot_id").is_overdue.sum().sort_values(ascending=False).head(3).to_dict()
F["due_14"] = int((mt.due_status == "Due in 0-14 days").sum())
F["pmi_overdue"] = int(mt[(mt.inspection_type.str.startswith("PMI")) & (mt.is_overdue == 1)].shape[0])
SC.findings_extra(X, F)            # profile-specific findings (named noise sources, fleet-mix specifics)
F = {k: F[k] for k in sorted(F, key=lambda k_: SC.FINDINGS_ORDER.index(k_) if k_ in getattr(SC, "FINDINGS_ORDER", []) else 10 ** 6)}
json.dump(F, open(os.path.join(C.REPORTS, "findings.json"), "w"), indent=2, default=float)

# ------------------------------------------------------------------ figures
mon = ex.groupby(["month_start", "outcome_group"]).size().unstack(fill_value=0)
order = ["Genuine - escalated", "Genuine - logged", "False positive", "Auto-closed", "Open"]
cols = [PLUM, SKY, LAVENDER, PALE_BLUE, GREY_BAR]
fig, ax = plt.subplots(figsize=(11, 4.6))
bottom = np.zeros(len(mon))
for o, c in zip(order, cols):
    if o in mon:
        ax.bar(mon.index, mon[o], width=24, bottom=bottom, color=c, label=o)
        bottom += mon[o].values
ax.axvline(pd.Timestamp(P["rule_change_date"]), color=VIOLET, ls="--", lw=1.4)
ax.text(pd.Timestamp(P["rule_change_date"]), bottom.max() * 0.97, "  " + P["ruleset"] + " go-live", color=VIOLET, fontsize=9)
ax.set_title("Monthly alerts by triage outcome: noise removed, genuine breaches kept")
if P.get("fig1_headroom"):    # optional per-profile y headroom so the legend clears the tallest bar
    ax.set_ylim(0, bottom.max() * P["fig1_headroom"])
ax.legend(frameon=False, ncol=5, fontsize=8, loc="upper right", bbox_to_anchor=(1, 0.93))
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x / 1000:.0f}k"))
fig.tight_layout()
fig.savefig(os.path.join(FIG, "01_alert_outcomes_monthly.png"), dpi=150)
plt.close(fig)

fig, ax = plt.subplots(figsize=(9, 4.6))
rl = byrule.sort_values(PRE)
y = np.arange(len(rl))
ax.barh(y + 0.2, rl[PRE], height=0.38, color=LAVENDER, label="Pre-change (v1.0)")
ax.barh(y - 0.2, rl[POST], height=0.38, color=PLUM, label="Post-change (v2.0)")
ax.set_yticks(y, rl.index)
ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
ax.set_title("False-positive rate by rule, before vs after " + P["ruleset"])
ax.legend(frameon=False, fontsize=8)
fig.tight_layout()
fig.savefig(os.path.join(FIG, "02_fp_rate_by_rule.png"), dpi=150)
plt.close(fig)

fig, ax = plt.subplots(figsize=(11, 4))
ax.fill_between(bl.index, bl.values, color=LAVENDER, alpha=0.8)
ax.plot(bl.index, bl.values, color=PLUM, lw=1)
ax.axvline(pd.Timestamp(P["rule_change_date"]), color=VIOLET, ls="--", lw=1.4)
ax.set_title("Triage backlog (alerts awaiting review, end of day)")
fig.tight_layout()
fig.savefig(os.path.join(FIG, "03_triage_backlog.png"), dpi=150)
plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 4.6))
cur = []
bks = np.round(np.arange(0.5, 2.01, 0.05), 2)
gt = wf[wf.is_genuine == 1].candidates.sum()
for b_ in bks:
    sel = wf[wf.ratio_bucket >= b_ - 1e-4]
    cur.append((sel[sel.is_genuine == 1].candidates.sum() / months, sel[sel.is_genuine == 0].candidates.sum() / months))
cur = np.array(cur)
ax.stackplot(bks, cur[:, 0], cur[:, 1], colors=[PLUM, LAVENDER], labels=["Genuine", "False positive"])
ax.axvline(1.0, color=VIOLET, ls="--", lw=1.2)
ax.set_xlabel("Threshold as % of live v2.0 threshold")
ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
ax.set_title("What-if replay: alerts per month by threshold")
ax.legend(frameon=False, fontsize=8)
fig.tight_layout()
fig.savefig(os.path.join(FIG, "04_threshold_whatif.png"), dpi=150)
plt.close(fig)

fig, ax = plt.subplots(figsize=(8, 4.6))
ax.hist(g.raw, bins=40, color=LAVENDER, alpha=0.9, label="Scored on raw alerts")
ax.hist(g.score, bins=40, color=PLUM, alpha=0.85, label="Scored on validated breaches")
ax.axvline(70, color=VIOLET, ls="--", lw=1.2)
ax.set_title("Driver safety scores: raw alerts vs analyst-validated")
ax.legend(frameon=False, fontsize=8)
fig.tight_layout()
fig.savefig(os.path.join(FIG, "05_driver_scores_raw_vs_validated.png"), dpi=150)
plt.close(fig)

fig, ax = plt.subplots(figsize=(11, 4))
cmf = tq.groupby(["month_start", "firmware_version"]).apply(lambda x: x.gps_records_received.sum() / x.gps_records_expected.sum(), include_groups=False).unstack()
for fwv, c in zip(cmf.columns, [VIOLET, SKY]):
    ax.plot(cmf.index, cmf[fwv], color=c, lw=2, label=f"Firmware {fwv}")
ax.plot(cm.index, cm.values, color=PLUM, lw=2.4, label="Fleet")
ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=1))
ax.set_title("GPS completeness by firmware branch")
ax.legend(frameon=False, fontsize=8)
fig.tight_layout()
fig.savefig(os.path.join(FIG, "06_gps_completeness_firmware.png"), dpi=150)
plt.close(fig)

for k in ("pre", "pilot", "post"):
    F[k] = {a: round(float(b), 4) for a, b in F[k].items()}
print(json.dumps(F, indent=1, default=float)[:6000])
