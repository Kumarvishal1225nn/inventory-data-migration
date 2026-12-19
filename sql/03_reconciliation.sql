-- =====================================================================
-- 03_reconciliation.sql
-- Source (stg_*) vs Target reconciliation. Every difference must be
-- EXPLAINED by a logged rule; an unexplained difference fails the check.
-- Statements are separated by a marker line (two dashes, space, two at-signs, name) so the runner can
-- execute and save each one separately.
-- =====================================================================

-- @@ RC01_supplier_count
-- Legacy supplier rows = target suppliers (excl. placeholder) + merged duplicates
SELECT
  (SELECT COUNT(*) FROM stg_suppliers)                                         AS source_rows,
  (SELECT COUNT(*) FROM dim_supplier WHERE is_placeholder = 0)                 AS target_rows,
  (SELECT COUNT(*) FROM dq_exception_log WHERE rule_id = 'TR-03')              AS merged_duplicates,
  (SELECT COUNT(*) FROM stg_suppliers)
   - (SELECT COUNT(*) FROM dim_supplier WHERE is_placeholder = 0)
   - (SELECT COUNT(*) FROM dq_exception_log WHERE rule_id = 'TR-03')           AS unexplained_diff;

-- @@ RC02_product_count
SELECT
  (SELECT COUNT(*) FROM stg_products)                                          AS source_rows,
  (SELECT COUNT(*) FROM dim_product)                                           AS target_rows,
  (SELECT COUNT(*) FROM dq_exception_log WHERE rule_id = 'TR-08')              AS merged_duplicates,
  (SELECT COUNT(*) FROM stg_products) - (SELECT COUNT(*) FROM dim_product)
   - (SELECT COUNT(*) FROM dq_exception_log WHERE rule_id = 'TR-08')           AS unexplained_diff;

-- @@ RC03_stock_row_count
-- source rows - rejected orphans + rows created for missing records = target rows
SELECT
  (SELECT COUNT(*) FROM stg_stock_on_hand)                                     AS source_rows,
  (SELECT COUNT(*) FROM dq_exception_log
     WHERE source_table='stock_on_hand' AND rule_id='TR-14')                   AS rejected_orphans,
  (SELECT COUNT(*) FROM dq_exception_log
     WHERE rule_id='TR-13' AND issue LIKE 'Missing stock record%')             AS created_from_movements,
  (SELECT COUNT(*) FROM fact_stock_on_hand)                                    AS target_rows,
  (SELECT COUNT(*) FROM stg_stock_on_hand)
   - (SELECT COUNT(*) FROM dq_exception_log WHERE source_table='stock_on_hand' AND rule_id='TR-14')
   + (SELECT COUNT(*) FROM dq_exception_log WHERE rule_id='TR-13' AND issue LIKE 'Missing stock record%')
   - (SELECT COUNT(*) FROM fact_stock_on_hand)                                 AS unexplained_diff;

-- @@ RC04_movement_totals
-- Movements must reconcile exactly on count and net quantity
SELECT
  (SELECT COUNT(*) FROM stg_stock_movements)                AS source_rows,
  (SELECT COUNT(*) FROM fact_stock_movement)                AS target_rows,
  (SELECT SUM(CAST(QTY AS INTEGER)) FROM stg_stock_movements) AS source_net_qty,
  (SELECT SUM(qty) FROM fact_stock_movement)                AS target_net_qty,
  (SELECT SUM(CAST(QTY AS INTEGER)) FROM stg_stock_movements)
   - (SELECT SUM(qty) FROM fact_stock_movement)             AS unexplained_diff;

-- @@ RC05_qty_by_store
-- Quantity bridge per store: legacy qty -> + negatives zeroed + blanks derived
-- + missing records derived - orphans rejected = target qty
WITH src AS (
  SELECT UPPER(TRIM(STORE_CODE)) AS store_code,
         SUM(CASE WHEN QTY_ON_HAND <> '' THEN CAST(CAST(QTY_ON_HAND AS REAL) AS INTEGER) ELSE 0 END) AS legacy_qty
  FROM stg_stock_on_hand GROUP BY 1
), orphan AS (
  SELECT UPPER(TRIM(s.STORE_CODE)) AS store_code,
         SUM(CAST(CAST(s.QTY_ON_HAND AS REAL) AS INTEGER)) AS orphan_qty
  FROM stg_stock_on_hand s
  JOIN dq_exception_log e ON e.rule_id='TR-14' AND e.source_table='stock_on_hand'
   AND e.source_key = UPPER(TRIM(s.STORE_CODE)) || '|' || s.ITEM_CODE
  GROUP BY 1
), tgt AS (
  SELECT d.store_code,
         SUM(f.qty_on_hand) AS target_qty,
         SUM(CASE WHEN f.qty_source='ZEROED' AND f.legacy_qty < 0 THEN -f.legacy_qty ELSE 0 END) AS negatives_zeroed,
         SUM(CASE WHEN f.qty_source IN ('DERIVED','ZEROED') AND f.legacy_qty IS NULL THEN f.qty_on_hand ELSE 0 END) AS blanks_and_missing_derived
  FROM fact_stock_on_hand f JOIN dim_store d USING (store_key) GROUP BY 1
)
SELECT t.store_code, s.legacy_qty, COALESCE(o.orphan_qty,0) AS orphans_rejected,
       t.negatives_zeroed, t.blanks_and_missing_derived, t.target_qty,
       s.legacy_qty - COALESCE(o.orphan_qty,0) + t.negatives_zeroed + t.blanks_and_missing_derived
         - t.target_qty AS unexplained_diff
