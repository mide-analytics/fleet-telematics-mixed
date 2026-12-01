"""Static integrity audit of the generated Tableau workbook (catches what an XSD cannot):
 - every column-instance / shelf / encoding / sort / filter reference resolves to a declared column of its data source
 - calc formulas only reference existing columns, other calcs or parameters (no self/circular refs)
 - no calculated-field caption equals a raw column name in the same data source (Tableau resolves by caption -> circular calc)
 - no dimension on the tooltip shelf
 - every [Parameters] reference / Parameters dependency resolves to a declared parameter
 - every dashboard zone names an existing worksheet; every textscan file exists in the .twbx
 - label density: each discrete header row of a bar/heatmap gets >= ~16 px for its font, labels fit the header width,
   headers take <= 55% of the zone (estimated from zone size, CSV member count and top-N/member filters)
Usage: python3 scripts/bi/audit_tableau.py"""
import os
import re
import sys
import zipfile
from lxml import etree

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import config as CFG  # noqa: E402
STEM = CFG.P["file_stem"]


def audit(twb_bytes, names_in_zip=None):
    errs = []
    doc = etree.fromstring(twb_bytes)
    ds_cols, ds_capt = {}, {}
    for ds in doc.find("datasources"):
        n = ds.get("name")
        cols = {c.get("name"): c for c in ds.findall("column")}
        ds_cols[n] = cols
        raw = {k.strip("[]") for k, c in cols.items() if c.find("calculation") is None}
        for k, c in cols.items():
            if c.find("calculation") is not None and n != "Parameters":
                cap = c.get("caption")
                if cap in raw:
                    errs.append(f"{n}: calc caption '{cap}' equals a raw column name")
                f = c.find("calculation").get("formula")
                for r in re.findall(r"\[([^\]]+)\]", f):
                    if r in ("Parameters", "Parameter 1"):
                        continue
                    if f"[{r}]" not in cols:
                        errs.append(f"{n}: calc '{cap}' references unknown [{r}]")
                    if f"[{r}]" == k:
                        errs.append(f"{n}: calc '{cap}' references itself")
        for nc in ds.iter("connection"):
            if nc.get("class") == "textscan" and names_in_zip is not None:
                p = nc.get("directory") + "/" + nc.get("filename")
                if p not in names_in_zip:
                    errs.append(f"{n}: file {p} not in .twbx")
    # parameters: every [Parameters].[x] reference anywhere must resolve to a declared parameter
    pcols = {k for k in ds_cols.get("Parameters", {})}
    for ref in set(re.findall(r"\[Parameters\]\.(\[[^\]]+\])", twb_bytes.decode("utf-8", "replace"))):
        if ref not in pcols:
            errs.append(f"parameter reference [Parameters].{ref} has no declared parameter")
    for el in doc.iter():
        if el.get("datasource") == "Parameters" or (el.tag == "datasource" and el.get("name") == "Parameters" and el.getparent().tag != "datasources"):
            if not pcols:
                errs.append(f"<{el.tag}> refers to the Parameters data source but no parameter is declared")
    sheets = set()
    for ws in doc.find("worksheets"):
        name = ws.get("name")
        sheets.add(name)
        view = ws.find("table/view")
        deps = {}
        for dd in view.findall("datasource-dependencies"):
            dsn = dd.get("datasource")
            for ci in dd.findall("column-instance"):
                if ci.get("column") not in ds_cols.get(dsn, {}):
                    errs.append(f"{name}: instance {ci.get('name')} -> missing column {ci.get('column')}")
                deps[f"[{dsn}].{ci.get('name')}"] = ci
        txt = etree.tostring(ws, encoding="unicode")
        for ref in set(re.findall(r"\[federated\.[0-9a-f]+\]\.\[[a-z]+:[^\]]+:[a-z]+\]", txt)):
            if ref.replace("&gt;", "") not in deps:
                errs.append(f"{name}: reference {ref} has no column-instance")
        for tt in ws.iter("tooltip"):
            ci = deps.get(tt.get("column"))
            if ci is not None and ci.get("derivation") == "None" and ci.get("type") != "quantitative":
                errs.append(f"{name}: dimension on tooltip {tt.get('column')}")
    for z in doc.iter("zone"):
        if z.get("name") and z.get("name") not in sheets:
            errs.append(f"zone '{z.get('name')}' has no worksheet")
    errs += audit_interactivity(doc, ds_cols)
    return errs


