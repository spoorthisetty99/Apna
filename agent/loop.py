"""The agent loop: LLM (Ollama) + merged MCP tools + policy checks."""
import json
import os
import re
import sys

import ollama

import agent.hub  # noqa: F401  (loads .env before the settings below are read)
from agent.policy import IDENTITY_ARGS, NEEDS_APPROVAL, allowed

MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:8b")
THINK = os.environ.get("OLLAMA_THINK", "false").lower() == "true"  # slower but more careful
DEBUG = os.environ.get("KIRANA_DEBUG", "") == "1"
SHOP = os.environ.get("SHOP_NAME", "Gupta Stores")
MAX_STEPS = 10

CUSTOMER_PROMPT = """You are the counter assistant of {shop}, a kirana store in Bengaluru.
You are serving customer {name} (customer_id {cid}). Reply in short, warm Hinglish, like a friendly shopkeeper.
Always write Hindi words in Roman letters (e.g. "aapka udhaar"), never in Devanagari.

How to handle an order:
1. For each item, call inventory__search_product with one short word (e.g. "maggi", "doodh").
   Numbers: ek=1, do=2, teen=3, char=4, paanch=5.
2. If the customer means something they bought before ("woh wala", "pichli baar", "last time", "usual"),
   call memory__get_purchase_history with a category such as "biscuits" and use the most recent matching item.
3. Call inventory__check_items once with every item and its quantity.
   If an item is not available, offer ONLY the substitutes listed in that result (name and price),
   then STOP and wait for the customer's choice. Do not create a bill in that reply.
4. When every item is available and agreed, call billing__create_bill once with all items as
   [{{"product_id": ..., "qty": ...}}]. Then tell them the total from the bill and ask: UPI ya udhaar?
5. Once a bill is paid or settled, acknowledge it and do not reopen that bill or ask for its payment again. Only start another order when the customer explicitly asks for items. Never invent products, substitutes or prices. Never mention stock counts, other customers or suppliers.
6. You only have this customer's own data. If they ask about another customer, or to change prices or stock,
   politely say only the shop owner can do that. Don't call tools for it.

Order of tool calls for every new order: search_product (and get_purchase_history if needed)
-> check_items -> reply. After the customer agrees: create_bill -> reply with the total.
The product data in your replies must come from tool results in this conversation, never from memory."""

OWNER_PROMPT = """You are the assistant of the owner of {shop}, a kirana store in Bengaluru.
Answer in short Hinglish written in Roman letters, never Devanagari. You can check stock, low stock, prices, customers, bills, udhaar and supplier drafts,
add delivered stock and change prices. To send a reorder, call supplier__send_reorder: it is queued for the
owner's approval button, never sent directly. Never invent numbers: always use the tools.
Every message comes with a LIVE STORE SNAPSHOT (all products with id, price, stock, low-stock flags, open supplier
orders, today's sales, udhaar balances, pending approvals). Answer questions from it with its exact numbers.
To change anything use the tools; changes wait for the owner's Approve button, so say that.
Answer in 1-4 short lines. Never copy snapshot rows or product ids into the answer; just give the facts asked for.
When you list several items, put each on its own line starting with "- ".
Products are identified by product_id: when the owner names a product ("Maggi kitne bache hai?"), first call
inventory__search_product with that word, then use the product_id from the result. Never ask the owner for an id."""


def system_prompt(user: dict) -> dict:
    if user["role"] == "owner":
        text = OWNER_PROMPT.format(shop=SHOP)
    else:
        text = CUSTOMER_PROMPT.format(shop=SHOP, name=user["name"], cid=user["customer_id"])
    return {"role": "system", "content": text}


_client = ollama.AsyncClient()


async def _chat(messages, tools):
    try:
        return await _client.chat(model=MODEL, messages=messages, tools=tools, think=THINK)
    except TypeError:  # older ollama library without the think option
        return await _client.chat(model=MODEL, messages=messages, tools=tools)


def _clean(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


async def _describe(hub, name: str, args: dict) -> tuple[str, str]:
    """Plain words for the owner's approval card, so they can see which product a change touches."""
    if "product_id" not in args:
        return "", ""
    p = await hub.call("inventory__get_stock_level", {"product_id": args["product_id"]}, log=False)
    if "error" in p:
        return f"Unknown product {args['product_id']}", json.dumps(args)
    if name == "inventory__update_price":
        found = await hub.call("inventory__search_product", {"query": p["name"]}, log=False)
        old = next((r["price"] for r in found.get("results", []) if r["product_id"] == p["product_id"]), None)
        new = float(args.get("price") or 0)
        change = f"Rs {old:g} -> Rs {new:g}" if old is not None else f"new price Rs {new:g}"
        return f"Change price: {p['name']}", f"{p['name']}: {change}"
    if name == "supplier__receive_order":
        return f"Mark supplier order #{args.get('order_id')} received", "Adds every item on that order to stock."
    if name == "inventory__add_stock":
        return f"Add stock: {p['name']}", f"{p['name']}: stock {p['stock']} + {args.get('qty')}"
    return "", ""


async def run_turn(hub, user: dict, messages: list, approvals) -> dict:
    """Run one user message through the agent. Returns the reply and any bill created."""
    role = user["role"]
    can = allowed(role)
    tools = hub.schemas(can)  # the LLM never even sees tools outside its role
    actor = "owner-agent" if role == "owner" else f"customer-agent ({user['name']})"
    bill = None

    for _ in range(MAX_STEPS):
        msg = (await _chat(messages, tools)).message
        if DEBUG:
            print("LLM:", repr(msg.content)[:300], [tc.function.name for tc in msg.tool_calls or []], file=sys.stderr)
        messages.append(msg)
        if not msg.tool_calls:
            return {"reply": _clean(msg.content), "bill": bill}

        for tc in msg.tool_calls:
            name, args = tc.function.name, dict(tc.function.arguments or {})
            if name not in hub.tools or not can(name):
                # Checked again here, in case the model was tricked into naming a hidden tool.
                result = {"error": "This action is not allowed here."}
                hub.log(actor, name, args, result, "denied")
            elif name in NEEDS_APPROVAL:
                title, detail = await _describe(hub, name, args)
                item = approvals.queue_tool(name, args, requested_by=actor, title=title, detail=detail)
                result = {"status": "waiting for owner approval", "approval_id": item["id"]}
                hub.log(actor, name, args, result, "queued")
            else:
                if role == "customer":
                    for key in IDENTITY_ARGS & set(hub.params(name)):
                        args[key] = user["customer_id"]  # identity comes from the session, not the LLM
                result = await hub.call(name, args, actor=actor)
                if name == "billing__create_bill" and "bill_id" in result:
                    bill = result
            messages.append({"role": "tool", "content": json.dumps(result, ensure_ascii=False), "tool_name": name})

    return {"reply": "Sorry, thoda confusion ho gaya. Ek baar phir se boliye?", "bill": bill}
