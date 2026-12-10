"""supplier-mcp: suppliers, reorder suggestions, reorder message drafts."""
import os

from mcp.server.fastmcp import FastMCP

from db import connect, rows

mcp = FastMCP("supplier", log_level="WARNING")

SHOP_NAME = os.environ.get("SHOP_NAME", "Kirana Store")


@mcp.tool()
def list_suppliers() -> dict:
    """All suppliers with their phone numbers and categories."""
    with connect() as con:
        return {"suppliers": rows(con.execute("SELECT id AS supplier_id, name, phone, categories FROM suppliers"))}


def _suggest_qty(stock: int, low_at: int) -> int:
    target = max(low_at * 4, 12)
    return max(target - stock, 6)


@mcp.tool()
def draft_reorder_message(product_ids: list[int]) -> dict:
    """Draft Hinglish reorder messages for these products, one per supplier.
    Drafts are saved and must be approved by the owner before sending."""
    with connect() as con:
        by_supplier: dict[int, list[dict]] = {}
        for pid in product_ids:
            p = con.execute(
                "SELECT id, name, stock, low_stock_at, supplier_id FROM products WHERE id = ?", (int(pid),)
            ).fetchone()
            if p and p["supplier_id"]:
                by_supplier.setdefault(p["supplier_id"], []).append(
                    {"product_id": p["id"], "name": p["name"], "qty": _suggest_qty(p["stock"], p["low_stock_at"])}
                )
        drafts = []
        for sid, items in by_supplier.items():
            s = con.execute("SELECT name, phone FROM suppliers WHERE id = ?", (sid,)).fetchone()
            lines = "\n".join(f"- {i['name']} x {i['qty']}" for i in items)
            text = (f"Namaste {s['name']} ji,\nKal tak yeh maal bhej dijiye:\n{lines}\n"
                    f"Dhanyavaad,\n{SHOP_NAME}")
            draft_id = con.execute(
                "INSERT INTO reorder_drafts(supplier_id, message, status) VALUES (?, ?, 'draft')", (sid, text)
            ).lastrowid
            con.executemany("INSERT INTO reorder_items(draft_id, product_id, qty) VALUES (?, ?, ?)",
                            [(draft_id, i["product_id"], i["qty"]) for i in items])
            drafts.append({"draft_id": draft_id, "supplier": s["name"], "items": items, "message": text})
    return {"drafts": drafts}


@mcp.tool()
def list_drafts(status: str = "draft") -> dict:
    """Reorder drafts by status: draft, sent or cancelled."""
    with connect() as con:
        return {"drafts": rows(con.execute(
            "SELECT d.id AS draft_id, s.name AS supplier, d.message, d.status FROM reorder_drafts d "
            "JOIN suppliers s ON s.id = d.supplier_id WHERE d.status = ? ORDER BY d.id DESC", (status,)
        ))}


@mcp.tool()
def send_reorder(draft_id: int) -> dict:
    """Mark a draft as sent. Requires owner approval."""
    with connect() as con:
        d = con.execute(
            "SELECT d.message, s.phone, s.name FROM reorder_drafts d JOIN suppliers s ON s.id = d.supplier_id "
            "WHERE d.id = ? AND d.status = 'draft'", (draft_id,)
        ).fetchone()
        if not d:
            return {"ok": False, "error": "no open draft with that id"}
        con.execute("UPDATE reorder_drafts SET status = 'sent', sent_at = datetime('now','localtime') WHERE id = ?",
                    (draft_id,))
    return {"ok": True, "supplier": d["name"]}


@mcp.tool()
def cancel_reorder(draft_id: int) -> dict:
    """Cancel a draft the owner rejected, so the products can be reordered later."""
    with connect() as con:
        cur = con.execute("UPDATE reorder_drafts SET status = 'cancelled' WHERE id = ? AND status = 'draft'", (draft_id,))
    return {"ok": cur.rowcount == 1}


@mcp.tool()
def list_orders(status: str = "") -> dict:
    """Supplier orders with their items: status draft (awaiting approval), sent (on the way), received or cancelled.
    Empty status = all, newest first (owner only)."""
    sql = ("SELECT d.id AS order_id, s.name AS supplier, s.phone, d.status, d.message, d.created_at, d.sent_at, "
           "d.received_at FROM reorder_drafts d JOIN suppliers s ON s.id = d.supplier_id")
    args = []
    if status:
        sql += " WHERE d.status = ?"
        args.append(status)
    with connect() as con:
        orders = rows(con.execute(sql + " ORDER BY d.id DESC", args))
        for o in orders:
            o["items"] = rows(con.execute(
                "SELECT i.product_id, p.name, i.qty, p.stock FROM reorder_items i JOIN products p ON p.id = i.product_id "
                "WHERE i.draft_id = ?", (o["order_id"],)))
    return {"orders": orders}


@mcp.tool()
def receive_order(order_id: int) -> dict:
    """The supplier delivered: add every item of a sent order to stock and mark it received (owner only)."""
    with connect() as con:
        d = con.execute("SELECT status FROM reorder_drafts WHERE id = ?", (order_id,)).fetchone()
        if not d or d["status"] != "sent":
            return {"ok": False, "error": "only a sent order can be received"}
        items = rows(con.execute("SELECT product_id, qty FROM reorder_items WHERE draft_id = ?", (order_id,)))
        for i in items:
            con.execute("UPDATE products SET stock = stock + ? WHERE id = ?", (i["qty"], i["product_id"]))
            con.execute("INSERT INTO stock_moves(product_id, change, reason, ref) VALUES (?, ?, 'restock', ?)",
                        (i["product_id"], i["qty"], f"supplier order {order_id}"))
        con.execute("UPDATE reorder_drafts SET status = 'received', received_at = datetime('now','localtime') "
                    "WHERE id = ?", (order_id,))
    return {"ok": True, "order_id": order_id, "received": items}


if __name__ == "__main__":
    mcp.run()
