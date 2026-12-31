// Every caliber drawn from its real measurements, in millimetres, so two of them side by side compare as they do in the hand.
import { s } from './dom.js';

// bullet width, neck width, body width, rim width, where the shoulder ends, case length, whole length, kind
const SIZES = {
  Caliber556x45NATO: [5.7, 6.4, 9.6, 9.6, 39.6, 44.7, 57.4], Caliber545x39: [5.6, 6.3, 10, 10, 32, 39.8, 57], Caliber762x39: [7.9, 8.6, 11.3, 11.3, 33, 38.7, 56],
  Caliber762x54R: [7.9, 8.5, 12.4, 14.4, 45, 53.7, 77], Caliber762x51: [7.8, 8.8, 11.9, 12, 43.6, 51.2, 71], Caliber762x35: [7.8, 8.5, 9.5, 9.6, 27.7, 34.7, 57.4], Caliber86x70: [8.6, 9.5, 14.9, 14.9, 61, 69.2, 93.5],
  Caliber68x51: [7, 8, 11.9, 12, 42, 51.2, 71], Caliber58x42: [6, 6.7, 10.5, 10.5, 35, 42.2, 58], Caliber93x64: [9.3, 10.3, 12.9, 12.6, 55, 64, 85.6], Caliber784x49: [7.8, 8.7, 11.9, 12, 41, 48, 71],
  Caliber127x99: [13, 14.2, 20.3, 20.4, 78, 99, 138], Caliber127x55: [13, 13.9, 13.9, 13.9, 0, 55, 97], Caliber9x39: [9.2, 10.2, 11.3, 11.3, 31, 38.8, 56], Caliber366TKM: [9.5, 10.2, 11.3, 11.3, 33, 38.7, 56],
  Caliber9x19PARA: [9, 9.7, 9.9, 9.9, 0, 19.2, 29.7], Caliber9x18PM: [9.3, 9.9, 9.9, 9.9, 0, 18.1, 25], Caliber9x21: [9, 9.7, 9.9, 9.9, 0, 21, 32.7], Caliber762x25TT: [7.8, 8.4, 9.8, 9.9, 20, 25, 34.8],
  Caliber1143x23ACP: [11.5, 12, 12, 12.2, 0, 22.8, 32.4], Caliber127x33: [12.7, 13.8, 13.8, 13, 0, 32.6, 40.9], Caliber9x33R: [9.1, 9.6, 9.6, 11.2, 0, 32.8, 40.4], Caliber46x30: [4.7, 5.3, 8, 8, 25.6, 30.5, 38.5], Caliber57x28: [5.7, 6.4, 7.9, 7.9, 23.6, 28.8, 40.4],
  Caliber12g: [0, 20.3, 20.3, 22.4, 0, 0, 65, 'shell', '#b83c2b'], Caliber20g: [0, 17.5, 17.5, 19.5, 0, 0, 65, 'shell', '#e0b13a'], Caliber23x75: [0, 24, 24, 26.6, 0, 0, 75, 'shell', '#7e8d94'], Caliber26x75: [0, 27, 27, 28.6, 0, 0, 75, 'shell', '#4f7a50'],
  Caliber40x46: [40, 40.6, 40.6, 44, 0, 46, 99, 'grenade'], Caliber40mmRU: [40, 40, 40, 40, 0, 28, 103, 'grenade'], Caliber20x1mm: [20, 20, 20, 20, 0, 0, 20, 'disc'],
};
const BRASS = '#d3a548', DARK = '#a77c2d', COPPER = '#b8683f', TIP = '#9a5230';

// Lying on its side, base to the left. Everything is in millimetres; the size on screen comes from `scale`.
export function cartridge(id, scale) {
  const size = SIZES[id];
  if (!size) return null;
  const [bullet, neck, body, rim, shoulder, tall, whole, kind, colour] = size, high = Math.max(rim, body), mid = high / 2;
  const up = w => mid - w / 2, box = (fill, x, w, wide) => s('rect', { fill, x, y: up(wide), width: w, height: wide });
  const slope = shoulder ? Math.max(shoulder - (body - neck) * 1.1, shoulder * .8) : 0;
  const shapes = {
    shell: () => [box(BRASS, 0, 2, rim), box(BRASS, 1, 15, body), box(colour, 16, whole - 16, body), box('rgb(0 0 0 / .22)', whole - 4, 1.2, body)],
    grenade: () => [box(DARK, 0, 3, rim), box('#8e9a95', 3, tall - 3, body), s('path', { fill: '#6a7a4a', d: `M${tall} ${up(bullet)}H${whole - 34}C${whole - 12} ${up(bullet)} ${whole} ${mid - 9} ${whole} ${mid}S${whole - 12} ${mid + bullet / 2} ${whole - 34} ${mid + bullet / 2}H${tall}Z` }), box(BRASS, tall, 4, bullet)],
    disc: () => [s('circle', { cx: mid, cy: mid, r: mid, fill: BRASS }), s('circle', { cx: mid, cy: mid, r: mid * .6, fill: DARK })],
  };
  const round = () => {
    const blunt = !shoulder && tall < 40, end = blunt ? whole - (whole - tall) * .5 : tall + (whole - tall) * .22;
    return [
      s('path', { fill: COPPER, d: `M${tall - 2} ${up(bullet)}H${end}C${blunt ? whole - 1 : end + (whole - end) * .55} ${up(bullet)} ${whole} ${mid - (blunt ? bullet * .3 : .7)} ${whole} ${mid}S${blunt ? whole - 1 : end + (whole - end) * .55} ${mid + bullet / 2} ${end} ${mid + bullet / 2}H${tall - 2}Z` }),
      box(DARK, 0, 1.4, rim), box(DARK, 1.4, 1.6, Math.min(rim, body) * .84),
      s('path', { fill: BRASS, d: shoulder ? `M3 ${up(body)}H${slope}L${shoulder} ${up(neck)}H${tall}V${mid + neck / 2}H${shoulder}L${slope} ${mid + body / 2}H3Z` : `M3 ${up(body)}H${tall}V${mid + body / 2}H3Z` }),
    ];
  };
  const draw = shapes[kind] || round;
  return s('svg', { class: 'cartridge', viewBox: `0 0 ${whole} ${high}`, width: whole * scale, height: high * scale, 'aria-hidden': 'true' }, draw(),
    s('svg', { x: 0, y: mid, width: whole, height: mid, viewBox: `0 ${mid} ${whole} ${mid}`, style: { filter: 'brightness(.8)' } }, draw()));
}