def audit_interactivity(doc, ds_cols):
    """Quick-filter zones, filter groups, filter actions and drill paths must resolve to real fields/sheets."""
    errs = []
    ws_filters, groups = {}, {}
    for ws in doc.find("worksheets"):
        view = ws.find("table/view")
        insts = {f"[{dd.get('datasource')}].{ci.get('name')}" for dd in view.findall("datasource-dependencies")
                 for ci in dd.findall("column-instance")}
        for f in view.findall("filter"):
            col = f.get("column")
            ws_filters.setdefault(ws.get("name"), set()).add(col)
            if col not in insts:
                errs.append(f"{ws.get('name')}: filter {col} has no column-instance")
            if f.get("filter-group"):
                groups.setdefault(f.get("filter-group"), set()).add(col)
            for g in f.iter("groupfilter"):
                lvl = g.get("level")
                if lvl and not col.endswith("." + lvl):
                    errs.append(f"{ws.get('name')}: groupfilter level {lvl} does not match {col}")
    for g, cols in groups.items():
        if len(cols) != 1:
            errs.append(f"filter-group {g} mixes fields {cols}")
    dash_sheets = {}
    for db in doc.find("dashboards"):
        dn = db.get("name")
        deps = {f"[{dd.get('datasource')}].{ci.get('name')}" for dd in db.findall("datasource-dependencies")
                for ci in dd.findall("column-instance")}
        names = set()
        for z in db.iter("zone"):
            if z.get("name"):
                names.add(z.get("name"))
            if z.get("type-v2") == "filter":
                p = z.get("param")
                if p not in ws_filters.get(z.get("name"), set()):
                    errs.append(f"{dn}: filter zone {p} - worksheet '{z.get('name')}' has no such filter")
                if p not in deps:
                    errs.append(f"{dn}: filter zone {p} missing from dashboard datasource-dependencies")
        dash_sheets[dn] = names
    acts = doc.find("actions")
    for act in (acts if acts is not None else []):
        if act.tag != "action":
            continue
        src = act.find("source")
        dn, sw = src.get("dashboard"), src.get("worksheet")
        if dn not in dash_sheets:
            errs.append(f"action {act.get('caption')}: unknown dashboard {dn}")
            continue
        if sw and sw not in dash_sheets[dn]:
            errs.append(f"action {act.get('caption')}: source sheet '{sw}' not on {dn}")
        params = {p.get("name"): p.get("value") for p in act.find("command").findall("param")}
        tgt = params.get("target")
        if tgt != dn and tgt not in dash_sheets[dn]:
            errs.append(f"action {act.get('caption')}: bad target {tgt}")
        for x in filter(None, (params.get("exclude") or "").split(",")):
            if x not in dash_sheets[dn]:
                errs.append(f"action {act.get('caption')}: excluded sheet '{x}' not on {dn}")
        link = act.find("link")
        if link is not None:
            from urllib.parse import unquote
            m = re.match(r"tsl:([^?]+)\?(.+)~s0=<(.+)~na>$", link.get("expression"))
            if not m:
                errs.append(f"action {act.get('caption')}: unparsable link expression")
                continue
            for qual in (unquote(m.group(2)), m.group(3)):
                mm = re.match(r"\[([^\]]+)\]\.(\[[^\]]+\])$", qual)
                if not mm or mm.group(2) not in ds_cols.get(mm.group(1), {}):
                    errs.append(f"action {act.get('caption')}: field {qual} does not resolve")
            tds = re.match(r"\[([^\]]+)\]", unquote(m.group(2))).group(1)
            # every non-excluded target sheet must use the target data source
            excl = set(filter(None, (params.get("exclude") or "").split(",")))
            for ws in doc.find("worksheets"):
                if ws.get("name") in dash_sheets[dn] and ws.get("name") not in excl:
                    if [d for d in ws.findall("table/view/datasources/datasource") if d.get("name") != "Parameters"][0].get("name") != tds:
                        errs.append(f"action {act.get('caption')}: target sheet '{ws.get('name')}' is on another data source")
    for ds in doc.find("datasources"):
        for dp in ds.iter("drill-path"):
            for f in dp.findall("field"):
                if f.text not in ds_cols.get(ds.get("name"), {}):
                    errs.append(f"{ds.get('name')}: drill-path {dp.get('name')} field {f.text} not a column")
    return errs


