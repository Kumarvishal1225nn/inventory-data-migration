"""
Step 1 - Generate synthetic LEGACY inventory data for 'FreshKart Retail' (fictional).

The legacy system is an old desktop inventory tool + store spreadsheets.
We deliberately inject the real-world data problems the project must fix:
  * duplicate suppliers   (same GSTIN, different IDs / spellings)
  * inconsistent codes    (SKU-00123, sku123, 00123, ' SKU_123 ')
  * inconsistent categories / units of measure ('Dairy', 'DAIRY ', 'kg', 'Kgs')
  * stock gaps            (negative / blank quantities, items with movements
                           but no stock record, on-hand not matching movements)
  * mixed date formats, missing reorder levels, orphan supplier references

Run:  python src/01_generate_legacy_data.py
Out:  data/legacy/*.csv
"""
import random
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
random.seed(SEED)
np.random.seed(SEED)

OUT = Path(__file__).resolve().parents[1] / "data" / "legacy"
OUT.mkdir(parents=True, exist_ok=True)

# ----------------------------------------------------------------- suppliers
BASE_SUPPLIERS = [
    "Ganga Dairy Foods", "Sahyadri Agro Products", "Northstar Beverages", "Kaveri Grains",
    "Himgiri Spices", "Bluebay Personal Care", "Sunrise Bakers", "Deccan Snacks",
    "Narmada Edible Oils", "Lotus Home Care", "Vindhya Pulses", "Coastal Frozen Foods",
    "Aravali Fresh Produce", "Shivalik Juices", "Thar Dry Fruits", "Indus Paper Products",
    "Konkan Seafoods", "Malwa Wheat Mills", "Brahmaputra Tea Estates", "Nilgiri Coffee Co",
    "Vaigai Rice Traders", "Satpura Detergents", "Godavari Sugars", "Chambal Pickles",
    "Yamuna Packaged Water", "Mahanadi Noodles", "Tapti Confectionery", "Sabarmati Soaps",
    "Pench Honey Works", "Kosi Masala House", "Periyar Coconut Products", "Gomti Biscuits",
    "Betwa Baby Care", "Sutlej Frozen Desserts", "Ravi Health Foods", "Beas Cereals",
    "Krishna Cold Drinks", "Tungabhadra Ghee", "Penna Cleaning Supplies", "Manas Organic Farms",
    "Damodar Plastics", "Subarnarekha Tissues", "Sharavati Sauces", "Kabini Breakfast Foods",
    "Mandovi Cashews", "Zuari Oral Care", "Barak Batteries", "Teesta Pet Foods",
    "Lohit Stationery", "Siang Kitchenware", "Rihand Eggs & Poultry", "Ken Instant Mixes",
]
SUFFIX = ["Pvt Ltd", "Pvt. Ltd.", "Private Limited", "LLP", "& Co", "Enterprises"]
CITIES = ["Patna", "Delhi", "Mumbai", "Pune", "Kolkata", "Lucknow", "Indore", "Jaipur", "Chennai", "Bengaluru"]
STATE_CODE = {"Patna": "10", "Delhi": "07", "Mumbai": "27", "Pune": "27", "Kolkata": "19",
              "Lucknow": "09", "Indore": "23", "Jaipur": "08", "Chennai": "33", "Bengaluru": "29"}


def make_gstin(city):
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    pan = "".join(random.choices(letters, k=5)) + f"{random.randint(1000, 9999)}" + random.choice(letters)
    return f"{STATE_CODE[city]}{pan}1Z{random.choice('0123456789ABCDEFGHIJ')}"


def name_variant(name, suffix):
    """Return a messy spelling of the same legal entity."""
    v = random.choice([
        lambda: f"{name.upper()} {suffix.upper()}",
        lambda: f"{name}",
        lambda: f"{name} {suffix}".replace(" ", "  ", 1),
        lambda: f" {name.lower()} {suffix.lower()} ",
        lambda: f"{name} {suffix}".replace("&", "and"),
        lambda: f"M/s {name} {suffix}",
    ])
    return v()


