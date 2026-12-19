"""
Single source of truth for all Business Analysis artefacts.
Used by 04_build_ba_artefacts.py (Excel files) and 06_build_interview_pdf.py (PDF).
"""

PROJECT = "FreshKart Retail - Inventory Data Migration & Process Improvement"

# ------------------------------------------------------------------ BRD
BRD_CONTEXT = {
    "Background": (
        "FreshKart Retail (fictional) runs 3 grocery stores and 1 central warehouse in Patna and Ranchi. "
        "Inventory lives in an old desktop tool plus store-level spreadsheets. The company is moving to a "
        "new ERP inventory module. Before go-live, the master data (suppliers, products) and the stock "
        "position must be migrated cleanly, and the stock-control process must be redesigned."),
    "Problem statement": (
        "Legacy data is unreliable: the same supplier exists under several IDs and spellings, item codes "
        "are typed in 6 different formats, categories and units are free text, and stock records have "
        "gaps - blank or negative quantities, items with movements but no stock record, and counts that "
        "do not match the transaction history. Buyers cannot trust stock reports, which drives stock-outs "
        "and over-ordering."),
    "Objectives": (
        "1) Migrate 100% of valid supplier, product and stock data to the new model with zero "
        "unexplained reconciliation differences. 2) Remove duplicate suppliers and products. "
        "3) Standardise codes, categories and units. 4) Give management a KPI dashboard for stock health "
        "and data quality. 5) Redesign the replenishment and stock-count process (TO-BE)."),
    "In scope": (
        "Supplier master, product master, store master, stock on hand at cut-over (31-Aug-2026), "
        "12 weeks of stock-movement history, data-quality exception handling, KPI dashboard, UAT."),
    "Out of scope": (
        "Sales/POS migration, pricing & promotions, purchase-order history older than 12 weeks, "
        "finance (GL) integration, hardware."),
    "Stakeholders": (
        "Sponsor - Head of Operations | Process owners - Store Managers, Warehouse Manager | "
        "Data owners - Procurement Lead (suppliers), Category Manager (products) | "
        "IT - ERP vendor & internal IT | Finance Controller (stock valuation sign-off) | "
        "BA - project author (requirements, mapping, validation, UAT)."),
}

# id, requirement, priority (MoSCoW), acceptance criteria, owner
REQUIREMENTS = [
    ("BR-01", "Each supplier (legal entity) must exist exactly once in the new system.", "Must",
     "No two suppliers share a GSTIN or normalised name; every legacy supplier ID maps to one new code.", "Procurement Lead"),
    ("BR-02", "Item codes must follow one standard format SKU-##### and be unique.", "Must",
     "100% of SKUs match the pattern; duplicates merged with a legacy-code cross-reference kept.", "Category Manager"),
    ("BR-03", "Category and unit of measure must come from controlled lists.", "Must",
     "8 approved categories; UOM in KG / LTR / EA only.", "Category Manager"),
    ("BR-04", "Stock on hand at cut-over must be complete and non-negative for every store x SKU with history.", "Must",
     "No NULL or negative qty; missing records derived from movements and flagged.", "Warehouse Manager"),
    ("BR-05", "Every product must be linked to a valid supplier.", "Must",
     "No orphan supplier references; unknown suppliers go to a review bucket.", "Procurement Lead"),
    ("BR-06", "Migrated totals must reconcile to the legacy system.", "Must",
     "Record counts and quantity totals per store reconcile with zero unexplained difference.", "Finance Controller"),
    ("BR-07", "Every corrected, defaulted, merged or rejected record must be logged.", "Must",
     "Exception log holds rule ID, issue, action and severity for each record touched.", "BA / IT"),
    ("BR-08", "Missing reorder levels must be defaulted by category and flagged for review.", "Should",
     "Default rule applied; flagged items listed for the Category Manager.", "Category Manager"),
    ("BR-09", "Dates must be stored in ISO format and be plausible.", "Must",
     "All count dates valid and within the history window / not after cut-over.", "BA / IT"),
    ("BR-10", "Management needs a KPI dashboard for stock health and migration data quality.", "Should",
     "Dashboard shows stock value, stock-out %, below-reorder %, stock accuracy %, DQ score, exceptions.", "Head of Operations"),
    ("BR-11", "Stock-count variances above threshold must be investigated before go-live.", "Should",
     "Top variance report produced; items >10 units recounted.", "Store Managers"),
    ("BR-12", "Legacy-to-new code lookup must be available to staff after go-live.", "Could",
     "xref tables exportable / searchable.", "IT"),
]

