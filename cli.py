"""Terminal test without the web screens.

python cli.py            -> chat as Priya (customer 1)
python cli.py owner      -> chat as the owner
python cli.py check      -> no LLM: start all MCP servers and run the judge's order through the tools directly
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent.app import Approvals, after_bill, hub  # noqa: E402
from agent.loop import run_turn, system_prompt  # noqa: E402
from agent.orders import OrderFlow  # noqa: E402


async def check():
    """Exercise every server without the LLM, so you can tell MCP problems from model problems."""
    await hub.start()
    try:
        print(f"Servers: {list(hub.sessions)}  tools: {len(hub.tools)}")
        for name in hub.tools:
            print("  ", name)
        maggi = (await hub.call("inventory__search_product", {"query": "maggi"}))["results"][0]
        doodh = (await hub.call("inventory__search_product", {"query": "doodh"}))["results"][0]
        hist = await hub.call("memory__get_purchase_history", {"customer_id": 1, "category": "biscuits"})
        biscuit = hist["purchases"][0]
        avail = await hub.call("inventory__is_available", {"product_id": biscuit["product_id"]})
        print("Last biscuit:", biscuit["name"], "available:", avail["available"])
        subs = await hub.call("inventory__find_substitutes", {"product_id": biscuit["product_id"]})
        pick = subs["substitutes"][0]
        print("Substitute:", pick["name"])
        items = [{"product_id": maggi["product_id"], "qty": 2}, {"product_id": doodh["product_id"], "qty": 1},
                 {"product_id": pick["product_id"], "qty": 1}]
        bill = await hub.call("billing__create_bill", {"customer_id": 1, "items": items})
        print("Bill total:", bill["total"], "UPI:", bill["upi_link"])
        approvals = Approvals()
        import agent.app as app_module
        app_module.approvals = approvals
        await after_bill(bill, 1)
        print("Low stock:", [p["name"] for p in (await hub.call("inventory__get_low_stock", {}))["low_stock"]])
        for a in approvals.items:
            print("Approval waiting:", a["title"], "\n" + a["detail"])
        print(f"\nOK: {len(hub.events)} MCP tool calls made.")
    finally:
        await hub.close()


async def chat(role: str):
    await hub.start()
    user = {"role": "owner", "name": "Owner"} if role == "owner" else {
        "role": "customer", "customer_id": 1, "name": "Priya Sharma"}
    messages, approvals, flow = [system_prompt(user)], Approvals(), OrderFlow(hub)
    print(f"Chatting as {user['name']}. Empty line to quit.")
    try:
        while True:
            text = await asyncio.to_thread(input, "> ")
            if not text.strip():
                break
            seen = len(hub.events)
            if user["role"] == "customer":
                out = await flow.turn(user, text, messages, approvals)
            else:
                messages.append({"role": "user", "content": text})
                out = await run_turn(hub, user, messages, approvals)
            for e in hub.events[seen:]:
                print(f"   [{e['status']}] {e['tool']} {json.dumps(e['args'], ensure_ascii=False)}")
            print(out["reply"])
            if out["bill"]:
                print(f"   BILL #{out['bill']['bill_id']}: ₹{out['bill']['total']}")
    finally:
        await hub.close()


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "customer"
    asyncio.run(check() if mode == "check" else chat(mode))
