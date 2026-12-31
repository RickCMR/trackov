// The works along the horizon, one tone lighter than the night. They slide by when you change pages.
import { s } from './dom.js';

const FLOOR = 240, times = (n, fn) => Array.from({ length: n }, (_, i) => fn(i));
const saw = (x, n, w, h, t) => `M${x} ${FLOOR}V${FLOOR - h}${times(n, i => `L${x + (i + 1) * w} ${FLOOR - h - t}V${FLOOR - h}`).join('')}V${FLOOR}Z`;
const stack = (x, w, h) => `M${x} ${FLOOR}V${FLOOR - h}h${w}V${FLOOR}Z`;
const FAR = [], NEAR = [];
for (let i = 0, x = -20; x < 2860; i++) { const n = 2 + (i * 5) % 4, w = 58 + (i * 23) % 40; FAR.push(saw(x, n, w, 60 + (i * 31) % 44, 30), stack(x + 22, 20, 170 + (i * 47) % 46), stack(x + 58, 16, 140 + (i * 29) % 40)); x += n * w + 40 + (i * 53) % 120; }
for (let i = 0, x = 90; x < 2800; i++) { const n = 3 + (i * 3) % 3, w = 74 + (i * 17) % 30; NEAR.push(saw(x, n, w, 26 + (i * 13) % 22, 40), stack(x + n * w - 46, 26, 128 + (i * 37) % 60)); x += n * w + 150 + (i * 71) % 190; }
const layer = (name, shapes) => s('svg', { class: name, viewBox: `0 0 5800 ${FLOOR}`, width: 5800, height: FLOOR, 'aria-hidden': 'true' }, [0, 2900].map(x => s('path', { d: shapes.join(''), fill: 'currentColor', transform: `translate(${x})` })));

const wall = document.querySelector('#mural');
wall.append(layer('far', FAR), layer('near', NEAR));
export function pass(stop, hidden) {
  wall.dataset.away = hidden;
  wall.style.setProperty('--far', `${-stop * 46}px`);
  wall.style.setProperty('--near', `${-stop * 118}px`);
}