NFR = [
    ("NFR-01", "Re-runnable: the full migration must be repeatable end-to-end for each mock run."),
    ("NFR-02", "Auditability: source data kept unchanged in staging; every change traceable to a rule."),
    ("NFR-03", "Performance: full load + checks complete in under 15 minutes (actual: < 1 minute)."),
    ("NFR-04", "Security: supplier GSTIN / contact data restricted to procurement and IT roles."),
]

# ----------------------------------------------------------- Gap analysis
# area, AS-IS, TO-BE, gap, resolution, linked requirement
GAP_ANALYSIS = [
    ("Supplier master", "Suppliers created by any store; same vendor under 2-3 IDs, no GSTIN check.",
     "Single supplier master owned by Procurement; GSTIN mandatory and unique.",
     "No ownership, no duplicate check.", "Dedup by GSTIN + normalised name; supplier creation workflow with approval.", "BR-01"),
    ("Item coding", "Codes typed free-hand: SKU-00123, sku123, 00123, ' SKU_123 '.",
     "System-generated SKU-##### only.", "No format control.", "TR-05 standardisation + xref table; field validation in ERP.", "BR-02"),
    ("Category / UOM", "Free text (Dairy, DAIRY, dairy; kg, Kgs, kilogram).",
     "Drop-down from controlled lists.", "No reference data.", "Reference mapping tables signed off by Category Manager.", "BR-03"),
    ("Stock records", "Negative and blank quantities; some items never counted.",
     "Non-negative stock; every ranged SKU has a record.", "System allows negative stock.", "TR-13 rules + recount list; ERP blocks negative stock.", "BR-04"),
    ("Stock counting", "Ad-hoc annual count on paper; variances never investigated.",
     "Cycle counting (A items weekly, B monthly, C quarterly) on handheld.", "No cycle-count process.", "TO-BE cycle-count process + variance approval step.", "BR-11"),
    ("Replenishment", "Store manager orders by 'feel', calls supplier by phone.",
     "System suggests orders when stock < reorder level; buyer approves.", "Reorder levels missing for 13% of items.", "TR-11 defaults + review; auto-replenishment report.", "BR-08"),
    ("Reporting", "Monthly Excel stock report built manually (2 days).",
     "Live Power BI dashboard refreshed daily.", "No single source of truth.", "Star schema + Power BI KPI dashboard.", "BR-10"),
    ("Data quality control", "Errors found only when stock runs out.",
     "Validation rules + exception log + DQ KPI.", "No DQ monitoring.", "SQL validation suite VR-01..14 run on every load.", "BR-07"),
]

