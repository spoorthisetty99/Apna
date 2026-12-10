"""customer-memory-mcp: who the customer is and what they usually buy."""
from mcp.server.fastmcp import FastMCP

from db import connect, rows

mcp = FastMCP("memory", log_level="WARNING")


@mcp.tool()
def identify_customer(name_or_phone: str) -> dict:
    """Look up a customer by name or phone number."""
    q = f"%{name_or_phone.strip()}%"
    with connect() as con:
        found = rows(con.execute(
            "SELECT id AS customer_id, name, phone, notes FROM customers WHERE name LIKE ? OR phone LIKE ?", (q, q)
        ))
    return {"customers": found}


@mcp.tool()
def get_purchase_history(customer_id: int, category: str = "", limit: int = 15) -> dict:
    """The customer's past purchases, newest first. Use it to resolve vague requests like
    'woh wala biscuit jo pichli baar liya tha' (the biscuit I bought last time).
    Optional category filter, e.g. 'biscuits', 'dairy', 'noodles'."""
    sql = (
        "SELECT p.id AS product_id, p.name, p.category, (p.stock > 0) AS in_stock, pu.qty, pu.price, "
        "date(pu.bought_at) AS date, strftime('%w', pu.bought_at) AS weekday "
        "FROM purchases pu JOIN products p ON p.id = pu.product_id WHERE pu.customer_id = ?"
    )
    args: list = [customer_id]
    if category and category.lower() not in ("all", "any", "*"):
        sql += " AND lower(p.category) LIKE ?"
        args.append(f"%{category.lower().rstrip('s')}%")
    sql += " ORDER BY pu.bought_at DESC LIMIT ?"
    args.append(limit)
    with connect() as con:
        hist = rows(con.execute(sql, args))
    names = {0: "Sunday", 1: "Monday", 2: "Tuesday", 3: "Wednesday", 4: "Thursday", 5: "Friday", 6: "Saturday"}
    for h in hist:
        h["weekday"] = names[int(h["weekday"])]
        h["in_stock"] = bool(h["in_stock"])
    return {"customer_id": customer_id, "purchases": hist}


@mcp.tool()
def get_usual_order(customer_id: int) -> dict:
    """Items this customer buys most often, with the weekday they usually buy them."""
    with connect() as con:
        usual = rows(con.execute(
            "SELECT p.id AS product_id, p.name, COUNT(*) AS times, "
            "CAST(ROUND(AVG(pu.qty)) AS INTEGER) AS usual_qty, "
            "(SELECT strftime('%w', bought_at) FROM purchases x WHERE x.customer_id = pu.customer_id "
            " AND x.product_id = pu.product_id GROUP BY 1 ORDER BY COUNT(*) DESC LIMIT 1) AS weekday "
            "FROM purchases pu JOIN products p ON p.id = pu.product_id WHERE pu.customer_id = ? "
            "GROUP BY p.id HAVING COUNT(*) >= 2 ORDER BY times DESC LIMIT 5",
            (customer_id,),
        ))
    names = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    for u in usual:
        u["usual_day"] = names[int(u.pop("weekday"))]
    return {"customer_id": customer_id, "usual": usual}


@mcp.tool()
def record_purchase(customer_id: int, items: list[dict], bill_id: int = 0) -> dict:
    """Remember what the customer bought. items = [{"product_id": 1, "qty": 2, "price": 14}, ...]"""
    with connect() as con:
        con.executemany(
            "INSERT INTO purchases(customer_id, product_id, qty, price, bill_id) VALUES (?, ?, ?, ?, ?)",
            [(customer_id, int(i["product_id"]), int(i["qty"]), float(i.get("price", 0)), bill_id or None)
             for i in items],
        )
    return {"ok": True, "recorded": len(items)}


@mcp.tool()
def list_customers() -> dict:
    """All known customers (owner only)."""
    with connect() as con:
        return {"customers": rows(con.execute("SELECT id AS customer_id, name, phone, notes FROM customers"))}



@mcp.tool()
def add_customer(name: str, phone: str, preferred_language: str = "Hinglish") -> dict:
    """Register a new customer (first visit at the kiosk). Returns the existing customer if the phone is known."""
    digits = "".join(ch for ch in phone if ch.isdigit())
    if not 4 <= len(digits) <= 15 or not name.strip():
        return {"ok": False, "error": "need a name and a phone number with 4 to 15 digits"}
    digits = digits[-10:] if len(digits) >= 10 else digits
    with connect() as con:
        for c in rows(con.execute("SELECT id AS customer_id, name, phone FROM customers")):
            if "".join(ch for ch in (c["phone"] or "") if ch.isdigit()).endswith(digits):
                return {"ok": True, "existing": True, **c}
        formatted_phone = f"+91-{digits[:5]}-{digits[5:]}" if len(digits) == 10 else f"+91-{digits}"
        cid = con.execute("INSERT INTO customers(name, phone, notes) VALUES (?, ?, ?)",
                          (name.strip().title(), formatted_phone,
                           f"Prefers {preferred_language}. New customer from the kiosk.")).lastrowid
    return {"ok": True, "existing": False, "customer_id": cid, "name": name.strip().title()}

if __name__ == "__main__":
    mcp.run()
