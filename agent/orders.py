"""Customer order flow: the LLM understands the Hinglish message, code runs the MCP steps in a fixed order.

Why: small open models skip steps or invent substitutes when they plan multi-step tool use on their own.
Here the model only does what it is good at (turning "2 Maggi, ek doodh, woh wala biscuit" into JSON),
and every lookup, stock check, substitute and bill still happens through real MCP tool calls.
"""
import difflib
import json
import re

from agent.loop import MODEL, _client, run_turn

# Words that match the dataset categories (e.g. "biscuit" finds "Biscuits & Snacks") in memory__get_purchase_history.
CATEGORIES = ["noodles", "dairy", "bread", "eggs", "biscuits", "snacks", "staples", "oil", "ghee", "spices", "masala",
              "beverages", "personal care", "household"]
WORD = r"[0-9a-z\u0900-\u097f]+"  # Latin letters, digits and Devanagari (incl. vowel signs), so "दूध" is one word

SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": ["order", "price", "choose", "confirm", "cancel", "udhaar", "payment", "other"]},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "qty": {"type": "integer"},
                    "from_history": {"type": "boolean"},
                    "category": {"type": "string"},
                },
                "required": ["name", "qty", "from_history", "category"],
            },
        },
        "choice": {"type": "string"},
    },
    "required": ["intent", "items", "choice"],
}

EXTRACT_PROMPT = """You turn a kirana store customer's message (Hinglish, Hindi or English) into JSON.
intent:
- "order": the customer asks for items. Fill items. A message that only names a product ("Bhaiya, Harpic") is an
  order for 1 of it.
- "price": they only ask what something costs ("Maggi ka price kitna hai?", "doodh kitne ka hai"). Fill items.
- "choose": the customer picks one of the substitutes the shop offered. Put what they picked in choice.
- "confirm": they just say yes/ok/theek hai to what the shop said.
- "cancel": they don't want the offered item ("nahi chahiye", "rehne do").
- "udhaar": they ask how much they owe (udhaar, baaki, khata).
- "payment": they say they paid or the bill is settled ("paid", "settled", "payment kar diya", "UPI kar diya").
- "other": anything else.
items: one entry per product.
- name: the exact name of the matching product from the retrieved catalog matches below. Use details the
  customer gave to pick between similar products ("1 kilo aata" -> the 1kg pack, "sarson ka tel" -> mustard oil).
  If no retrieved catalog entry matches a requested item, leave it out. Never invent or infer an unlisted product.
- qty: number. ek=1, do=2, teen=3, char=4, paanch=5, aadha=1. Default 1.
- from_history: true if they mean something they bought before ("woh wala", "pichli baar", "last time",
  "jo hamesha lete hai", "usual"), else false.
- category: one of {cats}, or "" if unsure.
choice: the product they picked for "choose", else "".
{context}"""


def _fmt_price(p) -> str:
    return f"₹{p:g}"


def _words(s: str) -> str:
    return " ".join(re.findall(WORD, s.lower()))


def _has_phrase(text: str, phrase: str) -> bool:
    """Whole-word phrase match on space-joined words (a regex word boundary breaks on Devanagari vowel signs)."""
    return re.search(r"(?<!\S)" + re.escape(phrase) + r"(?!\S)", text) is not None


# How close two spellings must be ("dood" ~ "doodh" is 0.89). 0.8 let "cahe" (chahiye) match "cashew".
SPELLING_MATCH = 0.85


def _spelling_score(a: str, b: str) -> float:
    if min(len(a), len(b)) < 4:
        return 0.0
    r = difflib.SequenceMatcher(None, a, b).ratio()
    return r if r >= SPELLING_MATCH else 0.0


def _sound(word: str) -> str:
    """Rough sound key for mis-heard or mis-spelt Hinglish words: harpic, harfik and "hard pick" -> hrpk."""
    w = re.sub(r"[^a-z]", "", word.lower()).replace("ph", "f")
    w = re.sub(r"([bcdgkpt])h", r"\1", w).replace("ck", "k")
    w = w.translate(str.maketrans("fcqwz", "pkkvj"))
    key = w[:1] + re.sub(r"[aeiouy]", "", w[1:])
    return re.sub(r"(.)\1+", r"\1", key)


