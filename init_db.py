"""Build data/kirana.db from the CSV files in data/csv. Run again any time to reset the demo.

Edit the CSVs (products, prices, stock, aliases, suppliers, customers, purchase_history) and re-run this script.

Dataset ids are mapped to the integer ids the servers use: P050 -> 50, CUST001 -> 1, SUP001 -> 1.
DEMO_OUT_OF_STOCK (default P003, Good Day) sets those products to 0 stock so the substitute scenario can be
shown; the CSVs have nothing out of stock. Set DEMO_OUT_OF_STOCK= (empty) to turn it off.
"""
import csv
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).parent
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

CSV_DIR = ROOT / "data" / "csv"
DB = Path(os.environ.get("KIRANA_DB") or "data/kirana.db")  # same setting the MCP servers use
if not DB.is_absolute():
    DB = ROOT / DB

SCHEMA = """
CREATE TABLE suppliers(id INTEGER PRIMARY KEY, name TEXT, phone TEXT, categories TEXT);
CREATE TABLE products(id INTEGER PRIMARY KEY, name TEXT, brand TEXT, category TEXT, unit TEXT,
                      price REAL, stock INTEGER, low_stock_at INTEGER, supplier_id INTEGER);
CREATE TABLE aliases(product_id INTEGER, alias TEXT);
CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT, phone TEXT, notes TEXT);
CREATE TABLE purchases(id INTEGER PRIMARY KEY, customer_id INTEGER, product_id INTEGER, qty INTEGER,
                       price REAL, bill_id INTEGER, bought_at TEXT DEFAULT (datetime('now','localtime')));
CREATE TABLE bills(id INTEGER PRIMARY KEY, customer_id INTEGER, total REAL,
                   status TEXT CHECK(status IN ('pending','paid','udhaar')),
                   created_at TEXT DEFAULT (datetime('now','localtime')));
CREATE TABLE bill_items(bill_id INTEGER, product_id INTEGER, qty INTEGER, price REAL);
CREATE TABLE udhaar_ledger(id INTEGER PRIMARY KEY, customer_id INTEGER, amount REAL,
                           type TEXT CHECK(type IN ('debit','credit')), bill_id INTEGER,
                           at TEXT DEFAULT (datetime('now','localtime')));
CREATE TABLE reorder_drafts(id INTEGER PRIMARY KEY, supplier_id INTEGER, message TEXT,
                            status TEXT CHECK(status IN ('draft','sent','received','cancelled')),
                            created_at TEXT DEFAULT (datetime('now','localtime')), sent_at TEXT, received_at TEXT);
CREATE TABLE reorder_items(draft_id INTEGER, product_id INTEGER, qty INTEGER);
CREATE TABLE stock_moves(id INTEGER PRIMARY KEY, product_id INTEGER, change INTEGER, reason TEXT, ref TEXT,
                         at TEXT DEFAULT (datetime('now','localtime')));
"""


def num(dataset_id: str) -> int:
    """P050 -> 50, CUST001 -> 1, SUP001 -> 1."""
    return int(re.sub(r"\D", "", dataset_id))


def load(name):
    with open(CSV_DIR / f"{name}.csv", newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def main():
    DB.parent.mkdir(exist_ok=True)
    try:
        DB.unlink(missing_ok=True)
    except PermissionError:  # Windows: the running app has the file open, so empty it in place instead
        with closing(sqlite3.connect(DB)) as old:
            tables = [r[0] for r in old.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
            old.executescript("".join(f"DROP TABLE IF EXISTS {t};" for t in tables if not t.startswith("sqlite_")))
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)

    for s in load("suppliers"):
        con.execute("INSERT INTO suppliers VALUES (?,?,?,?)", (
            num(s["supplier_id"]), s["name"], re.sub(r"\D", "", s["whatsapp"] or s["phone"]),
            ", ".join(c.strip() for c in s["categories"].split(";"))))

    products = load("products")
    for p in products:
        con.execute("INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?)", (
            num(p["product_id"]), p["name"], p["brand"], p["category"], p["unit"], float(p["price"]),
            int(p["stock"]), int(p["low_stock_threshold"]), num(p["supplier_id"])))

    con.executemany("INSERT INTO aliases VALUES (?,?)",
                    [(num(a["product_id"]), a["alias"].strip()) for a in load("aliases") if a["alias"].strip()])

    customers = load("customers")
    for c in customers:
        cid = num(c["customer_id"])
        notes = f"Prefers {c['preferred_language']}. {c['address']}."
        con.execute("INSERT INTO customers VALUES (?,?,?,?)", (cid, c["name"], c["phone"], notes))
        if float(c.get("khata_balance") or 0):
            con.execute("INSERT INTO udhaar_ledger(customer_id, amount, type) VALUES (?,?, 'debit')",
                        (cid, float(c["khata_balance"])))
    for it in load("purchase_history"):
        con.execute("INSERT INTO purchases(customer_id, product_id, qty, price, bought_at) VALUES (?,?,?,?,?)",
                    (num(it["customer_id"]), num(it["product_id"]), int(it["quantity"]), float(it["unit_price"]),
                     f"{it['date']} 10:00:00"))

    out = [p.strip() for p in os.environ.get("DEMO_OUT_OF_STOCK", "P003").split(",") if p.strip()]
    for pid in out:
        con.execute("UPDATE products SET stock = 0 WHERE id = ?", (num(pid),))

    con.commit()
    con.close()
    note = f" Demo out of stock: {', '.join(out)}." if out else ""
    print(f"Created {DB} with {len(products)} products and {len(customers)} customers.{note}")


if __name__ == "__main__":
    main()