# --------------------------------------------- Source-to-target mapping
# target table.column, source file.column, rule id, transformation, validation
S2T = [
    ("dim_supplier.supplier_code", "(generated)", "TR-03", "SUP- + 4-digit sequence per deduplicated entity", "Unique, NOT NULL"),
    ("dim_supplier.legal_name", "legacy_suppliers.SUPPLIER_NAME", "TR-01", "Trim, collapse spaces, drop 'M/s', Title Case (survivor record)", "NOT NULL; VR-04 unique"),
    ("dim_supplier.gstin", "legacy_suppliers.GSTIN", "TR-02", "Trim + UPPER; take first valid GSTIN in the duplicate group", "VR-03 15-char pattern & unique"),
    ("dim_supplier.phone", "legacy_suppliers.PHONE", "TR-01b", "Keep digits only, last 10 digits", "10 digits"),
    ("dim_supplier.email", "legacy_suppliers.EMAIL", "TR-03", "Take first non-blank email in the duplicate group", "-"),
    ("dim_supplier.city", "legacy_suppliers.CITY", "TR-01", "Trim + Title Case", "-"),
    ("dim_supplier.source_rec_count", "(derived)", "TR-03", "Count of legacy rows merged into the entity", ">= 1"),
    ("xref_supplier.*", "legacy_suppliers.SUPP_ID", "TR-03", "Legacy ID -> new key; match_rule GSTIN / NAME / SURVIVOR", "VR-13 every legacy ID mapped"),
    ("dim_product.sku", "legacy_products.ITEM_CODE", "TR-05", "Extract digits, zero-pad to 5, prefix 'SKU-'", "VR-01 pattern, VR-02 unique"),
    ("dim_product.product_name", "legacy_products.ITEM_DESC", "TR-05b", "Trim; ALL-CAPS -> Title Case", "NOT NULL"),
    ("dim_product.category", "legacy_products.CATEGORY", "TR-06", "lower/trim/'-'->' ' then lookup ref_category_map", "VR-09 approved list"),
    ("dim_product.uom", "legacy_products.UOM", "TR-07", "lower/trim then lookup ref_uom_map (KG/LTR/EA)", "VR-10"),
    ("dim_product.unit_cost", "legacy_products.UNIT_COST", "TR-12", "Cast to decimal; blank -> NULL + cost_status='MISSING'", "VR-12"),
    ("dim_product.reorder_level", "legacy_products.REORDER_LVL", "TR-11", "Cast to int; blank -> category default (Fresh 30, Dairy 25, Frozen 15, else 20)", "NOT NULL"),
    ("dim_product.supplier_key", "legacy_products.SUPP_ID", "TR-04 / TR-15", "Look up xref_supplier; not found -> placeholder SUP-9999", "VR-05 FK"),
    ("(dedup)", "legacy_products (all)", "TR-08", "Same standard SKU twice -> keep most complete row", "VR-02"),
    ("dim_store.store_code", "legacy_stores.STORE_CODE", "TR-09", "Trim + UPPER", "Unique"),
    ("fact_stock_on_hand.qty_on_hand", "legacy_stock_on_hand.QTY_ON_HAND", "TR-13", "Valid >=0 -> COUNTED; blank -> movement balance (DERIVED); negative -> 0 (ZEROED, recount)", "VR-07 >= 0"),
    ("fact_stock_on_hand.system_qty", "legacy_stock_movements.QTY", "TR-13", "SUM(qty) per store x SKU", "Used by RC07"),
    ("fact_stock_on_hand (new rows)", "legacy_stock_movements", "TR-13c", "Store x SKU with history but no stock row -> create from balance", "RC03"),
    ("fact_stock_on_hand.last_count_date", "legacy_stock_on_hand.LAST_COUNT_DATE", "TR-10", "Try 4 formats; keep reading inside [01-Jun-2026, 31-Aug-2026]", "VR-08"),
    ("(reject)", "legacy_stock_on_hand.ITEM_CODE", "TR-14", "SKU not in product master -> reject to exception log", "VR-06"),
    ("fact_stock_movement.*", "legacy_stock_movements.*", "TR-05/09", "Standardise SKU & store, look up keys", "RC04 exact match"),
]

TRANSFORM_RULES = [
    ("TR-01", "Clean supplier name/city", "Trim, collapse whitespace, remove 'M/s', Title Case; build a normalised match key without legal suffixes."),
    ("TR-02", "GSTIN standardisation", "Upper-case; validate 15-char structure (2-digit state + PAN + entity + Z + check)."),
    ("TR-03", "Supplier de-duplication", "Group rows sharing a valid GSTIN OR the same normalised name (union-find). Survivor = valid GSTIN, most complete, oldest ID."),
    ("TR-04", "Re-point product to survivor", "Product's legacy SUPP_ID replaced by surviving supplier key via xref."),
    ("TR-05", "SKU standardisation", "Digits extracted, zero-padded to 5, prefixed 'SKU-'."),
    ("TR-06", "Category mapping", "Reference table ref_category_map."),
    ("TR-07", "UOM mapping", "Reference table ref_uom_map -> KG, LTR, EA."),
    ("TR-08", "Product de-duplication", "Keep the most complete row per standard SKU."),
    ("TR-09", "Store code standardisation", "Trim + upper case."),
    ("TR-10", "Date parsing (v2)", "Multiple formats; only readings inside the valid window are accepted (fix for mock-1 defect)."),
    ("TR-11", "Reorder level default", "Category default when missing; flagged DEFAULTED."),
    ("TR-12", "Missing unit cost", "Loaded as NULL, flagged MISSING, routed to Category Manager."),
    ("TR-13", "Stock quantity rules", "COUNTED / DERIVED / ZEROED logic incl. creating missing records from movements."),
    ("TR-14", "Orphan rejection", "Stock / movement rows with unknown SKU or store rejected."),
    ("TR-15", "Unknown supplier", "Product with unknown supplier ID linked to placeholder SUP-9999 for review."),
]

