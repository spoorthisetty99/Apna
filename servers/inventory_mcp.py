"""inventory-mcp: products, Hinglish aliases, stock, substitutes."""
import difflib

from mcp.server.fastmcp import FastMCP

from db import connect, rows

mcp = FastMCP("inventory", log_level="WARNING")


def _search_keys(con) -> list[tuple[str, dict]]:
    """(lowercase key, product) pairs: every alias, product name and brand."""
    keys = []
    products = {r["id"]: dict(r) for r in con.execute("SELECT id, name, brand, price, unit, stock FROM products")}
    for p in products.values():
        keys.append((p["name"].lower(), p))
        keys.append((p["brand"].lower(), p))
    for r in con.execute("SELECT product_id, alias FROM aliases"):
        keys.append((r["alias"].lower(), products[r["product_id"]]))
    return keys


@mcp.tool()
def search_product(query: str) -> dict:
    """Find products by name, brand or Hinglish/Hindi alias, e.g. 'doodh', 'Parle wala', 'दूध', 'maggi'.
    Returns up to 5 matches with product_id, name, price and in_stock (true/false)."""
    q = query.lower().strip()
    with connect() as con:
        keys = _search_keys(con)
    hits = [p for k, p in keys if q and (q == k or q in k or (len(k) >= 4 and k in q))]
    if not hits:
        close = set(difflib.get_close_matches(q, [k for k, _ in keys], n=5, cutoff=0.6))
        hits = [p for k, p in keys if k in close]
    seen, results = set(), []
    for p in hits:
        if p["id"] not in seen:
            seen.add(p["id"])
            results.append({"product_id": p["id"], "name": p["name"], "price": p["price"],
                            "unit": p["unit"], "in_stock": p["stock"] > 0})
    return {"query": query, "results": results[:5]}


@mcp.tool()
def get_order_catalog() -> dict:
    """Small product catalog for grounding customer order understanding."""
    with connect() as con:
        products = rows(con.execute(
            "SELECT p.id AS product_id, p.name, p.brand, p.category, p.price, "
            "COALESCE(GROUP_CONCAT(a.alias, '|'), '') AS aliases "
            "FROM products p LEFT JOIN aliases a ON a.product_id = p.id "
            "GROUP BY p.id ORDER BY p.name"
        ))
    return {"products": products}


@mcp.tool()
def is_available(product_id: int, qty: int = 1) -> dict:
    """Check whether a product can be sold in this quantity. Does not reveal the stock count."""
    with connect() as con:
        r = con.execute("SELECT name, stock FROM products WHERE id = ?", (product_id,)).fetchone()
    if not r:
        return {"error": f"unknown product_id {product_id}"}
    return {"product_id": product_id, "name": r["name"], "available": r["stock"] >= qty}


@mcp.tool()
def check_items(items: list[dict]) -> dict:
    """Check a whole order at once. items = [{"product_id": 1, "qty": 2}, ...].
    For each item returns available true/false; unavailable items include real substitutes to offer."""
    out = []
    with connect() as con:
        for it in items:
            pid, qty = int(it["product_id"]), int(it.get("qty", 1))
            r = con.execute("SELECT name, price, stock FROM products WHERE id = ?", (pid,)).fetchone()
            if not r:
                out.append({"product_id": pid, "error": "unknown product"})
                continue
            entry = {"product_id": pid, "name": r["name"], "qty": qty, "price": r["price"],
                     "available": r["stock"] >= qty}
            if not entry["available"]:
                entry["substitutes"] = find_substitutes(pid)["substitutes"]
            out.append(entry)
    return {"items": out, "all_available": all(i.get("available") for i in out)}


@mcp.tool()
def get_stock_level(product_id: int) -> dict:
    """Exact stock count and reorder level of a product (owner only)."""
    with connect() as con:
        r = con.execute(
            "SELECT id AS product_id, name, stock, low_stock_at FROM products WHERE id = ?", (product_id,)
        ).fetchone()
    return dict(r) if r else {"error": f"unknown product_id {product_id}"}


