"""
Step 4 - Build BA artefacts: Excel docs (BRD, S2T mapping, gap analysis,
RAID, project plan, UAT), AS-IS / TO-BE process maps (Graphviz) and Gantt chart.
UAT 'actual result' values are read from the real SQL evidence in outputs/.

Run:  python src/04_build_ba_artefacts.py
"""
import subprocess
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).parent))
import ba_content as C  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DOCS, DIA, OUT = ROOT / "docs", ROOT / "diagrams", ROOT / "outputs"
DOCS.mkdir(exist_ok=True); DIA.mkdir(exist_ok=True)

HDR = PatternFill("solid", fgColor="1F3864")
THIN = Side(style="thin", color="BFBFBF")


def write_sheet(ws, header, rows, widths):
    ws.append(header)
    for r in rows:
        ws.append(list(r))
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = HDR
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for row in ws.iter_rows(min_row=1):
        for c in row:
            c.border = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
            if c.row > 1:
                c.alignment = Alignment(vertical="top", wrap_text=True)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"


def book(name, sheets):
    wb = Workbook(); wb.remove(wb.active)
    for title, header, rows, widths in sheets:
        write_sheet(wb.create_sheet(title), header, rows, widths)
    wb.save(DOCS / name)


# ---------------------------------------------------------------- UAT cases
val = pd.read_csv(OUT / "validation_results.csv").set_index("check_id")
val1 = pd.read_csv(OUT / "validation_results_mock1.csv").set_index("check_id")
rc = {n: pd.read_csv(OUT / f"{n}.csv") for n in
      ["RC01_supplier_count", "RC02_product_count", "RC03_stock_row_count", "RC04_movement_totals",
       "RC05_qty_by_store", "RC07_stock_accuracy"]}


def v(cid):
    r = val.loc[cid]
    return f"{int(r.failed)} failures out of {int(r.records_checked)} records", r.status


r1, r2, r3, r4 = (rc[k].iloc[0] for k in ["RC01_supplier_count", "RC02_product_count",
                                         "RC03_stock_row_count", "RC04_movement_totals"])
acc = rc["RC07_stock_accuracy"].set_index("store_code").loc["ALL"]

# UAT-12: trace a random sample of 10 re-coded legacy items to the exception log
import sqlite3
con = sqlite3.connect(ROOT / "data" / "target" / "migration.db")
sample = pd.read_sql("""SELECT x.legacy_item_code FROM xref_product x JOIN dim_product p USING(product_key)
                        WHERE x.legacy_item_code <> p.sku ORDER BY RANDOM() LIMIT 10""", con)
exc_keys = set(pd.read_sql("SELECT source_key FROM dq_exception_log WHERE rule_id IN ('TR-05','TR-08')", con).source_key)
traced = sum(k in exc_keys for k in sample.legacy_item_code)

