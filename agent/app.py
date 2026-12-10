"""FastAPI app: customer screen, owner screen, and the backend steps that never depend on the LLM."""
import io
import itertools
import os
import re
import subprocess
import sys
import threading
from contextlib import asynccontextmanager

import qrcode
import qrcode.image.svg
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent.hub import ROOT, Hub
from agent.loop import _chat, _clean, _describe, run_turn, system_prompt
from agent.orders import NOT_PRODUCTS, OrderFlow
from agent.i18n import instruction, translate
from agent.voice import transcribe, warm_up

hub = Hub()
sessions: dict[str, list] = {}


class Approvals:
    """Actions waiting for the owner's button."""

    def __init__(self):
        self.items: list[dict] = []
        self._ids = itertools.count(1)

    def add(self, **item) -> dict:
        item = {"id": next(self._ids), "status": "pending", **item}
        self.items.append(item)
        return item

    def queue_tool(self, tool: str, args: dict, requested_by: str, title: str = "", detail: str = "") -> dict:
        return self.add(kind="tool", tool=tool, args=args, title=title or f"{tool} requested by {requested_by}",
                        detail=detail)

    def get(self, approval_id: int) -> dict:
        for item in self.items:
            if item["id"] == approval_id:
                return item
        raise HTTPException(404, "unknown approval")


approvals = Approvals()
orders = OrderFlow(hub)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await hub.start()
    print(f"Connected {len(hub.sessions)} MCP servers with {len(hub.tools)} tools.")
    for o in (await hub.call("supplier__list_orders", {"status": "draft"}, log=False))["orders"]:
        queue_reorder(o["order_id"], o["supplier"], o["message"], o["items"])
    threading.Thread(target=warm_up, daemon=True).start()  # load Whisper without delaying startup
    yield
    await hub.close()


app = FastAPI(lifespan=lifespan)
WEB = ROOT / "web"
UI = WEB / "app"  # the "apna" frontend: owner dashboard + customer chat
app.mount("/static", StaticFiles(directory=WEB), name="static")
for folder in ("css", "js", "images"):
    app.mount(f"/{folder}", StaticFiles(directory=UI / folder), name=folder)

NO_CACHE = {"Cache-Control": "no-store"}  # always serve the latest page while you edit it


@app.get("/")
@app.get("/owner")
@app.get("/index.html")
def owner_page():
    return FileResponse(UI / "index.html", headers=NO_CACHE)


@app.get("/customer")
@app.get("/customer.html")
def customer_page():
    return FileResponse(UI / "customer.html", headers=NO_CACHE)


# The first, plain screens: still handy for debugging (they show every MCP call).
@app.get("/classic/customer")
def classic_customer_page():
    return FileResponse(WEB / "customer.html", headers=NO_CACHE)


@app.get("/classic/owner")
def classic_owner_page():
    return FileResponse(WEB / "owner.html", headers=NO_CACHE)


class SessionIn(BaseModel):
    customer_id: int


@app.post("/api/session/end")
async def end_session(body: SessionIn):
    """Kiosk walked away from (✕ or idle): forget the chat so the next visit starts fresh.
    An unpaid bill stays in billing as 'pending' for the owner to see."""
    sessions.pop(f"customer:{body.customer_id}", None)
    orders.state.pop(body.customer_id, None)
    return {"ok": True}


class NewCustomerIn(BaseModel):
    name: str
    phone: str
    language: str = "Hinglish"


@app.post("/api/customers")
async def add_customer(body: NewCustomerIn):
    """Kiosk: an unknown phone number registers a new customer."""
    r = await hub.call("memory__add_customer",
                       {"name": body.name, "phone": body.phone, "preferred_language": body.language}, actor="kiosk")
    if not r.get("ok"):
        raise HTTPException(400, r.get("error", "could not add customer"))
    return r


