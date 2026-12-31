import { h, redraw, glyph, roubles, short, duration } from './dom.js';
import { enter, travel } from './motion.js';
import { game, you, get, trader, tell } from './data.js';
import { icon, pick, empty } from './parts.js';
import { keepLine } from './keep.js';

let root, main, view = 'crafts', mine = true, flea = null, text = '', only = '', deals = [], turn = 0, limit = 60;
const seller = to => to === 'flea' ? 'flea market' : to ? trader(to).name : 'nobody';

function needs(deal) {
  return h('span.needs', deal.needs.map(n => h('span', { title: `${game.items[n.item]?.name}${n.tool ? ', kept after use' : n.price ? `, ${roubles(n.price)} each${n.found ? ', find it yourself' : ''}` : ', no price known'}`, 'data-tool': n.tool }, icon(n.item, { small: true }), n.count > 1 && h('b', n.count))));
}

function head() {
  return h('header.bar', h('h1', 'Market'),
    pick([['crafts', 'Crafts'], ['barters', 'Barters'], ['prices', 'Prices']], view, v => { view = v; limit = 60; load(true); }, 'view'),
    view !== 'prices' && pick([[true, 'You can do now'], [false, 'All']], mine, v => { mine = v; limit = 60; draw(true); }, 'reach'),
    h('span.push', pick([[true, 'With flea market'], [false, 'Traders only']], flea, v => { flea = v; load(false); }, 'flea')));
}

function craftRow(d) {
  return h('div.deal', { 'data-id': d.id, 'data-off': !d.open },
    h('span.makes', icon(d.makes), h('span', h('b', game.items[d.makes].name), d.count > 1 && ` × ${d.count}`, h('span.soft', view === 'crafts' ? `${game.hideout[d.station].name} ${d.level}, ${duration(d.seconds)}` : `${trader(d.trader).name}, loyalty ${d.level}`, d.task && !d.open && `, after ${game.tasks[d.task]?.name}`, d.limit > 0 && `, ${d.limit} per restock`))),
    needs(d),
    h('span.n', d.known ? short(d.cost) : h('span.soft', 'Unknown')),
    h('span.n', short(d.income), h('span.soft', seller(d.sell))),
    h('span.n.gain', { 'data-bad': d.known && d.profit <= 0 }, d.known ? short(view === 'crafts' ? d.hourly : d.profit) : '–', view === 'crafts' && d.known && h('span.soft', `${short(d.profit)} in all`)));
}

function draw(first) {
  if (view === 'prices') return drawPrices(first);
  // By what it makes or by what it takes: "what can I do with these" is as good a question.
  const words = only.toLowerCase().split(/\s+/).filter(Boolean), says = id => `${game.items[id]?.name} ${game.items[id]?.short}`.toLowerCase();
  const about = d => !words.length || [d.makes, ...d.needs.map(n => n.item)].some(id => words.every(w => says(id).includes(w)));
  const rows = deals.filter(d => (!mine || d.open) && about(d)), hidden = mine && words.length > 0 && deals.filter(d => !d.open && about(d)).length;
  const search = h('label.field.sift', glyph('search'), h('input', { type: 'text', placeholder: view === 'crafts' ? 'Made or used in a craft' : 'Given or taken in a barter', 'aria-label': 'Find an item', spellcheck: 'false', value: only, 'data-k': 'sift',
    oninput: e => { only = e.target.value; limit = 60; const at = e.target.selectionStart; draw(false); main.querySelector('[data-k="sift"]').setSelectionRange(at, at); } }));
  const fill = () => redraw(main, head(), search,
    h('p.soft.cash', flea ? `Costs use the flea market’s daily average. Income uses the lower of average and lowest price, after the listing fee.${you.profile.level < game.fleaLevel ? ` You unlock the flea market at level ${game.fleaLevel}.` : ''}` : `Prices from traders at your loyalty.${you.profile.level < game.fleaLevel ? ` The flea market opens at level ${game.fleaLevel}.` : ''}`, flea && ' Some goods are only traded there from level 20 to 40, and they are left out until you get there.', ' A part nobody sells you counts as what you would get for selling the one you found.'),
    rows.length ? [
      h('div.deal.heads', h('span', view === 'crafts' ? 'Craft' : 'Barter'), h('span', 'Takes'), h('span.n', 'Cost'), h('span.n', 'Sells for'), h('span.n', view === 'crafts' ? 'Profit per hour' : 'Profit')),
      rows.slice(0, limit).map(craftRow),
      rows.length > limit && h('button.act.quiet.more', { onclick: () => { limit += 100; draw(false); } }, `Show ${Math.min(100, rows.length - limit)} more`),
      hidden > 0 && h('button.link.more', { 'data-k': 'hidden', onclick: () => { mine = false; draw(true); } }, `And ${hidden} you cannot do yet`),
    ] : words.length ? empty('Nothing with that', hidden ? `You cannot do any of them yet, but ${hidden} would.` : 'No item in here goes by that name.', hidden > 0 && h('button.act.wall-act', { onclick: () => { mine = false; draw(true); } }, `Show ${hidden > 1 ? 'them' : 'it'}`), view)
      : empty(view === 'crafts' ? 'No crafts yet' : 'No barters yet', view === 'crafts' ? 'Build a workbench, lavatory or medstation, or look at all of them.' : 'Raise trader loyalty, or look at all of them.',
      h('button.act.wall-act', { onclick: () => { mine = false; draw(true); } }, view === 'crafts' ? 'Show all crafts' : 'Show all barters'), view));
  if (first) { fill(); enter(main.querySelectorAll('.deal'), { step: 16, limit: 24 }); } else travel(main, fill);
}

