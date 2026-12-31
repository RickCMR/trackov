// Lays out one trader's quests as a transit line. Left to right by the level a quest opens at,
// one lane per chain. Lines change lanes only in the gap between two columns, never over a name.
export const STEP_X = 172, STEP_Y = 78, TOP = 62;
const X0 = 26, GAP = STEP_X - 24, BEND = 12;

export function layout(quests, rows) {
  const mine = new Map(quests.map(q => [q.id, q]));
  const parents = new Map(quests.map(q => [q.id, q.after.map(a => a.task).filter(id => mine.has(id))]));
  const children = new Map(quests.map(q => [q.id, q.leads.filter(id => mine.has(id))]));
  const linked = id => parents.get(id).length + children.get(id).length > 0;

  // Columns: a band per level, as wide as its longest chain or its crowd needs.
  const column = new Map(), bands = [], depth = new Map();
  let columns = 0;
  for (const level of [...new Set(quests.map(q => q.opens_at))].sort((a, b) => a - b)) {
    const here = quests.filter(q => q.opens_at === level), ids = new Set(here.map(q => q.id));
    const deep = id => {
      if (!depth.has(id)) { depth.set(id, 0); depth.set(id, Math.max(0, ...parents.get(id).filter(p => ids.has(p)).map(p => deep(p) + 1))); }
      return depth.get(id);
    };
    const longest = Math.max(...here.map(q => deep(q.id)));
    const width = Math.max(longest + 1, Math.ceil(here.length / Math.max(2, rows - 1)));
    for (const q of here) if (linked(q.id)) column.set(q.id, columns + depth.get(q.id));
    bands.push({ level, from: columns, to: columns + width - 1, single: here.filter(q => !linked(q.id)) });
    columns += width;
  }

  // Chains: lay each one out on its own, then drop it into the first gap where it fits.
  const lane = new Map(), used = new Set(), cell = (c, l) => `${c}:${l}`;
  const seen = new Set(), chains = [];
  for (const q of quests) {
    if (seen.has(q.id) || !linked(q.id)) continue;
    const chain = [], todo = [q.id]; seen.add(q.id);
    while (todo.length) { const id = todo.pop(); chain.push(id); for (const n of [...parents.get(id), ...children.get(id)]) if (!seen.has(n)) { seen.add(n); todo.push(n); } }
    chains.push(chain);
  }
  chains.sort((a, b) => b.length - a.length);
  for (const chain of chains) {
    const order = chain.sort((a, b) => column.get(a) - column.get(b) || mine.get(b).reach - mine.get(a).reach);
    const own = new Map(), end = [], cells = [];
    for (const id of order) {
      const c = column.get(id), from = [...parents.get(id)].sort((a, b) => column.get(b) - column.get(a))[0];
      const since = from ? column.get(from) : c - 1, near = from ? own.get(from) : 0;
      let best = [...end.keys()].filter(l => end[l] <= since && end[l] < c).sort((a, b) => Math.abs(a - near) - Math.abs(b - near))[0];
      best ??= end.length;
      end[best] = c; own.set(id, best);
      for (let i = from ? since + 1 : c; i <= c; i++) cells.push([i, best]);
    }
    let shift = 0;
    while (cells.some(([c, l]) => used.has(cell(c, l + shift)))) shift++;
    for (const [c, l] of cells) used.add(cell(c, l + shift));
    for (const id of chain) lane.set(id, own.get(id) + shift);
  }

  // Quests on their own take whatever is left in their band.
  for (const band of bands) {
    const single = band.single.sort((a, b) => a.gates.length - b.gates.length || (a.gates[0]?.value || 0) - (b.gates[0]?.value || 0) || a.name.localeCompare(b.name));
    for (const q of single) {
      for (let l = 0; !lane.has(q.id); l++) for (let c = band.from; c <= band.to; c++) if (!used.has(cell(c, l))) {
        used.add(cell(c, l)); lane.set(q.id, l); column.set(q.id, c); break;
      }
    }
  }

  const spot = id => ({ x: X0 + column.get(id) * STEP_X, y: TOP + lane.get(id) * STEP_Y + 14 });
  const nodes = quests.map(q => ({ quest: q, column: column.get(q.id), lane: lane.get(q.id), ...spot(q.id) }));
  const stations = new Set(nodes.map(n => cell(n.column, n.lane)));
  const lanes = Math.max(1, ...nodes.map(n => n.lane + 1));
  const change = (x, from, to) => { const way = Math.sign(to - from); return way ? `H${x - BEND}l${BEND} ${way * BEND}V${to - way * BEND}l${BEND} ${way * BEND}` : ''; };
  const edges = quests.flatMap(q => parents.get(q.id).map(p => {
    const a = spot(p), b = spot(q.id), start = column.get(p), stop = column.get(q.id), goal = lane.get(q.id), home = lane.get(p);
    // Travel along the first lane with no station in the way, the quest's own if possible.
    const clear = l => { for (let c = start + 1; c < stop; c++) if (stations.has(cell(c, l))) return false; return true; };
    const along = [goal, home, ...[...Array(lanes + 1).keys()].sort((m, n) => Math.abs(m - goal) - Math.abs(n - goal))].find(clear) ?? goal;
    const y = TOP + along * STEP_Y + 14;
    return { from: p, to: q.id, column: start, along, d: `M${a.x} ${a.y}${change(a.x + GAP, a.y, y)}${change(b.x - STEP_X + GAP, y, b.y)}H${b.x}` };
  }));
  return { nodes, edges, bands, columns, lanes: Math.max(lanes, ...edges.map(e => e.along + 1)) };
}