def _sounds_like(heard: str, alias: str) -> bool:
    a, b = _sound(heard), _sound(alias)
    if len(a) < 3 or len(b) < 3:
        return False
    # Short keys must match exactly, or "sham" (evening) would sound like "shampoo".
    if a == b:
        return True
    if min(len(a), len(b)) < 4:
        return False
    # One sound off is common in speech-to-text: harpit (hrpt) or aurpik (arpk) for Harpic (hrpk).
    one_off = len(a) == len(b) and sum(x != y for x, y in zip(a, b)) == 1
    return one_off or difflib.SequenceMatcher(None, a, b).ratio() >= 0.85


def _ground(name: str, candidates: list[dict]) -> dict | None:
    """Match the model's item name ("maggi", "doodh", or the full catalog name) to one retrieved candidate."""
    said = _words(name)
    if not said:
        return None
    best, best_score = None, 0.0
    for p in candidates:
        terms = [p["name"], p.get("brand", "")] + p.get("aliases", "").split("|")
        for term in filter(None, map(_words, terms)):
            if said == term:
                return p
            # "maggi" inside "maggi 2 minute noodles 70g", or "maggi noodles" containing "maggi"
            score = 0.9 if _has_phrase(term, said) or _has_phrase(said, term) \
                else 0.8 if _sounds_like(said.replace(" ", ""), term.replace(" ", "")) \
                else _spelling_score(said, term)
            if score > best_score:
                best, best_score = p, score
    return best if best_score >= 0.8 else None


# Everyday words that must never be matched to a product by spelling or sound ("price" is one letter from "rice").
NOT_PRODUCTS = {"price", "prices", "rate", "daam", "kitna", "kitne", "kitni", "chahiye", "bhaiya", "bhaiyya",
                "dena", "dedo", "dijiye", "bhejo", "bhej", "kardo", "karo", "please", "packet", "wala", "wali",
                "pichli", "baar", "mera", "mujhe", "aapka", "udhaar", "total", "bill"}

NUMBER_WORDS = {"ek": 1, "one": 1, "do": 2, "two": 2, "teen": 3, "three": 3, "char": 4, "chaar": 4, "four": 4,
                "paanch": 5, "panch": 5, "five": 5, "chhe": 6, "che": 6, "six": 6, "saat": 7, "seven": 7,
                "aath": 8, "eight": 8, "nau": 9, "nine": 9, "das": 10, "ten": 10}


def _qty_before(product: dict, text: str) -> int | None:
    """The number said right before the product word: "do maggi" -> 2, "3 parle g" -> 3."""
    terms = [product["name"], product.get("brand", "")] + product.get("aliases", "").split("|")
    for term in sorted(filter(None, map(_words, terms)), key=len, reverse=True):
        m = re.search(rf"(?:^|\s)(\d+|{'|'.join(NUMBER_WORDS)})\s+(?:\S+\s+)?{re.escape(term)}(?!\S)", text)
        if m:
            n = m.group(1)
            return int(n) if n.isdigit() else NUMBER_WORDS[n]
    # Mis-heard product word ("ek harfik" for Harpic): find a word that sounds like an alias, read the number before it.
    words = text.split()
    for i, w in enumerate(words):
        if any(len(t) >= 4 and _sounds_like(w, t) for term in terms for t in _words(term).split()):
            for n in reversed(words[max(0, i - 2):i]):
                if n.isdigit() or n in NUMBER_WORDS:
                    return int(n) if n.isdigit() else NUMBER_WORDS[n]
    return None