true_suppliers = []
for i, n in enumerate(BASE_SUPPLIERS, start=1):
    city = random.choice(CITIES)
    true_suppliers.append({
        "true_id": i, "name": n, "suffix": random.choice(SUFFIX), "city": city,
        "gstin": make_gstin(city),
        "phone": f"9{random.randint(100000000, 999999999)}",
        "email": n.lower().replace(" ", "").replace("&", "")[:14] + "@example.com",
    })

sup_rows, sid = [], 100
for s in true_suppliers:
    n_dupes = np.random.choice([1, 2, 3], p=[0.62, 0.28, 0.10])   # ~38% of suppliers duplicated
    for k in range(n_dupes):
        sid += random.randint(1, 4)
        sup_rows.append({
            "SUPP_ID": f"V{sid}",
            "SUPPLIER_NAME": f"{s['name']} {s['suffix']}" if k == 0 else name_variant(s["name"], s["suffix"]),
            # duplicates sometimes miss GSTIN or have it in lower case
            "GSTIN": (s["gstin"] if k == 0 else random.choice([s["gstin"], s["gstin"].lower(), "", s["gstin"]])),
            "PHONE": s["phone"] if random.random() > 0.15 else f"+91-{s['phone'][:5]}-{s['phone'][5:]}",
            "EMAIL": s["email"] if random.random() > 0.1 else "",
            "CITY": s["city"] if random.random() > 0.1 else s["city"].upper(),
            "_true_id": s["true_id"],
        })
suppliers = pd.DataFrame(sup_rows).sample(frac=1, random_state=SEED).reset_index(drop=True)

# ------------------------------------------------------------------ products
CATALOG = {
    "Dairy": (["Toned Milk", "Paneer", "Curd", "Butter", "Cheese Slices", "Ghee", "Lassi", "Fresh Cream"], ["ltr", "kg", "pcs"]),
    "Staples": (["Basmati Rice", "Wheat Atta", "Toor Dal", "Moong Dal", "Sugar", "Salt", "Poha", "Besan"], ["kg"]),
    "Beverages": (["Mango Drink", "Cola", "Green Tea", "Instant Coffee", "Packaged Water", "Orange Juice"], ["ltr", "pcs"]),
    "Snacks": (["Potato Chips", "Namkeen Mix", "Cookies", "Cream Biscuits", "Roasted Peanuts", "Nachos"], ["pcs"]),
    "Personal Care": (["Bath Soap", "Shampoo", "Toothpaste", "Hair Oil", "Face Wash", "Body Lotion"], ["pcs"]),
    "Home Care": (["Detergent Powder", "Dishwash Bar", "Floor Cleaner", "Toilet Cleaner", "Garbage Bags"], ["pcs", "kg"]),
    "Frozen": (["Frozen Peas", "Ice Cream Tub", "Frozen Parathas", "Chicken Nuggets", "Frozen Corn"], ["pcs", "kg"]),
    "Fresh Produce": (["Onion", "Potato", "Tomato", "Banana", "Apple", "Green Chilli"], ["kg"]),
}
SIZES = {"kg": ["500g", "1kg", "2kg", "5kg"], "ltr": ["200ml", "500ml", "1L", "2L"],
         "pcs": ["Pack of 4", "Small", "Large", "Family Pack", "100g", "200g"]}
CAT_VARIANTS = lambda c: random.choice([c, c.upper(), c.lower(), f"{c} ", c.replace(" ", "-")])
UOM_VARIANTS = {"kg": ["kg", "KG", "Kgs", "kilogram"], "ltr": ["ltr", "L", "Litre", "LTR"], "pcs": ["pcs", "PCS", "Nos", "each"]}

