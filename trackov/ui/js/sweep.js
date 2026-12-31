// Going from one page to another: a red wedge drives across and drags a cream edge behind it.
import { h } from './dom.js';
import { calm } from './motion.js';

const stage = document.querySelector('#stage'), IN = 'cubic-bezier(.6, 0, .3, 1)', OUT = 'cubic-bezier(.6, 0, .15, 1)';
const drive = (node, way, from, to, duration, delay, easing) => node.animate({ transform: [`translateX(${from * way}%)`, `translateX(${to * way}%)`] }, { duration, delay, easing, fill: 'both' }).finished.catch(() => {});
const wedge = ink => h('div.wedge', h('i.red', { style: { background: ink } }), h('i.cream'));

export async function cover(way, ink = 'var(--band)') {
  const box = wedge(ink), [red, cream] = box.children;
  stage.append(box);
  drive(cream, way, 112, 0, 330, 50, IN);
  await drive(red, way, 112, 0, 330, 0, IN);
  return box;
}
export async function uncover(way, box, ink) {
  box ||= wedge(ink);
  stage.append(box); const [red, cream] = box.children;
  drive(red, way, 0, -112, 430, 40, OUT);
  await drive(cream, way, 0, -112, 430, 64, OUT);
  box.remove();
}
export async function sweep(old, way, swap) {
  stage.querySelectorAll('.wedge').forEach(n => n.remove());
  if (calm.matches || !old) { old?.remove(); swap(); return; }
  const box = await cover(way);
  old.remove(); swap();
  await uncover(way, box);
}