@app.get("/api/identify")
async def identify(q: str):
    """Kiosk sign-in: find a customer by phone number (last digits are enough) or name."""
    q = q.strip()
    digits = re.sub(r"\D", "", q)
    if len(digits) >= 4:  # phones are stored as +91-99000-11101: compare digits only
        everyone = (await hub.call("memory__list_customers", {}, actor="kiosk"))["customers"]
        found = [c for c in everyone if digits in re.sub(r"\D", "", c.get("phone") or "")]
    elif len(q) >= 3:
        found = (await hub.call("memory__identify_customer", {"name_or_phone": q}, actor="kiosk"))["customers"]
    else:
        raise HTTPException(400, "type at least 3 letters or 4 digits")
    return {"customers": [{"customer_id": c["customer_id"], "name": c["name"]} for c in found][:5]}


@app.get("/api/config")
def config():
    return {"shop": os.environ.get("SHOP_NAME", "Kirana Store"), "location": os.environ.get("SHOP_LOCATION", "")}


@app.get("/api/dashboard")
async def dashboard():
    """Owner overview: today's orders and sales, low stock, recent bills, customers, pending approvals."""
    from datetime import date
    bills = (await hub.call("billing__list_recent_bills", {"limit": 500}, log=False))["bills"]
    today = [b for b in bills if str(b["created_at"]).startswith(date.today().isoformat())]
    low = (await hub.call("inventory__get_low_stock", {}, log=False))["low_stock"]
    customers = (await hub.call("memory__list_customers", {}, log=False))["customers"]
    on_order = await products_on_order()
    return {
        "orders_today": len(today),
        "sales_today": sum(b["total"] for b in today if b["status"] in ("paid", "udhaar")),
        "udhaar_today": sum(b["total"] for b in today if b["status"] == "udhaar"),
        "low_stock": [{**p, "order_status": on_order.get(p["product_id"])} for p in low],
        "orders_on_the_way": len((await hub.call("supplier__list_orders", {"status": "sent"}, log=False))["orders"]),
        "recent_bills": bills[:6],
        "customers": len(customers),
        "pending_approvals": sum(1 for a in approvals.items if a["status"] == "pending"),
    }


@app.get("/api/today")
async def today_bills():
    """Every bill created today with its items, for the overview cards' detail panels."""
    from datetime import date
    bills = (await hub.call("billing__list_recent_bills", {"limit": 500}, log=False))["bills"]
    out = []
    for b in bills:
        if str(b["created_at"]).startswith(date.today().isoformat()):
            full = await hub.call("billing__get_bill", {"bill_id": b["bill_id"]}, log=False)
            out.append({**b, "lines": full.get("lines", [])})
    return {"bills": out}


@app.get("/api/products")
async def products():
    data = await hub.call("inventory__list_products", {}, log=False)
    on_order = await products_on_order()
    for p in data["products"]:
        p["order_status"] = on_order.get(p["product_id"])  # None, 'draft' or 'sent'
    return data


@app.get("/api/demand")
async def demand(days: int = 7):
    return await hub.call("inventory__get_demand", {"days": days}, log=False)


@app.get("/api/customers/{customer_id}/history")
async def customer_history(customer_id: int):
    hist = await hub.call("memory__get_purchase_history", {"customer_id": customer_id, "limit": 40}, log=False)
    due = await hub.call("billing__get_udhaar_balance", {"customer_id": customer_id}, log=False)
    return {**hist, "udhaar_due": due.get("udhaar_due", 0)}


@app.get("/api/udhaar")
async def udhaar_ledger():
    rows = []
    for c in (await hub.call("memory__list_customers", {}, log=False))["customers"]:
        due = await hub.call("billing__get_udhaar_balance", {"customer_id": c["customer_id"]}, log=False)
        rows.append({"customer_id": c["customer_id"], "name": c["name"], "udhaar_due": due.get("udhaar_due", 0)})
    return {"customers": rows}


class AmountIn(BaseModel):
    amount: float