class OrderFlow:
    def __init__(self, hub):
        self.hub = hub
        self.state: dict[int, dict] = {}  # customer_id -> order lines, pending substitute, active bill

    def _state(self, customer_id: int) -> dict:
        return self.state.setdefault(customer_id, {"lines": [], "pending": None, "active_bill": None})

    def payment_confirmed(self, customer_id: int, bill_id: int):
        """Close the matching bill in this customer's chat state."""
        st = self._state(customer_id)
        if st.get("active_bill") == bill_id:
            st["active_bill"] = None

    async def _extract(self, text: str, context: str, user: dict) -> dict:
        catalog = await self._call("inventory__get_order_catalog", {}, user)
        normalized = _words(text)
        words = [w for w in normalized.split() if w not in NOT_PRODUCTS]
        # Speech-to-text can split a brand ("hard pick" for Harpic), so also try each pair of words joined.
        heard = words + [a + b for a, b in zip(words, words[1:])]
        candidates = []
        for product in catalog.get("products", []):
            aliases = [product["name"], product.get("brand", "")]
            aliases.extend(product.get("aliases", "").split("|"))
            matched = False
            for alias in filter(None, aliases):
                alias_words = re.findall(WORD, alias.lower())
                phrase = " ".join(alias_words)
                if phrase and re.search(r"(?<!\S)" + re.escape(phrase) + r"(?!\S)", normalized):
                    matched = True
                    break
                if any(
                    len(word) >= 4 and len(alias_word) >= 4
                    and difflib.SequenceMatcher(None, word, alias_word).ratio() >= SPELLING_MATCH
                    for word in words for alias_word in alias_words
                ) or any(len(alias_word) >= 4 and _sounds_like(word, alias_word)
                         for word in heard for alias_word in alias_words):
                    matched = True
                    break
            if matched:
                candidates.append(product)
        catalog_context = (
            "Retrieved catalog matches from the customer's exact message. Only order products listed here. "
            "Return each listed product's exact name; never add a product from purchase history unless the customer "
            "explicitly asks for their usual/previous item.\n"
            + json.dumps(candidates, ensure_ascii=False)
        )
        prompt = EXTRACT_PROMPT.format(
            cats=", ".join(CATEGORIES),
            context=(context + "\n" + catalog_context).strip(),
        )
        resp = await _client.chat(
            model=MODEL,
            messages=[{"role": "system", "content": prompt}, {"role": "user", "content": text}],
            format=SCHEMA, options={"temperature": 0}, think=False,
        )
        try:
            intent = json.loads(resp.message.content)
        except json.JSONDecodeError:
            return {"intent": "other", "items": [], "choice": ""}
        history_cue = any(cue in normalized for cue in ("pichli baar", "last time", "usual", "hamesha", "woh wala"))
        grounded = []
        for item in intent.get("items", []):
            if item.get("from_history") and history_cue:  # "woh wala biscuit": resolved from purchase history
                grounded.append(item)
            elif product := _ground(item.get("name", ""), candidates):
                item["name"] = product["name"]
                item["product"] = product  # keep the match; a name search could pick a different pack
                item["from_history"] = False
                item["qty"] = _qty_before(product, normalized) or item.get("qty") or 1
                grounded.append(item)
        intent["items"] = grounded
        return intent

    @staticmethod
    def _record_reply(messages, text: str, reply: str) -> dict:
        messages.extend([
            {"role": "user", "content": text},
            {"role": "assistant", "content": reply},
        ])
        return {"reply": reply, "bill": None}

    async def _call(self, tool, args, user):
        return await self.hub.call(tool, args, actor=f"customer-agent ({user['name']})")

    async def _resolve(self, item: dict, user: dict):
        """Find the product the customer means. Returns a product dict or None."""
        cid = user["customer_id"]
        if item.get("from_history"):
            cat = item.get("category") or item.get("name", "")
            hist = await self._call("memory__get_purchase_history", {"customer_id": cid, "category": cat}, user)
            if hist.get("purchases"):
                p = hist["purchases"][0]
                return {"product_id": p["product_id"], "name": p["name"], "price": p["price"], "remembered": True}
        if item.get("product"):
            p = item["product"]
            return {"product_id": p["product_id"], "name": p["name"], "price": p["price"]}
        found = await self._call("inventory__search_product", {"query": item["name"]}, user)
        results = found.get("results", [])
        if not results and item.get("category"):
            found = await self._call("inventory__search_product", {"query": item["category"]}, user)
            results = found.get("results", [])
        return results[0] if results else None

    async def turn(self, user: dict, text: str, messages: list, approvals) -> dict:
        cid = user["customer_id"]
        st = self._state(cid)
        context = ""
        if st["pending"]:
            opts = ", ".join(o["name"] for o in st["pending"]["options"])
            context = f'The shop just asked the customer to choose a substitute for {st["pending"]["for"]}: {opts}.'
        intent = await self._extract(text, context, user)
        kind = intent.get("intent")

        # Asking about another customer, or to change prices/stock: refuse in code, not by trusting the model.
        if await self._owner_only(text, cid):
            return self._record_reply(messages, text,
                                      "Maaf kijiye, yeh sirf dukaan ke maalik dekh ya badal sakte hain. "
                                      "Aapke liye kuch order karna hai?")

        if kind == "price":
            # Prices come from the catalog, never from the model.
            known = [i["product"] for i in intent.get("items", []) if i.get("product")]
            if not known:
                return self._record_reply(messages, text, "Kis cheez ka price chahiye? Product ka naam bataiye.")
            listed = "\n".join(f"• {p['name']} — {_fmt_price(p['price'])}" for p in known)
            return self._record_reply(messages, text, f"Price:\n{listed}\nOrder karna hai?")

        if kind == "udhaar":
            bal = await self._call("billing__get_udhaar_balance", {"customer_id": cid}, user)
            due = bal.get("udhaar_due", 0)
            return {"reply": f"Aapka udhaar abhi {_fmt_price(due)} hai." if due else "Aapka koi udhaar baaki nahi hai.",
                    "bill": None}

        if kind == "payment":
            bill_id = st.get("active_bill")
            if not bill_id:
                return self._record_reply(messages, text, "Shukriya! Payment settled. Kuch aur chahiye?")
            bill = await self._call("billing__get_bill", {"bill_id": bill_id}, user)
            if bill.get("error") or bill.get("customer_id") != cid:
                st["active_bill"] = None
                return self._record_reply(messages, text, "Shukriya! Kuch aur chahiye?")
            if bill.get("status") == "pending":
                result = await self._call("billing__mark_paid", {"bill_id": bill_id}, user)
                if not result.get("ok"):
                    return self._record_reply(messages, text, "Payment status check nahi ho paya. Bill card par status dekh lijiye.")
            st["active_bill"] = None
            return self._record_reply(messages, text, "Payment settled. Dhanyavaad! Kuch aur chahiye?")

        if st["pending"] and kind in ("choose", "confirm", "cancel", "order"):
            return await self._answer_substitute(user, st, intent, text)

        if kind == "order":
            if intent.get("items"):
                return await self._new_order(user, st, intent["items"])
            return {"reply": "Catalog mein exact item nahi mila. Kripya product ka naam ya brand batayein.", "bill": None}

        # Anything else: let the full tool-using agent handle it.
        messages.append({"role": "user", "content": text})
        return await run_turn(self.hub, user, messages, approvals)

    async def _owner_only(self, text: str, cid: int) -> bool:
        words = _words(text)
        if re.search(r"(?<!\S)(price|prices|rate|daam|dam|keemat|kimat|stock|discount)(?!\S)", words) and \
                re.search(r"(?<!\S)(kar|karo|kardo|do|change|badal|badlo|kam|badha|set|update)(?!\S)", words):
            return True
        others = await self.hub.call("memory__list_customers", {}, log=False)
        return any(_has_phrase(words, _words(c["name"].split()[0]))
                   for c in others.get("customers", []) if c["customer_id"] != cid)

    async def _new_order(self, user, st, items):
        lines, missing, notes = [], [], []
        for it in items:
            p = await self._resolve(it, user)
            if not p:
                missing.append(it["name"])
                continue
            lines.append({"product_id": p["product_id"], "name": p["name"], "price": p["price"],
                          "qty": max(1, int(it.get("qty") or 1))})
            if p.get("remembered"):
                notes.append(f"Pichli baar aapne {p['name']} liya tha.")
        st["lines"], st["pending"] = lines, None
        if not lines:
            return {"reply": f"Maaf kijiye, {', '.join(missing)} samajh nahi aaya. Thoda aur bataiye?", "bill": None}
        prefix = " ".join(notes)
        if missing:
            prefix += f" {', '.join(missing)} hamare paas nahi mila."
        return await self._check_and_bill(user, st, prefix.strip())

    async def _check_and_bill(self, user, st, prefix=""):
        check = await self._call("inventory__check_items",
                                 {"items": [{"product_id": l["product_id"], "qty": l["qty"]} for l in st["lines"]]}, user)
        for entry in check.get("items", []):
            if not entry.get("available"):
                options = entry.get("substitutes", [])
                line = next(l for l in st["lines"] if l["product_id"] == entry["product_id"])
                ok = [l["name"] for l in st["lines"] if l is not line]
                have = ("Yeh mil jayenge:\n" + "\n".join(f"• {n}" for n in ok) + "\n") if ok else ""
                if not options:
                    st["lines"].remove(line)
                    msg = f"{prefix} {have}{line['name']} abhi khatam hai aur koi substitute nahi hai."
                    if not st["lines"]:
                        return {"reply": msg.strip(), "bill": None}
                    return await self._check_and_bill(user, st, msg.strip())
                st["pending"] = {"for": line["name"], "product_id": line["product_id"], "options": options}
                offer = " ya ".join(f"{o['name']} ({_fmt_price(o['price'])})" for o in options[:2])
                return {"reply": f"{prefix} {have}{line['name']} abhi khatam hai. {offer} chalega?".strip(),
                        "bill": None}
        bill = await self._call("billing__create_bill", {
            "customer_id": user["customer_id"],
            "items": [{"product_id": l["product_id"], "qty": l["qty"]} for l in st["lines"]]}, user)
        if "error" in bill:
            return {"reply": f"Bill nahi ban paya: {bill['error']}", "bill": None}
        st["lines"], st["pending"] = [], None
        st["active_bill"] = bill["bill_id"]
        summary = "\n".join(f"• {l['name']} × {l['qty']} — {_fmt_price(l['amount'])}" for l in bill["lines"])
        reply = f"{prefix}\nAapka bill:\n{summary}\nTotal {_fmt_price(bill['total'])}. UPI ya udhaar?".strip()
        return {"reply": reply, "bill": bill}

    async def _answer_substitute(self, user, st, intent, text):
        pending = st["pending"]
        options = pending["options"]
        line = next(l for l in st["lines"] if l["product_id"] == pending["product_id"])
        if intent.get("intent") == "cancel":
            st["lines"].remove(line)
            st["pending"] = None
            if not st["lines"]:
                return {"reply": "Theek hai, kuch aur chahiye toh bataiye.", "bill": None}
            return await self._check_and_bill(user, st, f"Theek hai, {line['name']} hata diya.")
        said = (intent.get("choice") or text).lower()
        pick = None
        if intent.get("intent") == "confirm" and len(options) == 1:
            pick = options[0]
        if not pick:
            found = await self._call("inventory__search_product", {"query": said}, user)
            ids = {o["product_id"] for o in options}
            pick = next((r for r in found.get("results", []) if r["product_id"] in ids), None)
        if not pick:
            names = {o["name"].lower(): o for o in options}
            close = difflib.get_close_matches(said, names, n=1, cutoff=0.3)
            pick = names[close[0]] if close else None
        if not pick:
            offer = " ya ".join(o["name"] for o in options[:2])
            return {"reply": f"Kaunsa chahiye: {offer}?", "bill": None}
        line.update(product_id=pick["product_id"], name=pick["name"], price=pick["price"])
        st["pending"] = None
        return await self._check_and_bill(user, st, f"{pick['name']} de diya.")
