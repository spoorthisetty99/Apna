(() => {
  const toastNode = document.getElementById('toast');
  let toastTimer;
  const toast = message => {
    toastNode.textContent = message;
    toastNode.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastNode.classList.remove('show'), 2500);
  };

  const inventory = [
    ['🍜','Maggi 2-Minute Noodles','Snacks','42 units','In stock'],
    ['🥛','Britannia Toned Milk','Dairy','0 units','Out of stock'],
    ['🥛','Amul Taaza Milk','Dairy','18 units','In stock'],
    ['🫗','Fortune Sunflower Oil','Cooking','2 units','Low stock'],
    ['🍚','Aashirvaad Atta','Staples','3 units','Low stock'],
    ['☕','Tata Tea Gold','Beverages','4 units','Low stock'],
    ['🍪','Parle-G Gold','Biscuits','26 units','In stock'],
    ['🍞','Britannia Milk Bread','Bakery','12 units','In stock']
  ];
  const supplierByProduct = {
    'Britannia Toned Milk':'Britannia Industries',
    'Fortune Sunflower Oil':'Adani Wilmar Distributors',
    'Aashirvaad Atta':'ITC Wholesale',
    'Tata Tea Gold':'Tata Consumer Products'
  };
  const supplierOrders = {};
  let demandData;
  try { demandData = JSON.parse(localStorage.getItem('apna-kirana-demand') || 'null'); } catch { demandData = null; }
  if (!Array.isArray(demandData)) {
    const now = Date.now();
    demandData = [
      {name:'Maggi 2-Minute Noodles',category:'Snacks',units7d:84,stock:42,restockedAt:now-2*86400000,received:24,soldSinceArrival:18,firstSaleAt:now-2*86400000+18*60000},
      {name:'Britannia Toned Milk',category:'Dairy',units7d:31,stock:0,restockedAt:now-5*86400000,received:12,soldSinceArrival:12,firstSaleAt:now-5*86400000+9*60000},
      {name:'Amul Taaza Milk',category:'Dairy',units7d:47,stock:18,restockedAt:now-1*86400000,received:24,soldSinceArrival:6,firstSaleAt:now-1*86400000+32*60000},
      {name:'Fortune Sunflower Oil',category:'Cooking',units7d:9,stock:2,restockedAt:now-7*86400000,received:12,soldSinceArrival:10,firstSaleAt:now-7*86400000+3*3600000},
      {name:'Aashirvaad Atta',category:'Staples',units7d:11,stock:3,restockedAt:now-4*86400000,received:10,soldSinceArrival:7,firstSaleAt:now-4*86400000+55*60000},
      {name:'Tata Tea Gold',category:'Beverages',units7d:7,stock:4,restockedAt:now-3*86400000,received:10,soldSinceArrival:6,firstSaleAt:now-3*86400000+2*3600000}
    ];
  }
  const saveDemand = () => localStorage.setItem('apna-kirana-demand', JSON.stringify(demandData));
  demandData.forEach(updateInventoryStock);
  const customerOrders = {
    'Ananya Sharma':[
      {date:'07 Dec 2026',id:'ORD-1041',total:92,items:'Amul Taaza Milk, Parle-G Gold, Milk Bread',status:'Delivered'},
      {date:'30 Nov 2026',id:'ORD-1028',total:76,items:'Maggi × 2, Parle-G Gold, Amul Taaza Milk',status:'Delivered'},
      {date:'23 Nov 2026',id:'ORD-1013',total:48,items:'Maggi × 2, Parle-G Gold',status:'Delivered'}
    ],
    'Priya Menon':[{date:'10 Dec 2026',id:'ORD-1047',total:142,items:'Milk, bread, eggs',status:'Delivered'},{date:'06 Dec 2026',id:'ORD-1039',total:86,items:'Milk, bread',status:'Delivered'}],
    'Arjun Shah':[{date:'10 Dec 2026',id:'ORD-1046',total:530,items:'Monthly staples',status:'Delivered'},{date:'10 Nov 2026',id:'ORD-0972',total:482,items:'Monthly staples',status:'Delivered'}],
    'Sneha Rao':[{date:'09 Dec 2026',id:'ORD-1044',total:118,items:'Tea, biscuits, snacks',status:'Delivered'}],
    'Rahul Verma':[{date:'05 Dec 2026',id:'ORD-1035',total:245,items:'Atta, oil, rice',status:'Delivered'}]
  };
  let creditRecords;
  try {
    creditRecords = JSON.parse(localStorage.getItem('apna-kirana-udhar') || 'null');
  } catch { creditRecords = null; }
  if (!Array.isArray(creditRecords)) creditRecords = [
    {id:1,name:'Ananya Sharma',date:'10 Dec 2026',amount:320,status:'Pending'},
    {id:2,name:'Arjun Shah',date:'08 Dec 2026',amount:850,status:'Pending'},
    {id:3,name:'Priya Menon',date:'02 Dec 2026',amount:245,status:'Paid'},
    {id:4,name:'Sneha Rao',date:'29 Nov 2026',amount:180,status:'Paid'}
  ];
  const saveCredits = () => localStorage.setItem('apna-kirana-udhar', JSON.stringify(creditRecords));

  function openVendorOrder(product) {
    const supplier = supplierByProduct[product] || 'Kumar Wholesale Distributors';
    document.getElementById('vendor-product').value = product;
    document.getElementById('vendor-name').value = supplier;
    document.getElementById('vendor-quantity').value = product.includes('Milk') ? 24 : 12;
    updateVendorMessage();
    document.getElementById('vendor-modal').classList.remove('hidden');
  }
  function updateVendorMessage() {
    const product = document.getElementById('vendor-product').value;
    const supplier = document.getElementById('vendor-name').value;
    const quantity = document.getElementById('vendor-quantity').value || '1';
    document.getElementById('vendor-message').value = `Hello ${supplier}, please deliver ${quantity} units of ${product} to Kumar's Kirana. Please confirm availability and delivery time. Thank you.`;
  }
  document.querySelectorAll('[data-close-modal]').forEach(button => button.addEventListener('click', () => document.getElementById('vendor-modal').classList.add('hidden')));
  document.getElementById('vendor-modal').addEventListener('click', event => { if (event.target.id === 'vendor-modal') event.currentTarget.classList.add('hidden'); });
  ['vendor-name','vendor-quantity'].forEach(id => document.getElementById(id).addEventListener('input', updateVendorMessage));
  document.getElementById('copy-vendor-message').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(document.getElementById('vendor-message').value); toast('Supplier message copied. Paste it into WhatsApp or SMS.'); }
    catch { document.getElementById('vendor-message').select(); document.execCommand('copy'); toast('Supplier message copied.'); }
  });
  document.getElementById('mark-vendor-ordered').addEventListener('click', () => {
    const product = document.getElementById('vendor-product').value;
    supplierOrders[product] = {supplier:document.getElementById('vendor-name').value, quantity:document.getElementById('vendor-quantity').value, status:'Order placed'};
    document.getElementById('vendor-modal').classList.add('hidden');
    toast(`Vendor order marked as placed for ${product}`);
    if (!document.getElementById('alternate-view').classList.contains('hidden')) showView('inventory');
  });

  function renderInventory() {
    const outOfStock = inventory.filter(row => row[3] === '0 units');
    const rows = inventory.map(row => {
      const order = supplierOrders[row[1]];
      const action = order ? `<button class="vendor-order-button" data-product="${row[1]}">Order placed</button>` : `<button class="vendor-order-button ${row[3] === '0 units' ? 'out' : ''}" data-product="${row[1]}">${row[3] === '0 units' ? 'Order from vendor' : row[4] === 'Low stock' ? 'Reorder' : 'Order stock'}</button>`;
      return `<div class="table-row"><b>${row[0]} &nbsp; ${row[1]}</b><span>${row[2]}</span><span>${row[3]}</span><span class="${row[4] === 'In stock' ? 'pill-ok' : 'pill-low'}">${row[4]}</span><span>${action}</span></div>`;
    }).join('');
    const orders = Object.entries(supplierOrders);
    return `<div class="supplier-callout"><span class="callout-icon">↗</span><div><strong>${outOfStock.length ? `${outOfStock.length} product is out of stock` : 'Stock levels look good'}</strong><p>${outOfStock.length ? 'Prepare a supplier order for an unavailable item.' : 'You can prepare a vendor order for any item below.'}</p></div>${outOfStock.length ? `<button class="vendor-order-button out" data-product="${outOfStock[0][1]}">Order from vendor</button>` : ''}</div><div class="inventory-table"><div class="table-head"><span>PRODUCT</span><span>CATEGORY</span><span>ON HAND</span><span>STOCK STATUS</span><span>ACTION</span></div>${rows}</div>${orders.length ? `<div class="supplier-summary"><div class="section-head"><div><h2>Supplier orders</h2><p>Orders you have marked as placed</p></div></div>${orders.map(([product,order])=>`<div class="supplier-history-row"><b>${product}</b><span>${order.supplier} · ${order.quantity} units</span><em>${order.status}</em></div>`).join('')}</div>` : ''}`;
  }

  function renderUdhar() {
    const pending = creditRecords.filter(record => record.status === 'Pending').reduce((total,record) => total + Number(record.amount),0);
    const paid = creditRecords.filter(record => record.status === 'Paid').reduce((total,record) => total + Number(record.amount),0);
    const unpaidCount = creditRecords.filter(record => record.status === 'Pending').length;
    document.getElementById('udhar-count').textContent = unpaidCount;
    return `<div class="udhar-view"><div class="udhar-stats"><div class="udhar-stat"><span>Total outstanding</span><strong>₹${pending.toLocaleString('en-IN')}</strong><small>Across ${unpaidCount} unpaid customer ${unpaidCount===1?'account':'accounts'}</small></div><div class="udhar-stat"><span>Collected</span><strong>₹${paid.toLocaleString('en-IN')}</strong><small>Marked as paid in this ledger</small></div><div class="udhar-stat"><span>Credit records</span><strong>${creditRecords.length}</strong><small>Customer balances tracked</small></div></div><div class="udhar-ledger"><div class="udhar-ledger-header"><div><h2>Customer udhār ledger</h2><p>Track credit given and record when it is paid back.</p></div><button class="add-credit-button" id="add-credit">＋ &nbsp; Record udhār</button></div><table class="ledger-table"><thead><tr><th>CUSTOMER</th><th>DATE</th><th>AMOUNT</th><th>STATUS</th><th>ACTION</th></tr></thead><tbody>${creditRecords.map(record=>`<tr><td><span class="ledger-customer"><span class="ledger-avatar">${record.name.split(' ').map(part=>part[0]).slice(0,2).join('')}</span>${record.name}</span></td><td>${record.date}</td><td><b>₹${Number(record.amount).toLocaleString('en-IN')}</b></td><td><span class="ledger-status ${record.status.toLowerCase()}">${record.status}</span></td><td><button class="mark-paid" data-credit-id="${record.id}" ${record.status==='Paid'?'disabled':''}>${record.status==='Paid'?'Paid ✓':'Mark paid'}</button></td></tr>`).join('')}</tbody></table></div></div>`;
  }

  function timeToFirstSale(product) {
    if (!product.firstSaleAt || !product.restockedAt) return 'No sale yet';
    const minutes = Math.max(1, Math.round((product.firstSaleAt - product.restockedAt) / 60000));
    return minutes < 60 ? `${minutes} min` : `${(minutes / 60).toFixed(1)} hr`;
  }
  function ageLabel(timestamp) {
    const hours = Math.max(0, Math.floor((Date.now() - timestamp) / 3600000));
    return hours < 1 ? 'Just now' : hours < 24 ? `${hours}h ago` : `${Math.floor(hours / 24)}d ago`;
  }
  function renderDemand() {
    const total = demandData.reduce((sum, product) => sum + Number(product.units7d), 0);
    const quickest = demandData.filter(product => product.firstSaleAt).sort((a,b) => a.firstSaleAt-a.restockedAt-(b.firstSaleAt-b.restockedAt))[0];
    const table = [...demandData].sort((a,b) => b.units7d-a.units7d).map(product => {
      const ratio = Math.min(100, Math.round(product.units7d / Math.max(1,...demandData.map(item=>item.units7d))*100));
      return `<tr><td><b>${product.name}</b><small class="demand-category">${product.category}</small></td><td><strong>${product.units7d}</strong><small>units / 7 days</small></td><td>${product.stock} units</td><td><span>${ageLabel(product.restockedAt)}</span><small>${product.soldSinceArrival} / ${product.received} sold</small></td><td>${timeToFirstSale(product)}</td><td><span class="demand-meter"><i style="width:${ratio}%"></i></span></td><td><button class="demand-action" data-record-sale="${product.name}">Record sale</button><button class="demand-action secondary" data-record-arrival="${product.name}">Restock</button></td></tr>`;
    }).join('');
    return `<div class="demand-page"><div class="demand-summary"><article><span>Units sold · last 7 days</span><b>${total}</b><small>Across ${demandData.length} tracked products</small></article><article><span>Fastest first sale after arrival</span><b>${quickest ? timeToFirstSale(quickest) : '—'}</b><small>${quickest ? quickest.name : 'Record a restock to start tracking'}</small></article><article><span>Currently selling fastest</span><b>${[...demandData].sort((a,b)=>b.units7d-a.units7d)[0].name}</b><small>${[...demandData].sort((a,b)=>b.units7d-a.units7d)[0].units7d} units sold this week</small></article></div><div class="demand-table-card"><div class="demand-table-heading"><div><h2>Product demand & sell-through</h2><p>See what customers buy and how quickly new stock starts selling.</p></div><span class="period-chip">Last 7 days</span></div><div class="demand-table-scroll"><table class="demand-table"><thead><tr><th>PRODUCT</th><th>DEMAND</th><th>IN STOCK</th><th>LATEST ARRIVAL</th><th>FIRST SALE AFTER ARRIVAL</th><th>DEMAND</th><th>UPDATE</th></tr></thead><tbody>${table}</tbody></table></div></div><div class="demand-footnote">First sale time measures the time from recording a new stock arrival to the first sale recorded for that batch.</div></div>`;
  }
  function renderCustomerDetail(name) {
    const orders = customerOrders[name] || [];
    const total = orders.reduce((sum,order)=>sum+order.total,0);
    return `<div class="customer-detail-card"><div class="customer-detail-person"><div class="customer-photo">${name.split(' ').map(part=>part[0]).slice(0,2).join('')}</div><div><h3>${name}</h3><small>${orders.length} recorded orders · ₹${total.toLocaleString('en-IN')} total</small></div></div><div class="history-title"><div><b>Order history</b><small>Most recent orders first</small></div><span>${orders.length} orders</span></div>${orders.length ? orders.map(order=>`<article class="history-order"><div class="history-order-top"><div><b>${order.id}</b><small>${order.date}</small></div><span class="history-status">${order.status}</span></div><p>${order.items}</p><div class="history-order-bottom"><span>Order total</span><b>₹${order.total}</b></div></article>`).join('') : '<p class="no-history">No order history has been recorded for this customer yet.</p>'}</div>`;
  }

  function showView(view) {
    const lower = document.getElementById('lower-panels');
    const alternate = document.getElementById('alternate-view');
    const stats = document.getElementById('stats');
    document.querySelectorAll('.nav-item').forEach(button => button.classList.toggle('active', button.dataset.view === view));
    if (view === 'overview') {
      lower.classList.remove('hidden'); alternate.classList.add('hidden'); stats.classList.remove('hidden');
      document.getElementById('crumb').textContent = 'Overview';
      document.getElementById('page-title').innerHTML = 'Good morning, Ramesh <span>☀️</span>';
      document.getElementById('page-subtitle').textContent = "Here's what's happening at your store today.";
      return;
    }
    lower.classList.add('hidden'); stats.classList.add('hidden'); alternate.classList.remove('hidden');
    const isInventory = view === 'inventory';
    const isDemand = view === 'demand';
    const isUdhar = view === 'udhar';
    document.getElementById('crumb').textContent = isInventory ? 'Inventory' : isDemand ? 'Demand' : isUdhar ? 'Udhār' : 'Customers';
    document.getElementById('page-title').textContent = isInventory ? 'Your inventory' : isDemand ? 'Product demand' : isUdhar ? 'Udhār ledger' : 'Your regulars';
    document.getElementById('page-subtitle').textContent = isInventory ? 'Keep stock moving and prepare supplier orders when items run out.' : isDemand ? 'Track what sells most and how quickly new stock gets its first sale.' : isUdhar ? 'Keep customer credit clear, current, and easy to settle.' : 'A little memory goes a long way. Your agent remembers their favourites.';
    if (isInventory) { alternate.innerHTML = renderInventory(); return; }
    if (isDemand) { alternate.innerHTML = renderDemand(); return; }
    if (isUdhar) { alternate.innerHTML = renderUdhar(); return; }
    const customers = [['A','Ananya Sharma','Last order · 3 days ago · Usually buys Maggi & biscuits'],['P','Priya Menon','Last order · Today · Milk, bread, eggs'],['A','Arjun Shah','Last order · Today · Monthly staples'],['S','Sneha Rao','Last order · Yesterday · Tea & snacks'],['R','Rahul Verma','Last order · 5 days ago · Regular since Jan 2025']];
    alternate.innerHTML = `<div class="customer-layout"><div class="customer-list">${customers.map(row => `<button class="customer-list-row selectable-customer ${row[1]==='Ananya Sharma'?'selected':''}" data-customer="${row[1]}"><span class="customer-photo">${row[0]}</span><span class="customer-row-info"><b>${row[1]}</b><small>${row[2]}</small></span><span class="customer-row-arrow">›</span></button>`).join('')}</div><div class="customer-detail-host">${renderCustomerDetail('Ananya Sharma')}</div></div>`;
  }

  document.querySelectorAll('[data-view]').forEach(button => button.addEventListener('click', () => showView(button.dataset.view)));
  document.addEventListener('click', event => {
    const vendorButton = event.target.closest('[data-product]');
    if (vendorButton && (vendorButton.classList.contains('vendor-order-button') || vendorButton.classList.contains('reorder-button'))) openVendorOrder(vendorButton.dataset.product);
    const paidButton = event.target.closest('[data-credit-id]');
    if (paidButton && !paidButton.disabled) {
      const record = creditRecords.find(entry => String(entry.id) === paidButton.dataset.creditId);
      if (record) { record.status = 'Paid'; saveCredits(); document.getElementById('alternate-view').innerHTML = renderUdhar(); toast(`${record.name}'s udhār marked as paid.`); }
    }
    if (event.target.closest('#add-credit')) {
      const name = prompt('Customer name:'); if (!name || !name.trim()) return;
      const rawAmount = prompt(`Udhār amount for ${name.trim()} (₹):`); const amount = Number(rawAmount);
      if (!Number.isFinite(amount) || amount <= 0) { toast('Enter a valid amount greater than ₹0.'); return; }
      creditRecords.unshift({id:Date.now(),name:name.trim(),date:new Intl.DateTimeFormat('en-IN',{day:'2-digit',month:'short',year:'numeric'}).format(new Date()),amount,status:'Pending'});
      saveCredits(); showView('udhar'); toast(`₹${amount} udhār recorded for ${name.trim()}.`);
    }
    const saleButton = event.target.closest('[data-record-sale]');
    if (saleButton) {
      const product = demandData.find(item => item.name === saleButton.dataset.recordSale);
      if (!product || product.stock <= 0) { toast('This item is out of stock. Record a vendor delivery first.'); return; }
      const quantity = Number(prompt(`How many units of ${product.name} were sold?`, '1'));
      if (!Number.isFinite(quantity) || quantity <= 0) return;
      const sold = Math.min(Math.floor(quantity), product.stock);
      product.stock -= sold; product.units7d += sold; product.soldSinceArrival += sold;
      if (!product.firstSaleAt) product.firstSaleAt = Date.now();
      updateInventoryStock(product);
      saveDemand(); showView('demand'); toast(`${sold} ${product.name} sale recorded.`);
    }
    const arrivalButton = event.target.closest('[data-record-arrival]');
    if (arrivalButton) {
      const product = demandData.find(item => item.name === arrivalButton.dataset.recordArrival);
      const quantity = Number(prompt(`How many units of ${product.name} arrived?`, '12'));
      if (!Number.isFinite(quantity) || quantity <= 0) return;
      const arrived = Math.floor(quantity); product.stock += arrived; product.received = arrived; product.soldSinceArrival = 0; product.restockedAt = Date.now(); product.firstSaleAt = null;
      updateInventoryStock(product);
      saveDemand(); showView('demand'); toast(`${arrived} ${product.name} units recorded as received.`);
    }
    const customerButton = event.target.closest('[data-customer]');
    if (customerButton) {
      document.querySelectorAll('.selectable-customer').forEach(button => button.classList.toggle('selected', button === customerButton));
      document.querySelector('.customer-detail-host').innerHTML = renderCustomerDetail(customerButton.dataset.customer);
    }
  });

  function updateInventoryStock(product) {
    const row = inventory.find(item => item[1] === product.name);
    if (!row) return;
    row[3] = `${product.stock} units`;
    row[4] = product.stock === 0 ? 'Out of stock' : product.stock < 5 ? 'Low stock' : 'In stock';
  }
})();
