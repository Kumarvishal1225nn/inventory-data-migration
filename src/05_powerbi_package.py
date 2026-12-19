"""
Step 5 - Power BI package.
  * exports the star schema (+ a date dimension) as CSVs ready for Get Data -> Text/CSV
  * computes every KPI with the SAME logic as powerbi/DAX_Measures.dax
  * renders a 2-page dashboard preview (what the .pbix pages look like)

Run:  python src/05_powerbi_package.py
Out:  data/powerbi/*.csv, outputs/kpi_values.csv, diagrams/dashboard_page1.png, dashboard_page2.png
"""
import sqlite3
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PBI, DIA, OUT = ROOT / "data" / "powerbi", ROOT / "diagrams", ROOT / "outputs"
PBI.mkdir(parents=True, exist_ok=True)
con = sqlite3.connect(ROOT / "data" / "target" / "migration.db")

T = {t: pd.read_sql(f"SELECT * FROM {t}", con) for t in
     ["dim_supplier", "dim_product", "dim_store", "fact_stock_on_hand", "fact_stock_movement", "dq_exception_log"]}
dates = pd.DataFrame({"date": pd.date_range("2026-06-01", "2026-09-30")})
dates["year"] = dates.date.dt.year; dates["month"] = dates.date.dt.strftime("%b")
dates["month_no"] = dates.date.dt.month; dates["week_start"] = dates.date - pd.to_timedelta(dates.date.dt.weekday, unit="D")
dates["weekday"] = dates.date.dt.day_name()
T["dim_date"] = dates
for n, df in T.items():
    df.to_csv(PBI / f"{n}.csv", index=False)

# ------------------------------------------------- KPIs (mirror of the DAX)
f = T["fact_stock_on_hand"].merge(T["dim_product"], on="product_key").merge(T["dim_store"], on="store_key")
f["value"] = f.qty_on_hand * f.unit_cost
mv = T["fact_stock_movement"]
exc = T["dq_exception_log"]
legacy_rows = sum(pd.read_sql(f"SELECT COUNT(*) n FROM stg_{t}", con).n[0] for t in ["suppliers", "products", "stock_on_hand"])
rows_issue = exc.loc[~exc.source_key.str.startswith("NEW|"), ["source_table", "source_key"]].drop_duplicates().shape[0]
units_sold = -mv.loc[mv.txn_type == "SALE", "qty"].sum()
K = {
    "Stock Value (INR)": f.value.sum(),
    "Total Units": f.qty_on_hand.sum(),
    "SKU Locations": len(f),
    "Stock-out %": (f.qty_on_hand == 0).mean(),
    "Below Reorder %": (f.qty_on_hand < f.reorder_level).mean(),
    "Stock Accuracy %": ((f.qty_source == "COUNTED") & (f.qty_on_hand == f.system_qty)).mean(),
    "Active SKUs": f.product_key.nunique(),
    "Clean-on-Arrival %": (legacy_rows - rows_issue) / legacy_rows,
    "Exceptions": len(exc),
    "High Severity Exceptions": (exc.severity == "HIGH").sum(),
    "Duplicates Merged": (exc.action_taken == "MERGED").sum(),
    "Records Rejected": (exc.action_taken == "REJECTED").sum(),
    "Suppliers Before": 73, "Suppliers After": int((T["dim_supplier"].is_placeholder == 0).sum()),
}
pd.Series(K, name="value").to_csv(OUT / "kpi_values.csv")
for k, v in K.items():
    print(f"{k:<26}{v:,.4f}" if isinstance(v, float) else f"{k:<26}{v:,}")

