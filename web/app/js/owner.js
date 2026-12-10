// Owner dashboard: every number comes from the MCP servers through the FastAPI backend. Nothing here is mock data.
(() => {
  let view = 'overview';
  let state = {approvals: [], events: [], low_stock: [], orders_on_the_way: 0};
  let selectedCustomer = null;
  let vendorApproval = null;

  const VIEWS = {
    overview: ['Overview', null, "Here's what's happening at your store today."],
    inventory: ['Inventory', 'Inventory', 'Live stock from inventory-mcp. Low items can be reordered from the supplier in one click.'],
    orders: ['Supplier orders', 'Supplier orders', 'Everything sent to your suppliers. Mark an order received when the delivery arrives — stock updates automatically.'],
    approvals: ['Approvals', 'Approvals', 'Nothing is sent to a supplier or changed in your shop until you approve it here.'],
    customers: ['Customers', 'Your regulars', 'What each customer buys, remembered by the agent (memory-mcp).'],
    udhar: ['Udhār', 'Udhār ledger', 'Customer credit from billing-mcp. Record a repayment when a customer pays back.'],
    demand: ['Demand', 'Product demand', 'What sells most, and how quickly new stock gets its first sale.'],
    activity: ['Activity log', 'Activity log', 'Every MCP tool call the agents and the backend make, newest first.'],
  };

  const greeting = () => { const h = new Date().getHours(); return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'; };
  const pending = () => state.approvals.filter(a => a.status === 'pending');
  const approvalForOrder = (orderId) => state.approvals.find(a => a.kind === 'reorder' && a.args?.draft_id === orderId);
  const date = (s) => s ? new Date(String(s).replace(' ', 'T')).toLocaleString('en-IN', {day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit'}) : '';

  function stockPill(p) {
    if (p.stock <= 0) return '<span class="pill bad">Out of stock</span>';
    if (p.stock <= p.low_stock_at) return `<span class="pill warn">Low · ${p.stock} left</span>`;
    return '<span class="pill ok">In stock</span>';
  }
  function orderAction(p) {
    if (p.order_status === 'sent') return '<button class="btn ghost" data-view="orders">🚚 On order</button>';
    if (p.order_status === 'draft') return '<button class="btn amber" data-view="approvals">Awaiting approval</button>';
    if (p.stock <= p.low_stock_at) return `<button class="btn ${p.stock <= 0 ? 'primary' : ''}" data-reorder="${p.product_id}">Reorder</button>`;
    return '';
  }

  function setBadge(id, n) { const el = $(id); el.textContent = n; el.classList.toggle('hidden', !n); }

  // ---------- overview ----------
  async function overview() {
    const d = await api('/api/dashboard');
    const out = d.low_stock.filter(p => p.stock <= 0).length;
    const lowRows = d.low_stock.slice(0, 6).map(p => `
      <div class="row-item">${catBadge(p.category || p.name)}<div class="grow"><b>${esc(p.name)}</b><small>${p.stock} left · reorder at ${p.low_stock_at}</small></div>${stockPill(p)}<div class="row-actions">${orderAction(p)}</div></div>`).join('');
    const bills = d.recent_bills.map(b => {
      const st = {paid: ['ok', 'Paid'], udhaar: ['warn', 'Udhār'], pending: ['muted', 'Unpaid']}[b.status] || ['muted', b.status];
      return `<div class="row-item"><span class="avatar-sm">${initials(b.customer)}</span><div class="grow"><b>${esc(b.customer)}</b><small>Bill #${b.bill_id} · ${ago(b.created_at)}</small></div><b class="amount">${rupees(b.total)}</b><span class="pill ${st[0]}">${st[1]}</span></div>`;
    }).join('');
    return `
      <div class="kpis">
        <article class="kpi clickable" data-detail="orders"><span>Orders today</span><b>${d.orders_today}</b><small>${d.orders_today ? 'bills from the counter' : 'no bills yet today'}</small></article>
        <article class="kpi clickable" data-detail="sales"><span>Today's sales</span><b>${rupees(d.sales_today)}</b><small>${d.udhaar_today ? `<em class="warn">${rupees(d.udhaar_today)}</em> on udhār` : 'paid + udhār'}</small></article>
        <article class="kpi clickable" data-detail="restock"><span>Needs restocking</span><b>${d.low_stock.length}</b><small>${out ? `<em class="bad">${out} out of stock</em>` : 'nothing out of stock'}</small></article>
        <article class="kpi clickable" data-detail="${d.pending_approvals ? 'waiting' : 'onway'}"><span>${d.pending_approvals ? 'Waiting for you' : 'Supplier orders on the way'}</span><b>${d.pending_approvals || d.orders_on_the_way}</b><small>${d.pending_approvals ? 'approvals pending' : 'mark received on arrival'}</small></article>
      </div>
      <div class="two-col">
        <article class="card"><div class="card-head"><div><h2>Running low</h2><p>At or below the reorder level</p></div><button class="link" data-view="inventory">All inventory →</button></div>${lowRows || '<p class="empty">Everything is above its reorder level. 🎉</p>'}</article>
        <article class="card"><div class="card-head"><div><h2>Recent bills</h2><p>From the customer kiosk</p></div><button class="link" data-view="activity">Activity log →</button></div>${bills || '<p class="empty">No bills yet. Place an order on the customer kiosk.</p>'}</article>
      </div>`;
  }

  // ---------- inventory ----------
  let invFilter = 'all';
  async function inventory() {
    const {products} = await api('/api/products');
    const counts = {all: products.length, low: products.filter(p => p.stock <= p.low_stock_at).length, ordered: products.filter(p => p.order_status).length};
    const shown = products.filter(p => invFilter === 'all' || (invFilter === 'low' ? p.stock <= p.low_stock_at : p.order_status));
    const rows = shown.map(p => `<tr><td><div class="prod">${catBadge(p.category)}<b>${esc(p.name)}</b></div></td><td class="muted">${esc(p.category)}</td><td class="num">${rupees(p.price)}</td><td class="num"><b>${p.stock}</b> <small class="muted">/ ${p.low_stock_at}</small></td><td>${stockPill(p)}</td><td><div class="row-actions">${orderAction(p)}<button class="btn ghost" data-restock="${p.product_id}" data-name="${esc(p.name)}">+ Stock</button></div></td></tr>`).join('');
    return `<div class="toolbar">${['all', 'low', 'ordered'].map(f => `<button class="seg ${invFilter === f ? 'on' : ''}" data-filter="${f}">${{all: 'All', low: 'Low stock', ordered: 'On order'}[f]} <span>${counts[f]}</span></button>`).join('')}</div>
      <div class="card flush"><table class="table"><thead><tr><th>Product</th><th>Category</th><th class="num">Price</th><th class="num">Stock / min</th><th>Status</th><th>Action</th></tr></thead><tbody>${rows || '<tr><td colspan="6" class="empty">Nothing here.</td></tr>'}</tbody></table></div>`;
  }

  // ---------- supplier orders ----------
  async function orders() {
    const {orders} = await api('/api/orders');
    const card = (o) => {
      const a = approvalForOrder(o.order_id);
      const status = {draft: ['warn', 'Awaiting your approval'], sent: ['info', 'On the way'], received: ['ok', 'Received'], cancelled: ['muted', 'Cancelled']}[o.status];
      const actions = o.status === 'draft' && a && a.status === 'pending'
        ? `<button class="btn" data-decide="reject" data-id="${a.id}">Reject</button><button class="btn primary" data-decide="approve" data-id="${a.id}">Approve &amp; send</button>`
        : o.status === 'sent' ? `<button class="btn primary" data-receive="${o.order_id}">✓ Mark received</button>` : '';
      const when = o.status === 'received' ? `Received ${date(o.received_at)}` : o.status === 'sent' ? `Sent ${date(o.sent_at)}` : `Drafted ${date(o.created_at)}`;
      return `<article class="card order"><div class="card-head"><div><h2>${esc(o.supplier)}</h2><p>Order #${o.order_id} · ${when}</p></div><span class="pill ${status[0]}">${status[1]}</span></div>
        <ul class="items">${o.items.map(i => `<li>${catBadge(i.name)}<span class="grow">${esc(i.name)}</span><b>× ${i.qty}</b><small class="muted">now ${i.stock} in stock</small></li>`).join('')}</ul>
        <details><summary>Message to supplier</summary><pre>${esc(o.message)}</pre></details>
        ${actions ? `<div class="card-actions">${actions}</div>` : ''}</article>`;
    };
    const groups = [['Awaiting your approval', o => o.status === 'draft'], ['On the way', o => o.status === 'sent'], ['History', o => o.status === 'received' || o.status === 'cancelled']];
    const html = groups.map(([title, f]) => { const list = orders.filter(f); return list.length ? `<h3 class="section">${title} <span>${list.length}</span></h3><div class="grid-cards">${list.map(card).join('')}</div>` : ''; }).join('');
    return html || '<div class="card"><p class="empty">No supplier orders yet. Use Reorder on a low item in Inventory, or sell something on the kiosk — the agent drafts reorders automatically when stock drops.</p></div>';
  }

  // ---------- approvals ----------
  function approvalsView() {
    const card = (a) => `<article class="card approval ${a.status}"><div class="card-head"><div><h2>${esc(a.title)}</h2><p>${a.kind === 'reorder' ? 'Supplier reorder' : 'Requested in the agent chat'}</p></div><span class="pill ${a.status === 'pending' ? 'warn' : a.status === 'approved' ? 'ok' : 'muted'}">${a.status}</span></div>${a.detail ? `<pre>${esc(a.detail)}</pre>` : ''}${a.status === 'pending' ? `<div class="card-actions"><button class="btn" data-decide="reject" data-id="${a.id}">Reject</button><button class="btn primary" data-decide="approve" data-id="${a.id}">Approve</button></div>` : ''}</article>`;
    const open = pending(), done = state.approvals.filter(a => a.status !== 'pending');
    return (open.length ? `<h3 class="section">Waiting for you <span>${open.length}</span></h3><div class="grid-cards">${open.map(card).join('')}</div>` : '<div class="card"><p class="empty">Nothing waiting for approval. ✓</p></div>')
      + (done.length ? `<h3 class="section">Decided <span>${done.length}</span></h3><div class="grid-cards">${done.slice(0, 12).map(card).join('')}</div>` : '');
  }

  // ---------- customers ----------
  async function customers() {
    const {customers} = await api('/api/customers');
    selectedCustomer = selectedCustomer || customers[0]?.customer_id;
    const list = customers.map(c => `<button class="row-item pick ${c.customer_id === selectedCustomer ? 'on' : ''}" data-customer="${c.customer_id}"><span class="avatar-sm">${initials(c.name)}</span><div class="grow"><b>${esc(c.name)}</b><small>${esc((c.notes || '').replace(/^Prefers ([^.]+)\.\s*/, '$1 · '))}</small></div><span class="chev">›</span></button>`).join('');
    return `<div class="two-col narrow-left"><article class="card">${list}</article><article class="card" id="customer-detail">${await customerDetail(customers.find(c => c.customer_id === selectedCustomer))}</article></div>`;
  }
  async function customerDetail(c) {
    if (!c) return '<p class="empty">No customers yet.</p>';
    const h = await api(`/api/customers/${c.customer_id}/history`);
    const visits = {};
    h.purchases.forEach(p => (visits[p.date] = visits[p.date] || []).push(p));
    const spent = h.purchases.reduce((s, p) => s + p.price * p.qty, 0);
    return `<div class="card-head"><div class="who-big"><span class="avatar-lg">${initials(c.name)}</span><div><h2>${esc(c.name)}</h2><p>${Object.keys(visits).length} visits · ${rupees(spent)} spent${h.udhaar_due ? ` · <em class="warn">udhār ${rupees(h.udhaar_due)}</em>` : ''}</p></div></div></div>
      ${Object.entries(visits).map(([d, items]) => `<div class="visit"><div class="visit-head"><b>${new Date(d).toLocaleDateString('en-IN', {weekday: 'short', day: 'numeric', month: 'short'})}</b><b>${rupees(items.reduce((s, p) => s + p.price * p.qty, 0))}</b></div><ul class="items">${items.map(p => `<li>${catBadge(p.category)}<span class="grow">${esc(p.name)}</span><b>× ${p.qty}</b></li>`).join('')}</ul></div>`).join('') || '<p class="empty">No purchases recorded yet.</p>'}`;
  }

  // ---------- udhaar ----------
  async function udhar() {
    const {customers} = await api('/api/udhaar');
    const owing = customers.filter(c => c.udhaar_due > 0).sort((a, b) => b.udhaar_due - a.udhaar_due);
    const total = owing.reduce((s, c) => s + c.udhaar_due, 0);
    const rows = customers.sort((a, b) => b.udhaar_due - a.udhaar_due).map(c => `<tr><td><div class="prod"><span class="avatar-sm">${initials(c.name)}</span><b>${esc(c.name)}</b></div></td><td class="num"><b>${rupees(c.udhaar_due)}</b></td><td>${c.udhaar_due > 0 ? '<span class="pill warn">Pending</span>' : '<span class="pill ok">Clear</span>'}</td><td>${c.udhaar_due > 0 ? `<button class="btn" data-settle="${c.customer_id}" data-name="${esc(c.name)}" data-due="${c.udhaar_due}">Record payment</button>` : ''}</td></tr>`).join('');
    return `<div class="kpis three"><article class="kpi"><span>Total outstanding</span><b>${rupees(total)}</b><small>across ${owing.length} customer${owing.length === 1 ? '' : 's'}</small></article><article class="kpi"><span>Largest balance</span><b>${owing.length ? rupees(owing[0].udhaar_due) : '—'}</b><small>${owing.length ? esc(owing[0].name) : 'nobody owes anything'}</small></article><article class="kpi"><span>How udhār is added</span><b class="small">Kiosk</b><small>customer taps "Udhaar mein likh do" on a bill</small></article></div>
      <div class="card flush"><table class="table"><thead><tr><th>Customer</th><th class="num">Balance</th><th>Status</th><th>Action</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  // ---------- demand ----------
  async function demand() {
    const {products, days} = await api('/api/demand');
    const max = Math.max(1, ...products.map(p => p.units));
    const sold = products.filter(p => p.units);
    const wait = (p) => p.first_sale_at ? new Date(p.first_sale_at.replace(' ', 'T')) - new Date(p.restocked_at.replace(' ', 'T')) : null;
    const fmt = (ms) => { const m = Math.max(1, Math.round(ms / 60000)); return m < 60 ? `${m} min` : `${(m / 60).toFixed(1)} h`; };
    const fastest = products.filter(p => wait(p) != null).sort((a, b) => wait(a) - wait(b))[0];
    const rows = products.map(p => `<tr><td><div class="prod">${catBadge(p.category)}<b>${esc(p.name)}</b></div></td><td><div class="meter"><i style="width:${Math.round(100 * p.units / max)}%"></i></div></td><td class="num"><b>${p.units}</b></td><td class="num">${p.stock}</td><td class="muted">${p.restocked_at ? `${ago(p.restocked_at)} · ${p.sold_since_restock}/${p.received} sold` : '—'}</td><td class="muted">${wait(p) != null ? fmt(wait(p)) : p.restocked_at ? 'no sale yet' : '—'}</td></tr>`).join('');
    return `<div class="kpis three"><article class="kpi"><span>Units sold · ${days} days</span><b>${products.reduce((s, p) => s + p.units, 0)}</b><small>${sold.length} products sold</small></article><article class="kpi"><span>Best seller</span><b class="small">${sold[0] ? esc(sold[0].name) : '—'}</b><small>${sold[0] ? `${sold[0].units} units` : 'no sales yet'}</small></article><article class="kpi"><span>Fastest first sale after restock</span><b>${fastest ? fmt(wait(fastest)) : '—'}</b><small>${fastest ? esc(fastest.name) : 'receive a supplier order to start tracking'}</small></article></div>
      <div class="card flush"><table class="table"><thead><tr><th>Product</th><th>Demand</th><th class="num">Sold</th><th class="num">Stock</th><th>Latest restock</th><th>First sale after</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  // ---------- activity ----------
  function activity() {
    const rows = state.events.map(e => `<tr class="${esc(e.status)}"><td class="muted">${esc(e.at)}</td><td>${esc(e.actor)}</td><td><code>${esc(e.tool)}</code></td><td><span class="pill ${e.status === 'ok' ? 'ok' : e.status === 'denied' ? 'bad' : 'warn'}">${esc(e.status)}</span></td><td class="muted small-cell" title="${esc(e.result)}">${esc(JSON.stringify(e.args))}</td><td class="num muted">${e.ms != null ? e.ms + ' ms' : ''}</td></tr>`).join('');
    return `<div class="card flush"><table class="table log"><thead><tr><th>Time</th><th>Who</th><th>Tool</th><th>Status</th><th>Arguments</th><th class="num">Time</th></tr></thead><tbody>${rows || '<tr><td colspan="6" class="empty">No tool calls yet.</td></tr>'}</tbody></table></div>`;
  }

  // ---------- overview card details: what the number means, and the records behind it ----------
  function billCard(b) {
    const st = {paid: ['ok', 'Paid (UPI)'], udhaar: ['warn', 'On udhār'], pending: ['muted', 'Not paid yet']}[b.status] || ['muted', b.status];
    return `<div class="visit"><div class="visit-head"><span><b>${esc(b.customer)}</b> <small class="muted">· Bill #${b.bill_id} · ${date(b.created_at)}</small></span><span><b>${rupees(b.total)}</b> <span class="pill ${st[0]}">${st[1]}</span></span></div><ul class="items">${b.lines.map(l => `<li>${catBadge(l.name)}<span class="grow">${esc(l.name)}</span><b>× ${l.qty}</b><small class="muted">${rupees(l.price * l.qty)}</small></li>`).join('')}</ul></div>`;
  }
  async function openDetail(kind) {
    let kicker = 'TODAY', title = '', explain = '', body = '';
    if (kind === 'orders' || kind === 'sales') {
      const {bills} = await api('/api/today');
      const paid = bills.filter(b => b.status === 'paid'), udh = bills.filter(b => b.status === 'udhaar'), open = bills.filter(b => b.status === 'pending');
      const sum = (list) => rupees(list.reduce((s, b) => s + b.total, 0));
      if (kind === 'orders') {
        title = `${bills.length} order${bills.length === 1 ? '' : 's'} today`;
        explain = 'Every bill created today at the customer kiosk, whether it was paid by UPI, put on udhār, or is still waiting for payment. Newest first.';
      } else {
        title = `${sum([...paid, ...udh])} in sales today`;
        explain = `Sales count bills that were settled: paid by UPI (${sum(paid)}) or put on udhār (${sum(udh)}). Bills still waiting for payment (${sum(open)}) are not counted until the customer pays.`;
      }
      const list = kind === 'sales' ? [...paid, ...udh] : bills;
      body = list.map(billCard).join('') || '<p class="empty">Nothing yet today. Place an order on the customer kiosk.</p>';
    } else if (kind === 'restock') {
      const {products} = await api('/api/products');
      const low = products.filter(p => p.stock <= p.low_stock_at).sort((a, b) => a.stock - b.stock);
      kicker = 'INVENTORY'; title = `${low.length} item${low.length === 1 ? '' : 's'} need restocking`;
      explain = 'An item needs restocking when its stock is at or below its reorder level (the low_stock_threshold in data/csv/products.csv). Reorder drafts a message to that product\'s supplier; when you approve it, it shows under Supplier orders until you mark it received.';
      body = low.map(p => `<div class="row-item">${catBadge(p.category)}<div class="grow"><b>${esc(p.name)}</b><small>${p.stock} in stock · reorder level ${p.low_stock_at}</small></div>${stockPill(p)}<div class="row-actions">${orderAction(p)}</div></div>`).join('') || '<p class="empty">Nothing is low. 🎉</p>';
    } else if (kind === 'waiting') {
      kicker = 'APPROVALS'; const open = pending(); title = `${open.length} waiting for your approval`;
      explain = 'The agent never sends a supplier order, changes a price or adds stock on its own. Each such action waits here until you approve or reject it.';
      body = open.map(a => `<div class="visit"><div class="visit-head"><b>${esc(a.title)}</b><span class="row-actions"><button class="btn" data-decide="reject" data-id="${a.id}">Reject</button><button class="btn primary" data-decide="approve" data-id="${a.id}">Approve</button></span></div>${a.detail ? `<pre>${esc(a.detail)}</pre>` : ''}</div>`).join('') || '<p class="empty">Nothing waiting.</p>';
    } else if (kind === 'onway') {
      const {orders} = await api('/api/orders');
      const sent = orders.filter(o => o.status === 'sent');
      kicker = 'SUPPLIER ORDERS'; title = `${sent.length} supplier order${sent.length === 1 ? '' : 's'} on the way`;
      explain = 'Orders you approved and sent to suppliers. When the delivery arrives, Mark received adds every item to stock.';
      body = sent.map(o => `<div class="visit"><div class="visit-head"><span><b>${esc(o.supplier)}</b> <small class="muted">· Order #${o.order_id} · sent ${date(o.sent_at)}</small></span><button class="btn primary" data-receive="${o.order_id}">✓ Mark received</button></div><ul class="items">${o.items.map(i => `<li>${catBadge(i.name)}<span class="grow">${esc(i.name)}</span><b>× ${i.qty}</b></li>`).join('')}</ul></div>`).join('') || '<p class="empty">Nothing on the way.</p>';
    }
    $('detail-kicker').textContent = kicker;
    $('detail-title').textContent = title;
    $('detail-explain').textContent = explain;
    $('detail-body').innerHTML = body;
    $('detail-modal').classList.remove('hidden');
  }

  // ---------- render ----------
  async function show(next, {quiet = false} = {}) {
    if (next) view = next;
    const [crumb, title, subtitle] = VIEWS[view];
    document.querySelectorAll('.nav-item').forEach(b => b.classList.toggle('active', b.dataset.view === view));
    $('crumb').textContent = crumb;
    $('page-title').textContent = title || greeting();
    $('page-subtitle').textContent = subtitle;
    try {
      const html = await ({overview, inventory, orders, approvals: approvalsView, customers, udhar, demand, activity}[view])();
      if (!quiet || !document.activeElement?.closest('#view details, #view input')) $('view').innerHTML = html;
    } catch (e) { if (!quiet) toast('Could not load: ' + e.message); }
  }

  async function refresh() {
    try {
      state = await api('/api/state');
      setBadge('badge-approvals', pending().length);
      setBadge('badge-low', state.low_stock.length);
      setBadge('badge-orders', state.orders_on_the_way);
    } catch { /* server restarting */ }
  }

  // ---------- actions ----------
  async function openReorder(productId) {
    try {
      vendorApproval = await api('/api/reorder', {method: 'POST', body: {product_id: productId}});
      $('vendor-product').value = vendorApproval.products || '';
      $('vendor-name').value = vendorApproval.supplier || '';
      $('vendor-message').value = vendorApproval.detail;
      $('vendor-modal').classList.remove('hidden');
      await refresh(); show(null, {quiet: true});
    } catch (e) { toast(e.message); }
  }
  async function decide(id, decision) {
    try {
      const r = await api(`/api/approvals/${id}/${decision}`, {method: 'POST'});
      toast(decision === 'reject' ? 'Rejected.' : r.kind === 'reorder' ? 'Sent to supplier. It is now under Supplier orders → On the way.' : 'Approved and done.');
    } catch (e) { toast(e.message); }
    await refresh(); show();
  }

  document.addEventListener('click', async (e) => {
    const t = (sel) => e.target.closest(sel);
    if (t('#agent-toggle') || t('#agent-close')) return toggleAgent();
    if (t('[data-close-detail]') || e.target.id === 'detail-modal') return $('detail-modal').classList.add('hidden');
    if (t('[data-detail]')) return openDetail(t('[data-detail]').dataset.detail).catch(err => toast(err.message));
    if (t('#detail-modal [data-view], #detail-modal [data-reorder], #detail-modal [data-decide], #detail-modal [data-receive]')) $('detail-modal').classList.add('hidden');
    if (t('[data-filter]')) { invFilter = t('[data-filter]').dataset.filter; return show(); }
    if (t('[data-view]')) return show(t('[data-view]').dataset.view);
    if (t('[data-reorder]')) return openReorder(Number(t('[data-reorder]').dataset.reorder));
    if (t('[data-decide]')) { const b = t('[data-decide]'); return decide(b.dataset.id, b.dataset.decide); }
    if (t('[data-receive]')) {
      try { const r = await api(`/api/orders/${t('[data-receive]').dataset.receive}/receive`, {method: 'POST'}); toast(`Received: ${r.received.length} item(s) added to stock.`); }
      catch (err) { toast(err.message); }
      await refresh(); return show();
    }
    if (t('[data-restock]')) {
      const b = t('[data-restock]');
      const qty = Number(prompt(`How many units of ${b.dataset.name} arrived?`, '12'));
      if (!Number.isFinite(qty) || qty <= 0) return;
      try { const r = await api(`/api/products/${b.dataset.restock}/restock`, {method: 'POST', body: {qty: Math.floor(qty)}}); toast(`${r.name}: stock now ${r.stock}`); }
      catch (err) { toast(err.message); }
      await refresh(); return show();
    }
    if (t('[data-settle]')) {
      const b = t('[data-settle]');
      const amount = Number(prompt(`Payment received from ${b.dataset.name} (₹):`, b.dataset.due));
      if (!Number.isFinite(amount) || amount <= 0) return;
      try { const r = await api(`/api/udhaar/${b.dataset.settle}/settle`, {method: 'POST', body: {amount}}); toast(`${b.dataset.name}: udhār now ${rupees(r.udhaar_due)}`); }
      catch (err) { toast(err.message); }
      return show();
    }
    if (t('[data-customer]')) {
      selectedCustomer = Number(t('[data-customer]').dataset.customer);
      document.querySelectorAll('[data-customer]').forEach(b => b.classList.toggle('on', Number(b.dataset.customer) === selectedCustomer));
      const {customers} = await api('/api/customers');
      $('customer-detail').innerHTML = await customerDetail(customers.find(c => c.customer_id === selectedCustomer));
      return;
    }
    if (t('[data-ask]')) return ask(t('[data-ask]').dataset.ask);
  });

  // vendor modal
  const closeModal = () => $('vendor-modal').classList.add('hidden');
  document.querySelectorAll('[data-close-modal]').forEach(b => b.addEventListener('click', closeModal));
  $('vendor-modal').addEventListener('click', (e) => { if (e.target.id === 'vendor-modal') closeModal(); });
  $('copy-vendor-message').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText($('vendor-message').value); toast('Message copied.'); } catch { toast('Could not copy.'); }
  });
  $('approve-vendor').addEventListener('click', () => { closeModal(); if (vendorApproval) decide(vendorApproval.id, 'approve'); });
  $('reject-vendor').addEventListener('click', () => { closeModal(); if (vendorApproval) decide(vendorApproval.id, 'reject'); });

  // ---------- store agent drawer (on every page) ----------
  const LOG_KEY = 'apna-owner-chat';
  let chatLog = [];
  try { chatLog = JSON.parse(sessionStorage.getItem(LOG_KEY) || '[]'); } catch { chatLog = []; }
  const saveLog = () => { try { sessionStorage.setItem(LOG_KEY, JSON.stringify(chatLog.slice(-60))); } catch { /* ignore */ } };

  function agentBubble(who, text) {
    const div = document.createElement('div');
    div.className = `dmsg ${who}`;
    div.textContent = text;
    $('agent-thread').appendChild(div);
    $('agent-thread').scrollTop = $('agent-thread').scrollHeight;
    return div;
  }
  function toggleAgent(open) {
    const drawer = $('agent-drawer');
    const willOpen = open ?? !drawer.classList.contains('open');
    drawer.classList.toggle('open', willOpen);
    drawer.setAttribute('aria-hidden', String(!willOpen));
    document.body.classList.toggle('agent-open', willOpen);
    if (willOpen) setTimeout(() => $('agent-input').focus(), 150);
  }
  async function ask(text) {
    text = (text || '').trim();
    if (!text) return;
    toggleAgent(true);
    chatLog.push(['me', text]); saveLog();
    agentBubble('me', text);
    const wait = agentBubble('agent typing', 'Dekh raha hoon…');
    try {
      const d = await api('/api/chat', {method: 'POST', body: {role: 'owner', text}});
      wait.remove();
      chatLog.push(['agent', d.reply]); saveLog();
      agentBubble('agent', d.reply || '…');
    } catch (e) { wait.remove(); agentBubble('agent error', 'Error: ' + e.message); }
    await refresh(); show(null, {quiet: true});
  }
  chatLog.forEach(([who, t]) => agentBubble(who, t));
  if (!chatLog.length) agentBubble('agent', 'Namaste! Main aapki dukaan ka live data dekh sakta hoon — stock, supplier orders, sales, udhār. Kuch bhi poochiye. Price ya stock badalna ho toh main Approvals mein card bana dunga.');
  $('agent-chips').innerHTML = ['Kya kya khatam ho raha hai?', 'Kiska udhaar baaki hai?', 'Aaj ki sale kitni hui?', 'Supplier se kya aa raha hai?', 'Harpic ka price 110 kar do']
    .map(q => `<button type="button" data-ask="${esc(q)}">${esc(q)}</button>`).join('');
  $('agent-form').addEventListener('submit', (e) => { e.preventDefault(); const t = $('agent-input').value; $('agent-input').value = ''; ask(t); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') toggleAgent(false); });
  attachMic($('agent-mic'), ask);

  $('reset-demo').addEventListener('click', async () => {
    if (!confirm('Reset the demo? This rebuilds the database from data/csv and clears chats, approvals, supplier orders and the log.')) return;
    try {
      await api('/api/reset', {method: 'POST'});
      chatLog = []; saveLog(); $('agent-thread').innerHTML = '';
      toast('Demo data reset.');
      await refresh(); show('overview');
    } catch (e) { toast(e.message); }
  });

  $('today').textContent = new Date().toLocaleDateString('en-IN', {weekday: 'long', day: 'numeric', month: 'long'});
  loadShop();
  refresh().then(() => show('overview'));
  // Keep badges and the current page live while the counter is busy (without wiping an open <details>).
  setInterval(async () => { await refresh(); if (['overview', 'approvals', 'activity', 'orders'].includes(view)) show(null, {quiet: true}); }, 4000);
})();