@app.post("/api/udhaar/{customer_id}/settle")
async def settle(customer_id: int, body: AmountIn):
    """Owner records a repayment (the dashboard button is the owner acting, so no approval card)."""
    if body.amount <= 0:
        raise HTTPException(400, "amount must be positive")
    return await hub.call("billing__settle_udhaar", {"customer_id": customer_id, "amount": body.amount}, actor="owner")


class QtyIn(BaseModel):
    qty: int


@app.post("/api/products/{product_id}/restock")
async def restock(product_id: int, body: QtyIn):
    if body.qty <= 0:
        raise HTTPException(400, "qty must be positive")
    return await hub.call("inventory__add_stock", {"product_id": product_id, "qty": body.qty}, actor="owner")


class ReorderIn(BaseModel):
    product_id: int


@app.post("/api/reorder")
async def reorder(body: ReorderIn):
    """Draft a supplier message for one product and put it in Approvals (reuses a pending draft if there is one)."""
    for a in approvals.items:
        if a["status"] == "pending" and a.get("kind") == "reorder" and body.product_id in a.get("product_ids", []):
            return a
    if (await products_on_order()).get(body.product_id) == "sent":
        raise HTTPException(409, "Already ordered from the supplier. Mark it received in Supplier orders when it arrives.")
    drafts = (await hub.call("supplier__draft_reorder_message", {"product_ids": [body.product_id]}, actor="owner"))
    if not drafts.get("drafts"):
        raise HTTPException(404, "no supplier for this product")
    d = drafts["drafts"][0]
    return queue_reorder(d["draft_id"], d["supplier"], d["message"], d["items"])


@app.get("/api/orders")
async def supplier_orders():
    return await hub.call("supplier__list_orders", {}, log=False)


@app.post("/api/orders/{order_id}/receive")
async def receive_supplier_order(order_id: int):
    """The delivery arrived: stock goes up for every item on the order."""
    result = await hub.call("supplier__receive_order", {"order_id": order_id}, actor="owner")
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "could not receive"))
    return result


@app.get("/api/customers")
async def customers():
    return await hub.call("memory__list_customers", {}, log=False)


class ChatIn(BaseModel):
    role: str  # "customer" or "owner"
    text: str
    customer_id: int | None = None
    lang: str = "hinglish"  # kiosk language: hinglish, english or hindi


async def _user(body: ChatIn) -> dict:
    if body.role == "owner":
        return {"role": "owner", "name": "Owner"}
    found = await hub.call("memory__list_customers", {}, log=False)
    match = [c for c in found["customers"] if c["customer_id"] == body.customer_id]
    if not match:
        raise HTTPException(400, "pick a customer first")
    return {"role": "customer", "customer_id": body.customer_id, "name": match[0]["name"]}


async def after_bill(bill: dict, customer_id: int):
    """Deterministic steps after a bill: update stock, remember the purchase, flag low stock, draft reorders."""
    items = [{"product_id": l["product_id"], "qty": l["qty"], "price": l["price"]} for l in bill["lines"]]
    stock = await hub.call("inventory__commit_order", {"items": items, "ref": f"bill {bill['bill_id']}"}, actor="backend")
    if not stock.get("ok"):
        return
    await hub.call("memory__record_purchase",
                   {"customer_id": customer_id, "items": items, "bill_id": bill["bill_id"]}, actor="backend")
    low = (await hub.call("inventory__get_low_stock", {}, actor="backend"))["low_stock"]
    already = await products_on_order()
    sold = {i["product_id"] for i in items}
    new_low = [p["product_id"] for p in low if p["product_id"] in sold and p["product_id"] not in already]
    if not new_low:
        return
    for pid in new_low:  # one order per product: the owner approves (or rejects) each item on its own
        drafts = await hub.call("supplier__draft_reorder_message", {"product_ids": [pid]}, actor="backend")
        for d in drafts.get("drafts", []):
            queue_reorder(d["draft_id"], d["supplier"], d["message"], d["items"], auto=True)


