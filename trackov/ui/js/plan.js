// The interactive map: the drawing and hundreds of small marks on a canvas, named pins on top.
import { h, s, glyph } from './dom.js';
import { move, tween, calm, SPRING } from './motion.js';
import { get, watch } from './data.js';
import { Tiles } from './tiles.js';
import { sprite, tint } from './signs.js';

const cache = new Map();
// The maps may have been drawn meanwhile, in their own window.
watch(kind => { if (kind === 'catalog') cache.clear(); });
addEventListener('focus', () => cache.clear());
const load = async place => {
  if (!cache.has(place)) {
    const data = await get(`/api/maps/${place}`);
    data.area = data.outline && new Path2D(data.outline);
    for (const c of data.contours || []) c.path = new Path2D(c.d);
    cache.set(place, data);
  }
  return cache.get(place);
};
const VIEW = 1.38; // how much the game shows from side to side with the usual settings, near enough
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

export class Plan {
  constructor(root, { inset = () => ({ l: 0, t: 0, r: 0, b: 0 }), describe = () => null, look = 'plan' } = {}) {
    this.root = root; this.inset = inset; this.describe = describe; this.look = this.wanted = look; this.level = 0;
    this.canvas = h('canvas'); this.pins = h('div.pins'); this.sign = h('div.plate.sign.no-pan', { hidden: true });
    this.lift = h('div.lift', { role: 'group', 'aria-label': 'Floor' });
    this.scale = h('div.scale', h('i'), h('span'));
    this.north = h('button.north', { title: 'Turn the map around', 'aria-label': 'Turn the map around', onclick: () => this.turn() },
      s('svg', { viewBox: '0 0 24 34', width: 24, height: 34 }, s('path', { d: 'M12 1 20 20 12 15.500 4 20Z', fill: 'currentColor' }), s('text', { x: 12, y: 33, 'text-anchor': 'middle', 'font-size': 12, 'font-weight': 600, fill: 'currentColor' }, 'N')));
    this.tools = h('div.plan-tools', this.north,
      h('button.step', { 'aria-label': 'Zoom out', onclick: () => this.zoom(1 / 1.6) }, glyph('minus')),
      h('button.step', { 'aria-label': 'Zoom in', onclick: () => this.zoom(1.6) }, glyph('plus')), this.lift);
    this.self = h('i.you', { hidden: true });
    root.append(this.canvas, this.pins, this.self, this.sign, this.tools, this.scale);
    this.view = { x: 0, y: 0, k: 1 }; this.flip = 1; this.rise = 0; this.marks = []; this.areas = []; this.points = []; this.trails = []; this.turned = {}; this.swap = 1;
    this.watcher = new ResizeObserver(() => { this.measure(); this.fit(false); });
    this.watcher.observe(root);
    this.listen();
  }

  destroy() { this.watcher.disconnect(); this.stopRise?.(); this.stopMove?.(); this.stopSwap?.(); this.stopStand?.(); this.tiles?.destroy(); cancelAnimationFrame(this.frame); this.gone = true; }

  measure() {
    const box = this.root.getBoundingClientRect(), d = devicePixelRatio || 1;
    this.w = box.width; this.h = box.height; this.d = d;
    this.canvas.width = Math.round(this.w * d); this.canvas.height = Math.round(this.h * d);
    this.lights = null;
  }

  // The colours change with the lights.
  dress() {
    const lights = document.documentElement.dataset.lights || 'on';
    if (lights === this.lights) return;
    this.lights = lights;
    const style = getComputedStyle(document.documentElement);
    this.ink = { chalk: style.getPropertyValue('--chalk'), faded: style.getPropertyValue('--faded'), lift: style.getPropertyValue('--lift'), alarm: style.getPropertyValue('--alarm'), foe: style.getPropertyValue('--foe'), want: style.getPropertyValue('--want'), un: style.getPropertyValue('--un'), you: style.getPropertyValue('--you'), dark: style.getPropertyValue('--mark-dark') };
    this.inks = new Map();
  }

