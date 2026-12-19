"""
Step 2 - Extract -> Stage -> Transform -> Load (ETL) into the target model.

  legacy CSVs --> stg_* tables (raw, all TEXT) --> cleansing rules TR-01..TR-15
             --> dim_* / fact_* / xref_* tables + dq_exception_log

Every transformation rule ID used here is documented in the
Source-to-Target Mapping (docs/Source_to_Target_Mapping.xlsx).

Run:  python src/02_run_migration.py
Out:  data/target/migration.db  (SQLite)  + data/target/*.csv
"""
import re
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LEG = ROOT / "data" / "legacy"
TGT = ROOT / "data" / "target"
TGT.mkdir(parents=True, exist_ok=True)
DB = TGT / "migration.db"
CUTOVER = "2026-08-31"
# MOCK_RUN=1 reproduces the first mock migration, before the TR-10 date fix
import os
NAIVE_DATES = os.environ.get("MOCK_RUN") == "1"

if DB.exists():
    DB.unlink()
con = sqlite3.connect(DB)
con.execute("PRAGMA foreign_keys = ON")
exceptions = []


def log(table, key, rule, issue, action, sev):
    exceptions.append((table, str(key), rule, issue, action, sev))


# ============================================================ 1. EXTRACT/STAGE
raw = {n: pd.read_csv(LEG / f"legacy_{n}.csv", dtype=str, keep_default_na=False)
       for n in ["suppliers", "products", "stores", "stock_on_hand", "stock_movements"]}
for n, df in raw.items():
    df.to_sql(f"stg_{n}", con, index=False)          # untouched copy for reconciliation
con.executescript((ROOT / "sql" / "01_target_schema.sql").read_text())

# Reference / mapping tables (owned by the business, signed off in the BRD)
ref_category = pd.DataFrame({
    "legacy_value_norm": ["dairy", "staples", "beverages", "snacks", "personal care",
                          "home care", "frozen", "fresh produce"],
    "target_category": ["Dairy", "Staples", "Beverages", "Snacks", "Personal Care",
                        "Home Care", "Frozen", "Fresh Produce"]})
ref_uom = pd.DataFrame({
    "legacy_value_norm": ["kg", "kgs", "kilogram", "ltr", "l", "litre", "pcs", "nos", "each"],
    "target_uom":        ["KG", "KG", "KG", "LTR", "LTR", "LTR", "EA", "EA", "EA"]})
ref_category.to_sql("ref_category_map", con, index=False)
ref_uom.to_sql("ref_uom_map", con, index=False)
DEFAULT_REORDER = {"Fresh Produce": 30, "Dairy": 25, "Frozen": 15}   # TR-11, else 20

# ============================================================ 2. SUPPLIERS
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9]Z[0-9A-Z]$")
SUFFIX_RE = re.compile(r"\b(m/s|pvt|private|ltd|limited|llp|enterprises|and co|& co|co)\b\.?")