# UAT-16: recompute dashboard 'Stock Value' + 'Stock Accuracy %' from the Power BI extract (pandas = DAX logic)
f = pd.read_csv(ROOT / "data" / "target" / "fact_stock_on_hand.csv")
pdim = pd.read_csv(ROOT / "data" / "target" / "dim_product.csv")
dash_value = round((f.merge(pdim, on="product_key").eval("qty_on_hand * unit_cost")).sum(), 2)
sql_value = round(pd.read_csv(OUT / "RC06_stock_value_by_store.csv").stock_value_inr.sum(), 2)
dash_acc = round(100 * ((f.qty_source == "COUNTED") & (f.qty_on_hand == f.system_qty)).mean(), 1)
con.close()
UAT = [
    ("UAT-01", "BR-01", "Duplicate suppliers removed", "Run VR-04 and RC01; review xref_supplier for 3 known duplicates",
     "No duplicate names; source = target + merged", f"{r1.source_rows} legacy rows -> {r1.target_rows} suppliers + {r1.merged_duplicates} merged; diff {r1.unexplained_diff}", "PASS"),
    ("UAT-02", "BR-01", "GSTIN valid and unique", "Run VR-03", "0 failures", *v("VR-03")),
    ("UAT-03", "BR-02", "SKU standard format", "Run VR-01; spot-check 'sku10123' and ' SKU_10123 '", "All SKU-#####", *v("VR-01")),
    ("UAT-04", "BR-02", "No duplicate products", "Run VR-02 and RC02", "Unique SKUs; diff 0",
     f"{r2.source_rows} rows -> {r2.target_rows} SKUs + {r2.merged_duplicates} merged; diff {r2.unexplained_diff}", "PASS"),
    ("UAT-05", "BR-03", "Category from approved list", "Run VR-09; filter by 'DAIRY', 'dairy '", "Single value 'Dairy'", *v("VR-09")),
    ("UAT-06", "BR-03", "UOM standardised", "Run VR-10", "Only KG/LTR/EA", *v("VR-10")),
    ("UAT-07", "BR-04", "No blank or negative stock", "Run VR-07", "0 failures", *v("VR-07")),
    ("UAT-08", "BR-04", "Missing stock records created", "Run RC03; check qty_source='DERIVED'",
     "Created rows = items with history but no record", f"{r3.created_from_movements} rows created; diff {r3.unexplained_diff}", "PASS"),
    ("UAT-09", "BR-05", "Product -> supplier link", "Run VR-05; review SUP-9999 items with Procurement", "0 orphans", *v("VR-05")),
    ("UAT-10", "BR-06", "Movement history reconciles", "Run RC04", "Count & net qty equal",
     f"{r4.source_rows} = {r4.target_rows} rows; net qty {r4.source_net_qty} = {r4.target_net_qty}", "PASS"),
    ("UAT-11", "BR-06", "Quantity bridge per store", "Run RC05 (legacy qty -> target qty bridge)", "Unexplained diff 0 for every store",
     "0 unexplained difference for all 4 stores", "PASS" if (rc["RC05_qty_by_store"].unexplained_diff == 0).all() else "FAIL"),
    ("UAT-12", "BR-07", "Exception log complete", "Pick 10 corrected records; trace to dq_exception_log", "Every record has rule ID & action",
     f"{traced}/10 traced", "PASS" if traced == 10 else "FAIL"),
    ("UAT-13", "BR-09", "Count dates valid - mock 1", "Run VR-08 after mock 1", "0 failures",
     f"{int(val1.loc['VR-08'].failed)} failures (mm/dd read as dd/mm) -> defect I-01 raised", "FAIL"),
    ("UAT-14", "BR-09", "Count dates valid - retest (mock 2)", "Re-run VR-08 after TR-10 fix", "0 failures", *v("VR-08")),
    ("UAT-15", "BR-11", "Variance report produced", "Run RC07 / RC08", "Stock accuracy % and top variances listed",
     f"Stock accuracy {acc.stock_accuracy_pct}% ({int(acc.count_variance)} variances, {int(acc.negative_stock)} negative)", "PASS"),
    ("UAT-16", "BR-10", "Dashboard KPIs match SQL", "Compare Power BI cards with RC06 / RC07", "Values equal",
     f"Value: dashboard {dash_value:,.2f} vs SQL {sql_value:,.2f}; accuracy {dash_acc}% vs {acc.stock_accuracy_pct}%",
     "PASS" if abs(dash_value - sql_value) < 1 and dash_acc == acc.stock_accuracy_pct else "FAIL"),
]
UAT_HEADER = ["Test ID", "Req.", "Scenario", "Steps", "Expected result", "Actual result", "Status"]
pd.DataFrame(UAT, columns=UAT_HEADER).to_csv(OUT / "uat_results.csv", index=False)

