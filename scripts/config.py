"""Shared configuration + fleet-profile selection for the synthetic Geotab-style telematics pipeline.

One code base serves several portfolio projects. Everything company-specific (name, depots, vehicle mix, rules,
noise sources, rule-change dates, generator hooks) lives in scripts/profiles/<profile>.py:
    profiles/logistics.py  -> Project 6 Option B  "Veltara Logistics"   (vans + HGVs, parcel & pallet delivery)
    profiles/mixed.py      -> Project 6 Option C  "Aldermoor Field Services" (company & pool cars, vans, 4x4s, HGVs)
Select a profile with FLEET_PROFILE=logistics|mixed. When it is not set, the profile is inferred from the project
folder name (fleet-telematics-mixed -> mixed), so each repo runs its own story by default.
SYNTHETIC DATA - all companies are fictional.
"""
import importlib
import os
import sys

SEED = 20241101
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
_FOLDER_DEFAULT = "mixed" if os.path.basename(ROOT).endswith("-mixed") else "logistics"
PROFILE_NAME = os.environ.get("FLEET_PROFILE", _FOLDER_DEFAULT)

# --------------------------------------------------------------------------- shared reference data
# Conversion factors (DESNZ/DEFRA 2024 GHG conversion factors; HMRC/industry averages)
KG_CO2_PER_L_DIESEL = 2.51279          # diesel (average biofuel blend), kg CO2e per litre
KG_CO2_PER_KWH_GRID = 0.20705          # UK electricity generation, kg CO2e per kWh
L_PER_UK_GALLON = 4.54609
DIESEL_GBP_PER_L = 1.20                # bunkered fleet diesel, ex-VAT (illustrative)
KG_CO2_PER_L_PETROL = 2.0844           # petrol (average biofuel blend), kg CO2e per litre (DESNZ 2024)
PETROL_GBP_PER_L = 1.15                # fuel-card petrol, ex-VAT (illustrative)
ANALYST_MIN_PER_REVIEW = 2.5           # average handling time of one alert review (minutes)
# England & Wales bank holidays 2024-2026
BANK_HOLIDAYS = ["2024-03-29", "2024-04-01", "2024-05-06", "2024-05-27", "2024-08-26",
                 "2024-12-25", "2024-12-26", "2025-01-01", "2025-04-18", "2025-04-21", "2025-05-05", "2025-05-26", "2025-08-25",
                 "2025-12-25", "2025-12-26", "2026-01-01", "2026-04-03", "2026-04-06", "2026-05-04", "2026-05-25", "2026-08-31",
                 "2026-12-25", "2026-12-28"]

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
SCEN = importlib.import_module(f"profiles.{PROFILE_NAME}")
P = SCEN.PROFILE
RULES = SCEN.RULES                     # (id, name, category, severity, unit, v1 thr, v2 thr, t1 ratio, safety weight)
RULE_LOGIC = SCEN.RULE_LOGIC
SAFETY_RULES = [r[0] for r in RULES if r[8] > 0]

RAW = os.path.join(ROOT, "data", "raw")
PROC = os.path.join(ROOT, "data", "processed")
SAMPLE = os.path.join(ROOT, "data", "sample")
DOCS = os.path.join(ROOT, "docs")
REPORTS = os.path.join(ROOT, "reports")