def queue_reorder(draft_id: int, supplier: str, message: str, items: list[dict], auto: bool = False) -> dict:
    names = ", ".join(f"{i['name']} × {i['qty']}" for i in items)
    return approvals.add(kind="reorder", tool="supplier__send_reorder", args={"draft_id": draft_id},
                         product_ids=[i["product_id"] for i in items], supplier=supplier, products=names, auto=auto,
                         title=f"Reorder {names}", detail=message)


async def withdraw_stale_reorders():
    """After a cancelled bill puts stock back, drop automatic reorder cards for items that are no longer low."""
    low = {p["product_id"] for p in (await hub.call("inventory__get_low_stock", {}, log=False))["low_stock"]}
    for a in approvals.items:
        if a["status"] == "pending" and a.get("auto") and not set(a.get("product_ids", [])) & low:
            a["status"] = "withdrawn"
            await hub.call("supplier__cancel_reorder", a["args"], actor="backend")


async def products_on_order() -> dict[int, str]:
    """product_id -> 'draft' (waiting for the owner's approval) or 'sent' (on the way from the supplier)."""
    out: dict[int, str] = {}
    for o in (await hub.call("supplier__list_orders", {}, log=False))["orders"]:
        if o["status"] in ("draft", "sent"):
            for i in o["items"]:
                out.setdefault(i["product_id"], o["status"])
    return out


LOW_STOCK_QUESTION = re.compile(r"khatam|low stock|kam ho|stock kam|reorder|kya.*bachaa?|out of stock", re.I)
STOCK_QUESTION = re.compile(r"\b(kitne|kitna|kitni)\b.*\b(bache|bacha|bachi|stock|pieces|packet)\b|\bstock\b", re.I)
STOCK_SKIP = {"kitne", "kitna", "kitni", "bache", "bacha", "bachi", "stock", "hai", "mein", "abhi"}


async def owner_stock_answer(text: str) -> str | None:
    """'Maggi kitne bache hai?': exact stock from the database, never a model guess."""
    if not STOCK_QUESTION.search(text) or re.search(r"\b(price|rate|daam|add|kar do|badha)\b", text, re.I):
        return None
    if re.search(r"\b(sabse|kaunsa|kaun sa|konsa|which|cheapest|sasta|mehenga|zyada|kam se kam|compare)\b", text, re.I):
        return None
    for word in re.findall(r"[a-z\u0900-\u097f]{3,}", text.lower()):
        if word in NOT_PRODUCTS or word in STOCK_SKIP:
            continue
        hits = (await hub.call("inventory__search_product", {"query": word}, actor="owner"))["results"]
        if hits:
            p = await hub.call("inventory__get_stock_level", {"product_id": hits[0]["product_id"]}, actor="owner")
            return f"{p['name']}: {p['stock']} bache hain (reorder level {p['low_stock_at']})."
    return None


PRICE_CHANGE = re.compile(r"^(?P<what>.+?)\s+(?:ka|ki|ke)\s+(?:price|rate|daam)\s+(?:rs\.?\s*|₹\s*)?(?P<n>\d+(?:\.\d+)?)", re.I)
STOCK_ADD = re.compile(r"^(?P<what>.+?)\s+(?:mein|me|ka|ki|ke)\s+(?P<n>\d+)\s+(?:\w+\s+)?add", re.I)


async def _find_product(words: str) -> dict | None:
    for word in [words] + re.findall(r"[a-zऀ-ॿ]{3,}", words.lower()):
        if word in NOT_PRODUCTS or word in STOCK_SKIP:
            continue
        hits = (await hub.call("inventory__search_product", {"query": word}, actor="owner"))["results"]
        if hits:
            return hits[0]
    return None