@mcp.tool()
def find_substitutes(product_id: int) -> dict:
    """In-stock products from the same category as product_id: same brand first (Good Day -> Bourbon, not chips),
    then closest in price."""
    with connect() as con:
        subs = rows(con.execute(
            "SELECT s.id AS product_id, s.name, s.price FROM products p "
            "JOIN products s ON s.category = p.category AND s.id != p.id "
            "WHERE p.id = ? AND s.stock > 0 ORDER BY s.brand = p.brand DESC, ABS(s.price - p.price) LIMIT 3",
            (product_id,),
        ))
    return {"for_product_id": product_id, "substitutes": subs}


@mcp.tool()
def commit_order(items: list[dict], ref: str = "") -> dict:
    """Reduce stock for a confirmed order. items = [{"product_id": 1, "qty": 2}, ...].
    All-or-nothing: if any item is short, nothing changes."""
    with connect() as con:
        for it in items:
            pid, qty = int(it["product_id"]), int(it["qty"])
            cur = con.execute(
                "UPDATE products SET stock = stock - ? WHERE id = ? AND stock >= ?", (qty, pid, qty)
            )
            if cur.rowcount == 0:
                con.rollback()
                return {"ok": False, "short_product_id": pid}
            con.execute(
                "INSERT INTO stock_moves(product_id, change, reason, ref) VALUES (?, ?, 'sale', ?)",
                (pid, -qty, ref),
            )
    return {"ok": True}


@mcp.tool()
def add_stock(product_id: int, qty: int) -> dict:
    """Add delivered stock for a product (owner only)."""
    with connect() as con:
        cur = con.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (qty, product_id))
        if cur.rowcount == 0:
            return {"error": f"unknown product_id {product_id}"}
        con.execute(
            "INSERT INTO stock_moves(product_id, change, reason) VALUES (?, ?, 'restock')", (product_id, qty)
        )
    return get_stock_level(product_id)


@mcp.tool()
def update_price(product_id: int, price: float) -> dict:
    """Change the selling price of a product (owner only)."""
    with connect() as con:
        cur = con.execute("UPDATE products SET price = ? WHERE id = ?", (price, product_id))
    return {"ok": cur.rowcount == 1, "product_id": product_id, "price": price}


@mcp.tool()
def get_low_stock() -> dict:
    """Products at or below their reorder level, out-of-stock first."""
    with connect() as con:
        items = rows(con.execute(
            "SELECT id AS product_id, name, stock, low_stock_at FROM products "
            "WHERE stock <= low_stock_at ORDER BY stock, name"
        ))
    return {"low_stock": items}


@mcp.tool()
def list_products() -> dict:
    """All products with price and stock (owner only)."""
    with connect() as con:
        items = rows(con.execute(
            "SELECT id AS product_id, name, category, price, stock, low_stock_at FROM products ORDER BY category, name"
        ))
    return {"products": items}


@mcp.tool()
def get_demand(days: int = 7) -> dict:
    """Units sold per product in the last `days` days, current stock, the latest restock and how long after it the
    first sale came (owner only)."""
    with connect() as con:
        items = rows(con.execute(
            "SELECT p.id AS product_id, p.name, p.category, p.stock, p.low_stock_at, "
            "COALESCE((SELECT SUM(qty) FROM purchases pu WHERE pu.product_id = p.id "
            "          AND pu.bought_at >= datetime('now', 'localtime', ?)), 0) AS units, "
            "(SELECT MAX(at) FROM stock_moves m WHERE m.product_id = p.id AND m.reason = 'restock') AS restocked_at, "
            "(SELECT change FROM stock_moves m WHERE m.product_id = p.id AND m.reason = 'restock' "
            "   ORDER BY at DESC LIMIT 1) AS received "
            "FROM products p ORDER BY units DESC, p.name", (f"-{int(days)} days",)
        ))
        for it in items:
            it["first_sale_at"] = None
            it["sold_since_restock"] = 0
            if it["restocked_at"]:
                r = con.execute(
                    "SELECT MIN(bought_at) AS first, COALESCE(SUM(qty), 0) AS sold FROM purchases "
                    "WHERE product_id = ? AND bought_at >= ?", (it["product_id"], it["restocked_at"])
                ).fetchone()
                it["first_sale_at"], it["sold_since_restock"] = r["first"], r["sold"]
    return {"days": days, "products": items}


@mcp.resource("inventory://low-stock")
def low_stock_resource() -> str:
    """Live low-stock list."""
    return "\n".join(f"{p['name']}: {p['stock']}" for p in get_low_stock()["low_stock"]) or "Nothing low"


if __name__ == "__main__":
    mcp.run()
