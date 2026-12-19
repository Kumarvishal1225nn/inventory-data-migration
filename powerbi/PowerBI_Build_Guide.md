# Power BI build guide (about 45 minutes)

The `.pbix` file has to be built in Power BI Desktop, which runs on Windows. The data, the DAX
and the page layout are all ready. `diagrams/dashboard_page1.png` and `dashboard_page2.png`
show the target layout, and every number on them is computed with the same logic as the DAX.

## 1. Load data
Home → Get Data → Text/CSV. Load every file in `data/powerbi/`:
`dim_date, dim_product, dim_store, dim_supplier, fact_stock_on_hand, fact_stock_movement, dq_exception_log`.
In Power Query, set the data types: `unit_cost` = Decimal, `qty_*` = Whole number,
`txn_date` and `last_count_date` = Date (Locale: English-India is not needed, because the dates are already ISO).

## 2. Model view - relationships (all Many-to-One, single direction)
| From (many) | To (one) |
|---|---|
| fact_stock_on_hand[product_key] | dim_product[product_key] |
| fact_stock_on_hand[store_key] | dim_store[store_key] |
| fact_stock_movement[product_key] | dim_product[product_key] |
| fact_stock_movement[store_key] | dim_store[store_key] |
| fact_stock_movement[txn_date] | dim_date[date] |
| dim_product[supplier_key] | dim_supplier[supplier_key] |

Mark `dim_date` as the date table. `dq_exception_log` stays disconnected, because its
`source_key` is a legacy key.

## 3. Measures
Home → Enter Data → create an empty table `_Measures`. Paste each measure from
`powerbi/DAX_Measures.dax`. Formats: Stock Value = Currency ₹ with 0 decimals; all `%` measures = Percentage with 1 decimal.

## 4. Page 1 - Inventory Health
* 5 **Card** visuals: Stock Value (INR), Stock-out %, Below Reorder %, Stock Accuracy %, Active SKUs
* **Clustered bar**: Axis = dim_product[category], Value = Stock Value (INR), sorted descending
* **Clustered column**: Axis = dim_store[store_code], Values = Stock-out %, Below Reorder %
* **Table**: store_code, sku, product_name, qty_on_hand, system_qty, Count Variance (Units),
  with a visual-level filter qty_source = "COUNTED", Top N 15 by |variance|
* **Slicers** (one row at the top): dim_store[store_code], dim_product[category], dim_supplier[legal_name]

## 5. Page 2 - Migration Data Quality
* Cards: Clean-on-Arrival %, Duplicates Merged, High Severity Exceptions, Records Rejected, Suppliers Before / After
* Bar: dq_exception_log[rule_id] by Exceptions
* Bar: dq_exception_log[severity] by Exceptions (colours: HIGH red, MEDIUM orange, LOW amber)
* Table: import `outputs/RC0*_*.csv` (or `validation_results.csv`) to show reconciliation / validation status

## 6. Check against SQL (UAT-16)
Stock Value must show ₹1,44,45,053 (1.44 Cr) and Stock Accuracy % must show 77.8%. These are the
same figures as RC06 / RC07 in `outputs/`. If they differ, check the relationships and the data types.

## 7. Save
Save as `powerbi/FreshKart_Inventory_KPI.pbix`. For a portfolio, also File → Export → PDF,
and publish to the web or add screenshots to GitHub.
