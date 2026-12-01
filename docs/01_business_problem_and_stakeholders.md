# 01 Business problem & stakeholders

## Problem
Aldermoor Field Services runs Geotab telematics on 1,860 vehicles: company cars, pool cars, vans and HGVs. Each group has different legal rules and a different usage policy. Speed limits depend on vehicle class, drivers' hours apply to HGVs, and private use is allowed in company cars but not in pool cars or commercial vehicles. Rule set v1.0 ignored these differences, so three quarters of reviewed alerts were false positives. The business needs to:

1. Triage every alert quickly: establish the cause and location, and escalate genuine breaches to the right line manager within SLA.
2. Make the rules **policy-aware** with the Geotab team (vehicle class, usage policy, on-call rota, tachograph mode) without losing genuine detections.
3. Trust the data: completeness, device health, driver identification, an accurate asset register, privacy.
4. Report safety, compliance, EV transition, company-car tax and vehicle health to managers in a consistent way.

## Stakeholders and decisions

| Stakeholder | Decisions supported | Pages |
|---|---|---|
| Head of Fleet | Is the fleet safe, compliant and efficient? Is PAR-25 working? How fast is the EV transition? | Executive overview, Vehicle health & operations |
| Fleet data analyst (this role) | What do I review first today? Which alerts are genuine? Which rules, vehicle classes or places are noisy? | Triage control room, Rule tuning, Data quality |
| Depot / line managers | Which of my drivers need a conversation? Which vehicles are overdue an inspection? | Driver safety, Vehicle health |
| Transport manager (O-licence) | Are HGV drivers' hours infringements under control? Are PMIs, DVSA tests, tachograph calibration, LOLER and PSSR examinations in date? | Driver safety (drivers' hours), Vehicle health |
| Geotab administrator / telematics team | Which thresholds, exemptions or speed-map fixes are needed? Which devices need an installer or a firmware update? | Rule tuning, Data quality |
| HR, payroll & finance | Which pool cars are used privately (HMRC exemption risk)? What do company cars cost in BIK and Class 1A NIC? What does charging cost? | Vehicle health & operations, Executive overview |
| Data protection officer | Are drivers pseudonymised? Is company-car private mode respected? Are third-party feeds (on-call rota, tachograph) minimised? Is the DPIA in date? | Data quality & governance |

## KPI targets (`ref_kpi_targets`)

| KPI | Target |
|---|---|
| Utilisation (weekday) | ≥ 85% |
| False-positive rate (reviewed alerts) | ≤ 30% |
| Triage SLA met | ≥ 90% |
| Fleet safety score | ≥ 85 |
| GPS data completeness | ≥ 98.5% |
| Maintenance overdue items | 0 (red > 1%) |
| Idle share of engine-on time | ≤ 12% |
| Genuine breaches escalated within SLA | ≥ 95% |

On the Power BI executive page, the scorecard rates each KPI On track / Watch / Action for whatever period the slicers select.
