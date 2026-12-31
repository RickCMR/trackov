// The marks of the map key: one drawing for the canvas and for the legend.
import { s } from './dom.js';

// Drawn on a 14 × 14 grid with a thin pen.
const LINES = {
  weapons: 'M1.6 6.1h10.8M3.2 6.1v3.6M7 6.1v2.5h2.2M10.8 6.1V4.9',
  ammo: 'M3.4 11V6.4c0-1.7 1.3-2.9 1.3-2.9S6 4.700 6 6.400V11ZM8 11V6.400c0-1.700 1.300-2.900 1.300-2.900s1.300 1.200 1.300 2.900V11Z',
  medical: 'M7 3v8M3 7h8',
  tools: 'M10.700 3.300a2.700 2.700 0 0 0-3.600 3.400L3 10.800l1.200 1.200 4.100-4.100a2.700 2.700 0 0 0 3.400-3.600L10 6 8.300 4.700Z',
  supplies: 'M2.800 3.500h8.400v7H2.800ZM2.800 3.500l8.400 7M11.200 3.500l-8.400 7',
  safes: 'M2.700 2.900h8.600v8.200H2.700ZM5.200 7a1.800 1.800 0 1 0 3.600 0 1.800 1.800 0 1 0-3.600 0M7 5.200V3.900',
  caches: 'M2.600 8.300h8.800M4 8.300l.8 3h4.400l.8-3M7 2.300v4M5.300 4.700 7 6.400l1.700-1.700',
  bags: 'M2.500 5.700h9v5.200h-9ZM5 5.700V4.300a2 2 0 0 1 4 0v1.400',
  computers: 'M2.500 3.100h9v5.700h-9ZM4.800 11.200h4.400M7 8.800v2.400',
  registers: 'M2.800 7.200h8.400v3.900H2.800ZM4.600 7.200V3h4.800v4.200M5 9.200h4',
  drawers: 'M3 2.900h8v8.200H3ZM3 7h8M6.100 5h1.800M6.100 9.100h1.800',
  bodies: 'M5.500 4a1.500 1.500 0 1 0 3 0 1.500 1.500 0 1 0-3 0M3.500 11.500C3.500 8.900 4.900 7.200 7 7.200s3.500 1.700 3.500 4.300',
  guns: 'M2 6.800h6.500l3-2.600M5.500 6.800 3.300 11.400M5.500 6.800l2.200 4.600',
  switches: 'M3.500 11.200h7M7 11.200 9.300 4.800M8.400 3.900a1.100 1.100 0 1 0 2.200 0 1.100 1.100 0 1 0-2.200 0',
  locks: 'M3.200 6.400h7.600v5H3.200ZM4.800 6.400V4.800a2.200 2.200 0 0 1 4.400 0v1.600',
  pads: 'M3 3.800h2M6 3.800h2M9 3.800h2M3 7h2M6 7h2M9 7h2M3 10.200h2M6 10.200h2M9 10.200h2',
};

const PLATE = 'M1.500 0h11A1.500 1.500 0 0 1 14 1.500v11a1.500 1.500 0 0 1-1.500 1.500h-11A1.500 1.500 0 0 1 0 12.500v-11A1.500 1.500 0 0 1 1.500 0Z';

// Every family has its ink, so a mark says what it is before its drawing can be read.
const FAMILY = {
  weapons: 'arms', ammo: 'arms', medical: 'heal', tools: 'gear', supplies: 'gear', computers: 'gear',
  safes: 'safe', registers: 'safe', bags: 'bags', drawers: 'bags', caches: 'hide', bodies: 'hide',
};
const DEEP = new Set(['gear', 'hide']); // inks dark enough to be drawn on in cream

