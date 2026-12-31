// Signs laid over the page. There is only ever one.
import { h } from './dom.js';
import { move, LEAVE } from './motion.js';

const stage = document.querySelector('#stage'), over = document.querySelector('#over');
export let closeOver = null;
export function overlay(build, { from = 'translateY(-22px)', onclose } = {}) {
  closeOver?.(true);
  const before = document.activeElement;
  const veil = h('div.veil', { onclick: () => close() });
  const box = build(() => close());
  over.replaceChildren(veil, box);
  stage.inert = true;
  move(veil, { opacity: [0, 1] }, { duration: 200 });
  move(box, { opacity: [0, 1], transform: [from, 'none'] }, { duration: 400 });
  function close(now) {
    if (closeOver !== close) return;
    closeOver = null; stage.inert = false; onclose?.();
    if (now) { over.replaceChildren(); return; }
    move(veil, { opacity: [1, 0] }, { duration: 160, fill: 'forwards' });
    move(box, { opacity: [1, 0], transform: ['none', from] }, { duration: 170, easing: LEAVE, fill: 'forwards' }).finished.catch(() => {})
      .then(() => { if (!closeOver) over.replaceChildren(); });
    before?.focus?.({ preventScroll: true });
  }
  closeOver = close;
  return box;
}
