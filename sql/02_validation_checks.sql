-- =====================================================================
-- 02_validation_checks.sql
-- Post-load data validation. Each check returns ONE row:
--   check_id | rule | records_checked | failed | status
-- A check PASSES when failed = 0. These are run after every load (mock
-- migration 1, 2, dress rehearsal, production) and attached to UAT.
-- =====================================================================

-- VR-01  SKU must follow the standard pattern SKU-##### (5 digits)
SELECT 'VR-01' AS check_id, 'SKU format = SKU-#####' AS rule,
       COUNT(*) AS records_checked,
       SUM(CASE WHEN sku GLOB 'SKU-[0-9][0-9][0-9][0-9][0-9]' THEN 0 ELSE 1 END) AS failed
FROM dim_product
UNION ALL
-- VR-02  SKU must be unique in the product master
SELECT 'VR-02', 'SKU is unique', COUNT(*), COUNT(*) - COUNT(DISTINCT sku)
FROM dim_product
UNION ALL
-- VR-03  GSTIN must be unique and match the 15-character GSTIN structure
SELECT 'VR-03', 'GSTIN valid & unique (when present)', COUNT(gstin),
       SUM(CASE WHEN gstin IS NOT NULL AND gstin NOT GLOB
           '[0-9][0-9][A-Z][A-Z][A-Z][A-Z][A-Z][0-9][0-9][0-9][0-9][A-Z][0-9]Z[0-9A-Z]' THEN 1 ELSE 0 END)
       + (COUNT(gstin) - COUNT(DISTINCT gstin))
FROM dim_supplier
UNION ALL
-- VR-04  No duplicate suppliers left: same normalised legal name twice
SELECT 'VR-04', 'No duplicate supplier names', COUNT(*), COUNT(*) - COUNT(DISTINCT LOWER(legal_name))
FROM dim_supplier
UNION ALL
-- VR-05  Every product points to an existing supplier (referential integrity)
SELECT 'VR-05', 'Product -> Supplier FK exists', COUNT(*),
       SUM(CASE WHEN s.supplier_key IS NULL THEN 1 ELSE 0 END)
FROM dim_product p LEFT JOIN dim_supplier s ON s.supplier_key = p.supplier_key
UNION ALL
-- VR-06  Every stock row points to an existing product AND store
SELECT 'VR-06', 'Stock -> Product & Store FK exist', COUNT(*),
       SUM(CASE WHEN p.product_key IS NULL OR s.store_key IS NULL THEN 1 ELSE 0 END)
FROM fact_stock_on_hand f
LEFT JOIN dim_product p ON p.product_key = f.product_key
LEFT JOIN dim_store   s ON s.store_key   = f.store_key
UNION ALL
-- VR-07  Quantity on hand is mandatory and non-negative
SELECT 'VR-07', 'qty_on_hand NOT NULL and >= 0', COUNT(*),
       SUM(CASE WHEN qty_on_hand IS NULL OR qty_on_hand < 0 THEN 1 ELSE 0 END)
FROM fact_stock_on_hand
UNION ALL
-- VR-08  Count date must be a real ISO date and not after cut-over
SELECT 'VR-08', 'last_count_date valid ISO & <= cut-over', COUNT(last_count_date),
       SUM(CASE WHEN last_count_date IS NOT NULL
                 AND (DATE(last_count_date) IS NULL OR last_count_date > '2026-08-31') THEN 1 ELSE 0 END)
FROM fact_stock_on_hand
UNION ALL
-- VR-09  Category must come from the approved list
SELECT 'VR-09', 'Category in approved list', COUNT(*),
       SUM(CASE WHEN category NOT IN ('Dairy','Staples','Beverages','Snacks','Personal Care',
                                      'Home Care','Frozen','Fresh Produce') THEN 1 ELSE 0 END)
FROM dim_product
UNION ALL
-- VR-10  Unit of measure must be standard (KG / LTR / EA)
SELECT 'VR-10', 'UOM in (KG, LTR, EA)', COUNT(*),
       SUM(CASE WHEN uom NOT IN ('KG','LTR','EA') THEN 1 ELSE 0 END)
FROM dim_product
UNION ALL
-- VR-11  One stock row per store x SKU
SELECT 'VR-11', 'Unique store x SKU in stock', COUNT(*),
       COUNT(*) - (SELECT COUNT(*) FROM (SELECT DISTINCT store_key, product_key FROM fact_stock_on_hand))
FROM fact_stock_on_hand
UNION ALL
-- VR-12  Unit cost must be positive (missing cost is allowed only if flagged)
SELECT 'VR-12', 'unit_cost > 0 or flagged MISSING', COUNT(*),
       SUM(CASE WHEN (unit_cost IS NULL AND cost_status <> 'MISSING') OR unit_cost <= 0 THEN 1 ELSE 0 END)
FROM dim_product
UNION ALL
-- VR-13  Every legacy supplier ID is mapped (nothing silently dropped)
SELECT 'VR-13', 'All legacy supplier IDs cross-referenced',
       (SELECT COUNT(*) FROM stg_suppliers),
       (SELECT COUNT(*) FROM stg_suppliers s LEFT JOIN xref_supplier x ON x.legacy_supp_id = s.SUPP_ID
        WHERE x.legacy_supp_id IS NULL)
UNION ALL
-- VR-14  Every movement has a valid type
SELECT 'VR-14', 'Movement type in allowed list', COUNT(*),
       SUM(CASE WHEN txn_type NOT IN ('OPENING','RECEIPT','SALE','ADJUSTMENT','TRANSFER_OUT') THEN 1 ELSE 0 END)
FROM fact_stock_movement;