  async show(place) {
    const turn = this.ask = (this.ask || 0) + 1;
    const data = await load(place);
    if (this.gone || turn !== this.ask) return false;
    if (this.data === data) { // still here, though it may have been on its way out, or about to be
      this.stopRise?.();
      const from = this.rise;
      if (from < 1) this.stopRise = tween(300, t => { this.rise = from + (1 - from) * t; this.paint(); }, t => t);
      return true;
    }
    if (!this.w) this.measure();
    if (this.data && !calm.matches) {
      this.stopRise?.();
      const from = this.rise;
      await new Promise(done => { this.stopRise = tween(170, t => { this.rise = from * (1 - t); this.paint(); if (t === 1) done(); }, t => t * t); setTimeout(done, 260); });
      if (this.gone || turn !== this.ask) return false;
    }
    this.data = data; this.place = place; this.hold(null);
    this.tiles?.destroy();
    this.tiles = data.drawing ? new Tiles(data.drawing, () => this.paint()) : null;
    this.level = data.drawing?.front ?? 0; this.swap = 1; this.old = null; this.look = this.nearest();
    this.drawLift();
    this.flip = this.turned[place] ? -1 : 1;
    this.north.style.visibility = data.north ? '' : 'hidden';
    this.north.style.setProperty('--turn', this.flip < 0 ? '180deg' : '0deg');
    this.setPins([], []); this.points = []; this.trails = []; this.stand(null);
    this.fit(false);
    this.stopRise?.();
    this.stopRise = tween(1050, t => { this.rise = t; this.paint(); }, t => t);
    return true;
  }

  drawLift() {
    const floors = this.data.drawing?.floors || [];
    this.lift.hidden = floors.length < 2;
    this.lift.replaceChildren(...[...floors].reverse().map(f => h('button', {
      'aria-pressed': String(f.level === this.level), 'aria-label': f.name, title: `${f.name}. Page Up and Page Down change floor`, onclick: () => this.setLevel(f.level),
    }, f.short)));
  }

  floorName(level) { return level == null ? 'Outside' : this.data.drawing?.floors.find(f => f.level === level)?.name; }

  setLevel(level) {
    if (level == null || level === this.level || !this.data.drawing?.floors.some(f => f.level === level)) return;
    this.change(() => { this.level = level; this.look = this.nearest(); });
    this.drawLift(); this.onlook?.(); this.sort(); this.untangle();
    const on = this.lift.querySelector('[aria-pressed="true"]');
    if (on) move(on, { transform: ['scale(.8)', 'none'] }, { duration: 380, easing: SPRING });
  }

  // One floor up (1) or down (-1).
  climb(by) {
    const all = (this.data?.drawing?.floors || []).map(f => f.level).sort((a, b) => a - b), next = all[all.indexOf(this.level) + by];
    if (next != null) this.setLevel(next);
  }

  // Without a sky there is no view from above, only the rooms. And only roofs show from above:
  // the other floors open the buildings.
  nearest() {
    const g = this.data?.drawing, has = g?.looks || {}, shut = this.wanted === 'aerial' && has.inside && this.level !== (g.front ?? 0);
    return [!shut && this.wanted, 'inside', 'aerial', 'plan'].find(l => has[l]) || this.wanted;
  }

  setLook(look) {
    this.wanted = look;
    if (look === 'aerial' && this.nearest() !== look && this.data?.drawing?.looks.aerial) { this.setLevel(this.data.drawing.front ?? 0); return; }
    const next = this.nearest(); if (next !== this.look) this.change(() => { this.look = next; });
  }

  // One drawing gives way to the other.
  change(what) {
    this.old = { look: this.look, level: this.level };
    what(); this.stopSwap?.(); this.swap = 0;
    this.stopSwap = tween(260, t => { this.swap = t; if (t === 1) this.old = null; this.paint(); });
  }

  // What lies in the open is there on every floor, but not under the ground.
  here(level) { return !this.data?.drawing || (level == null ? this.level >= 0 : level === this.level); }
  // The floor something is best seen on.
  reach(level) { if (!this.here(level)) this.setLevel(level ?? this.data.drawing.front ?? 0); }

  // Pins on another floor step back and say where they are.
  sort() {
    for (const m of this.marks) {
      const off = !this.here(m.level), where = m.node.querySelector('.where');
      m.node.classList.toggle('off', off);
      if (where) where.textContent = off ? this.floorName(m.level) : '';
    }
    for (const m of this.marks) { const label = m.node.querySelector('.tag'); m.size = label ? [label.offsetWidth, label.offsetHeight] : null; }
  }

