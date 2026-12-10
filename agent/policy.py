"""Who may call which tool. Enforced by our code, not by the LLM."""

# The customer chat only sees ordering tools. Everything else is hidden from it.
CUSTOMER_TOOLS = {
    "inventory__search_product",
    "inventory__get_order_catalog",
    "inventory__check_items",
    "inventory__find_substitutes",
    "memory__get_purchase_history",
    "memory__get_usual_order",
    "billing__create_bill",
    "billing__get_udhaar_balance",
}

# These never run straight from the LLM: they wait for the owner's button.
# Price and stock changes too: the small model has changed the wrong product before, so the owner confirms each one.
NEEDS_APPROVAL = {"supplier__send_reorder", "supplier__receive_order", "inventory__update_price", "inventory__add_stock"}

# Arguments that identify the customer. In a customer chat the backend fills them in
# from the session, so "show me Rahul's history" can't work.
IDENTITY_ARGS = {"customer_id"}


def allowed(role: str):
    if role == "owner":
        return lambda name: True
    return lambda name: name in CUSTOMER_TOOLS