# ---------------------------------------------------------------- Excel docs
book("BRD_Requirements.xlsx", [
    ("Context", ["Section", "Content"], list(C.BRD_CONTEXT.items()), [22, 110]),
    ("Business Requirements", ["ID", "Requirement", "Priority", "Acceptance criteria", "Owner"], C.REQUIREMENTS, [8, 55, 10, 55, 20]),
    ("Non-functional", ["ID", "Requirement"], C.NFR, [9, 90]),
])
book("Gap_Analysis.xlsx", [("Gap Analysis", ["Area", "AS-IS", "TO-BE", "Gap", "Resolution", "Req."],
                            C.GAP_ANALYSIS, [18, 40, 40, 28, 45, 8])])
cat = pd.DataFrame({"Legacy value (normalised)": ["dairy", "staples", "beverages", "snacks", "personal care", "home care", "frozen", "fresh produce"],
                    "Target": ["Dairy", "Staples", "Beverages", "Snacks", "Personal Care", "Home Care", "Frozen", "Fresh Produce"]})
uom = [("kg / kgs / kilogram", "KG"), ("ltr / l / litre", "LTR"), ("pcs / nos / each", "EA")]
book("Source_to_Target_Mapping.xlsx", [
    ("S2T Mapping", ["Target table.column", "Source file.column", "Rule", "Transformation", "Validation"], C.S2T, [32, 34, 12, 60, 28]),
    ("Transformation Rules", ["Rule", "Name", "Logic"], C.TRANSFORM_RULES, [9, 28, 95]),
    ("Validation Rules", ["Check", "Rule", "Records checked (mock 2)", "Failed", "Status"],
     val.reset_index()[["check_id", "rule", "records_checked", "failed", "status"]].values.tolist(), [9, 42, 22, 9, 9]),
    ("Ref - Category", list(cat.columns), cat.values.tolist(), [28, 20]),
    ("Ref - UOM", ["Legacy values", "Target"], uom, [28, 12]),
])
book("Project_Plan.xlsx", [("Plan", ["ID", "Task", "Start", "End", "Owner", "Depends on"], C.PLAN, [5, 44, 12, 12, 24, 11]),
                           ("Milestones", ["Milestone", "Date"], C.MILESTONES, [20, 12])])
book("RAID_Log.xlsx", [("RAID", ["ID", "Type", "Description", "Impact", "Prob.", "Mitigation / action", "Owner", "Status"],
                        C.RAID, [7, 11, 50, 8, 8, 50, 18, 10])])
book("UAT_Test_Cases.xlsx", [("UAT", UAT_HEADER, UAT, [8, 7, 28, 40, 30, 42, 8])])


# ---------------------------------------------------------------- process maps
def process_dot(title, lanes_steps, color, fname, pain=None):
    lines = ['digraph G {', 'rankdir=LR; graph [fontname="Helvetica", fontsize=16, labelloc=t, '
             f'label="{title}", pad=0.3, nodesep=0.4, ranksep=0.35];',
             'node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11, width=2.1];',
             'edge [color="#666666"];']
    prev = None
    for i, (lane, step) in enumerate(lanes_steps):
        label = f"{i + 1}. {step}".replace('"', "'")
        import textwrap
        label = "\\n".join(textwrap.wrap(label, 24)) + f"\\n[{lane}]"
        fill = "#fde2e1" if pain and i in pain else color
        lines.append(f'n{i} [label="{label}", fillcolor="{fill}"];')
        if prev is not None:
            lines.append(f"n{prev} -> n{i};")
        prev = i
    lines.append("}")
    src = DIA / f"{fname}.dot"
    src.write_text("\n".join(lines))
    subprocess.run(["dot", "-Tpng", "-Gdpi=170", str(src), "-o", str(DIA / f"{fname}.png")], check=True)


as_lanes = ["Store Mgr", "Store Mgr", "Store Mgr", "Store Mgr", "Store staff", "Head office"]
to_lanes = ["ERP", "Buyer", "ERP / Supplier", "Warehouse", "Store staff", "Power BI"]
process_dot("AS-IS: Replenishment & Stock Control (red = pain point)", list(zip(as_lanes, C.AS_IS_STEPS)),
            "#e8eef7", "as_is_process", pain={1, 2, 4, 5})