  // Points: {x, y, level, kind, ...}, painted on the canvas in the order given.
  setPoints(points) {
    this.points = points;
    if (!points.includes(this.held)) this.held = null;
    if (!points.includes(this.pointed)) this.pointed = null;
    this.show_();
  }

  // Pins: {at, node, rank, level, centre}. Areas: {points, color}.
  setPins(marks, areas, animate = true) {
    this.marks = marks; this.areas = areas;
    this.pins.replaceChildren(...marks.map(m => m.node));
    this.sort();
    this.place_();
    this.untangle();
    if (animate) marks.forEach((m, i) => move(m.node.firstChild, { opacity: [0, 1], transform: ['scale(.2)', 'none'] }, { duration: 420, delay: 380 + Math.min(i, 24) * 22, easing: SPRING }));
    this.paint();
  }

  fit(animate = true) {
    if (!this.data?.box || !this.w) { this.paint(); return; }
    const [x, y, w, height] = this.data.box, i = this.inset();
    const k = Math.min((this.w - i.l - i.r) / w, (this.h - i.t - i.b) / height);
    this.least = k * .8;
    this.glide({ k, x: i.l + (this.w - i.l - i.r) / 2 - (x + w / 2) * k * this.flip, y: i.t + (this.h - i.t - i.b) / 2 - (y + height / 2) * k * this.flip }, animate ? 420 : 0);
  }

  // Where the player is, {at, level, facing}: seen on its floor, and from the last place to this one.
  stand(to) {
    const from = this.you;
    if (to && from?.taken === to.taken) return;
    this.stopStand?.(); this.self.hidden = !to; this.you = to && { ...to, open: 0 };
    if (!to) { this.paint(); return; }
    this.reach(to.level);
    const turn = from?.facing == null || to.facing == null ? 0 : Math.atan2(Math.sin(to.facing - from.facing), Math.cos(to.facing - from.facing)), you = this.you;
    this.stopStand = tween(from ? 900 : 700, t => {
      if (from) you.at = to.at.map((v, i) => from.at[i] + (v - from.at[i]) * t);
      if (turn) you.facing = to.facing - turn * (1 - t);
      you.open = from ? 1 : t; you.ring = t;
      this.paint(); if (t === 1) this.untangle();
    });
    // Only when it is out of sight does the map move.
    const [x, y] = this.spot(to.at), i = this.inset();
    if (x < i.l || x > this.w - i.r || y < i.t || y > this.h - i.b) this.center(to.at, this.view.k);
  }

  // Which way you look, in two flat steps, and a ring that closes in on you with each new place.
  drawYou(c, reveal) {
    const you = this.you;
    if (!you) return;
    const [x, y] = this.spot(you.at), far = clamp(this.view.k * 30, 54, 180) * you.open * reveal, turn = you.facing + (this.flip < 0 ? Math.PI : 0);
    c.setTransform(this.d, 0, 0, this.d, 0, 0); c.lineJoin = 'round'; c.fillStyle = this.ink.you;
    if (you.facing != null && far > 1) {
      const slice = r => { c.beginPath(); c.moveTo(x, y); c.arc(x, y, r, turn - VIEW / 2, turn + VIEW / 2); c.closePath(); };
      const show = this.here(you.level) ? reveal : .4 * reveal;
      slice(far); c.globalAlpha = .22 * show; c.fill();
      slice(far * .58); c.globalAlpha = .26 * show; c.fill();
      slice(far); c.globalAlpha = .9 * show; c.strokeStyle = this.ink.dark; c.lineWidth = 3; c.stroke(); c.strokeStyle = this.ink.you; c.lineWidth = 1.5; c.stroke();
    }
    if (you.ring < 1) { c.beginPath(); c.arc(x, y, 12 + 70 * (1 - you.ring), 0, 7); c.globalAlpha = you.ring * reveal; c.strokeStyle = this.ink.you; c.lineWidth = 2.5; c.stroke(); }
    c.globalAlpha = 1;
  }

  glide(to, duration) {
    this.stopMove?.();
    if (!duration) { this.view = to; this.paint(); this.untangle(); return; }
    const from = { ...this.view };
    this.stopMove = tween(duration, t => {
      this.view = { k: from.k * (to.k / from.k) ** t, x: from.x + (to.x - from.x) * t, y: from.y + (to.y - from.y) * t };
      this.paint(); if (t === 1) this.untangle();
    });
  }

