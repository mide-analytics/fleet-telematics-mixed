# Fleet Telematics Analytics: Aldermoor Field Services (UK mixed fleet)

A portfolio project built in the shape of a **Fleet Data Analyst** role. The role covers daily triage of Geotab alerts, working with the telematics team to cut false positives, cleaning and validating multi-source data, and reporting to stakeholders. This is the **mixed-fleet** companion (Option C) to the [logistics project](https://github.com/mide-analytics/fleet-telematics-logistics) (Option B): same pipeline and dashboards, different operator, rules and story.

*Aldermoor Field Services* is a fictional UK utility and infrastructure field-services contractor: **1,860 vehicles** across 12 Midlands and Welsh-border depots (Warwick HQ, 24/7 emergency hubs at Birmingham, Stoke and Nottingham). The fleet mixes **company cars** (BEV, PHEV and petrol, private use taxed as a benefit in kind), **hybrid pool cars** that replaced the grey fleet, engineer and electric **vans**, 3.5 t crew/welfare vans, 4x4 pickups and **HGVs** (7.5 t tippers, 18 t jetters/tankers, 26 t crane/grab lorries). Two financial years of data (1 Apr 2024 to 31 Mar 2026). Every record is **synthetic**. It is generated in the shape of MyGeotab exports (Device, User, Rule, Trip, ExceptionEvent, FaultData, LogRecord) plus a fleet asset register, then cleaned, modelled and reported in **Power BI** and **Tableau**.

> **The story in one line:** the old rule set was "one size fits all": posted speed limits for every vehicle, ignition time as a stand-in for HGV driving time, and any movement after 18:00 flagged as misuse. Rule set **PAR-25** ("policy-aware rules") joined the fleet policy register, the HR on-call rota and tachograph driver-card data and added vehicle-class thresholds. It was piloted at Warwick and Nottingham from 2 Jun 2025 and went fleet-wide on 1 Sep 2025. Alerts fell **65%** (746 to 262 a day) and the false-positive rate fell from **74.0% to 24.1%**. Genuine detections **rose to 111%** of the old daily rate, because vans over 2 t and HGVs are now held to their legal class limits. About **522 analyst hours a month (≈3.2 FTE)** were freed.

![Alerts raised per month by triage outcome](reports/figures/01_alert_outcomes_monthly.png)

## Headline findings

| Area | Finding | So what |
|---|---|---|
| Alert noise | Before PAR-25, 74.0% of reviewed alerts were false positives. **Company-car private use** alone made up 27.7% of them: the out-of-hours rule could not tell a taxed company car from a commercial van. Private-use alerts were 99.7% false and drivers'-hours alerts 90.4% false (68% of those were PTO time on jetters and cranes, counted as "driving" by ignition). | The queue peaked at **5,026** alerts (19 Jan 2025, freeze-thaw emergency season) and Low-severity alerts waited a p90 of 18 days. |
| Rule change | Policy-aware exemptions (company car vs pool vs commercial, on-call rota), tachograph DRIVING mode for HGV hours, class speed limits, EV torque and regenerative-braking thresholds took the FP rate to 24.1% and SLA from 79.5% to **94.3%**. | Drivers'-hours alerts fell from 178 to 18 per 1,000 HGV-days while confirmed infringements stayed flat (≈15). The rule stopped crying wolf without hiding real breaches. |
| Detection gained | Genuine speeding rose 41% (41 to 58 a day) and class-limit speeding by vans > 2 t and HGVs nearly doubled (+98%), because v1 used the posted limit for every vehicle. | Not every rule change is a cut. Some genuine risk was invisible under v1. |
| Pilot | During the pilot window, Warwick and Nottingham ran at a 19.3% FP rate against 72.5% for the rest of the fleet. | A three-month controlled comparison before rollout (CHG-3107, then fleet-wide CHG-3152). |
| What-if | At 80% of the live threshold: 9,422 alerts a month, 38% FP. At 100%: 7,404 a month, 23% FP, 98.1% genuine capture. At 120%: 5,956 a month, but capture drops to 84.9%. | Keep 100%. |
| Remaining noise | Welfare-van heaters and site power are **42.5%** of post-change false positives (idling rule on 3.5 t crew vans at streetworks). | Add an idling exemption for vans with a welfare unit drawing site power. This is a policy decision, not a threshold change. |
| Triage cover | After the change, weekday SLA is 99.3% but **weekend SLA is 46.0%** for a fleet running 24/7 emergency response. | Weekend on-call triage, or auto-escalation of High alerts to the duty manager. |
| Pool cars & private use | 364 confirmed out-of-policy journeys. **26 of 118 pool cars** show private use, which puts their HMRC pool-car exemption at risk; 185 vans have at least one. Pool-car utilisation is only **62%**. | Booking-system controls on pool cars; right-size the pool (about 30 fewer cars would reach the 85% utilisation target); brief van drivers on the policy. |
| Driver safety | Fleet safety score is **82.6** on validated breaches, against 60.5 on raw alerts. 207 drivers fall below 70 on validated events; raw alerts would flag 1,321 and **misflag 1,114**, including every BEV company-car driver, 96% of electric-van drivers and 91% of jetter drivers (regenerative braking, instant torque and PTO time read as risk). Agency drivers score 73.4 against 83.7 for employed drivers. | Score only on analyst-validated events. Car drivers log the most validated events per mile (2.6 per 1k mi, against 2.3 for vans and 1.5 for HGVs): the business-mileage risk sits with the company cars. |
| EV & charging | **21.7%** of the fleet is battery-electric (39.7% of cars, 20.9% of vans; 18.2% of miles). Public rapid charging is 23% of kWh but **57% of charging spend**, and rises in winter (26% vs 21% in summer). BEVs cost 10.7p a mile against 17.2p for diesel vans. PHEVs achieve only **45 mpg** in real use. | Depot and home charging policy saves more than any tariff deal. Review PHEV company-car choices: they only make sense if drivers plug in. |
| Company-car tax | 324 active company cars carry £1.24 m of BIK a year and **£186k of employer Class 1A NIC**. Class 1A is £190 per BEV against £738 per PHEV and £1,519 per petrol car (HMRC 2025/26 rates, illustrative). | The EV salary-sacrifice and car-choice list is a cost lever as well as a CO2 one. |
| Data quality | GPS completeness is 98.39%. Firmware 38.6 runs at 96.3% against 98.9% on 42.4; the Oct–Nov 2025 campaign lifted the fleet average. Hereford, Wrexham and Shrewsbury (rural Welsh border) have the worst gaps. Nine vehicles were missing from the asset register. | Finish the firmware campaign; fix the asset register feed, because policy-aware rules depend on it. |
| Vehicle health | 4,888 fault codes (36.2 high/critical per 100 vehicle-years). Aftertreatment is 41.7% of codes, EV-specific codes (12 V auxiliary battery, HV isolation, on-board charger) 13.2%, and PTO/body faults 21.4% of HGV codes. 130 of 4,384 inspection items were overdue at the cut-off (17 HGV PMIs). | Clear overdue items at WRX, HER and NOT first; 12 V battery checks on EVs at service. |

## Dashboards (six pages in both tools)

| # | Page | Key visuals | Interactivity |
|---|---|---|---|
| 1 | Executive overview | 6 KPIs with deltas (incl. EV share), alerts by outcome, KPI scorecard vs target, **fleet mix by group and fuel**, safety by depot, narrative | Slicers (rule period, year, depot, vehicle class); click-to-filter; Year > Quarter > Month drill |
| 2 | Alert triage control room | Alert **map** (scatter on lat/long), queue by rule, triage funnel, backlog vs SLA breaches, SLA by day raised, location worklist | Rule & severity slicers; click a rule/location to filter; weekly drill |
| 3 | False positives & rule tuning | FP by rule before/after, depot × rule heatmap, noise sources, pilot vs other depots, **threshold what-if** (Power BI slicer 50–200%; Tableau at 80/100/120%), replay curve, rule change log | What-if slicer (Power BI) / fixed-threshold what-if (Tableau); cross-filtering |
| 4 | Driver safety | Events per 1,000 mi by type (incl. private use), depot scorecard (incl. drivers' hours), validated vs raw scores, driver scorecard (pseudonymised), **events by vehicle class**, drivers'-hours KPI per 1k HGV-days | Employment slicer; click a depot to filter |
| 5 | Data quality & governance | Completeness by firmware, issues by type, gap by depot, device worklist, UK GDPR control register (incl. company-car private mode and third-party feeds) | Click a depot to filter |
| 6 | Vehicle health & operations | DTC heatmap, top fault codes, inspection status (DVSA, PMI, tacho, LOLER, PSSR, HV battery), **charging mix by location**, **Class 1A NIC per company car by fuel**, utilisation by class | DTC severity slicer; click a class to filter; System > Fault drill (Tableau) |

**Power BI:** PBIR/TMDL project with 21 tables, 27 single-direction relationships, 172 DAX measures (a "7 Fleet mix & EV" folder adds EV share, charging, BIK/Class 1A, PHEV mpg, pool cars and drivers'-hours rates) and 6 pages (136 visuals). The map uses a scatter chart on longitude/latitude, so it does not depend on the Azure Maps / Bing tenant settings.
**Tableau:** 24 single-table data sources (adding fleet mix, EV charging and company-car tax), 110 calculated fields, 68 worksheets and 6 dashboards (1600 × 900). It has quick filters (Month range, Depot, Vehicle class, Rule), 8 click-to-filter actions, drill paths, a fixed-threshold what-if (80/100/120% of live) and a map on lat/long geographic roles.

The Power BI and Tableau project files are **not published in this repository**; see [`powerbi/README.md`](powerbi/README.md) and [`tableau/README.md`](tableau/README.md) for page outlines. Screenshots will go in [`docs/screenshots/`](docs/screenshots/).

## How this maps to the Fleet Data Analyst role

| Role requirement | Where it is shown |
|---|---|
| Daily review of Geotab alerts: identify the cause and location, escalate genuine breaches to the line manager | Triage control room (map, worklist, funnel to *Escalated to LM*) and the [daily triage runbook](docs/03_daily_triage_runbook.md), with mixed-fleet checks (policy, on-call rota, tachograph mode) |
| Work with the Geotab team to review rules and parameters, reduce false positives, support a rule change | Rule tuning page, the PAR-25 pilot → fleet rollout, versioned `dim_rule_version`, vehicle-class thresholds, threshold what-if replay and the [rule change case study](docs/case-study.md) |
| Collect, clean and validate data from multiple sources | `scripts/clean_transform.py` joins Geotab exports, the HR roster and the **fleet asset register** (policy, P11D, CO2, home charger): UTC→Europe/London, km→miles, duplicates, orphan test devices, null-island and swapped coordinates, vehicles missing from the register; [16-check DQ report](docs/05_data_quality_report.md) |
| Data governance and privacy | Pseudonymised drivers (DRV- keys), **company-car private-mode GPS suppression**, third-party feeds limited to yes/no on-call flags and tachograph mode, control register (UK GDPR, DPIA review due) |
| Reporting and stakeholder communication (Excel / PowerPoint) | Executive page with narrative, KPI targets scorecard, [insights & recommendations](docs/09_insights_and_recommendations.md) with owners (fleet, HR/payroll, finance, compliance); all tables export cleanly to Excel |
| Compliance knowledge for a mixed fleet | HGV drivers' hours (EU 561/2006 / AETR) via tachograph mode, vehicle-class speed limits, statutory inspections (DVSA annual test, PMI, tachograph calibration, LOLER, PSSR), BIK / Class 1A NIC, HMRC pool-car conditions |
| Analytical tools | Python (pandas, numpy, matplotlib), DAX / TMDL, Tableau calcs and LOD expressions, star schema design |

## Rebuild

Requires Python 3.11+ (`pip install -r requirements.txt`). The full rebuild takes about 3 minutes.

```sh
bash scripts/run_all.sh
# Windows: powershell -ExecutionPolicy Bypass -File ".\scripts\run_all.ps1"
```

The profile is picked from the folder name (`...-mixed`) or `FLEET_PROFILE=mixed`. The seed is fixed (`SEED = 20241101`). The shared engine (`generate_data.py`, `clean_transform.py`, `eda_validate.py`, `scripts/bi/*`) is identical in both projects; everything specific to Aldermoor lives in `scripts/profiles/mixed*.py`. Full raw/processed CSVs and the Desktop project files are git-ignored. The repository keeps a 500-row [`data/sample/`](data/sample/) of every processed table and all the Python. Checks: `scripts/bi/validate_powerbi.py`, `scripts/bi/validate_tableau.py`, `scripts/bi/audit_tableau.py`.

## Repository structure

```
fleet-telematics-mixed/
├── docs/        # case study, runbook, design notes 01-11
├── powerbi/     # README, Model.dax (all measures), queries/*.pq (Power Query); Desktop project is local
├── reports/     # findings.json and exploratory figures
├── scripts/     # shared generator, cleaning, EDA, Power BI and Tableau builders, validators
│   └── profiles/  # mixed.py (fleet, rules, hooks), mixed_report.py (Power BI pages), mixed_tableau.py (Tableau sheets)
├── tableau/     # README, colour palettes, interactivity report; workbooks are local
└── data/sample/ # 500-row preview of every processed table
```

## Documentation

| Doc | Content |
|---|---|
| [Case study](docs/case-study.md) | The PAR-25 rule change, from noise diagnosis to rollout and what is left to fix |
| [01 Business problem & stakeholders](docs/01_business_problem_and_stakeholders.md) | Users, decisions, KPIs and targets |
| [02 Scenario & data generation](docs/02_scenario_and_data_generation.md) | Fleet, Geotab-shaped entities, rule logic v1/v2, injected data issues |
| [03 Daily triage runbook](docs/03_daily_triage_runbook.md) | How an analyst works the queue each morning |
| [04 Data dictionary](docs/04_data_dictionary.md) | Every processed table and column (generated) |
| [05 Data quality report](docs/05_data_quality_report.md) | 16 validation checks with counts (generated) |
| [06 Star schema](docs/06_star_schema_design.md) | Facts, dimensions, relationships, helper tables |
| [07 KPI catalogue](docs/07_kpi_catalogue.md) | All DAX measures and Tableau calcs (generated) |
| [08 Dashboard specs](docs/08_dashboard_specs.md) | Page-by-page design and interactions in both tools |
| [09 Insights & recommendations](docs/09_insights_and_recommendations.md) | Findings with owners and next steps |
| [11 Windows setup](docs/11_windows_setup.md) | Opening the projects on Windows |

*Synthetic data. Aldermoor Field Services, its depots' data, drivers and devices are fictional. Geotab and MyGeotab are trademarks of Geotab Inc.; the record shapes are used for realism only, and this project is not affiliated with Geotab. CO2e uses UK Government (DESNZ) 2024 greenhouse-gas conversion factors; BIK and Class 1A NIC use HMRC 2025/26 rates for illustration only, not tax advice.*
