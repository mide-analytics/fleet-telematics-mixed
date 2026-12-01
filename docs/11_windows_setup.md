# 11 Windows setup

Project folder: `C:\Users\user\Documents\ChatGPT\8 Portfolio\fleet-telematics-mixed`

1. **Python (optional, only to rebuild):** install Python 3.11+, then in PowerShell:
   ```powershell
   cd "C:\Users\user\Documents\ChatGPT\8 Portfolio\fleet-telematics-mixed"
   python -m pip install -r requirements.txt
   powershell -ExecutionPolicy Bypass -File ".\scripts\run_all.ps1"
   ```
   The folder name ending in `-mixed` selects the mixed-fleet profile. You can also set `$env:FLEET_PROFILE = "mixed"`.
2. **Power BI Desktop** (current version; PBIP / PBIR and TMDL are on by default in recent builds): open `powerbi\AldermoorMixedFleet.pbip`. The model reads CSVs from the `DataFolder` parameter (default `...\fleet-telematics-mixed\data\processed\`). If you moved the folder, change it under *Transform data > Edit parameters*, then **Refresh**. If the PBIR report does not open in an older Desktop build, open `AldermoorMixedFleet_Legacy.pbip` instead.
3. **Tableau Desktop** (2024.2 or later): open `tableau\AldermoorMixedFleet.twbx`, a packaged workbook with its data. The unpackaged `.twb` points at `...\fleet-telematics-mixed\tableau\data`. For the custom palettes in your own workbooks, copy the blocks from `tableau\aldermoor_Preferences.tps` into `Documents\My Tableau Repository\Preferences.tps`.
4. The map in Tableau needs an internet connection for the background map tiles. The Power BI map is a scatter chart and works offline.
