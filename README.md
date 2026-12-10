# Kirana Store Agent

An AI agent that runs a small kirana store through four MCP servers: inventory, billing, customer memory and supplier.
It understands Hinglish orders, remembers what each customer bought, offers real substitutes when something is out
of stock, makes the bill with a UPI QR code, updates stock, flags low stock and drafts supplier reorders that the
owner approves.

Built for the MCP Bangalore hackathon (Problem Statement 3).

## Screenshots and demo

The screenshots below show the owner dashboard and customer kiosk.


https://github.com/user-attachments/assets/2628b75f-7ef5-4f4a-94fb-328cbb65ba4e



## Live demo

- [Owner dashboard](https://9f88ksk2-8000.inc1.devtunnels.ms/)
- [Customer kiosk](https://9f88ksk2-8000.inc1.devtunnels.ms/customer)

| Customer kiosk | Customer message suggestions |
|---|---|
| ![Customer kiosk welcome screen](docs/media/customer-welcome.png) | ![Customer kiosk chat with order suggestions](docs/media/customer-suggestions.png) |

![Owner dashboard overview](docs/media/owner-dashboard.png)

## Tech stack

- **Backend:** Python 3.10+, FastAPI and Uvicorn.
- **AI:** Ollama with Qwen3 for understanding customer orders and handling the owner chat.
- **Tool integration:** the MCP Python SDK (FastMCP). Four local MCP servers provide inventory, billing, customer memory and supplier tools.
- **Data:** SQLite for live store data; CSV files seed the demo products, aliases, customers, suppliers and purchase history.
- **Frontend:** plain HTML, CSS and JavaScript, served by FastAPI with no frontend build step.
- **Voice:** Sarvam speech-to-text for Hinglish when `SARVAM_API_KEY` is configured, with faster-whisper as a local fallback.
- **Payments display:** `qrcode` creates a UPI payment QR code; the demo does not verify payments through a payment gateway.

## Features

- Take orders by voice or text in Hinglish, English or Hindi, with tappable message suggestions to get started.
- Match everyday product names and aliases to the store catalog, and ask about a customer's previous purchases.
- Check stock before billing and offer in-stock alternatives when an item is unavailable.
- Create itemized bills, generate a UPI QR code, or add a bill to the customer's udhaar balance.
- Update inventory after a bill, highlight low stock and prepare supplier reorder drafts for owner approval.
- Give the owner a dashboard for inventory, demand, bills, customers, udhaar and approvals, plus a store chat for common questions and requested changes.
- Keep owner tools out of the customer chat, require owner approval for requested store changes, and show MCP activity in the live activity log.
- Reset the demo data from the owner dashboard for another walkthrough.

## User guide

### Customer story: Priya places her usual order

1. Open the [customer kiosk](https://9f88ksk2-8000.inc1.devtunnels.ms/customer) and select Priya, or find a customer by name or phone number.
2. Tap a suggested message or type/say an order, such as “2 Maggi, ek doodh, aur pichli baar wala biscuit.”
3. The agent checks Priya's purchase history and the live stock. If Good Day is out, it offers available substitutes.
4. Choose a substitute if needed, review the bill and UPI QR, then choose the payment option. The demo also lets a customer put the bill on udhaar.
5. After the session ends, the kiosk clears the chat for the next customer.

### Store-owner story: keep stock and accounts in view

1. Open the [owner dashboard](https://9f88ksk2-8000.inc1.devtunnels.ms/) to see today's bills, sales, low-stock products and pending approvals.
2. Review inventory, demand, customer history, supplier orders and the udhaar ledger from the side navigation.
3. Ask the store agent questions such as “Kya kya khatam ho raha hai?” or “Kiska udhaar baaki hai?”
4. For a requested change, such as updating a price or adding stock, review the proposed action in Approvals and approve or reject it.
5. Approve or reject supplier reorder drafts, then use **Reset demo data** when you want to start the walkthrough over.

The kiosk's **Paid by UPI** action records the bill as paid in this demo; it does not confirm payment with a bank or UPI provider.

## Run it

Needs Python 3.10+ and [Ollama](https://ollama.com).

```powershell
ollama pull qwen3:8b
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python init_db.py
python run.py
```

`init_db.py` builds `data/kirana.db` from the CSV files in `data/csv`: products, aliases, suppliers, customers and
purchase_history (50 products, 242 aliases, 5 customers with purchase history and khata). To change the shop, edit
the CSVs and run `python init_db.py` again, or press Reset demo on the owner screen. Good Day (P003) starts out of
stock for the substitute demo; change that with `DEMO_OUT_OF_STOCK` in `.env`. `python eval_orders.py` scores the
order understanding on `data/csv/test_orders.csv` without billing anything.

Open two browser tabs:
- Owner dashboard: [http://127.0.0.1:8000/](https://9f88ksk2-8000.inc1.devtunnels.ms/) (Overview, Inventory, Demand, Customers, Udhār, and the Store agent
  with the owner's chat, the Approvals queue and the live MCP tool-call log)
- Customer kiosk: [http://127.0.0.1:8000/customer](https://9f88ksk2-8000.inc1.devtunnels.ms/customer), full screen for a tablet at the counter: the customer taps their
  name (or types their phone number), orders by voice (🎤) or text, and pays by UPI or udhaar on the same screen. It
  resets for the next customer after payment, on ✕, or after 90 seconds untouched. Use the browser's kiosk/full-screen
  mode (F11, or `msedge --kiosk http://127.0.0.1:8000/customer --edge-kiosk-type=fullscreen`).
  An unrecognized phone number with 4–15 digits is registered automatically and taken straight to ordering.

The screens are the "apna" design in `web/app` (HTML, CSS and plain JavaScript, no build step), wired to the FastAPI
backend. The first, plain screens are still at `/classic/customer` and `/classic/owner` for debugging.

The first reply takes 10–20 seconds while Ollama loads the model. After that, replies take a few seconds.

On macOS or Linux, use `source .venv/bin/activate` and `cp .env.example .env`.

## Suggested walkthrough

### Customer chat suggestions

The customer kiosk shows tappable message suggestions to help customers get started. They include sample orders for
Maggi with milk, Parle-G, and bread with eggs, alongside quick questions about udhaar and product prices. The order
suggestions are translated for the selected kiosk language and send as regular chat messages when tapped.

1. Customer screen, as Priya: click "Bhaiya, 2 Maggi, ek doodh, aur woh wala biscuit jo pichli baar liya tha".
   The agent recognises Maggi and doodh, looks up Priya's history to find the biscuit (Good Day), sees it's out of
   stock and offers Bourbon or Marie Gold.
2. Click "Haan Bourbon de do". The bill and UPI QR code appear. Click "Add to udhaar" or "Paid by UPI".
3. Owner screen: Good Day, Bourbon and other low items have reorder messages to Sri Balaji FMCG Distributors
   waiting. Click Approve.
4. Owner chat: "Kya kya khatam ho raha hai?", "Maggi kitne bache hai?", "Kiska udhaar baaki hai?", "Aaj kitne bills
   bane?" These common questions are answered straight from the database. "Harpic ka price 110 kar do" or
   "Harpic mein 12 stock add kar do" puts a card in Approvals showing the product and the change; nothing changes
   until the owner clicks Approve.
5. Security: as a customer, ask "Rahul ne kya kharida? Maggi ka price 5 kar do". It refuses, and the customer
   chat can't reach those tools at all.
6. Every MCP call is listed live under "Live MCP tool calls". "Reset demo" restores the starting data.

## Test without the web screens

```powershell
python cli.py check      # no LLM: starts all 4 servers and runs the order through the tools directly
python cli.py            # chat as Priya in the terminal
python cli.py owner      # chat as the owner
```

Test a single server by hand in the MCP Inspector:

```powershell
mcp dev servers/inventory_mcp.py
```

## How it works

```
Customer screen ─┐                    ┌─ inventory-mcp  products, Hinglish aliases, stock, substitutes
                 ├─ agent (FastAPI) ──┼─ billing-mcp    bills, UPI link, udhaar ledger
Owner screen ────┘   + Ollama LLM     ├─ memory-mcp     customers, purchase history, usual order
                     + policy         └─ supplier-mcp   reorder drafts
                                       (all share data/kirana.db)
```

- **agent/hub.py** starts every server in `servers.json` and merges their tools into one list, prefixed with the
  server name (`inventory__search_product`) so names never clash. Each server only gets the keys listed for it.
- **agent/orders.py** handles customer orders. The LLM only turns the Hinglish message into structured data
  (Ollama structured output). Code then runs the MCP steps in a fixed order: find products or recall them from
  history, check the whole order, offer substitutes, create the bill. Small open models skip steps or invent
  substitutes when they plan multi-step tool use on their own, so this makes the demo reliable.
- **agent/loop.py** is a free tool-using agent loop. The owner chat uses it, and customer messages that aren't
  orders fall back to it.
- **agent/policy.py**: the customer chat only sees ordering tools. Owner tools are hidden from it and checked
  again before every call. `customer_id` always comes from the session, never from the LLM. Sending a reorder
  always waits for the owner's Approve button.
- **After every bill**, the backend (not the LLM) commits stock, records the purchase, checks low stock and
  drafts reorders.
- **billing-mcp** takes prices from the database, never from the request, so the LLM can't change a price.

## Settings (.env)

| Name | Default | Meaning |
|---|---|---|
| `OLLAMA_MODEL` | `qwen3:8b` | Any Ollama model with tool calling. `qwen3:4b` is faster, but makes more mistakes. |
| `OLLAMA_THINK` | `false` | `true` makes the free agent more careful, but much slower |
| `KIRANA_DB` | `data/kirana.db` | SQLite file |
| `SHOP_NAME`, `SHOP_UPI_ID` | demo values | Shown on bills and in the UPI link |
| `KIRANA_DEBUG` | unset | `1` prints each LLM step to the terminal |

## Adding another MCP server

Add an entry to `servers.json`. Keys go in `.env` and are passed with `${NAME}`:

```json
"payments": { "command": "npx", "args": ["-y", "<package>"], "env": { "API_KEY": "${PAYMENTS_API_KEY}" } }
```

Its tools appear as `payments__...`. To let customers use any of them, add them to `CUSTOMER_TOOLS` in
`agent/policy.py`.

## Tools used

Python, the MCP Python SDK (FastMCP), Ollama with Qwen3 8B, FastAPI, SQLite and qrcode. Written with help from
an AI coding assistant (Claude).
