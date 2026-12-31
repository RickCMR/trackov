// A poster alphabet of our own: every letter is one thick square stroke on a 56 by 100 block.
const GLYPHS = {
  A: 'M9 101V9H47V101M9 62H47', B: 'M9 9H36L47 19V40L38 50L47 60V81L36 91H9ZM9 50H38', C: 'M47 36V9H9V91H47V64', D: 'M9 9H34L47 22V78L34 91H9Z', E: 'M57 9H9V91H57M9 50H50', F: 'M57 9H9V101M9 52H50',
  G: 'M47 32V9H9V91H47V54H28', H: 'M9 -1V101M47 -1V101M9 50H47', I: [18, 'M9 -1V101'], J: 'M47 -1V91H9V62', K: 'M9 -1V101M58 -12L20 50L58 112', L: [50, 'M9 -1V91H51'], M: [76, 'M9 101V-1M67 101V-1M7 -14L38 62L69 -14'],
  N: [60, 'M9 101V-1M51 101V-1M6 -10L54 110'], O: 'M9 9H47V91H9Z', P: 'M9 101V9H47V58H9', Q: 'M9 9H47V91H9ZM30 66L58 108', R: 'M9 101V9H47V54H9M27 54L52 110', S: 'M47 32V9H9V50H47V91H9V68', T: 'M-1 9H57M28 9V101',
  U: 'M9 -1V91H47V-1', V: 'M7 -10L28 93L49 -10', W: [80, 'M9 -1V91H71V-1M40 34V91'], X: 'M4 -10L52 110M52 -10L4 110', Y: 'M9 -1V48H47V-1M28 48V101', Z: 'M-1 9H46L10 91H57',
  0: 'M9 9H47V91H9Z', 1: [32, 'M23 101V9H-1'], 2: 'M9 32V9H47V50H9V91H57', 3: 'M0 9H47V91H0M12 50H47', 4: 'M9 -1V62H57M42 28V101', 5: 'M56 9H9V46H47V91H0', 6: 'M47 32V9H9V91H47V48H9', 7: 'M-1 9H47V34L22 104', 8: 'M9 9H47V91H9ZM9 50H47', 9: 'M9 68V91H47V9H9V52H47',
  '/': [52, 'M46 -8L6 108'], '-': [36, 'M0 52H36'], '.': [18, 'M9 82V101'], ',': [18, 'M9 82V112'], '%': [84, 'M8 8H30V40H8ZM54 60H76V92H54ZM68 -8L16 108', 14], "'": [18, 'M9 -1V26'], '(': [30, 'M34 9H9V91H34'], ')': [30, 'M-4 9H21V91H-4'], '₽': 'M16 101V9H47V52H0M0 74H36', ' ': [22, ''],
};
export function letters(text, gap = 9) {
  let x = 0, out = '';
  for (const ch of String(text).toUpperCase()) {
    const g = GLYPHS[ch] ?? GLYPHS[' '], [w, d, weight = 18] = Array.isArray(g) ? g : [56, g];
    if (d) out += `<svg x="${x}" y="0" width="${w}" height="100" viewBox="0 0 ${w} 100" overflow="hidden"><path d="${d}" fill="none" stroke="currentColor" stroke-width="${weight}" stroke-miterlimit="6"/></svg>`;
    x += w + gap;
  }
  return { markup: `<svg class="letters" viewBox="0 0 ${x - gap} 100" role="img" aria-label="${String(text).replace(/[&<>"]/g, c => `&#${c.charCodeAt()};`)}">${out}</svg>`, width: x - gap };
}
// Words stacked so that every line fills the measure, as on a bill.
export function stack(text, width, most = 120) {
  return String(text).split(' ').map(word => { const l = letters(word); return `<span class="bill" style="max-width:${Math.min(width, l.width * most / 100)}px">${l.markup}</span>`; }).join('');
}
