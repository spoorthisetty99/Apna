"""Score the order understanding on the test orders in data/csv/test_orders.csv.

For each test: the LLM reads the message, the MCP servers resolve the products (aliases, purchase history),
and the result is compared with the expected items and total. Nothing is billed and stock isn't changed.
Run `python init_db.py` first so the database matches the CSVs.

python eval_orders.py
"""
import asyncio
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from agent.hub import Hub  # noqa: E402
from agent.orders import OrderFlow  # noqa: E402
from init_db import num  # noqa: E402


async def main():
    with open(ROOT / "data" / "csv" / "test_orders.csv", newline="", encoding="utf-8-sig") as f:
        tests = list(csv.DictReader(f))
    for t in tests:
        t["expected_items"] = json.loads(t["expected_items_json"])
        t["expected_total"] = float(t["expected_total"])
    hub = Hub()
    await hub.start()
    flow = OrderFlow(hub)
    customers = {c["customer_id"]: c for c in (await hub.call("memory__list_customers", {}, log=False))["customers"]}
    passed = 0
    try:
        for t in tests:
            c = customers[num(t["customer_id"])]
            user = {"role": "customer", "customer_id": c["customer_id"], "name": c["name"]}
            started = time.time()
            intent = await flow._extract(t["input_text"], "", user)
            lines, missing = [], []
            for item in intent.get("items", []):
                p = await flow._resolve(item, user)
                if p:
                    lines.append({"product_id": p["product_id"], "price": p["price"], "qty": max(1, int(item.get("qty") or 1))})
                else:
                    missing.append(item.get("name"))
            got = sorted((l["product_id"], l["qty"]) for l in lines)
            want = sorted((num(i["product_id"]), i["quantity"]) for i in t["expected_items"])
            total = sum(l["price"] * l["qty"] for l in lines)
            ok = got == want and total == t["expected_total"]
            passed += ok
            print(f"{'PASS' if ok else 'FAIL'} {t['test_id']} ({time.time() - started:.1f}s) {t['input_text']}")
            if not ok:
                print(f"     expected {want} total {t['expected_total']}")
                print(f"     got      {got} total {total:g}" + (f"  not found: {missing}" if missing else ""))
        print(f"\n{passed}/{len(tests)} test orders correct.")
    finally:
        await hub.close()


if __name__ == "__main__":
    asyncio.run(main())