async def owner_change_request(text: str) -> str | None:
    """'Harpic ka price 110 kar do' / 'Harpic mein 12 stock add kar do': queue it for the Approve button with the
    product looked up in code, so the model can't attach the change to the wrong product."""
    for pattern, tool in ((PRICE_CHANGE, "inventory__update_price"), (STOCK_ADD, "inventory__add_stock")):
        m = pattern.search(text.strip())
        if not m:
            continue
        p = await _find_product(m["what"])
        if not p:
            return f"'{m['what']}' catalog mein nahi mila."
        n = float(m["n"]) if tool == "inventory__update_price" else int(m["n"])
        args = {"product_id": p["product_id"], "price" if tool == "inventory__update_price" else "qty": n}
        title, detail = await _describe(hub, tool, args)
        approvals.queue_tool(tool, args, requested_by="owner", title=title, detail=detail)
        return f"{detail}. Approvals mein Approve dabaiye."
    return None


async def owner_udhaar_answer(text: str) -> str | None:
    """'Rahul ka udhaar kitna hai?' / 'kiska udhaar baaki hai?': straight from the ledger."""
    if not re.search(r"\b(udhaar|udhar|udhari|khata|baaki|baki)\b", text, re.I):
        return None
    customers = (await hub.call("memory__list_customers", {}, log=False))["customers"]
    named = [c for c in customers if re.search(rf"\b{re.escape(c['name'].split()[0])}\b", text, re.I)]
    rows = []
    for c in named or customers:
        due = (await hub.call("billing__get_udhaar_balance", {"customer_id": c["customer_id"]}, actor="owner"))
        rows.append((c["name"], due.get("udhaar_due", 0)))
    if named:
        return " ".join(f"{n} ka udhaar Rs {d:g} hai." if d else f"{n} ka koi udhaar baaki nahi hai." for n, d in rows)
    owing = [f"{n} Rs {d:g}" for n, d in rows if d]
    return f"Udhaar baaki: {', '.join(owing)}." if owing else "Kisi ka udhaar baaki nahi hai."


async def owner_sales_answer(text: str) -> str | None:
    """'Aaj kitne bills bane?' / 'aaj ki sale kitni hui?': today's bills from the database."""
    if not re.search(r"\b(bill|bills|sale|sales|bikri|kamai)\b", text, re.I):
        return None
    from datetime import date
    bills = (await hub.call("billing__list_recent_bills", {"limit": 500}, actor="owner"))["bills"]
    today = [b for b in bills if str(b["created_at"]).startswith(date.today().isoformat())]
    if not today:
        return "Aaj abhi tak koi bill nahi bana."
    by = {s: sum(b["total"] for b in today if b["status"] == s) for s in ("paid", "udhaar", "pending")}
    return (f"Aaj {len(today)} bill bane, total Rs {sum(b['total'] for b in today):g}: "
            f"UPI/paid Rs {by['paid']:g}, udhaar Rs {by['udhaar']:g}, pending Rs {by['pending']:g}.")


# Owner messages that ask to change something (these need tools and end up in Approvals).
CHANGE_REQUEST = re.compile(r"\b(kar do|kardo|karo|badal|badlo|set|update|change|add|jodo|bhejo|bhej do|send|order karo|reorder|mangwa|mangao|receive|aa gaya|approve|cancel)\b", re.I)
SUPPLIER_QUESTION = re.compile(r"supplier|vendor|delivery|maal kab|kya aa raha|order.*(aa|sent|bheja|pending)|reorder kiya", re.I)


async def owner_supplier_answer(text: str) -> str | None:
    """'Supplier se kya aa raha hai?': open supplier orders straight from supplier-mcp."""
    if not SUPPLIER_QUESTION.search(text) or re.search(r"\b(bhejo|bhej do|kar do|send)\b", text, re.I):
        return None
    orders_ = (await hub.call("supplier__list_orders", {}, actor="owner"))["orders"]
    line = lambda o: f"- #{o['order_id']} {o['supplier']}: " + ", ".join(f"{i['name']} x{i['qty']}" for i in o["items"])
    sent = [line(o) for o in orders_ if o["status"] == "sent"]
    draft = [line(o) for o in orders_ if o["status"] == "draft"]
    if not sent and not draft:
        return "Abhi koi supplier order open nahi hai. Inventory mein low item par Reorder dabaiye."
    parts = []
    if sent:
        parts.append("Raste mein hai (pahunchne par Supplier orders mein 'Mark received' dabaiye):\n" + "\n".join(sent))
    if draft:
        parts.append("Aapke Approve ka intezaar:\n" + "\n".join(draft))
    return "\n\n".join(parts)