  zoom(by, at = [this.w / 2, this.h / 2], duration = 260) {
    const now = this.view;
    const least = this.least || .1, most = this.data?.drawing ? Math.max(this.data.drawing.scale * 2.2, least * 4) : least * 22;
    const k = clamp(now.k * by, least, most), f = k / now.k;
    const to = { k, x: at[0] - (at[0] - now.x) * f, y: at[1] - (at[1] - now.y) * f };
    if (duration) this.glide(to, duration); else { this.stopMove?.(); this.view = to; this.paint(); clearTimeout(this.calmDown); this.calmDown = setTimeout(() => this.untangle(), 120); }
  }

  turn() {
    this.turned[this.place] = !this.turned[this.place];
    this.flip = -this.flip;
    this.north.style.setProperty('--turn', this.flip < 0 ? '180deg' : '0deg');
    this.fit(false);
    this.stopRise?.();
    this.stopRise = tween(700, t => { this.rise = t; this.paint(); }, t => t);
  }

  center(at, k = Math.max(this.view.k, (this.least || .1) * 3.2)) {
    const i = this.inset();
    this.glide({ k, x: i.l + (this.w - i.l - i.r) / 2 - at[0] * k * this.flip, y: i.t + (this.h - i.t - i.b) / 2 - at[1] * k * this.flip }, 620);
  }