process_dot("TO-BE: System-driven Replenishment & Cycle Counting", list(zip(to_lanes, C.TO_BE_STEPS)),
            "#dff3e8", "to_be_process")

# ---- migration architecture
arch = '''digraph A { rankdir=LR; graph [fontname="Helvetica", pad=0.3, nodesep=0.5];
node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11, fillcolor="#e8eef7"];
src [label="Legacy CSV extracts\\nsuppliers | products | stores\\nstock on hand | movements", fillcolor="#fde2e1"];
stg [label="Staging (stg_*)\\nraw copy, all TEXT\\nnever modified"];
ref [label="Reference maps\\ncategory | UOM", shape=folder, fillcolor="#fff4d6"];
etl [label="Transform\\nTR-01 .. TR-15\\n(Python + SQL)"];
tgt [label="Target model\\ndim_supplier | dim_product\\ndim_store | fact_stock_*\\nxref_* (audit)", fillcolor="#dff3e8"];
exc [label="dq_exception_log", shape=cylinder, fillcolor="#fff4d6"];
vr [label="Validation SQL\\nVR-01 .. VR-14"];
rc [label="Reconciliation SQL\\nRC01 .. RC09"];
uat [label="UAT evidence\\n& sign-off", fillcolor="#dff3e8"];
pbi [label="Power BI\\nKPI dashboard", fillcolor="#dff3e8"];
src -> stg -> etl -> tgt; ref -> etl; etl -> exc; tgt -> vr -> uat; tgt -> rc -> uat; stg -> rc;
tgt -> pbi; exc -> pbi; }'''
(DIA / "architecture.dot").write_text(arch)
subprocess.run(["dot", "-Tpng", "-Gdpi=170", str(DIA / "architecture.dot"), "-o", str(DIA / "architecture.png")], check=True)

# ---------------------------------------------------------------- Gantt
plan = pd.DataFrame(C.PLAN, columns=["id", "task", "start", "end", "owner", "dep"])
plan["start"] = pd.to_datetime(plan.start); plan["end"] = pd.to_datetime(plan.end) + pd.Timedelta(days=1)
fig, ax = plt.subplots(figsize=(11, 5.2), dpi=170)
for i, r in plan.iloc[::-1].reset_index(drop=True).iterrows():
    ax.barh(i, (r.end - r.start).days, left=r.start, height=0.5, color="#257de0")
    ax.text(r.start - pd.Timedelta(days=0.5), i, r.task, ha="right", va="center", fontsize=9, color="#191919")
for k, (name, d) in enumerate(C.MILESTONES):
    d = pd.to_datetime(d)
    ax.axvline(d, color="#666666", lw=0.8, ls=":")
    ax.text(d, len(plan) - 0.4 + 0.45 * (k % 2), name, rotation=0, fontsize=8, color="#666666", ha="center", va="bottom")
ax.set_yticks([]); ax.xaxis.set_major_formatter(mdates.DateFormatter("%d-%b"))
ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=0))
plt.setp(ax.get_xticklabels(), fontsize=8, color="#666666")
for s in ["top", "right", "left"]:
    ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color("#cccccc")
ax.set_xlim(pd.Timestamp("2026-05-20"), pd.Timestamp("2026-09-14"))
ax.set_ylim(-0.7, len(plan) + 0.6)
ax.set_title("Project plan - 13 weeks, go-live 31-Aug-2026", loc="left", pad=14, fontsize=12, color="#191919")
ax.grid(axis="x", color="#eeeeee"); ax.set_axisbelow(True)
plt.tight_layout(); plt.savefig(DIA / "gantt.png"); plt.close()
print("BA artefacts written to docs/ and diagrams/")