async def owner_quick_answer(text: str) -> str | None:
    """The owner's most common questions, answered straight from the tools so the numbers are always right."""
    if supplier := await owner_supplier_answer(text):
        return supplier
    if sales := await owner_sales_answer(text):
        return sales
    if change := await owner_change_request(text):
        return change
    if udhaar := await owner_udhaar_answer(text):
        return udhaar
    if stock := await owner_stock_answer(text):
        return stock
    if not LOW_STOCK_QUESTION.search(text):
        return None
    low = (await hub.call("inventory__get_low_stock", {}, actor="owner"))["low_stock"]
    if not low:
        return "Sab theek hai, koi item reorder level ke neeche nahi hai."
    out = [p["name"] for p in low if p["stock"] <= 0]
    few = [f"{p['name']} ({p['stock']} bache)" for p in low if p["stock"] > 0]
    parts = ([f"Khatam: {', '.join(out)}."] if out else []) + ([f"Kam hai: {', '.join(few)}."] if few else [])
    if any(a["status"] == "pending" and a.get("kind") == "reorder" for a in approvals.items):
        parts.append("Reorder messages Approvals mein aapke button ka intezaar kar rahe hain.")
    return " ".join(parts)


async def store_snapshot() -> str:
    """Everything the owner's agent should know right now, rebuilt before every model turn."""
    from datetime import date
    prods = (await hub.call("inventory__list_products", {}, log=False))["products"]
    on_order = await products_on_order()
    order_note = {"draft": " | reorder awaiting approval", "sent": " | ordered from supplier"}
    lines = [f"- [{p['product_id']}] {p['name']} | {p['category']} | Rs {p['price']:g} | stock {p['stock']}"
             f" (reorder at {p['low_stock_at']})" + (" LOW" if p["stock"] <= p["low_stock_at"] else "")
             + order_note.get(on_order.get(p["product_id"]), "")
             for p in prods]
    all_orders = (await hub.call("supplier__list_orders", {}, log=False))["orders"]
    open_orders = [f"- order #{o['order_id']} {o['supplier']} ({o['status']}): "
                   + ", ".join(f"{i['name']} x{i['qty']}" for i in o["items"])
                   for o in all_orders if o["status"] in ("draft", "sent")]
    bills = (await hub.call("billing__list_recent_bills", {"limit": 500}, log=False))["bills"]
    today = [b for b in bills if str(b["created_at"]).startswith(date.today().isoformat())]
    dues = []
    for c in (await hub.call("memory__list_customers", {}, log=False))["customers"]:
        due = (await hub.call("billing__get_udhaar_balance", {"customer_id": c["customer_id"]}, log=False))["udhaar_due"]
        dues.append(f"{c['name']} (id {c['customer_id']}): Rs {due:g}")
    pending = [a["title"] for a in approvals.items if a["status"] == "pending"]
    return ("LIVE STORE SNAPSHOT (fresh this turn; use these exact numbers; product ids in brackets):\n"
            "Products:\n" + "\n".join(lines)
            + "\nOpen supplier orders:\n" + ("\n".join(open_orders) or "- none")
            + f"\nToday: {len(today)} bills; paid Rs {sum(b['total'] for b in today if b['status'] == 'paid'):g}, "
              f"udhaar Rs {sum(b['total'] for b in today if b['status'] == 'udhaar'):g}, "
              f"not paid yet Rs {sum(b['total'] for b in today if b['status'] == 'pending'):g}"
            + "\nUdhaar balances: " + "; ".join(dues)
            + "\nWaiting for owner approval: " + ("; ".join(pending) or "nothing"))