# ---------------------------------------------------------------- label density (px per row) check
DASH_W, DASH_H = 1600, 900
TITLE_PX, AXIS_PX, PAD_PX = 28, 30, 14       # sheet title, continuous axis + its title, zone padding/border
MIN_ROW_PX = 16                               # Tableau needs ~16 px for a 9 pt header row (and for a bar value label)


def _font_pt(ws):
    """Header font size set on the worksheet (default 9 pt in Tableau)."""
    for f in ws.iter("format"):
        if f.get("attr") == "font-size" and f.getparent().get("element") == "header":
            return float(f.get("value"))
    return 9.0


def _row_px_needed(pt):
    return pt * 1.333 * 1.2 + 2          # line height + gap


def _char_px(pt):
    return pt * 1.333 * 0.55              # average Segoe UI glyph width


def audit_label_density(doc, data_dir):
    """Every bar/text chart with discrete row (or column) headers must give each header row >= ~16 px and each label
    must fit its header width, given the zone size on its dashboard, the member count in the packaged CSV and any top-N /
    member filter on the sheet. Returns (errors, report lines)."""
    import csv
    errs, rep = [], []
    files, cols_of = {}, {}
    for ds in doc.find("datasources"):
        for nc in ds.iter("connection"):
            if nc.get("class") == "textscan":
                files[ds.get("name")] = os.path.join(data_dir, nc.get("filename"))
        cols_of[ds.get("name")] = {c.get("name"): c for c in ds.findall("column")}
    cache = {}

    def table(dsn):
        if dsn not in cache:
            with open(files[dsn], encoding="utf-8") as fh:
                cache[dsn] = list(csv.DictReader(fh))
        return cache[dsn]

    zones = {}
    for db in doc.find("dashboards"):
        for z in db.iter("zone"):
            if z.get("name") and not z.get("type-v2"):
                zones.setdefault(z.get("name"), []).append((db.get("name"), int(z.get("w")) * DASH_W / 100000,
                                                             int(z.get("h")) * DASH_H / 100000))
    for ws in doc.find("worksheets"):
        name = ws.get("name")
        mark = ws.find("table/panes/pane/mark")
        if mark is None or mark.get("class") not in ("Bar", "Square", "Circle", "Text", "Automatic") or name not in zones:
            continue
        view = ws.find("table/view")
        dsn = [d.get("name") for d in view.findall("datasources/datasource") if d.get("name") != "Parameters"][0]
        insts = {ci.get("name"): ci for dd in view.findall("datasource-dependencies") for ci in dd.findall("column-instance")}
        widths = {f.get("field"): float(f.get("value")) for f in ws.iter("format") if f.get("attr") == "width" and f.get("field")}
        labels_on = any(f.get("attr") == "mark-labels-show" and f.get("value") == "true" for f in ws.iter("format"))
        topn = None
        members = {}
        for flt in view.findall("filter"):
            for g in flt.iter("groupfilter"):
                if g.get("function") == "end" and g.get("count"):
                    topn = int(g.get("count"))
                if g.get("function") == "member":
                    members.setdefault(flt.get("column"), set()).add(g.get("member"))
        pt = _font_pt(ws)
        for shelf in ("rows", "cols"):
            el = ws.find(f"table/{shelf}")
            txt = el.text if el is not None and el.text else ""
            disc = [r for r in re.findall(r"\[federated\.[0-9a-f]+\]\.\[([a-z]+:[^\]]+:(?:nk|ok))\]", txt)]
            other = ws.find(f"table/{'cols' if shelf == 'rows' else 'rows'}")
            has_axis = other is not None and other.text and ":qk]" in other.text
            if not disc or not has_axis:
                continue
            fields, longest, unknown = [], 0, False
            for iname in disc:
                ci = insts.get(f"[{iname}]")
                col = ci.get("column").strip("[]") if ci is not None else None
                if ci is None or ci.get("derivation") != "None" or col not in (table(dsn)[0] if table(dsn) else {}):
                    unknown = True
                    continue
                fields.append((iname, col))
            if unknown and not fields:
                continue
            rows = table(dsn)
            combos = {tuple(r[c] for _, c in fields) for r in rows}
            for iname, col in fields:
                full = f"[{dsn}].[{iname}]"
                if full in members:
                    combos = {k for k in combos if k[[c for _, c in fields].index(col)] in members[full]}
            n = len(combos)
            if topn and len(fields) == 1:
                n = min(n, topn)
            if not n:
                continue
            last = fields[-1][1]
            vals = [str(k[-1]) for k in combos]
            longest = max(len(v) for v in vals)
            for dn, zw, zh in zones[name]:
                if shelf == "rows":
                    avail = zh - TITLE_PX - AXIS_PX - PAD_PX
                    per = avail / n
                    need = max(_row_px_needed(pt), MIN_ROW_PX)
                    hdr_w = widths.get(f"[{dsn}].[{disc[-1]}]", 0)
                    fit_chars = int((hdr_w - 14) / _char_px(pt)) if hdr_w else 99
                    rep.append(f"{name} @ {dn}: {n} rows x {per:.1f}px (need {need:.1f}), longest label {longest} ch "
                               f"(fits {fit_chars}), header {hdr_w:.0f}px of {zw:.0f}px, labels={'on' if labels_on else 'off'}")
                    if per < need:
                        errs.append(f"{name} @ {dn}: {n} rows in {avail:.0f}px = {per:.1f}px/row < {need:.1f}px ({pt:g}pt) - rows crowd")
                    elif labels_on and per < need + 2:
                        errs.append(f"{name} @ {dn}: bar value labels on at {per:.1f}px/row - labels would overlap; drop them or cut rows")
                    if longest > fit_chars:
                        errs.append(f"{name} @ {dn}: longest '{last}' label is {longest} chars, header fits {fit_chars} - truncated")
                    if hdr_w and hdr_w > 0.55 * zw:
                        errs.append(f"{name} @ {dn}: header {hdr_w:.0f}px > 55% of {zw:.0f}px zone")
                else:
                    avail = zw - 60 - PAD_PX
                    per = avail / n
                    need = max(longest * _char_px(pt) + 6, MIN_ROW_PX) if longest <= 12 else MIN_ROW_PX * 1.0
                    rep.append(f"{name} @ {dn}: {n} cols x {per:.1f}px (need {need:.1f}), longest {longest} ch")
                    if per < need:
                        errs.append(f"{name} @ {dn}: {n} columns in {avail:.0f}px = {per:.1f}px/col < {need:.1f}px - columns crowd")
                    if longest > 12 and per < longest * _char_px(pt) * 0.55:
                        errs.append(f"{name} @ {dn}: column labels ({longest} ch) need wrapping room")
    return errs, rep


def main():
    bad = 0
    twb = open(os.path.join(ROOT, "tableau", STEM + ".twb"), "rb").read()
    with zipfile.ZipFile(os.path.join(ROOT, "tableau", STEM + ".twbx")) as z:
        inner, names = z.read(STEM + ".twb"), set(z.namelist())
    for label, data, nz in (("twb", twb, None), ("twbx", inner, names)):
        e = audit(data, nz)
        print(f"{label}: {len(e)} problems")
        for x in e[:60]:
            print("  ", x)
        bad += len(e)
    d_errs, d_rep = audit_label_density(etree.fromstring(twb), os.path.join(ROOT, "tableau", "data"))
    print(f"label density: {len(d_rep)} bar/dot-chart header sets checked, {len(d_errs)} problems")
    for x in d_errs:
        print("  ", x)
    with open(os.path.join(ROOT, "tableau", "label_density_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(d_rep) + "\n")
    bad += len(d_errs)
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
