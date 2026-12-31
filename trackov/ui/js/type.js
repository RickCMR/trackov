// Block lettering set like movable type: every letter slides into its own box, one from above and the next from below.
import { h } from './dom.js';
import { letters } from './letters.js';
import { move, LEAVE } from './motion.js';

export function word(text, kind = '') { const n = h(`span.cast${kind && `.${kind}`}`); n.innerHTML = letters(text).markup; n.dataset.text = text; return n; }
export function compose(node, { delay = 0, step = 26, duration = 460, from = 114 } = {}) {
  node.querySelectorAll('.letters path').forEach((p, i) => move(p, { transform: [`translateY(${i % 2 ? -from : from}px)`, 'translateY(0)'] }, { duration, delay: delay + i * step, easing: 'cubic-bezier(.16, .9, .2, 1)' }));
  return node;
}
export function scatter(node, { step = 14, duration = 190, to = 114 } = {}) {
  const all = [...node.querySelectorAll('.letters path')].map((p, i) => move(p, { transform: ['translateY(0)', `translateY(${i % 2 ? to : -to}px)`] }, { duration, delay: i * step, easing: LEAVE, fill: 'forwards' }).finished.catch(() => {}));
  return Promise.all(all);
}
// Swap one word for another in the same box.
export function reset(box, text, options) {
  if (box.dataset.next === text) return;
  box.dataset.next = text;
  if (box.busy) return; // the letters are already on their way out: the last word asked for goes in
  const old = box.firstChild;
  if (!old) { const first = word(text); box.append(first); if (options) compose(first, options); return; }
  box.busy = true;
  scatter(old).then(() => { box.busy = false; const next = word(box.dataset.next); if (old.parentNode === box) { old.replaceWith(next); compose(next, options); } });
}

// Page titles are written in ordinary text by the pages; here they are set in type.
const stage = document.querySelector('#stage'), seen = new Map();
function dress() {
  for (const h1 of stage.querySelectorAll(':is(.bar, .journal .side, .welcome, .loading) h1:not([data-set])')) {
    const nodes = [...h1.childNodes].filter(n => n.nodeType === 3), text = nodes.map(n => n.data).join('').trim();
    if (!text) continue;
    h1.dataset.set = ''; h1.setAttribute('aria-label', text);
    const w = word(text); nodes.forEach((n, i) => i ? n.remove() : n.replaceWith(w));
    const page = h1.closest('.page') || h1.parentNode; if (seen.get(page) !== text) { seen.set(page, text); compose(w, { delay: 60 }); }
    if (seen.size > 4) seen.delete(seen.keys().next().value);
  }
}
new MutationObserver(dress).observe(stage, { childList: true, subtree: true });
