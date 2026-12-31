// The game catalogue, the player's state, and the only place that talks to the server.
import { released } from './dom.js';

export const game = { ready: false };
export const you = {};
const listeners = new Set();
export const watch = fn => { listeners.add(fn); return () => listeners.delete(fn); };
export const tell = (kind, detail) => { for (const fn of [...listeners]) fn(kind, detail); };

async function ask(path, body) {
  const answer = await fetch(path, body === undefined ? {} : {
    method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) throw new Error(data.error || `The app's server answered ${answer.status}.`);
  return data;
}
export const get = path => ask(path);
export const post = (path, body = {}) => ask(path, body);

export async function boot() {
  const fresh = await get('/api/boot');
  // The app learns about more things along the way, and pages may still show them.
  Object.assign(game, fresh, { items: { ...game.items, ...fresh.items } });
  if (game.ready) Object.assign(you, await get('/api/state'));
  return game.ready;
}

// Changes go one after another. A function is asked when its turn comes, with everything before it
// already counted, so that quick clicks add up. The page is drawn again once the last one is in.
let queue = Promise.resolve(), waiting = 0, sum = {};
export function change(what, { quiet = false } = {}) {
  waiting++;
  const run = queue.then(async () => {
    let body, answer, failed;
    try { body = typeof what === 'function' ? what() : what; answer = body && await post('/api/change', body); } catch (error) { failed = error; }
    waiting--;
    if (failed) tell('error', failed.message);
    if (answer) {
      Object.assign(you, answer.state);
      for (const k of ['done', 'opened', 'failed']) sum[k] = [...(sum[k] || []), ...(answer.moved[k] || [])];
      tell('moved', { moved: answer.moved, op: body.op, quiet });
    }
    if (!waiting) await released();
    if (!waiting) { const moved = { ...answer?.moved, ...sum }; sum = {}; tell('state', { moved, op: body?.op, quiet }); }
    return answer ? answer.moved : null;
  });
  queue = run.catch(() => {});
  return run;
}
export const undo = () => change({ op: 'undo' });
export const refresh = async moved => { Object.assign(you, await get('/api/state')); const news = { moved: moved || {}, op: 'game' }; await released(); tell('moved', news); tell('state', news); };

// Lookups ----------------------------------------------------------------
export const quest = id => game.tasks[id];
export const trader = id => game.traders[id];
export const lineOf = id => game.traders[quest(id).trader].slug;
export const statusOf = id => you.quests[id].status;
// Yours to do. When the logs tell what you accept, the rest may be on offer, or not yet.
export const taken = id => statusOf(id) === 'open' && !you.quests[id].offer;
export const locked = place => !you.profile.maps[place];
export const doneCount = o => Math.min(o.count, you.objectives[o.id] || 0);
// Found in raid ones are good for everything, so they count where any origin will do.
export const haveOf = (item, fir) => (you.have[`${item}:1`] || 0) + (fir ? 0 : you.have[`${item}:0`] || 0);
export const hold = (item, fir, count) => change({ op: 'have', key: `${item}:${fir ? 1 : 0}`, count: Math.max(0, count - (fir ? 0 : haveOf(item, true))) }, { quiet: true });
export const holdRow = (row, count) => change({ op: 'have', key: row.key, count: Math.max(0, count - row.extra) }, { quiet: true });
export const openLink = url => post('/api/open', { url }).catch(error => tell('error', error.message));

// Some quests go by the reputation with Fence, up or down.
export const signed = n => String(Math.round(n * 100) / 100).replace('-', '−');
export const karma = w => `${trader(w.trader).name} reputation ${{ '<': 'below ', '>': 'above ' }[w.compare] || ''}${signed(w.value)}${{ '>=': ' or more', '<=': ' or lower' }[w.compare] || ''}`;

export function reason(why) {
  switch (why.kind) {
    case 'prestige': return `Reach prestige ${why.level}`;
    case 'level': return `Reach level ${why.level}`;
    case 'quest': return `${why.want === 'failed' ? 'Fail' : why.want === 'active' ? 'Accept' : 'Finish'} ${quest(why.quest).name}`;
    case 'loyalty': return `${trader(why.trader).name} loyalty ${why.level}`;
    case 'karma': return karma(why);
    case 'meet': return `Unlock ${trader(why.trader).name}`;
    case 'station': return `${game.hideout[why.station].name} ${why.level}`;
    case 'counter': return `Opens as you finish more quests for ${trader(why.trader).name}`;
    default: return '';
  }
}

function together(told) {
  const all = told.filter(m => m.label); // some only say to look again
  if (all.length < 2) return all[0] || {};
  const sum = { many: true, label: `${all.length} things from the game` };
  for (const k of ['done', 'opened', 'failed']) sum[k] = [...new Set(all.flatMap(m => m[k] || []))].filter(id => statusOf(id) !== undefined);
  return sum;
}

export function listen() {
  const news = new EventSource('/api/events');
  let lost = false;
  const on = (kind, fn) => news.addEventListener(kind, e => fn(JSON.parse(e.data)));
  on('sync', s => { game.sync = s; tell('sync', s); });
  on('catalog', async () => { await boot(); tell('catalog'); });
  on('prices', async () => { await boot(); tell('prices'); }); // the same quests and maps, other figures
  // The first reading of the logs tells of hundreds of things one after another.
  let told = [], soon = null;
  on('progress', moved => { told.push(moved); soon ??= setTimeout(() => { const all = told; told = []; soon = null; refresh({ ...together(all), fromGame: true }).catch(() => {}); }, 400); });
  on('raid', raid => tell('raid', raid));
  on('back', raid => tell('back', raid));
  on('stock', () => tell('stock'));
  on('where', async () => { const { where } = await get('/api/where'); if (where) tell('where', where); });
  on('picture', news => tell('picture', news));
  news.onerror = () => { lost = true; };
  news.onopen = async () => { if (lost) { lost = false; if (await boot()) tell('catalog'); } };
}
