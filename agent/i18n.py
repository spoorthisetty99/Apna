"""Customer replies in the language picked on the kiosk: Hinglish (as written), English or Hindi.

The order flow writes fixed Hinglish templates (so prices and products are never invented); here each template
phrase is swapped for its English or Hindi version. Product names and prices pass through untouched.
"""
import re

LANGS = {"hinglish", "english", "hindi"}
N = r"([^.\n\s][^.\n]*?)"  # a product name or list: never starts with a space or crosses a full stop

# (Hinglish pattern, English, Hindi). Order matters: longer phrases first. \1, \2 keep captured names or amounts.
PHRASES = [
    (r"Maaf kijiye, yeh sirf dukaan ke maalik dekh ya badal sakte hain\. Aapke liye kuch order karna hai\?",
     "Sorry, only the shop owner can see or change that. Would you like to order something?",
     "माफ़ कीजिए, यह सिर्फ़ दुकान के मालिक देख या बदल सकते हैं। आपके लिए कुछ ऑर्डर करना है?"),
    (r"Kis cheez ka price chahiye\? Product ka naam bataiye\.",
     "Which item's price do you need? Please tell me the product name.",
     "किस चीज़ का दाम चाहिए? प्रोडक्ट का नाम बताइए।"),
    (r"Catalog mein exact item nahi mila\. Kripya product ka naam ya brand batayein\.",
     "I couldn't find that item. Please tell me the product name or brand.",
     "यह सामान नहीं मिला। कृपया प्रोडक्ट का नाम या ब्रांड बताइए।"),
    (r"Payment status check nahi ho paya\. Bill card par status dekh lijiye\.",
     "I couldn't check the payment status. Please look at the bill.",
     "पेमेंट की स्थिति नहीं देख पाया। कृपया बिल देखिए।"),
    (r"Shukriya! Payment settled\. Kuch aur chahiye\?", "Thank you! Payment settled. Anything else?",
     "शुक्रिया! पेमेंट हो गया। कुछ और चाहिए?"),
    (r"Payment settled\. Dhanyavaad! Kuch aur chahiye\?", "Payment settled. Thank you! Anything else?",
     "पेमेंट हो गया। धन्यवाद! कुछ और चाहिए?"),
    (r"Payment settled\. Dhanyavaad!", "Payment settled. Thank you!", "पेमेंट हो गया। धन्यवाद!"),
    (r"Shukriya! Kuch aur chahiye\?", "Thank you! Anything else?", "शुक्रिया! कुछ और चाहिए?"),
    (r"Theek hai, bill udhaar mein add ho gaya\.", "Okay, the bill has been added to your credit (udhaar).",
     "ठीक है, बिल उधार में लिख दिया।"),
    (r"Theek hai, order cancel kar diya\. Kuch aur chahiye\?", "Okay, I've cancelled the order. Anything else?",
     "ठीक है, ऑर्डर कैंसल कर दिया। कुछ और चाहिए?"),
    (r"Bill khali ho gaya, isliye cancel kar diya\.", "The bill is empty now, so I cancelled it.",
     "बिल खाली हो गया, इसलिए कैंसल कर दिया।"),
    (r"Theek hai, kuch aur chahiye toh bataiye\.", "Okay, tell me if you need anything else.",
     "ठीक है, कुछ और चाहिए तो बताइए।"),
    (r"Aapka koi udhaar baaki nahi hai\.", "You have no credit (udhaar) due.", "आपका कोई उधार बाकी नहीं है।"),
    (r"Aapka udhaar abhi (₹[\d,.]+) hai\.", r"Your credit (udhaar) due is \1.", r"आपका उधार अभी \1 है।"),
    (rf"Maaf kijiye, {N} samajh nahi aaya\. Thoda aur bataiye\?", r"Sorry, I didn't understand \1. Could you say a bit more?",
     r"माफ़ कीजिए, \1 समझ नहीं आया। थोड़ा और बताइए?"),
    (rf"Pichli baar aapne {N} liya tha\.", r"Last time you bought \1.", r"पिछली बार आपने \1 लिया था।"),
    (rf"{N} bill se hata diya\. Updated total Rs ([\d.]+)\.", r"Removed \1 from the bill. New total ₹\2.",
     r"\1 बिल से हटा दिया। नया टोटल ₹\2।"),
    (rf"Theek hai, {N} hata diya\.", r"Okay, removed \1.", r"ठीक है, \1 हटा दिया।"),
    (rf"{N} hamare paas nahi mila\.", r"We don't have \1.", r"\1 हमारे पास नहीं मिला।"),
    (r"abhi khatam hai aur koi substitute nahi hai\.", "is out of stock and there is no substitute.",
     "अभी खत्म है और कोई विकल्प नहीं है।"),
    (r"abhi khatam hai\.", "is out of stock.", "अभी खत्म है।"),
    (r"(\(₹[\d.]+\)) ya ", r"\1 or ", r"\1 या "),
    (r"chalega\?", "— would that be okay?", "चलेगा?"),
    (rf"Kaunsa chahiye: {N} ya {N}\?", r"Which one would you like: \1 or \2?", r"कौन सा चाहिए: \1 या \2?"),
    (r"Yeh mil jayenge:", "These are available:", "ये मिल जाएंगे:"),
    (r"Bill nahi ban paya:", "Could not make the bill:", "बिल नहीं बन पाया:"),
    (r"Aapka bill:", "Your bill:", "आपका बिल:"),
    (r"UPI ya udhaar\?", "Pay by UPI or add to credit (udhaar)?", "UPI से या उधार में?"),
    (r"Order karna hai\?", "Would you like to order?", "ऑर्डर करना है?"),
    (r"^Price:", "Price:", "दाम:"),
    (r"Total (₹)", r"Total \1", r"कुल \1"),
    (rf"{N} de diya\.", r"Added \1.", r"\1 दे दिया।"),
]


def translate(text: str, lang: str) -> str:
    lang = (lang or "hinglish").lower()
    if lang not in ("english", "hindi") or not text:
        return text
    col = 1 if lang == "english" else 2
    out = []
    for line in text.split("\n"):  # line by line, so names on bullet lines never get mixed into a phrase
        for row in PHRASES:
            line = re.sub(row[0], row[col], line)
        out.append(line.strip())
    return "\n".join(out)


def instruction(lang: str) -> str:
    """Extra system-prompt line for the free-form agent replies."""
    lang = (lang or "hinglish").lower()
    if lang == "english":
        return "\nLANGUAGE: the customer chose English. Reply only in simple English (this overrides the Hinglish rule)."
    if lang == "hindi":
        return ("\nLANGUAGE: the customer chose Hindi. Reply only in Hindi written in Devanagari script "
                "(this overrides the Roman-letters rule). Keep product names as they are.")
    return ""
