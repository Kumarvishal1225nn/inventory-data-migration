-- =====================================================================
-- 01_target_schema.sql
-- TO-BE target model for the new inventory module (star-schema friendly)
-- Engine: SQLite (portable; syntax kept close to ANSI / SQL Server)
-- =====================================================================

DROP TABLE IF EXISTS fact_stock_movement;
DROP TABLE IF EXISTS fact_stock_on_hand;
DROP TABLE IF EXISTS xref_product;
DROP TABLE IF EXISTS xref_supplier;
DROP TABLE IF EXISTS dim_product;
DROP TABLE IF EXISTS dim_supplier;
DROP TABLE IF EXISTS dim_store;
DROP TABLE IF EXISTS dq_exception_log;

-- ---------- Supplier master (one row per legal entity, deduplicated)
CREATE TABLE dim_supplier (
    supplier_key     INTEGER PRIMARY KEY,
    supplier_code    TEXT    NOT NULL UNIQUE,          -- SUP-0001
    legal_name       TEXT    NOT NULL,
    gstin            TEXT    UNIQUE,                   -- 15-char GSTIN, upper case
    phone            TEXT,
    email            TEXT,
    city             TEXT,
    source_rec_count INTEGER NOT NULL DEFAULT 1,       -- how many legacy rows were merged
    is_placeholder   INTEGER NOT NULL DEFAULT 0        -- 1 = 'Unknown supplier' bucket
);

-- ---------- Legacy-to-new cross reference (audit trail for every merge)
CREATE TABLE xref_supplier (
    legacy_supp_id   TEXT PRIMARY KEY,
    supplier_key     INTEGER NOT NULL REFERENCES dim_supplier(supplier_key),
    match_rule       TEXT    NOT NULL,                 -- GSTIN / NAME / SURVIVOR / PLACEHOLDER
    is_survivor      INTEGER NOT NULL
);

-- ---------- Store / location master
CREATE TABLE dim_store (
    store_key    INTEGER PRIMARY KEY,
    store_code   TEXT NOT NULL UNIQUE,
    store_name   TEXT NOT NULL,
    city         TEXT NOT NULL,
    store_type   TEXT NOT NULL CHECK (store_type IN ('Store','Warehouse'))
);

-- ---------- Product / item master (one row per standard SKU)
CREATE TABLE dim_product (
    product_key      INTEGER PRIMARY KEY,
    sku              TEXT    NOT NULL UNIQUE,          -- SKU-#####
    product_name     TEXT    NOT NULL,
    category         TEXT    NOT NULL,
    uom              TEXT    NOT NULL CHECK (uom IN ('KG','LTR','EA')),
    unit_cost        REAL,
    cost_status      TEXT    NOT NULL DEFAULT 'OK',    -- OK / MISSING
    reorder_level    INTEGER NOT NULL,
    reorder_status   TEXT    NOT NULL DEFAULT 'OK',    -- OK / DEFAULTED
    supplier_key     INTEGER NOT NULL REFERENCES dim_supplier(supplier_key)
);

CREATE TABLE xref_product (
    legacy_item_code TEXT PRIMARY KEY,
    product_key      INTEGER NOT NULL REFERENCES dim_product(product_key)
);

-- ---------- Stock on hand at cut-over (one row per store x SKU)
CREATE TABLE fact_stock_on_hand (
    store_key        INTEGER NOT NULL REFERENCES dim_store(store_key),
    product_key      INTEGER NOT NULL REFERENCES dim_product(product_key),
    qty_on_hand      INTEGER NOT NULL CHECK (qty_on_hand >= 0),
    legacy_qty       INTEGER,                          -- as found in legacy (may be NULL / negative)
    system_qty       INTEGER,                          -- balance implied by movement history
    qty_source       TEXT    NOT NULL,                 -- COUNTED / DERIVED / ZEROED
    last_count_date  TEXT,                             -- ISO yyyy-mm-dd
    bin_location     TEXT,
    PRIMARY KEY (store_key, product_key)
);

-- ---------- Stock movements history (12 weeks before cut-over)
CREATE TABLE fact_stock_movement (
    txn_id       INTEGER PRIMARY KEY,
    txn_date     TEXT    NOT NULL,
    store_key    INTEGER NOT NULL REFERENCES dim_store(store_key),
    product_key  INTEGER NOT NULL REFERENCES dim_product(product_key),
    txn_type     TEXT    NOT NULL CHECK (txn_type IN ('OPENING','RECEIPT','SALE','ADJUSTMENT','TRANSFER_OUT')),
    qty          INTEGER NOT NULL
);

-- ---------- Every record that was rejected, corrected or defaulted
CREATE TABLE dq_exception_log (
    exception_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    source_table  TEXT NOT NULL,
    source_key    TEXT,
    rule_id       TEXT NOT NULL,
    issue         TEXT NOT NULL,
    action_taken  TEXT NOT NULL,                       -- CORRECTED / DEFAULTED / MERGED / REJECTED / FLAGGED
    severity      TEXT NOT NULL                        -- HIGH / MEDIUM / LOW
);
