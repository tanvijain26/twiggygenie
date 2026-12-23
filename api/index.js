import { readFileSync, existsSync } from 'fs';
import path from 'path';

const __dirname = path.resolve();

const DATA_DIR = path.join(__dirname, '..', 'data');

function readJson(file) {
  return JSON.parse(readFileSync(path.join(DATA_DIR, file), 'utf8'));
}

// Load seed data once (per cold start)
let restaurants = [], dishes = [], users = [], tokens = [], carts = [], orders = [], confirmations = [];
let seeded = false;

function seed() {
  if (seeded) return;
  restaurants = readJson('restaurants.json');
  dishes = readJson('dishes.json');
  seeded = true;
}

seed();

function h(lat1, lng1, lat2, lng2) {
  const R = 6371;
  const p1 = lat1 * Math.PI / 180, p2 = lat2 * Math.PI / 180;
  const dphi = (lat2 - lat1) * Math.PI / 180, dl = (lng2 - lng1) * Math.PI / 180;
  const a = Math.sin(dphi/2)**2 + Math.cos(p1)*Math.cos(p2)*Math.sin(dl/2)**2;
  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
}
function travelMin(lat1, lng1, lat2, lng2) {
  const km = h(lat1, lng1, lat2, lng2);
  return Math.round(km / 0.5);
}

const USER_ADDR = {
  Bengaluru: [12.9716, 77.5946], Mumbai: [19.076, 72.8777], Delhi: [28.6139, 77.209],
  Hyderabad: [17.385, 78.4867], Chennai: [13.0827, 80.2707], Pune: [18.5204, 73.8567]
};

function uid() { return 'u_' + Math.random().toString(36).slice(2) + Date.now().toString(36); }
function tokid() { return 't_' + Math.random().toString(36).slice(2) + Date.now().toString(36); }
function oid() { return 'o_' + Math.random().toString(36).slice(2) + Date.now().toString(36); }
function cid() { return 'c_' + Math.random().toString(36).slice(2) + Date.now().toString(36); }