class CancelIn(BaseModel):
    customer_id: int
    lang: str = "hinglish"


@app.post("/api/bills/{bill_id}/cancel")
async def cancel_bill(bill_id: int, body: CancelIn):
    """The customer changed their mind: remove every line, which puts the stock back and deletes the bill."""
    bill = await hub.call("billing__get_bill", {"bill_id": bill_id}, actor="backend")
    if bill.get("error") or bill.get("customer_id") != body.customer_id:
        raise HTTPException(404, "bill not found for this customer")
    if bill.get("status") != "pending":
        raise HTTPException(409, "only unpaid bills can be cancelled")
    for line in bill["lines"]:
        await hub.call("billing__remove_bill_item",
                       {"customer_id": body.customer_id, "bill_id": bill_id, "product_id": line["product_id"]},
                       actor="backend")
    orders.payment_confirmed(body.customer_id, bill_id)
    await withdraw_stale_reorders()
    msgs = sessions.get(f"customer:{body.customer_id}")
    if msgs is not None:
        msgs.append({"role": "assistant", "content": "Order cancel kar diya."})
    return {"ok": True, "cancelled": True,
            "reply": translate("Theek hai, order cancel kar diya. Kuch aur chahiye?", body.lang)}


@app.post("/api/chat")
async def chat(body: ChatIn):
    user = await _user(body)
    key = "owner" if user["role"] == "owner" else f"customer:{user['customer_id']}"
    messages = sessions.setdefault(key, [system_prompt(user)])
    try:
        if user["role"] == "customer":
            messages[0] = {"role": "system", "content": system_prompt(user)["content"] + instruction(body.lang)}
            out = await orders.turn(user, body.text, messages, approvals)
            out["reply"] = translate(out["reply"], body.lang)
        elif reply := await owner_quick_answer(body.text):
            messages.extend([{"role": "user", "content": body.text}, {"role": "assistant", "content": reply}])
            out = {"reply": reply, "bill": None}
        else:
            messages[0] = {"role": "system", "content": system_prompt(user)["content"] + "\n\n" + await store_snapshot()}
            messages.append({"role": "user", "content": body.text})
            if CHANGE_REQUEST.search(body.text):
                out = await run_turn(hub, user, messages, approvals)  # needs tools; changes wait for Approve
            else:
                # A question: the snapshot already has every number, so answer without tools (fast, can't loop).
                msg = (await _chat(messages, None)).message
                # Small models sometimes paste raw snapshot rows before the answer: drop those lines.
                reply = "\n".join(l for l in _clean(msg.content).splitlines()
                                  if not re.match(r"\s*-\s*\[\d+\]", l)).strip() or "Maaf kijiye, phir se poochiye?"
                messages.append({"role": "assistant", "content": reply})
                out = {"reply": reply, "bill": None}
    except Exception as e:  # e.g. Ollama not running
        raise HTTPException(503, f"Agent error: {e}")
    if out["bill"] and user["role"] == "customer":
        await after_bill(out["bill"], user["customer_id"])
    return out


@app.post("/api/transcribe")
async def transcribe_audio(audio: UploadFile = File(...), lang: str = Form("hinglish")):
    """Voice input: Sarvam (or local Whisper) turns the clip into text; the page then sends it through /api/chat."""
    data = await audio.read()
    if not data:
        raise HTTPException(400, "empty recording")
    try:
        return await run_in_threadpool(transcribe, data, audio.filename or "speech.webm",
                                       audio.content_type or "audio/webm", lang)
    except Exception as e:  # e.g. Sarvam failed and Whisper is not installed
        raise HTTPException(503, f"Speech recognition error: {e}")


class PayIn(BaseModel):
    customer_id: int
    method: str  # "upi" or "udhaar"
    lang: str = "hinglish"


class RemoveBillItemIn(BaseModel):
    customer_id: int
    lang: str = "hinglish"


