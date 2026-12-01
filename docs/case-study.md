# Case study: policy-aware telematics rules for a mixed fleet

*Synthetic scenario. Aldermoor Field Services is fictional; the numbers come from the generated dataset and are reproducible with `scripts/run_all.sh`.*

## 1. The problem (Apr 2024 – Aug 2025)

Aldermoor runs one Geotab rule set (v1.0) across very different vehicles: taxed company cars, hybrid pool cars, engineer vans, crew/welfare vans and HGVs with jetting, crane and grab equipment. v1.0 treated them all the same. It raised **746 alerts a day** across 1,860 vehicles, and **74.0%** of reviewed alerts were false positives. The analyst team can clear about 1,200 reviews per working day. That was enough on an average day, but not in the freeze-thaw emergency season: the backlog peaked at **5,026 alerts on 19 January 2025**. Only **79.5%** of alerts met the severity SLA (High 4 h, Medium 24 h, Low 72 h), and Low-severity alerts waited a p90 of **18 days**.

## 2. Diagnosis: one-size-fits-all rules

Every false positive was tagged with a cause at triage. The noise was mostly a **policy and vehicle-type problem**, not a threshold problem:

| Cause | Rule | Why v1.0 got it wrong | Fix in PAR-25 |
|---|---|---|---|
| Company car used privately (taxed as BIK) | PRV out-of-hours use | Any movement outside 07:00–18:00 flagged on every vehicle. Company-car private use is allowed and taxed. It alone made up **27.7%** of all pre-change false positives, and PRV was 99.7% noise | Join the fleet policy register: PRV applies only to pool cars and commercial vehicles, ≥ 10 miles outside working time |
| Engineer on call | PRV | Callouts from home were flagged as misuse | Join the HR on-call rota (a yes/no flag per driver-day only) |
| PTO time on jetters, cranes and grabs | DHR drivers' hours | Ignition-on time was used as a stand-in for driving time. **68%** of DHR false positives were PTO work with the engine running | Use tachograph driver-card DRIVING mode (EU 561/2006 / AETR): 4h30 without a qualifying break |
| BEV instant torque and one-pedal regen | HAC / HBR | One g-threshold for all powertrains. BEVs caused **93%** of harsh-acceleration false positives | BEV cars and vans ≥ 0.42 g acceleration; regenerative braking filtered; class-specific braking thresholds |
| Expired roadworks limits in the speed map | SPD | 11 stale segments (e.g. an expired 50 mph roadworks limit on the A46 Warwick bypass) | Speed map corrected with the Geotab team |
| Streetworks site shuttles | SBT seatbelt | Moving between cones at walking pace | 30 s above 15 mph |

PAR-25 also **added** detection that v1.0 missed. v1.0 judged every vehicle against the posted limit, but in the UK vans over 2 t and HGVs have lower legal limits (50 mph on single carriageways, 60 mph on dual carriageways). PAR-25 uses the lower of the posted and vehicle-class limits.

## 3. The change: pilot, then rollout

* **Pilot (CHG-3107):** PAR-25 at Warwick (HQ) and Nottingham from **2 Jun 2025**. Over the pilot window, pilot depots ran at a **19.3%** FP rate against **72.5%** elsewhere, over the same summer weeks.
* **Fleet-wide (CHG-3152):** from **1 Sep 2025**. Every rule has a versioned row in `dim_rule_version` (threshold, condition, scope, ticket).
* **What-if replay:** every candidate detection was replayed at 50–200% of the proposed threshold. At 100%, 98.1% of genuine breaches are captured at a 22.9% FP rate. At 120%, capture drops to 84.9%. The same replay is on the dashboards: a 50–200% slicer in Power BI and 80% / 100% / 120% views in Tableau.

## 4. Results (1 Sep 2025 – 31 Mar 2026 vs pre-change)

| KPI | Before | After | Change |
|---|---|---|---|
| Alerts per day | 746 | 262 | −65% |
| False-positive rate | 74.0% | 24.1% | −49.9 pp |
| Genuine breaches per day | 173 | 193 | 111% of the old rate |
| Genuine speeding per day | 41 | 58 | +41% (class-limit speeding +98%) |
| Drivers'-hours alerts per 1,000 HGV-days | 178 | 18 | confirmed infringements steady at ≈15 |
| Triage SLA met | 79.5% | 94.3% | +14.8 pp |
| p90 hours to triage | 59 h | 15 h | |
| Duplicate alerts auto-closed | 10.8% of alerts | 2.8% | |

Review time saved: about **522 hours a month (≈3.2 FTE)**. Validated scoring stays fair to drivers: on raw alerts, 1,321 of 2,007 scored drivers would be "high risk", including every BEV company-car driver; on validated breaches, 207 are.

## 5. What is still wrong, and the next actions

1. **Welfare vans.** Heaters and site power on 3.5 t crew vans are **42.5%** of post-change false positives (idling). *Action:* an idling exemption for vans with a welfare unit, agreed with the sustainability lead because the idling has a real fuel cost.
2. **Weekend cover.** Weekday SLA is 99.3% but weekend SLA is **46.0%**, on a fleet that runs 24/7 emergency response. *Action:* weekend on-call triage, or auto-escalation of High alerts.
3. **Pool cars.** **26 of 118** pool cars show confirmed private use. That puts their HMRC pool-car status at risk, which would make the use a taxable benefit. Pool utilisation is only 62%. *Action:* booking-system controls, a smaller pool, and a monthly exception list to HR and payroll.
4. **EV charging cost.** Public rapid charging is 23% of kWh but **57% of charging spend**, rising in winter. *Action:* depot charge points at the busiest hubs and a home-charger offer for drivers who regularly charge on public networks.
5. **PHEVs.** Real-world economy is **45 mpg**, against official figures above 150 mpg. *Action:* review PHEVs on the company-car choice list (Class 1A is £738 per PHEV against £190 per BEV).
6. **Governance.** PAR-25 adds third-party feeds (policy register, on-call rota, tachograph). The DPIA is marked *review due*. *Action:* refresh it, and keep the HR feed to a yes/no flag.

## 6. How it was built

The same shared Python engine as the logistics project generates Geotab-shaped raw exports (UTC, km, km/h, hh:mm:ss) plus a fleet asset register, with realistic defects. Nine vehicles are missing from the register, and there are duplicate trips, orphan test devices, null-island and swapped coordinates, late records and unassigned drivers. A profile module (`scripts/profiles/mixed.py`) supplies the fleet, rules, noise sources and hooks. The cleaning step validates the exports, converts to Europe/London, miles and mph, merges the register (policy, P11D, CO2, BIK band) and builds a star schema. The same measures are implemented in DAX (172 measures) and Tableau (112 calculated fields), and both tools reconcile to `reports/findings.json`.
