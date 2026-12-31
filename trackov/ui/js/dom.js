// Small helpers to build the page. Text always goes in as text, never as markup.
const SVG = 'http://www.w3.org/2000/svg';

function fill(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child == null || child === false || child === true) continue;
    node.append(child instanceof Node ? child : String(child));
  }
  return node;
}

function make(node, props, children) {
  for (const [name, value] of Object.entries(props || {})) {
    if (typeof value === 'boolean' && /^(data|aria)-/.test(name)) { node.setAttribute(name, String(value)); continue; }
    if (value == null || value === false) continue;
    if (name.startsWith('on')) node.addEventListener(name.slice(2), value);
    else if (name === 'style') for (const [k, v] of Object.entries(value)) node.style.setProperty(k, v);
    else if (name === 'value') node.value = value;
    else node.setAttribute(name, value === true ? '' : value);
  }
  return fill(node, children);
}

const plain = p => p && p.constructor === Object;
export function h(tag, props, ...children) {
  if (!plain(props)) { children.unshift(props); props = null; }
  const [name, ...classes] = tag.split('.');
  const node = document.createElement(name || 'div');
  if (classes.length) node.className = classes.join(' ');
  if (name === 'button') node.type = 'button';
  return make(node, props, children);
}
export function s(tag, props, ...children) {
  if (!plain(props)) { children.unshift(props); props = null; }
  return make(document.createElementNS(SVG, tag), props, children);
}

// Replace what a node holds, keeping its scroll position and the focused control.
export function redraw(node, ...children) {
  const top = node.scrollTop, left = node.scrollLeft;
  const active = node.contains(document.activeElement) ? document.activeElement.dataset.k : null;
  node.replaceChildren();
  fill(node, children);
  node.scrollTop = top; node.scrollLeft = left;
  if (active) node.querySelector(`[data-k="${CSS.escape(active)}"]`)?.focus({ preventScroll: true });
  return node;
}

// A button that is replaced between press and release loses its click, so what draws a page again waits here for the finger.
let pressed = null;
addEventListener('pointerdown', () => {
  pressed ??= new Promise(free => {
    const end = () => setTimeout(() => { pressed = null; free(); }); // the click comes right after the release
    addEventListener('pointerup', end, { once: true, capture: true }); addEventListener('pointercancel', end, { once: true, capture: true });
    setTimeout(end, 1500); // dragging a map is no reason to wait for longer
  });
}, true);
export const released = () => pressed || Promise.resolve();

const paths = {
  plus: 'M6 1v10M1 6h10', minus: 'M1 6h10', check: 'M1.5 6.5 4.7 10 10.5 2.5', cross: 'M2 2l8 8M10 2l-8 8',
  search: 'M7.6 7.6 11 11M8.5 4.8a3.7 3.7 0 1 1-7.4 0 3.7 3.7 0 0 1 7.4 0Z', back: 'M7.5 1.5 3 6l4.5 4.5',
  down: 'M6 1.500v9M2.500 7 6 10.500 9.500 7', out: 'M4 2H2v8h8V8M6.5 1.5H10.5V5.5M10 2 5.5 6.5',
};
export const glyph = name => s('svg', { viewBox: '0 0 12 12', width: 12, height: 12, 'aria-hidden': 'true' },
  s('path', { d: paths[name], fill: 'none', stroke: 'currentColor', 'stroke-width': 1.7 }));

export const number = n => Math.round(n).toLocaleString('en-US');
export const roubles = n => `${n < 0 ? '−' : ''}₽${number(Math.abs(n))}`;
export function short(n) {
  const a = Math.abs(n), sign = n < 0 ? '−' : '';
  if (a >= 1e6) return `${sign}₽${(a / 1e6).toFixed(a >= 1e7 ? 0 : 1)}M`;
  if (a >= 1e4) return `${sign}₽${Math.round(a / 1e3)}k`;
  return `${sign}₽${number(a)}`;
}
export function duration(seconds) {
  const m = Math.round(seconds / 60);
  if (m < 60) return `${m} min`;
  const hours = Math.floor(m / 60);
  return hours >= 48 ? `${Math.round(hours / 24)} days` : m % 60 ? `${hours} h ${m % 60} min` : `${hours} h`;
}
export const plural = (n, one, many = `${one}s`) => `${number(n)} ${n === 1 ? one : many}`;
export const list = words => words.length < 2 ? words.join('') : `${words.slice(0, -1).join(', ')} and ${words.at(-1)}`;