TARGET_PRODUCTS = 520
prod_rows, used = [], set()
n = 0
while n < TARGET_PRODUCTS:
    cat = random.choice(list(CATALOG))
    items, uoms = CATALOG[cat]
    uom = random.choice(uoms)
    pname = f"{random.choice(items)} {random.choice(SIZES[uom])}"
    if pname in used:
        pname = f"{pname} V{random.randint(2, 9)}"
    used.add(pname)
    n += 1
    true_sku = f"SKU-{10000 + n:05d}"
    num = true_sku.split("-")[1]
    # inconsistent legacy code formats
    code = random.choices(
        [true_sku, f"sku{num}", num, f" SKU_{num} ", f"SKU{num}", f"SKU-{num}"],
        weights=[50, 12, 12, 8, 10, 8])[0]
    true_sup = random.choice(true_suppliers)
    legacy_ids = suppliers.loc[suppliers["_true_id"] == true_sup["true_id"], "SUPP_ID"].tolist()
    cost = round(np.random.lognormal(mean=4.2, sigma=0.7), 2)
    prod_rows.append({
        "ITEM_CODE": code,
        "ITEM_DESC": pname if random.random() > 0.05 else pname.upper(),
        "CATEGORY": CAT_VARIANTS(cat),
        "UOM": random.choice(UOM_VARIANTS[uom]),
        "UNIT_COST": cost if random.random() > 0.02 else None,          # a few missing costs
        "SUPP_ID": random.choice(legacy_ids) if random.random() > 0.02 else "V9999",  # orphan refs
        "REORDER_LVL": random.choice([10, 15, 20, 25, 30, 40, 50]) if random.random() > 0.12 else None,
        "_true_sku": true_sku, "_true_cat": cat, "_true_uom": uom,
    })
products = pd.DataFrame(prod_rows)
# Exact duplicate product rows keyed in twice by different stores (same SKU, other format)
dup_prod = products.sample(18, random_state=1).copy()
dup_prod["ITEM_CODE"] = dup_prod["_true_sku"].str.replace("SKU-", "sku", regex=False)
products = pd.concat([products, dup_prod]).sample(frac=1, random_state=SEED).reset_index(drop=True)

# -------------------------------------------------------------------- stores
stores = pd.DataFrame([
    {"STORE_CODE": "PAT01", "STORE_NAME": "FreshKart Boring Road", "CITY": "Patna", "TYPE": "Store"},
    {"STORE_CODE": "PAT02", "STORE_NAME": "FreshKart Kankarbagh", "CITY": "Patna", "TYPE": "Store"},
    {"STORE_CODE": "RAN01", "STORE_NAME": "FreshKart Main Road", "CITY": "Ranchi", "TYPE": "Store"},
    {"STORE_CODE": "WH01",  "STORE_NAME": "FreshKart Central Warehouse", "CITY": "Patna", "TYPE": "Warehouse"},
])

# ------------------------------------------------- stock movements (12 weeks)
start = date(2026, 6, 1)
cutover = date(2026, 8, 31)        # migration cut-over date
uniq_prod = products.drop_duplicates("_true_sku")
mov_rows, tid = [], 500000
opening = {}
for _, p in uniq_prod.iterrows():
    for st in stores["STORE_CODE"]:
        if st != "WH01" and random.random() < 0.25:   # not every store ranges every item
            continue
        opening[(st, p["_true_sku"])] = random.randint(20, 200)
        for _ in range(np.random.poisson(6)):
            d = start + timedelta(days=random.randint(0, (cutover - start).days))
            ttype = random.choices(["RECEIPT", "SALE", "ADJUSTMENT", "TRANSFER_OUT"], weights=[25, 60, 7, 8])[0]
            q = random.randint(5, 60) if ttype == "RECEIPT" else -random.randint(1, 25)
            if ttype == "ADJUSTMENT":
                q = random.randint(-6, 4)
            tid += 1
            mov_rows.append({"TXN_ID": tid, "TXN_DATE": d.isoformat(), "STORE_CODE": st,
                             "ITEM_CODE": p["ITEM_CODE"], "TXN_TYPE": ttype, "QTY": q,
                             "_true_sku": p["_true_sku"]})
