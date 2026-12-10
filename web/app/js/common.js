// Helpers shared by the owner dashboard and the customer chat.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const rupees = (n) => '₹' + Number(n || 0).toLocaleString('en-IN', {maximumFractionDigits: 2});
const initials = (name) => String(name || '').split(/\s+/).filter(Boolean).map(w => w[0]).slice(0, 2).join('').toUpperCase();
const clock = () => new Date().toLocaleTimeString('en-IN', {hour: 'numeric', minute: '2-digit'});

async function api(path, options = {}) {
  const init = {...options};
  if (init.body && typeof init.body !== 'string' && !(init.body instanceof FormData)) {
    init.headers = {'Content-Type': 'application/json', ...(init.headers || {})};
    init.body = JSON.stringify(init.body);
  }
  const r = await fetch(path, init);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || r.statusText);
  return data;
}

let toastTimer;
function toast(message) {
  const node = $('toast');
  node.textContent = message;
  node.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.remove('show'), 2600);
}

// Product names first (the low-stock list has no category), then the dataset's categories.
const CATEGORY_EMOJI = [
  [/noodle|maggi|yippee|instant/i, '🍜'], [/biscuit|cookie|bourbon|marie|parle|good day|chocolate|dairy milk/i, '🍪'],
  [/milk|curd|dahi|paneer|butter|cheese|dairy/i, '🥛'], [/bread/i, '🍞'], [/egg|anda/i, '🥚'],
  [/chips|kurkure|lay's|namkeen|bhujia|snack/i, '🥨'], [/harpic|vim|toilet|clean/i, '🧽'], [/\boil\b|ghee/i, '🫗'], [/haldi|mirch|jeera|spice|masala/i, '🌶️'],
  [/atta|rice|dal|sugar|salt|poha|suji|rava|staple|grain/i, '🌾'], [/tea|coffee|coke|thums|drink|juice|beverage/i, '☕'],
  [/soap|shampoo|paste|colgate|dettol|personal/i, '🧴'], [/harpic|vim|surf|clean|detergent|household/i, '🧽'],
];
const emojiFor = (text) => (CATEGORY_EMOJI.find(([re]) => re.test(text || '')) || [null, '🛒'])[1];

function ago(when) {
  const t = new Date(String(when).replace(' ', 'T')).getTime();
  if (!t) return '';
  const min = Math.max(0, Math.round((Date.now() - t) / 60000));
  if (min < 1) return 'just now';
  if (min < 60) return `${min} min ago`;
  if (min < 1440) return `${Math.round(min / 60)} h ago`;
  return `${Math.round(min / 1440)} d ago`;
}

// Small coloured badge per category (emoji render inconsistently at table sizes on Windows).
const CATS = [
  [/noodle|instant|maggi/i, 'NO', '#fdf0dc', '#9a6a12'], [/biscuit|snack|cookie|chips|kurkure|choc/i, 'BS', '#f7e9e2', '#9b5136'],
  [/dairy|bread|milk|paneer|curd/i, 'DB', '#e6f0fb', '#2f5f9e'], [/egg/i, 'EG', '#fbf3df', '#8a6a1a'],
  [/household|clean|harpic|vim/i, 'HH', '#e8eef3', '#3f5f78'], [/\boil\b|ghee/i, 'OG', '#fdf6d8', '#8a7412'], [/spice|masala|haldi|mirch|jeera/i, 'SM', '#fde8e4', '#ad3f2f'],
  [/staple|grain|atta|rice|dal|sugar|salt/i, 'SG', '#eef3e3', '#5b6e28'], [/beverage|tea|coffee|drink|coke/i, 'BV', '#efe8f8', '#6a4c9c'],
  [/personal|soap|paste|shampoo/i, 'PC', '#e3f4f3', '#2a7a73'], [/household|clean|harpic|vim/i, 'HH', '#e8eef3', '#3f5f78'],
];
function catBadge(text) {
  const c = CATS.find(([re]) => re.test(text || '')) || [null, '··', '#eef3ec', '#4f6b52'];
  return `<span class="cat" style="background:${c[2]};color:${c[3]}" title="${esc(text || '')}">${c[1]}</span>`;
}

// The shop name comes from SHOP_NAME in .env, so every screen and every bill agree.
let SHOP = 'Apna Kirana';
async function loadShop() {
  let location = '';
  try { const c = await api('/api/config'); SHOP = c.shop || SHOP; location = c.location || ''; } catch { /* keep default */ }
  document.querySelectorAll('.shop-location').forEach(n => n.textContent = location);
  document.querySelectorAll('.shop-name').forEach(n => n.textContent = SHOP);
  document.querySelectorAll('.shop-initials').forEach(n => n.textContent = initials(SHOP));
  document.title = document.title.replace(/your kirana|Apna Store/i, SHOP);
  return SHOP;
}