  // Steps close enough to see these places together, on the floor of the first.
  around(spots) {
    if (!spots.length) return;
    if (!spots.some(p => this.here(p.level))) this.reach(spots[0].level);
    const xs = spots.map(p => p.x), ys = spots.map(p => p.y), [l, r, t, b] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)], i = this.inset();
    const k = Math.min((this.w - i.l - i.r) / (r - l + 1) * .8, (this.h - i.t - i.b) / (b - t + 1) * .8, (this.least || .1) * 3.2);
    this.center([(l + r) / 2, (t + b) / 2], Math.max(k, this.least || .1));
  }

  listen() {
    let last = null, start = null, speed = [0, 0];
    const el = this.root;
    el.addEventListener('wheel', e => {
      if (e.target.closest('.no-pan')) return;
      e.preventDefault();
      const box = el.getBoundingClientRect();
      if (e.shiftKey) { if (performance.now() - (this.climbed || 0) > 160) { this.climbed = performance.now(); this.climb(-Math.sign(e.deltaY || e.deltaX)); } return; }
      this.zoom(Math.exp(-clamp(e.deltaY, -240, 240) * .0016), [e.clientX - box.left, e.clientY - box.top], 0);
    }, { passive: false });
    el.addEventListener('pointerdown', e => {
      if (e.button || e.target.closest('button, .no-pan')) return;
      el.setPointerCapture(e.pointerId); el.classList.add('dragging');
      last = [e.clientX, e.clientY, performance.now()]; start = [e.clientX, e.clientY]; speed = [0, 0]; this.stopMove?.();
    });
    el.addEventListener('pointermove', e => {
      if (!last) { this.hover(e); return; }
      const now = performance.now(), dx = e.clientX - last[0], dy = e.clientY - last[1], dt = Math.max(1, now - last[2]);
      speed = [speed[0] * .6 + dx / dt * .4, speed[1] * .6 + dy / dt * .4];
      last = [e.clientX, e.clientY, now];
      this.view.x += dx; this.view.y += dy; this.paint();
    });
    const drop = e => {
      if (!last) return;
      if (e.type === 'pointerup' && Math.hypot(e.clientX - start[0], e.clientY - start[1]) < 4) { const p = this.find(e); this.hold(p === this.held ? null : p); if (p) this.reach(p.level); }
      const still = performance.now() - last[2] > 60; last = null; el.classList.remove('dragging');
      if (!still && Math.hypot(...speed) > .15) this.glide({ ...this.view, x: this.view.x + speed[0] * 160, y: this.view.y + speed[1] * 160 }, 480); else this.untangle();
    };
    el.addEventListener('pointerleave', () => { cancelAnimationFrame(this.waiting); this.waiting = null; this.point(null); });
    el.addEventListener('pointerup', drop); el.addEventListener('pointercancel', drop);
    el.addEventListener('dblclick', e => { if (e.target.closest('button, .no-pan')) return; const box = el.getBoundingClientRect(); this.zoom(2, [e.clientX - box.left, e.clientY - box.top], 320); });
  }

  // Marks under the pointer --------------------------------------------------
  find(e) {
    if (e.target.closest?.('button, .no-pan')) return null;
    const box = this.root.getBoundingClientRect(), x = e.clientX - box.left, y = e.clientY - box.top;
    let best = null, reach = 13;
    for (const p of this.points) {
      const [a, b] = this.spot([p.x, p.y]), far = Math.hypot(a - x, b - y) + (this.here(p.level) ? 0 : 5);
      if (far < reach) { reach = far; best = p; }
    }
    return best;
  }

  hover(e) {
    if (this.waiting) return;
    this.waiting = requestAnimationFrame(() => { this.waiting = null; if (!this.gone) this.point(this.find(e)); });
  }

  point(p) {
    this.root.classList.toggle('pointing', !!p);
    if (p === this.pointed) return;
    this.pointed = p;
    this.show_();
  }

  hold(p) { this.held = p; this.show_(); }

  show_() {
    const p = this.pointed || this.held, held = !!p && p === this.held;
    if (p !== this.signed || held !== this.signedHeld) {
      const other = p !== this.signed;
      this.signed = p; this.signedHeld = held; this.sign.hidden = !p;
      if (p) { this.sign.replaceChildren(...[this.describe(p, held)].flat().filter(Boolean)); this.signSize = [this.sign.offsetWidth, this.sign.offsetHeight]; if (other) move(this.sign, { opacity: [0, 1] }, { duration: 140 }); }
    }
    this.paint();
  }

  placeSign() {
    const p = this.signed;
    if (!p) return;
    const [x, y] = this.spot([p.x, p.y]), [w, t] = this.signSize, i = this.inset();
    const left = x + 16 + w > this.w - i.r + 30 ? x - 16 - w : x + 16, top = clamp(y - 22, 8, Math.max(8, this.h - t - 8));
    this.sign.style.transform = `translate(${left.toFixed(1)}px, ${top.toFixed(1)}px)`;
  }

  spot([x, y]) { return [x * this.view.k * this.flip + this.view.x, y * this.view.k * this.flip + this.view.y]; }

  place_() {
    if (this.you) { const [x, y] = this.spot(this.you.at); this.self.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`; this.self.classList.toggle('off', !this.here(this.you.level)); }
    for (const m of this.marks) { const [x, y] = this.spot(m.at); m.x = x; m.y = y; m.node.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`; }
  }

  // Hide the labels that would land on a more important one.
  untangle() {
    this.place_(); this.seat(); this.paint();
    const { r, near = 0, lean = 0 } = this.inset(), edge = this.w - r + 14, start = y => near - lean * y / this.h + 4; // a cut panel leaves more room the lower you go
    const taken = this.marks.filter(m => !m.centre).map(m => { const r = m.away > 13 ? 16 : 8; return [m.x - r, m.y - r, m.x + r, m.y + r, m]; });
    if (this.you) { const [x, y] = this.spot(this.you.at); taken.push([x - 11, y - 11, x + 11, y + 11]); }
    for (const m of [...this.marks].sort((a, b) => a.rank - b.rank)) {
      if (!m.size) continue;
      if (m.centre) {
        const box = [m.x - m.size[0] / 2, m.y - m.size[1] / 2, m.x + m.size[0] / 2, m.y + m.size[1] / 2];
        const clear = !taken.some(o => o[4] !== m && box[0] < o[2] && box[2] > o[0] && box[1] < o[3] && box[3] > o[1]);
        m.node.classList.toggle('mute', !clear);
        if (clear) taken.push([...box, m]);
        continue;
      }
      const away = m.away || 13, left = [m.x + away, m.y - m.size[1] / 2, m.x + away + m.size[0], m.y + m.size[1] / 2];
      const right = [m.x - away - m.size[0], left[1], m.x - away, left[3]];
      const free = b => b[0] > start(b[1]) && b[2] < edge && !taken.some(o => o[4] !== m && b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]);
      const side = free(left) ? left : free(right) ? right : null;
      m.node.dataset.side = side === right ? 'left' : 'right';
      m.node.classList.toggle('mute', !side);
      if (side) taken.push(side);
    }
  }

  paint() {
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => { this.frame = null; this.draw(); });
  }

  draw() {
    const { data, view: v, d, flip } = this, c = this.canvas.getContext('2d');
    c.setTransform(1, 0, 0, 1, 0, 0);
    c.clearRect(0, 0, this.canvas.width, this.canvas.height);
    this.dress(); this.place_(); this.placeSign();
    this.pins.style.opacity = this.self.style.opacity = data && this.rise > .25 ? 1 : 0;
    if (!data?.box) return;
    const k = v.k * flip, px = 1 / v.k, t = this.rise;
    const base = (grow = 1) => {
      const [x, y, w, height] = data.box, cx = x + w / 2, cy = y + height / 2;
      c.setTransform(k * d * grow, 0, 0, k * d * grow, (v.x + cx * k * (1 - grow)) * d, (v.y + cy * k * (1 - grow)) * d);
    };
    c.lineJoin = 'round';
    if (this.tiles) this.drawing(c, t);
    else if (data.area) { base(); c.globalAlpha = Math.min(1, t * 2.4); c.fillStyle = this.ink.lift; c.fill(data.area); c.lineWidth = 1.4 * px; c.strokeStyle = this.ink.faded; c.globalAlpha *= .7; c.stroke(data.area); }
    const n = data.contours?.length || 1;
    if (!this.tiles) data.contours?.forEach((line, i) => {
      const local = clamp((t * 1.75 - i / n) / .75, 0, 1), ease = 1 - (1 - local) ** 3;
      if (!ease) return;
      base(1 + (1 - ease) * .05);
      c.strokeStyle = this.ink.faded; c.lineWidth = (line.major ? 1.25 : .7) * px; c.globalAlpha = ease * (line.major ? .62 : .36);
      c.stroke(line.path);
    });
    base();
    c.globalAlpha = .15 * t; c.fillStyle = this.ink.alarm;
    for (const zone of data.hazards) { this.shape(c, zone); c.fill(); }
    c.globalAlpha = .55 * t; c.strokeStyle = this.ink.alarm; c.lineWidth = px; c.setLineDash([5 * px, 5 * px]);
    for (const zone of data.hazards) { this.shape(c, zone); c.stroke(); }
    c.setLineDash([]);
    for (const area of this.areas) {
      if (area.hatch) { this.hatch(c, area, px, t); continue; }
      this.shape(c, area.points);
      c.fillStyle = c.strokeStyle = area.color;
      c.globalAlpha = (area.dim ? .05 : .22) * t; c.fill();
      c.globalAlpha = (area.dim ? .2 : .9) * t; c.lineWidth = 1.5 * px; c.stroke();
    }
    if (this.tiles) this.drawRooms(c, clamp((t - .35) / .65, 0, 1) * this.swap);
    this.drawYou(c, clamp((t - .35) / .65, 0, 1));
    this.drawTrails(c, clamp((t - .35) / .65, 0, 1));
    this.drawPoints(c, clamp((t - .35) / .65, 0, 1));
    c.globalAlpha = 1;
    this.measureBar();
  }

  // The map opens from its middle, like a sheet being unrolled.
  drawing(c, t) {
    const v = { ...this.view, k: this.view.k * this.flip }, size = [this.w, this.h], [x, y, w, height] = this.data.drawing.box;
    c.save();
    if (t < 1) {
      const ease = 1 - (1 - t) ** 3, [cx, cy] = this.spot([x + w / 2, y + height / 2]);
      c.setTransform(this.d, 0, 0, this.d, 0, 0); c.beginPath(); c.arc(cx, cy, Math.max(1, ease * Math.hypot(this.w, this.h)), 0, 7); c.clip();
    }
    const [ax, ay] = this.spot([x, y]), [bx, by] = this.spot([x + w, y + height]);
    c.setTransform(this.d, 0, 0, this.d, 0, 0); c.beginPath(); c.rect(Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay)); c.clip();
    if (this.old) this.tiles.draw(c, this.old.look, this.old.level, v, size, this.d, 1);
    this.tiles.draw(c, this.look, this.level, v, size, this.d, Math.min(1, t * 1.6) * this.swap);
    // The paper fades into the wall instead of ending in a cut.
    const [[l, tp], [r, b]] = [this.spot([x, y]), this.spot([x + w, y + height])].map(p => p.map(n => n * this.d)), [x0, x1, y0, y1] = [Math.min(l, r), Math.max(l, r), Math.min(tp, b), Math.max(tp, b)];
    const deep = Math.min(x1 - x0, y1 - y0) * .09;
    c.setTransform(1, 0, 0, 1, 0, 0); c.globalAlpha = 1; c.globalCompositeOperation = 'destination-out';
    for (const [ax, ay, bx, by] of [[x0, 0, x0 + deep, 0], [x1, 0, x1 - deep, 0], [0, y0, 0, y0 + deep], [0, y1, 0, y1 - deep]]) {
      const fade = c.createLinearGradient(ax, ay, bx, by);
      fade.addColorStop(0, '#000'); fade.addColorStop(.5, 'rgb(0 0 0 / .45)'); fade.addColorStop(1, 'transparent');
      c.fillStyle = fade;
      if (ay === by) c.fillRect(Math.min(ax, bx) - 1, y0 - 1, deep + 2, y1 - y0 + 2); else c.fillRect(x0 - 1, Math.min(ay, by) - 1, x1 - x0 + 2, deep + 2);
    }
    if (this.lights === 'off') { c.globalCompositeOperation = 'source-atop'; c.globalAlpha = 1; c.fillStyle = `rgb(0 0 0 / ${{ aerial: .3, inside: .24 }[this.look] || .12})`; c.fillRect(0, 0, this.canvas.width, this.canvas.height); } // it still has to be read at a glance
    c.restore();
  }

  drawPoints(c, reveal) {
    if (!reveal) return;
    const { k } = this.view, d = this.d, near = clamp((k - .9) / 1.5, 0, 1), [x, y, w, height] = this.data.box, reach = reveal * Math.hypot(w, height) / 2, cx = x + w / 2, cy = y + height / 2;
    c.setTransform(d, 0, 0, d, 0, 0);
    for (const p of this.points) {
      if (reveal < 1 && Math.hypot(p.x - cx, p.y - cy) > reach) continue;
      const [a, b] = this.spot([p.x, p.y]);
      if (a < -20 || b < -20 || a > this.w + 20 || b > this.h + 20) continue;
      const lit = p === this.signed, here = this.here(p.level);
      c.globalAlpha = lit || here ? 1 : .3 + .45 * (1 - near); // floors only matter up close
      if (near < .3 && !p.big && !lit) {
        // From afar a mark is a dot: its shape would only be noise.
        const r = p.small ? 1.5 : 2.2;
        c.fillStyle = this.ink.dark; c.fillRect(a - r - 1, b - r - 1, 2 * r + 2, 2 * r + 2);
        c.fillStyle = this.dot(p.kind); c.fillRect(a - r, b - r, 2 * r, 2 * r);
        continue;
      }
      const { canvas, side } = sprite(p.kind, d * 1.5, this.lights), s = side * (lit ? 1.25 : p.big ? .8 + .2 * near : .55 + .45 * near);
      c.drawImage(canvas, a - s / 2, b - s / 2, s, s);
    }
  }

  // An area that belongs to somebody: slanted lines, always as far apart on the screen.
  hatch(c, { points, level, dim }, px, t) {
    const show = (this.here(level) ? 1 : .35) * (dim ? .3 : 1) * t, xs = points.map(p => p[0]), ys = points.map(p => p[1]);
    const [l, r, top, b] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)], step = 7 * px, high = b - top;
    c.save();
    this.shape(c, points); c.strokeStyle = c.fillStyle = this.ink.un;
    c.globalAlpha = .16 * show; c.fill(); c.globalAlpha = .95 * show; c.lineWidth = 1.8 * px; c.stroke();
    c.clip(); c.beginPath();
    for (let x = Math.floor((l - high) / step) * step; x < r; x += step) { c.moveTo(x, b); c.lineTo(x + high, top); }
    c.globalAlpha = .6 * show; c.lineWidth = 1.4 * px; c.stroke();
    c.restore();
  }

  // The rounds of the bosses, and what ties a keypad to its code. Straight from one place to the next.
  drawTrails(c, reveal) {
    const seen = this.signed;
    if (!reveal || !this.trails.length && !seen?.tied) return;
    c.setTransform(this.d, 0, 0, this.d, 0, 0); c.lineCap = 'round'; c.lineJoin = 'round';
    const line = (a, b, wide, dash, ink, show) => {
      c.beginPath(); c.moveTo(...a); c.lineTo(...b);
      c.setLineDash([]); c.globalAlpha = .8 * show; c.strokeStyle = this.ink.dark; c.lineWidth = wide + 3; c.stroke();
      c.setLineDash(dash); c.globalAlpha = show; c.strokeStyle = ink; c.lineWidth = wide; c.stroke();
    };
    for (const r of this.trails) {
      const lit = seen?.round === r, legs = r.stops.length - 1;
      for (let i = 0; i < legs; i++) {
        const [a, b] = [r.stops[i], r.stops[i + 1]], far = clamp(reveal * legs - i, 0, 1);
        if (!far) break;
        const from = this.spot(a), to = this.spot(b), here = this.here(a[2]) || this.here(b[2]);
        line(from, [from[0] + (to[0] - from[0]) * far, from[1] + (to[1] - from[1]) * far], lit ? 3.4 : 2.4, lit ? [] : [5, 6], this.ink.foe, lit ? 1 : here ? .95 : .4);
      }
    }
    for (const p of seen?.tied || []) line(this.spot([seen.x, seen.y]), this.spot([p.x, p.y]), 2, [6, 6], this.ink.want, 1);
    c.setLineDash([]); c.lineCap = 'butt'; c.globalAlpha = 1;
  }

  // A number with a mark on it moves to the other spot of its room, if that one is free.
  seat() {
    this.spare = new Set();
    if (!this.numbered || !this.data?.rooms?.length || this.view.k < 3.4) return;
    const size = clamp(this.view.k * 1.7, 9, 30), marks = this.points.filter(p => this.here(p.level)).map(p => this.spot([p.x, p.y])).filter(([a, b]) => a > 0 && b > 0 && a < this.w && b < this.h);
    const covered = at => { const [a, b] = this.spot(at); return marks.some(([x, y]) => Math.abs(x - a) < size * .8 + 7 && Math.abs(y - b) < size * .35 + 7); };
    const rooms = this.data.rooms.filter(r => r[2] == null || r[2] === this.level), at = r => (this.spare.has(r) ? [r[4], r[5]] : r);
    const apart = (r, [x, y]) => rooms.every(o => o === r || Math.abs(at(o)[0] - x) * this.view.k > size * 1.9 || Math.abs(at(o)[1] - y) * this.view.k > size);
    for (const r of rooms) if (r.length > 4 && covered(r) && !covered([r[4], r[5]]) && apart(r, [r[4], r[5]])) this.spare.add(r);
  }

  dot(kind) {
    if (!this.inks.has(kind)) this.inks.set(kind, getComputedStyle(document.documentElement).getPropertyValue(tint(kind)));
    return this.inks.get(kind);
  }

  // The number of each room, as if stencilled on its floor: it grows with the map and stays upright.
  drawRooms(c, t) {
    const { k } = this.view, seen = clamp((k - 3.4) / 1.4, 0, 1) * t, rooms = this.numbered && this.data.rooms;
    if (!rooms?.length || !seen) return;
    c.setTransform(this.d, 0, 0, this.d, 0, 0);
    const size = clamp(k * 1.7, 9, 30), photo = this.look !== 'plan';
    c.font = `700 ${size}px Bahnschrift, "DIN Alternate", "Segoe UI", sans-serif`; c.textAlign = 'center'; c.textBaseline = 'middle';
    for (const room of rooms) {
      const level = room[2], text = room[3];
      if (level != null && level !== this.level) continue;
      const [a, b] = this.spot(this.spare?.has(room) ? [room[4], room[5]] : room);
      if (a < -40 || b < -40 || a > this.w + 40 || b > this.h + 40) continue;
      if (photo) { c.globalAlpha = .7 * seen; c.strokeStyle = this.ink.dark; c.lineWidth = size * .2; c.strokeText(text, a, b); }
      c.globalAlpha = (photo ? .95 : .7) * seen; c.fillStyle = photo ? this.ink.chalk : this.ink.dark; c.fillText(text, a, b);
    }
  }

  shape(c, points) { c.beginPath(); points.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y)); c.closePath(); }

  measureBar() {
    const metres = [5, 10, 20, 50, 100, 200, 500].find(m => m * this.view.k > 56) || 1000;
    this.scale.firstChild.style.width = `${metres * this.view.k}px`;
    this.scale.lastChild.textContent = `${metres} m`;
  }
}
