// Counter kiosk: pick a language and who you are, talk to the store agent, pay, and the screen resets.
(() => {
  const IDLE_WARN_MS = 75_000;   // nobody touching the kiosk: warn, then go back to the welcome screen
  const IDLE_RESET_MS = 90_000;
  const DONE_SECONDS = 6;

  // Screen text in the three kiosk languages. The agent's replies are translated on the server.
  const T = {
    hinglish: {
      name: 'Hinglish', hello: 'Namaste! 🙏', who: 'Bol ke ya likh ke order kijiye. Pehle bataiye, aap kaun hain?',
      phone: 'Ya apna phone number likhiye', find: 'Dhoondhein', newWelcome: 'Dukaan mein aapka swagat hai! Aaj kya chahiye? 🎤 dabake boliye, ya neeche likhiye.',
      phoneDigits: 'Naye customer ke liye 4 se 15 digits wala number likhiye.', end: '✕  Khatam karein', type: 'Bhaiya, 2 Maggi aur ek doodh…',
      hint: '🎤 dabaiye, boliye, phir dobara dabaiye', yourBill: 'Aapka bill', cancelOrder: 'Order cancel', total: 'Total',
      scan: 'UPI app se scan kijiye', paidUpi: '✓  Paid by UPI', udhaar: 'Udhaar mein likh do', thanks: 'Dhanyavaad!',
      greet: (n) => `Namaste ${n} ji! 👋 Kya chahiye aaj? 🎤 dabake boliye, ya neeche likhiye.`, helloName: (n) => `Namaste, ${n} ji`,
      lastOrder: 'Pichli baar wala order', udhaarQ: 'Mera udhaar kitna hai?', priceQ: 'Maggi ka price kitna hai?',
      orderSug1: '2 Maggi aur ek doodh de do', orderSug2: 'Parle-G ke 2 packet dena', orderSug3: 'Ek bread aur 6 ande de do',
      want: (x) => `${x} de do`, no: 'Nahi, rehne do', wait: 'Ek second…', error: 'Maaf kijiye, kuch gadbad ho gayi. Dobara boliye?',
      paidText: (t) => `${t} ka payment ho gaya.`, udhaarText: (t, d) => `${t} udhaar mein likh diya. Kul udhaar: ${d}.`,
      countdown: (s) => `Agle customer ke liye screen ${s} second mein taiyaar…`, idle: 'Koi hai? Screen 15 second mein reset ho jayegi.',
      confirmEnd: 'Bill abhi pay nahi hua hai. Phir bhi khatam karein?', confirmCancel: 'Poora order cancel karein?',
    },
    english: {
      name: 'English', hello: 'Welcome! 🙏', who: 'Order by speaking or typing. First, tell us who you are.',
      phone: 'Or type your phone number', find: 'Find me', newWelcome: 'Welcome to the store! What would you like today? Tap 🎤 and speak, or type below.',
      phoneDigits: 'Enter a number with 4 to 15 digits to start as a new customer.', end: '✕  Finish', type: '2 Maggi and one milk, please…',
      hint: 'Tap 🎤, speak, then tap again', yourBill: 'Your bill', cancelOrder: 'Cancel order', total: 'Total',
      scan: 'Scan with any UPI app', paidUpi: '✓  Paid by UPI', udhaar: 'Add to my credit (udhaar)', thanks: 'Thank you!',
      greet: (n) => `Hello ${n}! 👋 What would you like today? Tap 🎤 and speak, or type below.`, helloName: (n) => `Hello, ${n}`,
      lastOrder: 'My last order again', udhaarQ: 'How much udhaar do I owe?', priceQ: 'What is the price of Maggi?',
      orderSug1: '2 Maggi and one milk, please', orderSug2: '2 packets of Parle-G, please', orderSug3: 'One bread and 6 eggs, please',
      want: (x) => `${x} please`, no: 'No, leave it', wait: 'One second…', error: 'Sorry, something went wrong. Could you say that again?',
      paidText: (t) => `Payment of ${t} received.`, udhaarText: (t, d) => `${t} added to your credit. Total due: ${d}.`,
      countdown: (s) => `Ready for the next customer in ${s} seconds…`, idle: 'Still there? The screen resets in 15 seconds.',
      confirmEnd: 'The bill is not paid yet. Finish anyway?', confirmCancel: 'Cancel the whole order?',
    },
    hindi: {
      name: 'हिंदी', hello: 'नमस्ते! 🙏', who: 'बोलकर या लिखकर ऑर्डर कीजिए। पहले बताइए, आप कौन हैं?',
      phone: 'या अपना फ़ोन नंबर लिखिए', find: 'ढूंढें', newWelcome: 'दुकान में आपका स्वागत है! आज क्या चाहिए? 🎤 दबाकर बोलिए, या नीचे लिखिए।',
      phoneDigits: 'नए ग्राहक के लिए 4 से 15 अंकों वाला नंबर लिखें।', end: '✕  खत्म करें', type: 'भैया, 2 मैगी और एक दूध…',
      hint: '🎤 दबाइए, बोलिए, फिर दोबारा दबाइए', yourBill: 'आपका बिल', cancelOrder: 'ऑर्डर कैंसल', total: 'कुल',
      scan: 'UPI ऐप से स्कैन कीजिए', paidUpi: '✓  UPI से पेमेंट हो गया', udhaar: 'उधार में लिख दो', thanks: 'धन्यवाद!',
      greet: (n) => `नमस्ते ${n} जी! 👋 आज क्या चाहिए? 🎤 दबाकर बोलिए, या नीचे लिखिए।`, helloName: (n) => `नमस्ते, ${n} जी`,
      lastOrder: 'पिछली बार वाला ऑर्डर', udhaarQ: 'मेरा उधार कितना है?', priceQ: 'मैगी का दाम कितना है?',
      orderSug1: '2 मैगी और एक दूध दीजिए', orderSug2: 'पारले-जी के 2 पैकेट दीजिए', orderSug3: 'एक ब्रेड और 6 अंडे दीजिए',
      want: (x) => `${x} दे दो`, no: 'नहीं, रहने दो', wait: 'एक सेकंड…', error: 'माफ़ कीजिए, कुछ गड़बड़ हो गई। दोबारा बोलिए?',
      paidText: (t) => `${t} का पेमेंट हो गया।`, udhaarText: (t, d) => `${t} उधार में लिख दिया। कुल उधार: ${d}।`,
      countdown: (s) => `अगले ग्राहक के लिए स्क्रीन ${s} सेकंड में तैयार…`, idle: 'कोई है? स्क्रीन 15 सेकंड में रीसेट हो जाएगी।',
      confirmEnd: 'बिल अभी पे नहीं हुआ है। फिर भी खत्म करें?', confirmCancel: 'पूरा ऑर्डर कैंसल करें?',
    },
  };

  let lang = 'hinglish';
  try { lang = localStorage.getItem('apna-kiosk-lang') || 'hinglish'; } catch { /* private mode */ }
  const t = () => T[lang] || T.hinglish;
  let customer = null;  // {customer_id, name}
  let bill = null;
  let busy = false;
  let lastOrder = [];   // [{qty, name}] from memory-mcp
  let idleWarn, idleReset, countdownTimer;

  const show = (id) => ['welcome', 'chat-screen', 'done'].forEach(s => $(s).classList.toggle('hidden', s !== id));
  const firstName = (n) => String(n || '').split(' ')[0];

  function applyLanguage() {
    document.documentElement.lang = lang === 'hindi' ? 'hi' : 'en';
    document.body.classList.toggle('deva', lang === 'hindi');
    document.querySelectorAll('[data-t]').forEach(el => { el.textContent = t()[el.dataset.t]; });
    document.querySelectorAll('[data-ph]').forEach(el => { el.placeholder = t()[el.dataset.ph]; });
    document.querySelectorAll('.lang-switch').forEach(box => {
      box.innerHTML = Object.entries(T).map(([k, v]) => `<button type="button" data-lang="${k}" class="${k === lang ? 'on' : ''}">${v.name}</button>`).join('');
    });
    if (customer) { $('hello').textContent = t().helloName(firstName(customer.name)); setChips(''); }
  }

  // ---------- 1. welcome ----------
  async function loadPeople() {
    const {customers} = await api('/api/customers');
    $('people').innerHTML = customers.map(c => `<button class="person" data-id="${c.customer_id}" data-name="${esc(c.name)}"><span class="avatar">${initials(c.name)}</span><b>${esc(firstName(c.name))}</b><small>${esc(c.name.split(' ').slice(1).join(' '))}</small></button>`).join('');
  }

  $('phone-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const q = $('phone').value.trim();
    $('phone-results').innerHTML = '';
    if (!q) return;
    try {
      const {customers} = await api(`/api/identify?q=${encodeURIComponent(q)}`);
      if (customers.length) {
        $('phone-results').innerHTML = customers.map(c => `<button class="person small" data-id="${c.customer_id}" data-name="${esc(c.name)}"><span class="avatar">${initials(c.name)}</span><b>${esc(c.name)}</b></button>`).join('');
        return;
      }
      const digits = q.replace(/\D/g, '');
      if (digits.length < 4) {
        $('phone-results').innerHTML = `<p>${esc(t().phoneDigits)}</p>`;
        return;
      }
      if (digits.length > 15) {
        $('phone-results').innerHTML = `<p>${esc(t().phoneDigits)}</p>`;
        return;
      }
      const c = await api('/api/customers', {
        method: 'POST',
        body: {name: `Customer ${digits.slice(-4)}`, phone: q, language: T[lang].name},
      });
      start({customer_id: c.customer_id, name: c.name}, true);
      loadPeople().catch((err) => toast(err.message));
    } catch (err) { $('phone-results').innerHTML = `<p>${esc(err.message)}</p>`; }
  });

  // ---------- 2. chat ----------
  function bubble(who, text, list) {
    const row = document.createElement('div');
    row.className = `msg ${who}`;
    row.textContent = text;
    if (list && list.length) {
      const ul = document.createElement('ul');
      list.forEach(i => { const li = document.createElement('li'); li.textContent = i; ul.appendChild(li); });
      row.appendChild(ul);
    }
    $('thread').appendChild(row);
    $('thread').scrollTop = $('thread').scrollHeight;
    return row;
  }

  function setChips(reply) {
    // "A (₹30) ya/or/या B (₹40) chalega?" -> one big button per substitute.
    const line = String(reply || '').split('\n').find(l => /\(₹[\d.]+\)\s+(ya|or|या)\s+/.test(l));
    let chips;
    if (line) {
      const [first, rest] = line.split(/\(₹[\d.]+\)\s+(?:ya|or|या)\s+/);
      const a = first.split(/[.।]\s+/).pop().trim();
      const b = rest.split(/\s*\(₹/)[0].trim();
      chips = [[t().want(a)], [t().want(b)], [t().no]];
    } else if (bill) {
      chips = [];
    } else {
      chips = [lastOrder.length && [t().lastOrder, 'repeat'], [t().orderSug1], [t().orderSug2], [t().orderSug3], [t().udhaarQ], [t().priceQ]].filter(Boolean);
    }
    $('chips').innerHTML = chips.map(([label, kind]) => `<button type="button" data-chip="${esc(label)}" ${kind ? `data-kind="${kind}"` : ''}>${esc(label)}</button>`).join('');
  }

  function renderBill() {
    $('kiosk-main').classList.toggle('has-bill', !!bill);
    $('bill').classList.toggle('hidden', !bill);
    if (!bill) return;
    $('bill-lines').innerHTML = bill.lines.map(l => `<div class="line"><span class="em">${emojiFor(l.name)}</span><div><b>${esc(l.name)}</b><small>${l.qty} × ${rupees(l.price)}</small></div><strong>${rupees(l.amount ?? l.price * l.qty)}</strong><button class="x" data-remove="${l.product_id}" aria-label="Remove ${esc(l.name)}">✕</button></div>`).join('');
    $('bill-total').textContent = rupees(bill.total);
    $('qr').src = `/api/qr?data=${encodeURIComponent(bill.upi_link)}`;
    document.querySelectorAll('[data-pay]').forEach(b => b.disabled = false);
  }

  async function send(text, shown) {
    text = (text || '').trim();
    if (!text || busy || !customer) return;
    busy = true;
    bubble('me', shown ? shown.label : text, shown && shown.items);
    const typing = bubble('agent typing', t().wait);
    try {
      const d = await api('/api/chat', {method: 'POST', body: {role: 'customer', customer_id: customer.customer_id, text, lang}});
      typing.remove();
      bubble('agent', d.reply || '…');
      if (d.bill) { bill = d.bill; renderBill(); }
      setChips(d.reply);
    } catch (e) {
      typing.remove();
      bubble('agent error', t().error);
    } finally {
      busy = false;
    }
  }

  function repeatLastOrder() {
    // Sent to the agent as a normal order (so stock and substitutes are checked), shown as a list.
    send(lastOrder.map(p => `${p.qty} ${p.name}`).join(', ') + ' de do',
         {label: t().lastOrder + ':', items: lastOrder.map(p => `${p.name} × ${p.qty}`)});
  }

  async function removeItem(productId) {
    try {
      const d = await api(`/api/bills/${bill.bill_id}/items/${productId}`, {method: 'DELETE', body: {customer_id: customer.customer_id, lang}});
      bill = d.cancelled ? null : d;
      renderBill();
      bubble('agent', d.reply);
      setChips('');
    } catch (e) { toast(e.message); }
  }

  async function cancelOrder() {
    if (!bill || !confirm(t().confirmCancel)) return;
    try {
      const d = await api(`/api/bills/${bill.bill_id}/cancel`, {method: 'POST', body: {customer_id: customer.customer_id, lang}});
      bill = null;
      renderBill();
      bubble('agent', d.reply);
      setChips('');
    } catch (e) { toast(e.message); }
  }

  async function pay(method) {
    if (!bill) return;
    document.querySelectorAll('[data-pay]').forEach(b => b.disabled = true);  // no double payment
    try {
      const d = await api(`/api/bills/${bill.bill_id}/pay`, {method: 'POST', body: {customer_id: customer.customer_id, method, lang}});
      if (!d.closed) throw new Error('Payment not recorded');
      finish(method === 'udhaar' ? t().udhaarText(rupees(bill.total), rupees(d.udhaar_due)) : t().paidText(rupees(bill.total)));
    } catch (e) {
      toast(e.message);
      document.querySelectorAll('[data-pay]').forEach(b => b.disabled = false);
    }
  }

  async function start(c, isNew = false) {
    customer = c;
    bill = null;
    lastOrder = [];
    $('thread').innerHTML = '';
    $('hello').textContent = t().helloName(firstName(c.name));
    renderBill();
    show('chat-screen');
    bubble('agent', isNew ? t().newWelcome : t().greet(firstName(c.name)));
    setChips('');
    poke();
    try {  // "my last order" chip, from memory-mcp
      const h = await api(`/api/customers/${c.customer_id}/history`);
      const last = h.purchases.length ? h.purchases[0].date : null;
      lastOrder = h.purchases.filter(p => p.date === last).map(p => ({qty: p.qty, name: p.name}));
      if (!bill) setChips('');
    } catch { /* chip is optional */ }
  }

  // ---------- 3. done, and back to the start ----------
  function finish(text) {
    $('done-text').textContent = text;
    show('done');
    let left = DONE_SECONDS;
    const tick = () => { $('countdown').textContent = t().countdown(left); if (left-- <= 0) reset(); };
    clearInterval(countdownTimer);
    tick();
    countdownTimer = setInterval(tick, 1000);
  }

  function reset() {
    clearInterval(countdownTimer);
    clearTimeout(idleWarn); clearTimeout(idleReset);
    if (customer) api('/api/session/end', {method: 'POST', body: {customer_id: customer.customer_id}}).catch(() => {});
    customer = null; bill = null;
    $('thread').innerHTML = '';
    $('phone').value = '';
    $('phone-results').innerHTML = '';
    show('welcome');
  }

  // A forgotten session must not stay on screen for the next person.
  function poke() {
    clearTimeout(idleWarn); clearTimeout(idleReset);
    if (!customer) return;
    idleWarn = setTimeout(() => toast(t().idle), IDLE_WARN_MS);
    idleReset = setTimeout(reset, IDLE_RESET_MS);
  }
  ['pointerdown', 'keydown'].forEach(ev => document.addEventListener(ev, poke, {passive: true}));

  // ---------- wiring ----------
  document.addEventListener('click', (e) => {
    const langBtn = e.target.closest('[data-lang]');
    if (langBtn) {
      lang = langBtn.dataset.lang;
      try { localStorage.setItem('apna-kiosk-lang', lang); } catch { /* private mode */ }
      return applyLanguage();
    }
    const person = e.target.closest('[data-id]');
    if (person) return start({customer_id: Number(person.dataset.id), name: person.dataset.name});
    const chip = e.target.closest('[data-chip]');
    if (chip) return chip.dataset.kind === 'repeat' ? repeatLastOrder() : send(chip.dataset.chip);
    const rm = e.target.closest('[data-remove]');
    if (rm) return removeItem(Number(rm.dataset.remove));
    const p = e.target.closest('[data-pay]');
    if (p && !p.disabled) return pay(p.dataset.pay);
  });
  $('cancel-order').addEventListener('click', cancelOrder);
  $('composer').addEventListener('submit', (e) => { e.preventDefault(); send($('text').value); $('text').value = ''; });
  $('end-session').addEventListener('click', () => {
    if (bill && !confirm(t().confirmEnd)) return;
    reset();
  });
  $('done').addEventListener('click', reset);  // tap the thank-you screen to skip the countdown
  attachMic($('mic'), (text) => send(text), () => lang);

  applyLanguage();
  loadShop();
  loadPeople().catch(() => { $('people').innerHTML = '<p>Server se connect nahi ho paya.</p>'; });
})();