# ------------------------------------------------------- Project plan
# id, phase/task, start, end, owner, depends on
PLAN = [
    ("1", "Initiation & stakeholder mapping", "2026-06-15", "2026-06-19", "BA / Sponsor", ""),
    ("2", "Requirements workshops & BRD", "2026-06-22", "2026-07-03", "BA", "1"),
    ("3", "AS-IS process mapping & data profiling", "2026-06-29", "2026-07-08", "BA", "1"),
    ("4", "TO-BE design & gap analysis", "2026-07-06", "2026-07-15", "BA / Process owners", "3"),
    ("5", "Source-to-target mapping & rules sign-off", "2026-07-09", "2026-07-20", "BA / Data owners", "2,3"),
    ("6", "Build ETL & SQL validation suite", "2026-07-16", "2026-07-31", "BA / IT", "5"),
    ("7", "Mock migration 1 + defect triage", "2026-08-03", "2026-08-07", "BA / IT", "6"),
    ("8", "Fix defects, mock migration 2", "2026-08-10", "2026-08-14", "IT", "7"),
    ("9", "UAT execution & sign-off", "2026-08-17", "2026-08-26", "Business users / BA", "8"),
    ("10", "Power BI KPI dashboard", "2026-08-10", "2026-08-26", "BA", "6"),
    ("11", "Cut-over & production load", "2026-08-29", "2026-08-31", "IT / BA", "9"),
    ("12", "Hypercare & recount follow-up", "2026-09-01", "2026-09-11", "Store Managers / BA", "11"),
]
MILESTONES = [("BRD signed", "2026-07-03"), ("Mapping signed", "2026-07-20"),
              ("UAT sign-off", "2026-08-26"), ("Go-live", "2026-08-31")]

# --------------------------------------------------------------- RAID
# id, type, description, impact, probability/severity, mitigation/action, owner, status
RAID = [
    ("R-01", "Risk", "Duplicate suppliers merged wrongly (two real vendors with similar names).", "High", "Medium",
     "Match on GSTIN first; name-only matches reviewed by Procurement before load.", "Procurement Lead", "Closed"),
    ("R-02", "Risk", "Stock counts change between extract and cut-over.", "High", "High",
     "Freeze stock movements on cut-over weekend; final delta load.", "Warehouse Manager", "Closed"),
    ("R-03", "Risk", "Business users unavailable for UAT during festival season.", "Medium", "Medium",
     "UAT slots booked 3 weeks ahead; nominated deputies.", "Sponsor", "Closed"),
    ("R-04", "Risk", "Missing unit costs understate stock valuation.", "Medium", "High",
     "Flag MISSING; Finance to supply costs before month-end close.", "Finance Controller", "Open"),
    ("A-01", "Assumption", "Physical count is the source of truth when it differs from movement history.", "-", "-",
     "Confirmed with Finance; variances posted as adjustments.", "Finance Controller", "Validated"),
    ("A-02", "Assumption", "dd/mm/yyyy is the default date format in India.", "-", "-",
     "Proved only partly true - see I-01.", "BA", "Revised"),
    ("A-03", "Assumption", "Legacy store master (4 locations) is complete.", "-", "-",
     "Confirmed with Operations.", "Operations", "Validated"),
    ("I-01", "Issue", "Mock 1: VR-08 failed - 9 count dates typed as mm/dd/yyyy read as future dates.", "High", "-",
     "TR-10 changed to window-based parsing; mock 2 passed.", "BA / IT", "Closed"),
    ("I-02", "Issue", "About 7% of store x SKU balances negative in legacy (selling before receipts posted).", "High", "-",
     "Set to 0 (ZEROED), added to recount list; ERP setting blocks negative stock.", "Store Managers", "Closed"),
    ("I-03", "Issue", "7 stock rows reference SKUs that are not in the product master.", "Medium", "-",
     "Rejected to exception log; Category Manager to confirm if items are discontinued.", "Category Manager", "Open"),
    ("D-01", "Dependency", "ERP vendor must deliver target table structures before ETL build.", "High", "-",
     "Received 15-Jul-2026.", "IT", "Closed"),
    ("D-02", "Dependency", "Procurement sign-off on supplier merge list before mock 2.", "High", "-",
     "Signed 07-Aug-2026.", "Procurement Lead", "Closed"),
]

# ----------------------------------------------------------- AS-IS / TO-BE
AS_IS_STEPS = [
    "Store manager walks the aisles and notices low stock",
    "Checks stock in spreadsheet (may be out of date / negative)",
    "Phones supplier (finds number in any of 2-3 supplier records)",
    "Places order verbally; notes it in a register",
    "Goods arrive; receipt keyed into legacy tool later (sometimes days)",
    "Monthly: staff compile Excel stock report manually (~2 days)",
]
TO_BE_STEPS = [
    "ERP flags SKUs where qty_on_hand < reorder level (daily)",
    "Buyer reviews suggested order list; approves / edits",
    "PO sent to the single supplier master record (email / portal)",
    "Goods receipt scanned at dock against the PO (same day)",
    "Weekly cycle count on handheld; variance > 10 units needs approval",
    "Power BI dashboard refreshes daily - stock health & DQ KPIs",
]
