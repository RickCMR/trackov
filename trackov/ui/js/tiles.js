// The drawn map, in square pictures: only the ones in view, at the detail the zoom asks for.
const MOST = 280;   // pictures kept in memory
const FADE = 170;

export class Tiles {
  constructor(drawing, repaint) {
    this.g = drawing; this.repaint = repaint; this.kept = new Map();
    this.has = {};
    for (const look of Object.values(drawing.looks)) for (const s of Object.values(look)) this.has[s.sheet] = Object.fromEntries(Object.entries({ ...s.tiles, ...(s.close && { [-1]: s.close }) }).map(([z, all]) => [z, new Set(all)]));
  }

  destroy() { this.gone = true; for (const t of this.kept.values()) t.bitmap?.close(); this.kept.clear(); }

  // The picture if it is here; otherwise it is asked for (unless we only peek).
  get(sheet, z, c, r, peek) {
    const key = `${sheet}/${z}/${c}_${r}`;
    let t = this.kept.get(key);
    if (t) { this.kept.delete(key); this.kept.set(key, t); return t; }
    if (peek) return null;
    t = { bitmap: null, at: 0 };
    this.kept.set(key, t);
    fetch(`/map/${this.g.place}/${key}.webp?v=${this.g.at}`).then(a => a.ok ? a.blob() : Promise.reject(new Error(a.status))).then(createImageBitmap).then(reprint).then(bitmap => {
      if (this.gone || !this.kept.has(key)) { bitmap.close(); return; }
      t.bitmap = bitmap; t.at = performance.now(); this.repaint();
    }).catch(() => { setTimeout(() => this.kept.delete(key), 4000); });
    while (this.kept.size > MOST) { const [old, gone] = this.kept.entries().next().value; this.kept.delete(old); gone.bitmap?.close(); }
    return t;
  }

  // view: {x, y, k} in CSS pixels, k with the sign of the turn; d: device pixels per CSS pixel.
  draw(c, look, level, view, size, d, alpha) {
    const g = this.g, sheets = g.looks[look], own = sheets[level] || sheets[0], k = Math.abs(view.k);
    const z = Math.max(own.close ? -1 : 0, Math.min(g.depth, Math.floor(Math.log2(g.scale / (k * d)) + .3)));
    // What a sheet leaves out is on the one below: open buildings stand in the photo from above.
    const base = (look === 'inside' && g.looks.aerial?.[0]) || sheets[0];
    if (z < 0) this.layer(c, own, base, 0, view, size, d, alpha);
    this.layer(c, own, base, z, view, size, d, alpha);
  }

  layer(c, own, base, z, view, size, d, alpha) {
    const g = this.g, flip = Math.sign(view.k), has = this.has[own.sheet][z];
    const unit = g.tile * 2 ** z / g.scale, [left, top] = g.box;
    const columns = Math.ceil(g.across / 2 ** z), rows = Math.ceil(g.down / 2 ** z);
    const xs = [(0 - view.x) / view.k, (size[0] - view.x) / view.k].sort((a, b) => a - b), ys = [(0 - view.y) / view.k, (size[1] - view.y) / view.k].sort((a, b) => a - b);
    const from = [Math.max(0, Math.floor((xs[0] - left) / unit)), Math.max(0, Math.floor((ys[0] - top) / unit))];
    const to = [Math.min(columns - 1, Math.floor((xs[1] - left) / unit)), Math.min(rows - 1, Math.floor((ys[1] - top) / unit))];
    const X = m => Math.round((m * view.k + view.x) * d), Y = m => Math.round((m * view.k + view.y) * d), now = performance.now();
    let moving = false;
    for (let r = from[1]; r <= to[1]; r++) for (let q = from[0]; q <= to[0]; q++) {
      const known = !has || has.has(`${q}_${r}`), sheet = known ? own.sheet : base.sheet;
      if (z < 0 && !known) continue;
      const t = this.get(sheet, z, q, r), seen = t.bitmap ? Math.min(1, (now - t.at) / FADE) : 0;
      const x = X(left + q * unit), y = Y(top + r * unit), w = Math.abs(X(left + (q + 1) * unit) - x), h = Math.abs(Y(top + (r + 1) * unit) - y);
      c.setTransform(flip, 0, 0, flip, x, y);
      moving ||= seen > 0 && seen < 1;
      if (seen < 1 && z >= 0) {
        for (let up = 1; z + up <= g.depth; up++) {
          const old = this.get(sheet, z + up, q >> up, r >> up, true);
          if (!old?.bitmap) continue;
          const part = g.tile / 2 ** up;
          c.globalAlpha = alpha; c.drawImage(old.bitmap, (q % 2 ** up) * part, (r % 2 ** up) * part, part, part, 0, 0, w, h);
          break;
        }
      }
      if (seen) { c.globalAlpha = alpha * seen; c.drawImage(t.bitmap, 0, 0, w, h); }
    }
    if (moving) this.repaint();
  }
}

// The drawings are kept in the inks they were made with; here they are printed again in ours.
// How light a spot was decides which ink it gets.
const RAMP = [[0, 20, 24, 29], [52, 22, 26, 32], [66, 38, 43, 50], [95, 62, 66, 72], [160, 150, 143, 130], [230, 240, 228, 204], [255, 240, 228, 204]];
const TABLE = Array.from({ length: 256 }, (_, v) => {
  const i = Math.max(1, RAMP.findIndex(r => r[0] >= v)), [a, b] = [RAMP[i - 1], RAMP[i]], t = (v - a[0]) / (b[0] - a[0]);
  return [1, 2, 3].map(k => a[k] + (b[k] - a[k]) * t);
});
function reprint(bitmap) {
  const c = new OffscreenCanvas(bitmap.width, bitmap.height), g = c.getContext('2d', { willReadFrequently: true });
  g.drawImage(bitmap, 0, 0); bitmap.close();
  const image = g.getImageData(0, 0, c.width, c.height), d = image.data;
  for (let i = 0; i < d.length; i += 4) { const v = TABLE[Math.round(d[i] * .3 + d[i + 1] * .59 + d[i + 2] * .11)]; d[i] = v[0]; d[i + 1] = v[1]; d[i + 2] = v[2]; }
  g.putImageData(image, 0, 0);
  return createImageBitmap(c);
}