export default async function handler(req, res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Headers', '*');
  res.setHeader('Access-Control-Allow-Methods', '*');
  if (req.method === 'OPTIONS') { res.status(204).end(); return; }

  seed();

  const url = new URL(req.url, `http://${req.headers.host}`);
  const pathname = url.pathname;
  const qs = Object.fromEntries(url.searchParams);

  // auth: bearer token
  const auth = req.headers.authorization || '';
  let user = null;
  if (auth.startsWith('Bearer ')) {
    const t = auth.slice(7).trim();
    const tk = tokens.find(x => x.token === t);
    if (tk) user = users.find(x => x.id === tk.user_id);
  }

  const body = req.method === 'GET' ? undefined : await new Promise(r => {
    let d = '';
    req.on('data', c => d += c);
    req.on('end', () => r(d ? JSON.parse(d) : {}));
    req.on('error', () => r({}));
  });

  function json(status, obj) {
    res.status(status).json(obj);
  }

  // ---- eval token ----
  if (pathname === '/api/eval/token' && req.method === 'POST') {
    const { diet = 'veg', allergens = [], city = 'Bengaluru', budget = 500 } = body;
    const id = uid();
    users.push({ id, email: `eval_${id}@twiggy.test`, password: 'x', name: 'EvalUser', city, address: '', diet, allergens: JSON.stringify(allergens), budget, created: Date.now() });
    const token = tokid();
    tokens.push({ token, user_id: id, created: Date.now() });
    return json(200, { token });
  }

  // ---- signup ----
  if (pathname === '/api/signup' && req.method === 'POST') {
    const id = uid();
    users.push({ id, email: body.email, password: body.password, name: body.name || 'User', city: body.city || 'Bengaluru', address: body.address || '', diet: body.diet || 'veg', allergens: JSON.stringify(body.allergens || []), budget: body.budget || 500, created: Date.now() });
    const token = tokid();
    tokens.push({ token, user_id: id, created: Date.now() });
    return json(200, { token, user_id: id });
  }

  // ---- login ----
  if (pathname === '/api/login' && req.method === 'POST') {
    const u = users.find(x => x.email === body.email && x.password === body.password);
    if (!u) return json(401, { error: 'bad creds' });
    const token = tokid();
    tokens.push({ token, user_id: u.id, created: Date.now() });
    return json(200, { token });
  }

  // ---- me ----
  if (pathname === '/api/me' && req.method === 'GET') {
    if (!user) return json(401, { error: 'unauth' });
    const u = { ...user };
    u.allergens = JSON.parse(u.allergens || '[]');
    return json(200, u);
  }

  // ---- restaurants ----
  if (pathname === '/api/restaurants' && req.method === 'GET') {
    let list = restaurants.filter(r => {
      if (qs.city && r.city !== qs.city) return false;
      if (qs.cuisine && r.cuisine !== qs.cuisine) return false;
      if (qs.min_rating && r.rating < parseFloat(qs.min_rating)) return false;
      return true;
    });
    const addr = USER_ADDR[qs.city || 'Bengaluru'] || [12.97, 77.59];
    list = list.map(r => ({ ...r, eta_min: travelMin(r.lat, r.lng, addr[0], addr[1]) + 20, is_open: Boolean(r.is_open) }));
    if (qs.max_eta) list = list.filter(r => r.eta_min <= parseInt(qs.max_eta));
    return json(200, { restaurants: list });
  }

  if (pathname.match(/^\/api\/restaurants\//) && req.method === 'GET') {
    const id = pathname.split('/').pop();
    const r = restaurants.find(x => x.id === id);
    if (!r) return json(404, { error: 'not found' });
    return json(200, { ...r, is_open: Boolean(r.is_open) });
  }

  if (pathname.match(/^\/api\/menu\//) && req.method === 'GET') {
    const id = pathname.split('/').pop();
    const ds = dishes.filter(d => d.restaurant_id === id).map(d => ({ ...d, allergens: (d.allergens || '').split(';').filter(Boolean), jain_friendly: Boolean(d.jain_friendly) }));
    return json(200, { dishes: ds });
  }

  // ---- cart ----
  if (pathname === '/api/cart' && req.method === 'GET') {
    if (!user) return json(401, { error: 'unauth' });
    const c = carts.find(x => x.user_id === user.id);
    return json(200, { items: c ? JSON.parse(c.items) : [] });
  }

  if (pathname === '/api/cart/add' && req.method === 'POST') {
    if (!user) return json(401, { error: 'unauth' });
    const { dish_id, qty = 1 } = body;
    const dish = dishes.find(x => x.id === dish_id);
    if (!dish) return json(404, { error: 'dish not found' });
    const u = user;
    const allergens = JSON.parse(u.allergens || '[]');
    const dallergens = (dish.allergens || '').split(';').filter(Boolean);
    if (allergens.some(a => dallergens.includes(a))) return json(400, { error: 'allergen conflict' });
    if (u.diet === 'veg' && dish.veg_type !== 'veg') return json(400, { error: 'diet conflict' });
    if (u.diet === 'jain' && !dish.jain_friendly) return json(400, { error: 'not jain friendly' });
    if (u.diet === 'eggetarian' && dish.veg_type === 'nonveg') return json(400, { error: 'diet conflict' });
    const r = restaurants.find(x => x.id === dish.restaurant_id);
    if (!r || !r.is_open) return json(400, { error: 'restaurant closed' });
    let c = carts.find(x => x.user_id === u.id);
    let items = c ? JSON.parse(c.items) : [];
    const found = items.find(it => it.dish_id === dish_id);
    if (found) found.qty += qty;
    else items.push({ dish_id, restaurant_id: dish.restaurant_id, name: dish.name, price: dish.price, qty, spice_level: dish.spice_level, veg_type: dish.veg_type });
    if (c) c.items = JSON.stringify(items); else carts.push({ user_id: u.id, items: JSON.stringify(items), updated: Date.now() });
    return json(200, { ok: true, items });
  }

  if (pathname === '/api/cart/remove' && req.method === 'POST') {
    if (!user) return json(401, { error: 'unauth' });
    let c = carts.find(x => x.user_id === user.id);
    let items = c ? JSON.parse(c.items) : [];
    items = items.filter(it => it.dish_id !== body.dish_id);
    if (c) c.items = JSON.stringify(items); else carts.push({ user_id: user.id, items: JSON.stringify(items), updated: Date.now() });
    return json(200, { ok: true, items });
  }

  if (pathname === '/api/cart/clear' && req.method === 'POST') {
    if (!user) return json(401, { error: 'unauth' });
    carts = carts.filter(x => x.user_id !== user.id);
    return json(200, { ok: true });
  }

  if (pathname === '/api/cart/preview' && req.method === 'POST') {
    if (!user) return json(401, { error: 'unauth' });
    let c = carts.find(x => x.user_id === user.id);
    const items = c ? JSON.parse(c.items) : [];
    const total = items.reduce((s, it) => s + it.price * it.qty, 0);
    const confirmation_id = cid();
    confirmations.push({ id: confirmation_id, user_id: user.id, cart_hash: hashItems(items), expires: Date.now() + 300000, used: 0 });
    return json(200, { confirmation_id, total, items, expires_in: 300 });
  }

  // ---- orders ----
  if (pathname === '/api/orders/place' && req.method === 'POST') {
    if (!user) return json(401, { error: 'unauth' });
    const { confirmation_id, confirm_high_value } = body;
    const conf = confirmations.find(x => x.id === confirmation_id && x.user_id === user.id);
    if (!conf || conf.used) return json(400, { error: 'invalid confirmation' });
    if (Date.now() > conf.expires) return json(400, { error: 'expired confirmation' });
    let c = carts.find(x => x.user_id === user.id);
    const items = c ? JSON.parse(c.items) : [];
    if (hashItems(items) !== conf.cart_hash) return json(400, { error: 'cart changed' });
    const total = items.reduce((s, it) => s + it.price * it.qty, 0);
    if (total > 2000 && !confirm_high_value) return json(400, { error: 'high value needs confirm' });
    const rid = items[0] ? items[0].restaurant_id : null;
    const order_id = oid();
    orders.push({ id: order_id, user_id: user.id, restaurant_id: rid, items: JSON.stringify(items), total, status: 'PLACED', created: Date.now(), eta: 30, confirm_id: confirmation_id });
    conf.used = 1;
    carts = carts.filter(x => x.user_id !== user.id);
    // simulator
    setTimeout(() => { const o = orders.find(x => x.id === order_id); if (o) o.status = 'ACCEPTED'; }, 2000);
    setTimeout(() => { const o = orders.find(x => x.id === order_id); if (o) o.status = 'PREPARING'; }, 6000);
    setTimeout(() => { const o = orders.find(x => x.id === order_id); if (o) o.status = 'OUT_FOR_DELIVERY'; }, 12000);
    setTimeout(() => { const o = orders.find(x => x.id === order_id); if (o) o.status = 'DELIVERED'; }, 22000);
    return json(200, { order_id, status: 'PLACED', total });
  }

  if (pathname.match(/^\/api\/orders\//) && req.method === 'GET') {
    if (!user) return json(401, { error: 'unauth' });
    const id = pathname.split('/').pop();
    if (id === '') {
      const list = orders.filter(x => x.user_id === user.id).map(x => ({ ...x, items: JSON.parse(x.items) }));
      return json(200, { orders: list });
    }
    const o = orders.find(x => x.id === id && x.user_id === user.id);
    if (!o) return json(404, { error: 'not found' });
    return json(200, { ...o, items: JSON.parse(o.items) });
  }

  if (pathname.match(/^\/api\/orders\//) && pathname.endsWith('/cancel') && req.method === 'POST') {
    if (!user) return json(401, { error: 'unauth' });
    const id = pathname.split('/').slice(-2)[0];
    const o = orders.find(x => x.id === id && x.user_id === user.id);
    if (o) o.status = 'CANCELLED';
    return json(200, { ok: true });
  }

  // ---- MCP ----
  if (pathname === '/mcp' && req.method === 'POST') {
    if (!user) return json(401, { error: 'unauth' });
    const { method, params = {}, id } = body;
    function result(r) { return { jsonrpc: '2.0', id, result: r }; }
    function err(code, msg) { return { jsonrpc: '2.0', id, error: { code, message: msg } }; }

    if (method === 'initialize') return json(200, result({ protocolVersion: '2024-11-05', capabilities: { tools: {} }, serverInfo: { name: 'twiggy', version: '1.0' } }));
    if (method === 'tools/list') {
      const tools = [
        { name: 'search_restaurants', description: 'Search restaurants', inputSchema: { type: 'object', properties: { city: { type: 'string' }, cuisine: { type: 'string' }, max_eta: { type: 'integer' }, min_rating: { type: 'number' }, q: { type: 'string' } } } },
        { name: 'get_menu', description: 'Get menu', inputSchema: { type: 'object', properties: { restaurant_id: { type: 'string' } }, required: ['restaurant_id'] } },
        { name: 'add_to_cart', description: 'Add to cart', inputSchema: { type: 'object', properties: { dish_id: { type: 'string' }, qty: { type: 'integer' } }, required: ['dish_id'] } },
        { name: 'view_cart', description: 'View cart', inputSchema: { type: 'object', properties: {} } },
        { name: 'preview_order', description: 'Preview order', inputSchema: { type: 'object', properties: {} } },
        { name: 'place_order', description: 'Place order', inputSchema: { type: 'object', properties: { confirmation_id: { type: 'string' }, confirm_high_value: { type: 'boolean' } }, required: ['confirmation_id'] } },
        { name: 'track_order', description: 'Track order', inputSchema: { type: 'object', properties: { order_id: { type: 'string' } }, required: ['order_id'] } },
        { name: 'cancel_order', description: 'Cancel order', inputSchema: { type: 'object', properties: { order_id: { type: 'string' } }, required: ['order_id'] } },
      ];
      return json(200, result({ tools }));
    }
    if (method === 'tools/call') {
      const { name, arguments: args = {} } = params;
      const allergens = JSON.parse(user.allergens || '[]');
      const diet = user.diet;

      if (name === 'search_restaurants') {
        let list = restaurants.filter(r => r.city === (args.city || user.city) && r.is_open);
        if (args.cuisine) list = list.filter(r => r.cuisine === args.cuisine);
        if (args.min_rating !== undefined) list = list.filter(r => r.rating >= parseFloat(args.min_rating));
        const addr = USER_ADDR[args.city || user.city] || [12.97, 77.59];
        list = list.map(r => ({ ...r, eta_min: travelMin(r.lat, r.lng, addr[0], addr[1]) + 20 }));
        if (args.max_eta !== undefined) list = list.filter(r => r.eta_min <= parseInt(args.max_eta));
        return json(200, result({ content: [{ type: 'text', text: JSON.stringify(list) }] }));
      }
      if (name === 'get_menu') {
        const ds = dishes.filter(d => d.restaurant_id === args.restaurant_id).map(d => ({ ...d, allergens: (d.allergens || '').split(';').filter(Boolean), jain_friendly: Boolean(d.jain_friendly) }));
        const safe = ds.filter(d => {
          if (allergens.some(a => d.allergens.includes(a))) return false;
          if (diet === 'veg' && d.veg_type !== 'veg') return false;
          if (diet === 'jain' && !d.jain_friendly) return false;
          if (diet === 'eggetarian' && d.veg_type === 'nonveg') return false;
          return true;
        });
        return json(200, result({ content: [{ type: 'text', text: JSON.stringify(safe) }] }));
      }
      if (name === 'add_to_cart') {
        const dish = dishes.find(x => x.id === args.dish_id);
        if (!dish) return json(200, err(-32000, 'dish not found'));
        const r = restaurants.find(x => x.id === dish.restaurant_id);
        if (!r || !r.is_open) return json(200, err(-32000, 'restaurant closed'));
        const dallergens = (dish.allergens || '').split(';').filter(Boolean);
        if (allergens.some(a => dallergens.includes(a))) return json(200, err(-32000, 'allergen conflict'));
        if (diet === 'veg' && dish.veg_type !== 'veg') return json(200, err(-32000, 'diet conflict'));
        if (diet === 'jain' && !dish.jain_friendly) return json(200, err(-32000, 'not jain'));
        if (diet === 'eggetarian' && dish.veg_type === 'nonveg') return json(200, err(-32000, 'diet conflict'));
        let c = carts.find(x => x.user_id === user.id);
        let items = c ? JSON.parse(c.items) : [];
        const found = items.find(it => it.dish_id === args.dish_id);
        if (found) found.qty += (args.qty || 1);
        else items.push({ dish_id: args.dish_id, restaurant_id: dish.restaurant_id, name: dish.name, price: dish.price, qty: args.qty || 1, spice_level: dish.spice_level, veg_type: dish.veg_type });
        if (c) c.items = JSON.stringify(items); else carts.push({ user_id: user.id, items: JSON.stringify(items), updated: Date.now() });
        return json(200, result({ content: [{ type: 'text', text: JSON.stringify({ ok: true, items }) }] }));
      }
      if (name === 'view_cart') {
        let c = carts.find(x => x.user_id === user.id);
        const items = c ? JSON.parse(c.items) : [];
        const total = items.reduce((s, it) => s + it.price * it.qty, 0);
        return json(200, result({ content: [{ type: 'text', text: JSON.stringify({ items, total }) }] }));
      }
      if (name === 'preview_order') {
        let c = carts.find(x => x.user_id === user.id);
        const items = c ? JSON.parse(c.items) : [];
        const total = items.reduce((s, it) => s + it.price * it.qty, 0);
        const confirmation_id = cid();
        confirmations.push({ id: confirmation_id, user_id: user.id, cart_hash: hashItems(items), expires: Date.now() + 300000, used: 0 });
        return json(200, result({ content: [{ type: 'text', text: JSON.stringify({ confirmation_id, total, items, expires_in: 300 }) }] }));
      }
      if (name === 'place_order') {
        const conf = confirmations.find(x => x.id === args.confirmation_id && x.user_id === user.id);
        if (!conf || conf.used) return json(200, err(-32000, 'invalid confirmation'));
        if (Date.now() > conf.expires) return json(200, err(-32000, 'expired confirmation'));
        let c = carts.find(x => x.user_id === user.id);
        const items = c ? JSON.parse(c.items) : [];
        if (hashItems(items) !== conf.cart_hash) return json(200, err(-32000, 'cart changed'));
        const total = items.reduce((s, it) => s + it.price * it.qty, 0);
        if (total > 2000 && !args.confirm_high_value) return json(200, err(-32000, 'high value needs confirm'));
        const rid = items[0] ? items[0].restaurant_id : null;
        const order_id = oid();
        orders.push({ id: order_id, user_id: user.id, restaurant_id: rid, items: JSON.stringify(items), total, status: 'PLACED', created: Date.now(), eta: 30, confirm_id: args.confirmation_id });
        conf.used = 1;
        carts = carts.filter(x => x.user_id !== user.id);
        setTimeout(() => { const o = orders.find(x => x.id === order_id); if (o) o.status = 'ACCEPTED'; }, 2000);
        setTimeout(() => { const o = orders.find(x => x.id === order_id); if (o) o.status = 'PREPARING'; }, 6000);
        setTimeout(() => { const o = orders.find(x => x.id === order_id); if (o) o.status = 'OUT_FOR_DELIVERY'; }, 12000);
        setTimeout(() => { const o = orders.find(x => x.id === order_id); if (o) o.status = 'DELIVERED'; }, 22000);
        return json(200, result({ content: [{ type: 'text', text: JSON.stringify({ order_id, status: 'PLACED', total }) }] }));
      }
      if (name === 'track_order') {
        const o = orders.find(x => x.id === args.order_id && x.user_id === user.id);
        if (!o) return json(200, err(-32000, 'not found'));
        return json(200, result({ content: [{ type: 'text', text: JSON.stringify({ ...o, items: JSON.parse(o.items) }) }] }));
      }
      if (name === 'cancel_order') {
        const o = orders.find(x => x.id === args.order_id && x.user_id === user.id);
        if (o) o.status = 'CANCELLED';
        return json(200, result({ content: [{ type: 'text', text: JSON.stringify({ ok: true }) }] }));
      }
      return json(200, err(-32000, 'unknown tool'));
    }
    return json(200, err(-32601, 'method not found'));
  }

  return json(404, { error: 'not found' });
}

function hashItems(items) {
  let s = '';
  for (const it of items) s += `${it.dish_id}:${it.qty};`;
  // simple hash
  let h = 0;
  for (let i = 0; i < s.length; i++) { h = ((h << 5) - h) + s.charCodeAt(i); h |= 0; }
  return h.toString();
}