@app.delete("/api/bills/{bill_id}/items/{product_id}")
async def remove_bill_item(bill_id: int, product_id: int, body: RemoveBillItemIn):
    bill = await hub.call("billing__get_bill", {"bill_id": bill_id}, actor="backend")
    if bill.get("error") or bill.get("customer_id") != body.customer_id:
        raise HTTPException(404, "bill not found for this customer")
    if bill.get("status") != "pending":
        raise HTTPException(409, "only unpaid bills can be changed")
    result = await hub.call(
        "billing__remove_bill_item",
        {"customer_id": body.customer_id, "bill_id": bill_id, "product_id": product_id},
        actor="backend",
    )
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "could not remove item"))
    if result.get("cancelled"):
        orders.payment_confirmed(body.customer_id, bill_id)
        result["reply"] = translate("Bill khali ho gaya, isliye cancel kar diya.", body.lang)
    else:
        removed = next((line["name"] for line in bill["lines"] if line["product_id"] == product_id), "Item")
        result["reply"] = translate(f"{removed} bill se hata diya. Updated total Rs {result['total']:g}.", body.lang)
    return result


@app.post("/api/bills/{bill_id}/pay")
async def pay(bill_id: int, body: PayIn):
    bill = await hub.call("billing__get_bill", {"bill_id": bill_id}, actor="backend")
    if bill.get("error") or bill.get("customer_id") != body.customer_id:
        raise HTTPException(404, "bill not found for this customer")
    if body.method == "udhaar":
        result = await hub.call("billing__add_udhaar", {"customer_id": body.customer_id, "bill_id": bill_id}, actor="backend")
    else:
        result = await hub.call("billing__mark_paid", {"bill_id": bill_id}, actor="backend")
    if result.get("ok") or bill.get("status") in ("paid", "udhaar"):
        orders.payment_confirmed(body.customer_id, bill_id)
        result["reply"] = translate("Payment settled. Dhanyavaad!" if body.method != "udhaar"
                                    else "Theek hai, bill udhaar mein add ho gaya.", body.lang)
        # Transaction done: forget this chat so the next visit (or next customer) starts fresh.
        sessions.pop(f"customer:{body.customer_id}", None)
        orders.state.pop(body.customer_id, None)
        result["closed"] = True
    return result


@app.get("/api/qr")
def qr(data: str):
    buf = io.BytesIO()
    qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, box_size=8).save(buf)
    return Response(buf.getvalue(), media_type="image/svg+xml")


@app.get("/api/state")
async def state():
    low = await hub.call("inventory__get_low_stock", {}, log=False)
    bills = await hub.call("billing__list_recent_bills", {"limit": 8}, log=False)
    sent = (await hub.call("supplier__list_orders", {"status": "sent"}, log=False))["orders"]
    return {
        "orders_on_the_way": len(sent),
        "events": hub.events[-80:][::-1],
        "approvals": approvals.items[::-1],
        "low_stock": low["low_stock"],
        "bills": bills["bills"],
        "servers": {s: sum(1 for t in hub.tools.values() if t[0] == s) for s in hub.sessions},
    }


@app.post("/api/approvals/{approval_id}/{decision}")
async def decide(approval_id: int, decision: str):
    item = approvals.get(approval_id)
    if item["status"] != "pending":
        raise HTTPException(400, "already decided")
    if decision == "reject":
        item["status"] = "rejected"
        if item.get("kind") == "reorder":
            await hub.call("supplier__cancel_reorder", item["args"], actor="owner")
        return item
    result = await hub.call(item["tool"], item["args"], actor="owner (approved)")
    item["status"] = "approved"
    item["result"] = result
    return item


@app.post("/api/reset")
async def reset():
    """Reset the demo: fresh database, empty chats, log and approvals."""
    subprocess.run([sys.executable, str(ROOT / "init_db.py")], check=True, cwd=ROOT)
    sessions.clear()
    orders.state.clear()
    hub.events.clear()
    approvals.items.clear()
    return {"ok": True}
