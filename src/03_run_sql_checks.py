"""
Step 3 - Execute SQL validation (VR) and reconciliation (RC) scripts against
the migrated database and save evidence for UAT sign-off.

Run:  python src/03_run_sql_checks.py
Out:  outputs/validation_results.csv, outputs/RC*.csv
"""
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
OUT.mkdir(exist_ok=True)
con = sqlite3.connect(ROOT / "data" / "target" / "migration.db")

# ---- validation
vr = pd.read_sql((ROOT / "sql" / "02_validation_checks.sql").read_text(), con)
vr["status"] = vr["failed"].apply(lambda f: "PASS" if f == 0 else "FAIL")
vr.to_csv(OUT / "validation_results.csv", index=False)
print("=== VALIDATION ===")
print(vr.to_string(index=False))

# ---- reconciliation
print("\n=== RECONCILIATION ===")
blocks = (ROOT / "sql" / "03_reconciliation.sql").read_text().split("-- @@ ")[1:]
for b in blocks:
    name, sql = b.split("\n", 1)
    df = pd.read_sql(sql, con)
    df.to_csv(OUT / f"{name.strip()}.csv", index=False)
    print(f"\n--- {name.strip()}")
    print(df.to_string(index=False))
con.close()
