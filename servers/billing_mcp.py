"""billing-mcp: bills, UPI payment links, udhaar (credit) ledger."""
import os
from urllib.parse import quote

from mcp.server.fastmcp import FastMCP

from db import connect, rows

mcp = FastMCP("billing", log_level="WARNING")

SHOP_UPI_ID = os.environ.get("SHOP_UPI_ID", "shop@demo")
SHOP_NAME = os.environ.get("SHOP_NAME", "Kirana Store")


def _upi_link(amount: float, bill_id: int) -> str:
    return (
        f"upi://pay?pa={quote(SHOP_UPI_ID)}&pn={quote(SHOP_NAME)}"
        f"&am={amount:.2f}&cu=INR&tn={quote(f'Bill {bill_id}')}"
    )


@mcp.tool()
def create_bill(customer_id: int, items: list[dict]) -> dict:
    """Create a bill. items = [{"product_id": 1, "qty": 2}, ...].
    Prices always come from the shop's price list, never from the request."""
    if not items:
        return {"error": "no items"}
    with connect() as con:
        lines = []
        for it in items:
            pid, qty = int(it["product_id"]), int(it.get("qty", 1))
            p = con.execute("SELECT name, price, stock FROM products WHERE id = ?", (pid,)).fetchone()
            if not p:
                return {"error": f"unknown product_id {pid}"}
            if p["stock"] < qty:
                return {"error": f"{p['name']} is out of stock (product_id {pid}). "
                                 "Call inventory__find_substitutes and ask the customer first."}
            lines.append({"product_id": pid, "name": p["name"], "qty": qty,
                          "price": p["price"], "amount": round(p["price"] * qty, 2)})
        total = round(sum(l["amount"] for l in lines), 2)
        bill_id = con.execute(
            "INSERT INTO bills(customer_id, total, status) VALUES (?, ?, 'pending')", (customer_id, total)
        ).lastrowid
        con.executemany(
            "INSERT INTO bill_items(bill_id, product_id, qty, price) VALUES (?, ?, ?, ?)",
            [(bill_id, l["product_id"], l["qty"], l["price"]) for l in lines],
        )
    return {"bill_id": bill_id, "customer_id": customer_id, "lines": lines,
            "total": total, "upi_link": _upi_link(total, bill_id)}


@mcp.tool()
def get_bill(bill_id: int) -> dict:
    """Bill with its lines and status."""
    with connect() as con:
        b = con.execute("SELECT * FROM bills WHERE id = ?", (bill_id,)).fetchone()
        if not b:
            return {"error": f"unknown bill_id {bill_id}"}
        lines = rows(con.execute(
            "SELECT bi.product_id, p.name, bi.qty, bi.price FROM bill_items bi "
            "JOIN products p ON p.id = bi.product_id WHERE bi.bill_id = ?", (bill_id,)
        ))
    return {**dict(b), "lines": lines}