async function drawPrices(first) {
  const input = h('input', { type: 'text', placeholder: 'Item name', 'aria-label': 'Item name', spellcheck: 'false', value: text, 'data-k': 'price' });
  const results = h('div');
  redraw(main, head(), h('label.field.wide', glyph('search'), input), results);
  const look = async animate => {
    text = input.value; const asked = ++turn;
    if (!text.trim()) { results.replaceChildren(empty('Look up any item', 'You get its flea price, what traders pay and where to sell it.', null, 'prices')); return; }
    const found = await get(`/api/items?flea=${flea ? 1 : 0}&q=${encodeURIComponent(text)}`).catch(e => { tell('error', e.message); });
    if (!found || asked !== turn || view !== 'prices') return;
    Object.assign(game.items, found.items);
    results.replaceChildren(...found.rows.length ? [
      h('div.deal.price.heads', h('span', 'Item'), h('span.n', 'Flea average'), h('span.n', 'Lowest offer'), h('span.n', 'Buy it from'), h('span.n', 'Sell it to')),
      ...found.rows.map(r => h('div.deal.price', h('span.makes', icon(r.id), h('span', h('b', game.items[r.id].name), keepLine(r), h('span.soft', r.traders.length ? r.traders.map(t => `${trader(t.to)?.name} ${short(t.net)}`).join(', ') : 'Traders do not buy it'))),
        h('span.n', r.banned ? h('span.soft', 'Not sold there') : r.flea ? roubles(r.flea) : '–', !r.banned && r.level && h('span.soft', `From level ${r.level}`)), h('span.n', !r.banned && r.low ? roubles(r.low) : '–'),
        h('span.n', r.buy ? short(r.buy.price) : '–', r.buy && h('span.soft', seller(r.buy.from))),
        h('span.n.gain', r.sell.net ? short(r.sell.net) : '–', r.sell.to && h('span.soft', seller(r.sell.to)))))]
      : [empty('No item by that name', 'Try part of the name, or its short name.', null, 'prices')]);
    if (animate) enter(results.children, { step: 18, limit: 20 });
  };
  let wait; input.addEventListener('input', () => { clearTimeout(wait); wait = setTimeout(() => look(false), 90); });
  look(first); if (first) input.focus({ preventScroll: true });
}

async function load(first) {
  if (view === 'prices') { drawPrices(first); return; }
  const asked = ++turn;
  try { const found = await get(`/api/${view}?flea=${flea ? 1 : 0}`); if (asked === turn) { deals = found; draw(first); } }
  catch (error) { tell('error', error.message); }
}

export default {
  mount(node, params) {
    root = node; main = h('div.main.scroll'); root.append(main);
    flea ??= you.profile.level >= game.fleaLevel;
    if (params.item) { view = 'prices'; text = params.text; }
    load(true);
  },
  arrive(params) { if (params.item) { view = 'prices'; text = params.text; load(true); } },
  update({ op }) { if (op !== 'profile' || view !== 'prices') load(false); },
  prices() { load(false); },
  leave() { turn++; },
};