FROM tgt t JOIN src s USING (store_code) LEFT JOIN orphan o USING (store_code)
ORDER BY t.store_code;

-- @@ RC06_stock_value_by_store
SELECT d.store_code, d.store_name,
       COUNT(*)                                       AS sku_count,
       SUM(f.qty_on_hand)                             AS units,
       ROUND(SUM(f.qty_on_hand * p.unit_cost), 2)     AS stock_value_inr,
       SUM(CASE WHEN p.cost_status='MISSING' THEN f.qty_on_hand ELSE 0 END) AS units_without_cost
FROM fact_stock_on_hand f
JOIN dim_store d   USING (store_key)
JOIN dim_product p USING (product_key)
GROUP BY d.store_code, d.store_name ORDER BY d.store_code;

-- @@ RC07_stock_accuracy
-- Stock gap analysis: counted qty vs movement-implied (system) qty
SELECT d.store_code,
       COUNT(*)                                                                AS skus,
       SUM(CASE WHEN f.qty_source='COUNTED' AND f.qty_on_hand = f.system_qty THEN 1 ELSE 0 END) AS exact_match,
       SUM(CASE WHEN f.qty_source='COUNTED' AND f.qty_on_hand <> f.system_qty THEN 1 ELSE 0 END) AS count_variance,
       SUM(CASE WHEN f.qty_source='ZEROED'  THEN 1 ELSE 0 END)                 AS negative_stock,
       SUM(CASE WHEN f.qty_source='DERIVED' THEN 1 ELSE 0 END)                 AS derived_no_count,
       ROUND(100.0 * SUM(CASE WHEN f.qty_source='COUNTED' AND f.qty_on_hand = f.system_qty THEN 1 ELSE 0 END)
             / COUNT(*), 1)                                                    AS stock_accuracy_pct
FROM fact_stock_on_hand f JOIN dim_store d USING (store_key)
GROUP BY d.store_code
UNION ALL
SELECT 'ALL', COUNT(*),
       SUM(CASE WHEN qty_source='COUNTED' AND qty_on_hand = system_qty THEN 1 ELSE 0 END),
       SUM(CASE WHEN qty_source='COUNTED' AND qty_on_hand <> system_qty THEN 1 ELSE 0 END),
       SUM(CASE WHEN qty_source='ZEROED' THEN 1 ELSE 0 END),
       SUM(CASE WHEN qty_source='DERIVED' THEN 1 ELSE 0 END),
       ROUND(100.0 * SUM(CASE WHEN qty_source='COUNTED' AND qty_on_hand = system_qty THEN 1 ELSE 0 END) / COUNT(*), 1)
FROM fact_stock_on_hand;

-- @@ RC08_top_variances
-- The 15 largest absolute count-vs-system variances (for the stock-count team)
SELECT d.store_code, p.sku, p.product_name, f.qty_on_hand AS counted, f.system_qty,
       f.qty_on_hand - f.system_qty AS variance,
       ROUND((f.qty_on_hand - f.system_qty) * p.unit_cost, 2) AS variance_value_inr
FROM fact_stock_on_hand f
JOIN dim_store d USING (store_key) JOIN dim_product p USING (product_key)
WHERE f.qty_source='COUNTED' AND f.qty_on_hand <> f.system_qty
ORDER BY ABS(f.qty_on_hand - f.system_qty) * COALESCE(p.unit_cost,0) DESC
LIMIT 15;

-- @@ RC09_data_quality_scorecard
-- Clean-on-arrival rate: % of legacy rows that needed NO correction.
-- Rows created by TR-13c (key starts 'NEW|') are not legacy rows -> excluded.
WITH tot AS (
  SELECT 'suppliers' AS source_table, COUNT(*) AS legacy_rows FROM stg_suppliers
  UNION ALL SELECT 'products', COUNT(*) FROM stg_products
  UNION ALL SELECT 'stock_on_hand', COUNT(*) FROM stg_stock_on_hand
), iss AS (
  SELECT source_table,
         COUNT(DISTINCT source_key)                          AS rows_with_issues,
         COUNT(DISTINCT CASE WHEN severity='HIGH' THEN source_key END) AS rows_with_high
  FROM dq_exception_log WHERE source_key NOT LIKE 'NEW|%' GROUP BY source_table
)
SELECT t.source_table, t.legacy_rows, COALESCE(i.rows_with_issues,0) AS rows_with_issues,
       COALESCE(i.rows_with_high,0) AS rows_with_high_severity,
       ROUND(100.0 * (t.legacy_rows - COALESCE(i.rows_with_issues,0)) / t.legacy_rows, 1) AS clean_on_arrival_pct
FROM tot t LEFT JOIN iss i USING (source_table)
UNION ALL
SELECT 'ALL', (SELECT SUM(legacy_rows) FROM tot), (SELECT SUM(rows_with_issues) FROM iss),
       (SELECT SUM(rows_with_high) FROM iss),
       ROUND(100.0 * ((SELECT SUM(legacy_rows) FROM tot) - (SELECT SUM(rows_with_issues) FROM iss))
             / (SELECT SUM(legacy_rows) FROM tot), 1);