@mcp.tool()
def remove_bill_item(customer_id: int, bill_id: int, product_id: int) -> dict:
    """Remove one product line from a customer's unpaid bill and reverse its sale records."""
    with connect() as con:
        bill = con.execute("SELECT customer_id, status FROM bills WHERE id = ?", (bill_id,)).fetchone()
        if not bill or bill["customer_id"] != customer_id:
            return {"ok": False, "error": "bill not found for this customer"}
        if bill["status"] != "pending":
            return {"ok": False, "error": "only unpaid bills can be changed"}
        item = con.execute(
            "SELECT rowid AS rid, qty FROM bill_items WHERE bill_id = ? AND product_id = ? ORDER BY rowid LIMIT 1",
            (bill_id, product_id),
        ).fetchone()
        if not item:
            return {"ok": False, "error": "item is not on this bill"}
        purchase = con.execute(
            "SELECT rowid AS rid, qty FROM purchases WHERE bill_id = ? AND product_id = ? AND qty = ? ORDER BY rowid LIMIT 1",
            (bill_id, product_id, item["qty"]),
        ).fetchone()
        if purchase:
            con.execute("DELETE FROM purchases WHERE rowid = ?", (purchase["rid"],))
            con.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (purchase["qty"], product_id))
            con.execute(
                "INSERT INTO stock_moves(product_id, change, reason, ref) VALUES (?, ?, 'sale reversal', ?)",
                (product_id, purchase["qty"], f"bill {bill_id} item removed"),
            )
        con.execute("DELETE FROM bill_items WHERE rowid = ?", (item["rid"],))
        remaining = con.execute("SELECT COUNT(*) AS count FROM bill_items WHERE bill_id = ?", (bill_id,)).fetchone()["count"]
        if not remaining:
            con.execute("DELETE FROM bills WHERE id = ?", (bill_id,))
            return {"ok": True, "cancelled": True, "bill_id": bill_id}
        total = con.execute(
            "SELECT ROUND(COALESCE(SUM(qty * price), 0), 2) AS total FROM bill_items WHERE bill_id = ?",
            (bill_id,),
        ).fetchone()["total"]
        con.execute("UPDATE bills SET total = ? WHERE id = ?", (total, bill_id))
        lines = rows(con.execute(
            "SELECT bi.product_id, p.name, bi.qty, bi.price, ROUND(bi.qty * bi.price, 2) AS amount "
            "FROM bill_items bi JOIN products p ON p.id = bi.product_id "
            "WHERE bi.bill_id = ? ORDER BY bi.rowid", (bill_id,),
        ))
    return {"ok": True, "cancelled": False, "bill_id": bill_id, "customer_id": customer_id,
            "total": total, "lines": lines, "upi_link": _upi_link(total, bill_id)}


@mcp.tool()
def mark_paid(bill_id: int) -> dict:
    """Mark a bill as paid (UPI or cash)."""
    with connect() as con:
        cur = con.execute("UPDATE bills SET status = 'paid' WHERE id = ? AND status = 'pending'", (bill_id,))
    return {"ok": cur.rowcount == 1, "bill_id": bill_id}


@mcp.tool()
def add_udhaar(customer_id: int, bill_id: int) -> dict:
    """Put a pending bill on the customer's credit (udhaar) account."""
    with connect() as con:
        b = con.execute(
            "SELECT total FROM bills WHERE id = ? AND customer_id = ? AND status = 'pending'",
            (bill_id, customer_id),
        ).fetchone()
        if not b:
            return {"ok": False, "error": "no pending bill for this customer"}
        con.execute("UPDATE bills SET status = 'udhaar' WHERE id = ?", (bill_id,))
        con.execute(
            "INSERT INTO udhaar_ledger(customer_id, amount, type, bill_id) VALUES (?, ?, 'debit', ?)",
            (customer_id, b["total"], bill_id),
        )
    return {"ok": True, **get_udhaar_balance(customer_id)}


@mcp.tool()
def get_udhaar_balance(customer_id: int) -> dict:
    """How much the customer owes on credit."""
    with connect() as con:
        r = con.execute(
            "SELECT COALESCE(SUM(CASE type WHEN 'debit' THEN amount ELSE -amount END), 0) AS due "
            "FROM udhaar_ledger WHERE customer_id = ?", (customer_id,)
        ).fetchone()
    return {"customer_id": customer_id, "udhaar_due": round(r["due"], 2)}


@mcp.tool()
def settle_udhaar(customer_id: int, amount: float) -> dict:
    """Record a credit repayment (owner only)."""
    with connect() as con:
        con.execute(
            "INSERT INTO udhaar_ledger(customer_id, amount, type) VALUES (?, ?, 'credit')", (customer_id, amount)
        )
    return get_udhaar_balance(customer_id)


@mcp.tool()
def list_recent_bills(limit: int = 10) -> dict:
    """Latest bills across all customers (owner only)."""
    with connect() as con:
        bills = rows(con.execute(
            "SELECT b.id AS bill_id, c.name AS customer, b.total, b.status, b.created_at FROM bills b "
            "JOIN customers c ON c.id = b.customer_id ORDER BY b.id DESC LIMIT ?", (limit,)
        ))
    return {"bills": bills}


if __name__ == "__main__":
    mcp.run()