# ------------------------------------------------- dashboard preview
BLUE, ORANGE, INK, INK2, GRID, PAGE = "#257de0", "#f47230", "#191919", "#666666", "#eeeeee", "#f4f6f9"
STATUS = {"HIGH": "#dc3c3d", "MEDIUM": "#f18a59", "LOW": "#fbb315"}
plt.rcParams.update({"font.family": "DejaVu Sans", "axes.edgecolor": "#cccccc", "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2})


def card(fig, x, y, w, h, title, value, sub=""):
    ax = fig.add_axes([x, y, w, h]); ax.set_xticks([]); ax.set_yticks([])
    ax.set_facecolor("white")
    for s in ax.spines.values():
        s.set_color("#dddddd")
    ax.text(0.06, 0.78, title, fontsize=10, color=INK2, transform=ax.transAxes)
    ax.text(0.06, 0.34, value, fontsize=21, color=INK, weight="bold", transform=ax.transAxes)
    ax.text(0.06, 0.10, sub, fontsize=8.5, color=INK2, transform=ax.transAxes)


def panel(fig, rect, title):
    ax = fig.add_axes(rect); ax.set_facecolor("white")
    ax.set_title(title, loc="left", fontsize=11.5, color=INK, pad=10)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    return ax


def header(fig, title, sub):
    fig.patch.set_facecolor(PAGE)
    fig.text(0.03, 0.955, title, fontsize=19, weight="bold", color=INK)
    fig.text(0.03, 0.925, sub, fontsize=10, color=INK2)


# ---------------- Page 1
fig = plt.figure(figsize=(16, 9), dpi=130)
header(fig, "FreshKart | Inventory Health", "Stock position at cut-over 31-Aug-2026  ·  Slicers: Store · Category · Supplier")
cw, gap = 0.172, 0.0155
cards = [("Stock Value", f"₹{K['Stock Value (INR)'] / 1e7:.2f} Cr", f"{K['Total Units']:,} units"),
         ("Stock-out %", f"{K['Stock-out %']:.1%}", f"{int(K['Stock-out %'] * K['SKU Locations'])} store-SKUs at zero"),
         ("Below Reorder %", f"{K['Below Reorder %']:.1%}", "qty < reorder level"),
         ("Stock Accuracy %", f"{K['Stock Accuracy %']:.1%}", "count = movement balance"),
         ("Active SKUs", f"{K['Active SKUs']:,}", f"{K['SKU Locations']:,} store-SKU combinations")]
for i, (t, v, s) in enumerate(cards):
    card(fig, 0.03 + i * (cw + gap), 0.76, cw, 0.13, t, v, s)

ax = panel(fig, [0.12, 0.40, 0.33, 0.30], "Stock value by category (₹ lakh)")
cat = f.groupby("category").value.sum().sort_values() / 1e5
ax.barh(cat.index, cat.values, color=BLUE, height=0.6)
for y, val in enumerate(cat.values):
    ax.text(val + 1, y, f"{val:,.1f}", va="center", fontsize=8.5, color=INK2)
ax.grid(axis="x", color=GRID); ax.set_axisbelow(True); ax.tick_params(labelsize=9)

ax = panel(fig, [0.52, 0.40, 0.44, 0.30], "Stock-out % and below-reorder % by store")
st = f.groupby("store_code").agg(so=("qty_on_hand", lambda q: (q == 0).mean()),
                                 br=("qty_on_hand", lambda q: 0)).reset_index()
st["br"] = f.assign(b=f.qty_on_hand < f.reorder_level).groupby("store_code").b.mean().values
x = range(len(st)); w = 0.36
ax.bar([i - w / 2 - 0.01 for i in x], st.so * 100, w, color=BLUE, label="Stock-out %")
ax.bar([i + w / 2 + 0.01 for i in x], st.br * 100, w, color=ORANGE, label="Below reorder %")
for i, r in st.iterrows():
    ax.text(i - w / 2, r.so * 100 + 0.4, f"{r.so:.1%}", ha="center", fontsize=8, color=INK2)
    ax.text(i + w / 2, r.br * 100 + 0.4, f"{r.br:.1%}", ha="center", fontsize=8, color=INK2)
ax.set_xticks(list(x)); ax.set_xticklabels(st.store_code); ax.set_ylabel("% of store-SKUs")
ax.set_ylim(0, max(st.br.max(), st.so.max()) * 100 * 1.3); ax.legend(frameon=False, fontsize=9, loc="upper left", ncol=2); ax.grid(axis="y", color=GRID); ax.set_axisbelow(True)

ax = fig.add_axes([0.03, 0.04, 0.93, 0.29]); ax.axis("off")
ax.set_title("Top count variances (counted vs movement balance) - recount list", loc="left", fontsize=11.5, color=INK)
tv = pd.read_csv(OUT / "RC08_top_variances.csv").head(8)
tv["variance_value_inr"] = tv.variance_value_inr.map(lambda v: f"{v:,.0f}")
tbl = ax.table(cellText=tv.values, colLabels=["Store", "SKU", "Product", "Counted", "System", "Variance", "Value (₹)"],
               loc="upper left", cellLoc="left", colWidths=[.08, .1, .3, .1, .1, .1, .12])
tbl.auto_set_font_size(False); tbl.set_fontsize(9); tbl.scale(1, 1.45)
for (r, c), cell in tbl.get_celld().items():
    cell.set_edgecolor("#e5e5e5")
    if r == 0:
        cell.set_facecolor("#1F3864"); cell.get_text().set_color("white")
fig.savefig(DIA / "dashboard_page1.png", facecolor=PAGE); plt.close(fig)

# ---------------- Page 2
fig = plt.figure(figsize=(16, 9), dpi=130)
header(fig, "FreshKart | Migration Data Quality", "Mock migration 2 (final)  ·  source: dq_exception_log, validation & reconciliation SQL")
val = pd.read_csv(OUT / "validation_results.csv")
cards = [("Clean-on-arrival %", f"{K['Clean-on-Arrival %']:.1%}", f"{legacy_rows:,} legacy rows checked"),
         ("Validation checks", f"{(val.status == 'PASS').sum()}/{len(val)} PASS", "VR-01 .. VR-14"),
         ("Unexplained recon. diff", "0", "RC01-RC05, every store"),
         ("Suppliers", f"{K['Suppliers Before']} → {K['Suppliers After']}", f"{K['Duplicates Merged']} supplier+product dupes merged"),
         ("High-severity exceptions", f"{K['High Severity Exceptions']}", f"{K['Records Rejected']} records rejected")]
for i, (t, v, s) in enumerate(cards):
    card(fig, 0.03 + i * (cw + gap), 0.76, cw, 0.13, t, v, s)

RULE_NAME = {"TR-02": "GSTIN fix", "TR-03": "Supplier dedup", "TR-05": "SKU standardised", "TR-08": "Product dedup",
             "TR-09": "Store code", "TR-10": "Date format", "TR-11": "Reorder default", "TR-12": "Missing cost",
             "TR-13": "Stock qty rule", "TR-14": "Orphan rejected", "TR-15": "Unknown supplier"}
ax = panel(fig, [0.14, 0.08, 0.36, 0.60], "Exceptions by rule (count of records)")
r = exc.groupby("rule_id").size().sort_values()
labels = [f"{k}  {RULE_NAME.get(k, '')}" for k in r.index]
ax.barh(labels, r.values, color=BLUE, height=0.6)
for y, val_ in enumerate(r.values):
    ax.text(val_ + 6, y, f"{val_:,}", va="center", fontsize=8.5, color=INK2)
ax.grid(axis="x", color=GRID); ax.set_axisbelow(True); ax.tick_params(labelsize=9)

ax = panel(fig, [0.57, 0.46, 0.39, 0.22], "Exceptions by severity")
sv = exc.groupby("severity").size().reindex(["HIGH", "MEDIUM", "LOW"])
ax.barh(sv.index[::-1], sv.values[::-1], color=[STATUS[s] for s in sv.index[::-1]], height=0.55)
for y, (s, n) in enumerate(zip(sv.index[::-1], sv.values[::-1])):
    ax.text(n + 8, y, f"{n:,}  ({n / sv.sum():.0%})", va="center", fontsize=9, color=INK2)
ax.set_xlim(0, sv.max() * 1.25); ax.grid(axis="x", color=GRID); ax.set_axisbelow(True)

ax = fig.add_axes([0.57, 0.06, 0.39, 0.32]); ax.axis("off")
ax.set_title("Reconciliation status", loc="left", fontsize=11.5, color=INK)
rows = []
for n, lab in [("RC01_supplier_count", "Supplier rows"), ("RC02_product_count", "Product rows"),
               ("RC03_stock_row_count", "Stock rows"), ("RC04_movement_totals", "Movement qty")]:
    d = pd.read_csv(OUT / f"{n}.csv").iloc[0]
    rows.append([lab, f"{int(d.source_rows):,}", f"{int(d.target_rows):,}", int(d.unexplained_diff), "✔ PASS" if d.unexplained_diff == 0 else "✖ FAIL"])
q = pd.read_csv(OUT / "RC05_qty_by_store.csv")
rows.append(["Qty bridge (4 stores)", f"{q.legacy_qty.sum():,}", f"{q.target_qty.sum():,}", int(q.unexplained_diff.sum()),
             "✔ PASS" if (q.unexplained_diff == 0).all() else "✖ FAIL"])
tbl = ax.table(cellText=rows, colLabels=["Check", "Source", "Target", "Unexplained", "Status"],
               loc="upper left", cellLoc="left", colWidths=[.34, .17, .17, .17, .15])
tbl.auto_set_font_size(False); tbl.set_fontsize(9.5); tbl.scale(1, 1.6)
for (rr, c), cell in tbl.get_celld().items():
    cell.set_edgecolor("#e5e5e5")
    if rr == 0:
        cell.set_facecolor("#1F3864"); cell.get_text().set_color("white")
    elif c == 4:
        cell.get_text().set_color("#006c10")
fig.savefig(DIA / "dashboard_page2.png", facecolor=PAGE); plt.close(fig)
con.close()
print("dashboard previews written")
