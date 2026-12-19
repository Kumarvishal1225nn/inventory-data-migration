# Inventory Data Migration & Process Improvement - IT Business Analysis Project

A complete, end-to-end simulation of a retail inventory migration for a fictional grocery chain, **FreshKart Retail**
(3 stores + 1 warehouse). All data is synthetic, and the data defects were added on purpose.

**Stack:** Python (pandas) · SQL (SQLite) · Power BI (DAX) · Graphviz · Excel

## What it does
1. **Generates legacy data** with real-world defects: duplicate suppliers, item codes in 6 formats,
   free-text categories and units, negative or blank stock, missing stock records, and mixed date formats.
2. **Migrates** it through staging → 15 transformation rules → a target star schema, with a full exception log.
3. **Validates** with 14 SQL checks (VR-01..14) and **reconciles** source vs target (RC01..09). The result is
   zero unexplained difference.
4. **Documents** everything a BA delivers: BRD, AS-IS / TO-BE maps, gap analysis, source-to-target mapping,
   project plan, RAID log and UAT test cases (with results taken from the real SQL evidence).
5. **Reports** through a 2-page Power BI KPI dashboard (Inventory Health + Migration Data Quality).

## Headline results (mock migration 2)
| | Before | After |
|---|---|---|
| Supplier records | 73 | 52 (21 duplicates merged, 100% match with the answer key) |
| Product records | 538 | 520 (18 duplicates merged) |
| SKU code formats | 6 | 1 (`SKU-#####`) |
| Validation checks | 13/14 in mock 1 | 14/14 PASS |
| Unexplained reconciliation difference | - | 0 |
| Stock accuracy (count = movement balance) | unknown | 77.8%, with a recount list |

## Run it
```bash
pip install pandas matplotlib openpyxl      # graphviz 'dot' is needed for the process maps
python run_all.py
```

## Folder map
```
src/        01 generate → 02 migrate (ETL) → 03 SQL checks → 04 BA docs → 05 Power BI package
sql/        01_target_schema.sql · 02_validation_checks.sql · 03_reconciliation.sql
docs/       BRD, Gap Analysis, S2T Mapping, Project Plan, RAID Log, UAT Test Cases (.xlsx)
diagrams/   AS-IS / TO-BE process maps, architecture, Gantt, dashboard previews
powerbi/    DAX_Measures.dax · PowerBI_Build_Guide.md
data/       legacy/ (source) · target/ (migration.db + CSV) · powerbi/ (model extracts)
outputs/    validation & reconciliation evidence (mock 1 and mock 2), UAT results, KPI values
```