def norm_name(s):                                     # TR-01 (match key)
    s = s.lower().strip()
    s = SUFFIX_RE.sub(" ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def clean_name(s):                                    # TR-01 (display value)
    s = re.sub(r"^\s*m/s\s+", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip()
    return s.title().replace("Pvt. Ltd.", "Pvt Ltd").replace("Llp", "LLP")


sup = raw["suppliers"].copy()
sup["gstin_u"] = sup["GSTIN"].str.strip().str.upper()                     # TR-02
sup["gstin_ok"] = sup["gstin_u"].apply(lambda g: bool(GSTIN_RE.match(g)))
sup["name_key"] = sup["SUPPLIER_NAME"].apply(norm_name)
sup["phone_c"] = sup["PHONE"].str.replace(r"\D", "", regex=True).str[-10:]   # TR-01b
sup["city_c"] = sup["CITY"].str.strip().str.title()
for _, r in sup[(sup.GSTIN != "") & (sup.GSTIN != sup.gstin_u)].iterrows():
    log("suppliers", r.SUPP_ID, "TR-02", "GSTIN in lower case", "CORRECTED", "LOW")
for _, r in sup[sup.GSTIN == ""].iterrows():
    log("suppliers", r.SUPP_ID, "TR-02", "GSTIN missing", "FLAGGED", "MEDIUM")

# TR-03 duplicate detection = union-find on (valid GSTIN) OR (normalised name)
parent = {i: i for i in sup.index}


def find(i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


for col in ["gstin_u", "name_key"]:
    for _, grp in sup[(sup[col] != "") & (sup.gstin_ok | (col == "name_key"))].groupby(col):
        idx = list(grp.index)
        for j in idx[1:]:
            parent[find(j)] = find(idx[0])
sup["cluster"] = [find(i) for i in sup.index]

# survivorship: valid GSTIN first, then most complete, then oldest (lowest) legacy id
sup["completeness"] = (sup[["GSTIN", "PHONE", "EMAIL", "CITY"]] != "").sum(axis=1)
sup["id_num"] = sup.SUPP_ID.str[1:].astype(int)
sup = sup.sort_values(["cluster", "gstin_ok", "completeness", "id_num"], ascending=[True, False, False, True])

dim_sup, xref_sup = [], []
for k, (cid, grp) in enumerate(sup.groupby("cluster", sort=False), start=1):
    s = grp.iloc[0]
    # fill gaps on the survivor from the duplicates (e.g. email only on a duplicate)
    email = next((e for e in grp.EMAIL if e), "")
    gstin = next((g for g, ok in zip(grp.gstin_u, grp.gstin_ok) if ok), None)
    dim_sup.append((k, f"SUP-{k:04d}", clean_name(s.SUPPLIER_NAME), gstin, s.phone_c,
                    email, s.city_c, len(grp), 0))
    for _, r in grp.iterrows():
        surv = r.SUPP_ID == s.SUPP_ID
        rule = "SURVIVOR" if surv else ("GSTIN" if r.gstin_ok and r.gstin_u == s.gstin_u else "NAME")
        xref_sup.append((r.SUPP_ID, k, rule, int(surv)))
        if not surv:
            log("suppliers", r.SUPP_ID, "TR-03", f"Duplicate of {s.SUPP_ID} (match on {rule})", "MERGED", "MEDIUM")
placeholder_key = len(dim_sup) + 1                                         # TR-15
dim_sup.append((placeholder_key, "SUP-9999", "Unknown Supplier - Pending Review", None, None, None, None, 0, 1))
con.executemany("INSERT INTO dim_supplier VALUES (?,?,?,?,?,?,?,?,?)", dim_sup)
con.executemany("INSERT INTO xref_supplier VALUES (?,?,?,?)", xref_sup)
sup_map = {x[0]: x[1] for x in xref_sup}

# ============================================================ 3. STORES
st = raw["stores"]
con.executemany("INSERT INTO dim_store VALUES (?,?,?,?,?)",
                [(i, r.STORE_CODE.upper(), r.STORE_NAME, r.CITY, r.TYPE) for i, r in enumerate(st.itertuples(), 1)])
store_map = {r.STORE_CODE.upper(): i for i, r in enumerate(st.itertuples(), 1)}


# ============================================================ 4. PRODUCTS
def std_sku(code):                                                          # TR-05
    digits = re.sub(r"\D", "", code)
    return f"SKU-{int(digits):05d}" if digits else None


cat_map = dict(zip(ref_category.legacy_value_norm, ref_category.target_category))
uom_map = dict(zip(ref_uom.legacy_value_norm, ref_uom.target_uom))
pr = raw["products"].copy()
pr["sku"] = pr.ITEM_CODE.apply(std_sku)
pr["cat"] = pr.CATEGORY.str.strip().str.lower().str.replace("-", " ").map(cat_map)        # TR-06
pr["uom"] = pr.UOM.str.strip().str.lower().map(uom_map)                                    # TR-07
pr["name"] = pr.ITEM_DESC.str.strip().apply(lambda s: s.title() if s.isupper() else s)
for _, r in pr[pr.ITEM_CODE != pr.sku].iterrows():
    log("products", r.ITEM_CODE, "TR-05", f"Non-standard code -> {r.sku}", "CORRECTED", "LOW")
pr["completeness"] = (pr[["UNIT_COST", "REORDER_LVL", "SUPP_ID"]] != "").sum(axis=1)
pr = pr.sort_values(["sku", "completeness"], ascending=[True, False])
dupes = pr[pr.duplicated("sku", keep="first")]
for _, r in dupes.iterrows():                                                              # TR-08
    log("products", r.ITEM_CODE, "TR-08", f"Duplicate product row for {r.sku}", "MERGED", "MEDIUM")
pr_u = pr.drop_duplicates("sku", keep="first").reset_index(drop=True)

dim_prod, xref_prod = [], []
for k, r in enumerate(pr_u.itertuples(), start=1):
    skey = sup_map.get(r.SUPP_ID)
    if skey is None:                                                                       # TR-15
        skey = placeholder_key
        log("products", r.ITEM_CODE, "TR-15", f"Supplier {r.SUPP_ID} not in supplier master", "DEFAULTED", "HIGH")
    cost = float(r.UNIT_COST) if r.UNIT_COST else None
    if cost is None:                                                                       # TR-12
        log("products", r.ITEM_CODE, "TR-12", "Unit cost missing", "FLAGGED", "HIGH")
    if r.REORDER_LVL:
        rl, rls = int(float(r.REORDER_LVL)), "OK"
    else:                                                                                  # TR-11
        rl, rls = DEFAULT_REORDER.get(r.cat, 20), "DEFAULTED"
        log("products", r.ITEM_CODE, "TR-11", f"Reorder level missing -> default {rl}", "DEFAULTED", "LOW")
    dim_prod.append((k, r.sku, r.name, r.cat, r.uom, cost, "OK" if cost else "MISSING", rl, rls, skey))
con.executemany("INSERT INTO dim_product VALUES (?,?,?,?,?,?,?,?,?,?)", dim_prod)
prod_map = {p[1]: p[0] for p in dim_prod}
for code, sku in pr[["ITEM_CODE", "sku"]].drop_duplicates("ITEM_CODE").itertuples(index=False):
    xref_prod.append((code, prod_map[sku]))
con.executemany("INSERT INTO xref_product VALUES (?,?)", xref_prod)

# ============================================================ 5. MOVEMENTS
mv = raw["stock_movements"].copy()
mv["sku"] = mv.ITEM_CODE.apply(std_sku)
mv["pk"] = mv.sku.map(prod_map)
mv["sk"] = mv.STORE_CODE.str.upper().map(store_map)
bad_mv = mv[mv.pk.isna() | mv.sk.isna()]
for _, r in bad_mv.iterrows():
    log("stock_movements", r.TXN_ID, "TR-14", "Unknown SKU or store", "REJECTED", "HIGH")
mv_ok = mv.drop(bad_mv.index)
con.executemany("INSERT INTO fact_stock_movement VALUES (?,?,?,?,?,?)",
                [(int(r.TXN_ID), r.TXN_DATE, int(r.sk), int(r.pk), r.TXN_TYPE, int(r.QTY)) for r in mv_ok.itertuples()])
system_bal = mv_ok.assign(QTY=mv_ok.QTY.astype(int)).groupby(["sk", "pk"]).QTY.sum().to_dict()


# ============================================================ 6. STOCK ON HAND
WINDOW_START = "2026-06-01"          # earliest plausible count date (start of history)


def parse_date(s):                                                                         # TR-10 (v2)
    """Mock run 1 defect fix: '08/11/2026' was read as 8-Nov (dd/mm) although the
    store had typed 11-Aug (mm/dd). We now try every format and keep only
    readings inside the valid count window [history start, cut-over].
    If two readings are both valid we prefer dd/mm (Indian standard)."""
    cands = []
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%b-%y"):
        try:
            iso = datetime.strptime(s.strip(), f).date().isoformat()
            if WINDOW_START <= iso <= CUTOVER and iso not in cands:
                cands.append(iso)
        except ValueError:
            pass
    if NAIVE_DATES:                    # reproduce mock-run-1 behaviour (first format that parses wins)
        for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%b-%y", "%m/%d/%Y"):
            try:
                return datetime.strptime(s.strip(), f).date().isoformat()
            except ValueError:
                pass
        return None
    return cands[0] if cands else None


soh = raw["stock_on_hand"].copy()
soh["store_u"] = soh.STORE_CODE.str.strip().str.upper()                                    # TR-09
soh["sku"] = soh.ITEM_CODE.apply(std_sku)
soh["pk"] = soh.sku.map(prod_map)
soh["sk"] = soh.store_u.map(store_map)
for _, r in soh[soh.STORE_CODE != soh.store_u].iterrows():
    log("stock_on_hand", f"{r.store_u}|{r.ITEM_CODE}", "TR-09", "Store code in lower case", "CORRECTED", "LOW")
orphan = soh[soh.pk.isna()]
for _, r in orphan.iterrows():                                                             # TR-14
    log("stock_on_hand", f"{r.store_u}|{r.ITEM_CODE}", "TR-14", "SKU not in product master", "REJECTED", "HIGH")
soh = soh.drop(orphan.index)

fact = {}
for r in soh.itertuples():
    key = (int(r.sk), int(r.pk))
    sysq = system_bal.get(key)
    iso = parse_date(r.LAST_COUNT_DATE)
    if iso and iso != r.LAST_COUNT_DATE.strip():
        log("stock_on_hand", f"{r.store_u}|{r.ITEM_CODE}", "TR-10", f"Date '{r.LAST_COUNT_DATE}' -> {iso}", "CORRECTED", "LOW")
    legacy_q = int(float(r.QTY_ON_HAND)) if r.QTY_ON_HAND else None
    if legacy_q is None:                                                                   # TR-13a
        q, src = max(sysq or 0, 0), "DERIVED"
        log("stock_on_hand", f"{r.store_u}|{r.ITEM_CODE}", "TR-13", f"Blank qty -> movement balance {q}", "DEFAULTED", "MEDIUM")
    elif legacy_q < 0:                                                                     # TR-13b
        q, src = 0, "ZEROED"
        log("stock_on_hand", f"{r.store_u}|{r.ITEM_CODE}", "TR-13", f"Negative qty {legacy_q} -> 0, recount", "CORRECTED", "HIGH")
    else:
        q, src = legacy_q, "COUNTED"
    fact[key] = (key[0], key[1], q, legacy_q, sysq, src, iso, r.BIN_LOC or None)

# TR-13c: items with movement history but NO stock record -> derive from movements
for key, sysq in system_bal.items():
    if key not in fact:
        q = max(sysq, 0)
        fact[key] = (key[0], key[1], q, None, sysq, "DERIVED" if sysq >= 0 else "ZEROED", None, None)
        log("stock_on_hand", f"NEW|store {key[0]}|product {key[1]}", "TR-13",
            f"Missing stock record -> derived {q} from movements", "DEFAULTED", "HIGH")
con.executemany("INSERT INTO fact_stock_on_hand VALUES (?,?,?,?,?,?,?,?)", list(fact.values()))

con.executemany("INSERT INTO dq_exception_log (source_table, source_key, rule_id, issue, action_taken, severity) "
                "VALUES (?,?,?,?,?,?)", exceptions)
con.commit()

for t in ["dim_supplier", "xref_supplier", "dim_store", "dim_product", "xref_product",
          "fact_stock_on_hand", "fact_stock_movement", "dq_exception_log"]:
    df = pd.read_sql(f"SELECT * FROM {t}", con)
    df.to_csv(TGT / f"{t}.csv", index=False)
    print(f"{t:<22}{len(df):>7} rows")
con.close()