movements = pd.DataFrame(mov_rows)
# opening balances recorded as a movement type
open_rows = [{"TXN_ID": 400000 + i, "TXN_DATE": start.isoformat(), "STORE_CODE": k[0],
              "ITEM_CODE": uniq_prod.set_index("_true_sku").loc[k[1], "ITEM_CODE"],
              "TXN_TYPE": "OPENING", "QTY": v, "_true_sku": k[1]} for i, (k, v) in enumerate(opening.items())]
movements = pd.concat([pd.DataFrame(open_rows), movements]).reset_index(drop=True)

# ----------------------------------------------------- stock on hand snapshot
bal = movements.groupby(["STORE_CODE", "_true_sku"])["QTY"].sum().reset_index()
stock_rows = []
for _, r in bal.iterrows():
    if random.random() < 0.04:            # STOCK GAP: item has movements but no stock record
        continue
    qty = int(r["QTY"])
    rnd = random.random()
    if rnd < 0.10:                        # STOCK GAP: on-hand drifted from movement balance
        qty = qty + random.choice([-1, 1]) * random.randint(3, 25)
    elif rnd < 0.13:
        qty = None                        # blank count
    d = cutover - timedelta(days=random.randint(0, 20))
    date_fmt = random.choices(["%Y-%m-%d", "%d/%m/%Y", "%d-%b-%y", "%m/%d/%Y"], weights=[55, 25, 12, 8])[0]
    p = uniq_prod.set_index("_true_sku").loc[r["_true_sku"]]
    stock_rows.append({
        "STORE_CODE": r["STORE_CODE"] if random.random() > 0.05 else r["STORE_CODE"].lower(),
        "ITEM_CODE": random.choice([p["ITEM_CODE"], r["_true_sku"]]),
        "QTY_ON_HAND": qty,
        "LAST_COUNT_DATE": d.strftime(date_fmt),
        "BIN_LOC": f"{random.choice('ABCDEF')}-{random.randint(1, 30):02d}" if random.random() > 0.2 else "",
        "_true_sku": r["_true_sku"],
    })
stock = pd.DataFrame(stock_rows)
# a handful of stock rows for codes that don't exist in the product master
ghost = pd.DataFrame([{"STORE_CODE": "PAT01", "ITEM_CODE": f"SKU-9{random.randint(1000, 9999)}",
                       "QTY_ON_HAND": random.randint(1, 30), "LAST_COUNT_DATE": "2026-08-25",
                       "BIN_LOC": "Z-99", "_true_sku": None} for _ in range(7)])
stock = pd.concat([stock, ghost]).sample(frac=1, random_state=SEED).reset_index(drop=True)

# --------------------------------------------------------------------- write
hidden = lambda df: df[[c for c in df.columns if not c.startswith("_")]]
hidden(suppliers).to_csv(OUT / "legacy_suppliers.csv", index=False)
hidden(products).to_csv(OUT / "legacy_products.csv", index=False)
stores.to_csv(OUT / "legacy_stores.csv", index=False)
hidden(stock).to_csv(OUT / "legacy_stock_on_hand.csv", index=False)
hidden(movements).to_csv(OUT / "legacy_stock_movements.csv", index=False)

# answer key (kept separately so we can prove the ETL got it right)
key = Path(__file__).resolve().parents[1] / "data" / "_answer_key"
key.mkdir(exist_ok=True)
suppliers[["SUPP_ID", "_true_id"]].to_csv(key / "supplier_truth.csv", index=False)
products[["ITEM_CODE", "_true_sku"]].to_csv(key / "product_truth.csv", index=False)

print(f"suppliers rows : {len(suppliers):>6}  (true entities {len(true_suppliers)})")
print(f"products rows  : {len(products):>6}  (true SKUs {TARGET_PRODUCTS})")
print(f"stock rows     : {len(stock):>6}")
print(f"movement rows  : {len(movements):>6}")