// How each mark is built: a shape, then what is drawn inside it. Colours are names of the theme.
export const SIGNS = {
  ...Object.fromEntries(Object.keys(LINES).map(k => [k, { shape: PLATE, fill: 'dark', edge: 'chalk', line: LINES[k], pen: 'chalk', size: 17 }])),
  ...Object.fromEntries(Object.entries(FAMILY).map(([k, ink]) => [k, { shape: PLATE, fill: ink, edge: 'dark', line: LINES[k], pen: DEEP.has(ink) ? 'chalk' : 'dark', size: 17 }])),
  asked: { shape: PLATE, fill: 'want', edge: 'dark', line: LINES.locks, pen: 'dark', size: 19 },
  unlocked: { shape: PLATE, fill: 'out', edge: 'dark', line: 'M3.2 6.4h7.6v5H3.2ZM4.8 6.4V4.6a2.2 2.2 0 0 1 4.2-.9', pen: 'dark', size: 17 },
  pmc: { shape: 'M7 .5a6.500 6.500 0 1 0 0 13 6.500 6.500 0 0 0 0-13Z', fill: 'chalk', edge: 'dark', line: 'M3.800 6.700 7 3.700l3.200 3M3.800 10 7 7l3.200 3', pen: 'dark', size: 15 },
  scav: { shape: 'M7 1.500a5.500 5.500 0 1 0 0 11 5.500 5.500 0 0 0 0-11Z', fill: 'foe', edge: 'dark', line: 'M4.800 4.800l4.400 4.400M9.200 4.800 4.800 9.200', pen: 'dark', size: 14 },
  sniper: { shape: 'M7 2a5 5 0 1 0 0 10A5 5 0 0 0 7 2Z', fill: 'dark', edge: 'foe', line: 'M7 .2v4.300M7 9.500v4.300M.2 7h4.300M9.500 7h4.300', pen: 'foe', size: 18 },
  loose: { shape: 'M7 2.600 11.400 7 7 11.400 2.600 7Z', fill: 'chalk', edge: 'dark', size: 13 },
  wanted: { shape: 'M7 .8 13.200 7 7 13.200.8 7Z', fill: 'want', edge: 'dark', line: 'M4.600 7.100 6.300 8.800 9.500 5.400', pen: 'dark', size: 18 },
  clues: { shape: PLATE, fill: 'dark', edge: 'want', line: 'M5.800 2.900 4.700 11.100M9.300 2.900 8.200 11.100M3.200 5.500h8M2.800 8.500h8', pen: 'want', size: 18 },
  stops: { shape: 'M7 3.200a3.800 3.800 0 1 0 0 7.600 3.800 3.800 0 0 0 0-7.600Z', fill: 'foe', edge: 'dark', size: 13 },
  un: { shape: PLATE, fill: 'chalk', edge: 'un', line: 'M2.900 8.400a4.100 4.100 0 0 1 8.200 0ZM1.900 10.600h10.200', pen: 'un', size: 18 },
  checkpoints: { shape: PLATE, fill: 'chalk', edge: 'un', line: 'M2 4.900h10v2.900H2ZM5.700 4.900 4.500 7.800M9.200 4.900 8 7.800M3.600 7.800v3.400M10.400 7.800v3.400', pen: 'un', size: 18 },
  exits: { shape: 'M2.500 2.500h9v9h-9Z', fill: 'out', edge: 'dark' },
  scavExits: { shape: 'M2.500 2.500h9v9h-9Z', fill: 'scavOut', edge: 'dark' },
  transits: { shape: 'M7 1.500 12.500 7 7 12.500 1.500 7Z', fill: 'dark', edge: 'through' },
  bosses: { shape: 'M7 1.800 12.500 12h-11Z', fill: 'foe', edge: 'dark' },
  squads: { shape: 'M7 1.500 12.500 7 7 12.500 1.500 7Z', fill: 'dark', edge: 'foe' },
  names: { line: 'M2.500 11.500 7 2.500l4.500 9M4.200 8.300h5.600', pen: 'ink' },
  rooms: { line: 'M1.600 4.400 3.300 3v8M6 4.600C6.300 2.300 9.300 2.700 9 5 8.800 6.700 6 8.700 6 11h3.200M11.500 11h.6', pen: 'ink' },
};

const TOKENS = { chalk: '--chalk', dark: '--mark-dark', ink: '--ink', want: '--want', foe: '--foe', arms: '--arms', heal: '--heal', gear: '--gear', safe: '--safe', bags: '--bags', hide: '--hide', out: '--out', scavOut: '--out-scav', through: '--through', un: '--un' };

// The ink of a mark seen from so far that it is only a dot.
export const tint = kind => { const { fill, edge } = SIGNS[kind]; return TOKENS[fill === 'dark' ? edge : fill]; };

// For the legend: the same mark as on the map.
export function sign(kind) {
  const m = SIGNS[kind], ink = name => `var(${TOKENS[name]})`;
  return s('svg', { class: 'sign-mark', viewBox: '-1 -1 16 16', width: 20, height: 20, 'aria-hidden': 'true' },
    m.shape && s('path', { d: m.shape, fill: ink(m.fill), stroke: ink(m.edge), 'stroke-width': m.fill === 'dark' ? 1.6 : 1.1 }),
    m.line && s('path', { d: m.line, fill: 'none', stroke: ink(m.pen), 'stroke-width': kind === 'medical' ? 2.4 : 1.35 }));
}

// For the canvas: every mark is painted once per theme and then copied.
const painted = new Map();
export function sprite(kind, scale, lights) {
  const key = `${kind}/${scale}/${lights}`;
  if (!painted.has(key)) {
    const m = SIGNS[kind], style = getComputedStyle(document.documentElement), ink = name => style.getPropertyValue(TOKENS[name]);
    const side = Math.ceil((m.size + 4) * scale), canvas = Object.assign(document.createElement('canvas'), { width: side, height: side }), c = canvas.getContext('2d');
    c.scale(side / 16, side / 16); c.translate(1, 1); c.lineJoin = 'round';
    const shape = new Path2D(m.shape);
    if (m.fill) { c.fillStyle = ink(m.fill); c.fill(shape); }
    if (m.edge) { c.strokeStyle = ink(m.edge); c.lineWidth = 1.1; c.stroke(shape); }
    if (m.line) { c.strokeStyle = ink(m.pen); c.lineWidth = kind === 'medical' ? 2.4 : 1.35; c.stroke(new Path2D(m.line)); }
    painted.set(key, { canvas, side: (m.size + 4) });
  }
  return painted.get(key);
}
