// The eight sections, cut from circles, wedges and bars. One part of each is printed in the second ink.
import { s } from './dom.js';
const ICONS = {
  raid: ['M24 4A20 20 0 1 0 24 44A20 20 0 1 0 24 4ZM24 10A14 14 0 1 1 24 38A14 14 0 1 1 24 10Z', 'M40 8L29 29L8 40L19 19Z'],
  quests: ['M20 3H28V45H20ZM26 33L38 20V4H46V23L26 43Z', 'M24 11A9.500 9.500 0 1 0 24 30A9.500 9.500 0 1 0 24 11ZM24 17A3.500 3.500 0 1 1 24 24A3.500 3.500 0 1 1 24 17Z'],
  hideout: ['M4 44V22L17 11V22L30 11V22L36 17V4H44V44H31V30H17V44Z', 'M20 33H28V44H20Z'],
  stash: ['M4 7H44V44H4ZM11 14V37H37V14Z', 'M11 30L29 14H37V21L19 37H11Z'],
  market: ['M14 4L26 18H19V39H9V18H2Z', 'M34 44L22 30H29V9H39V30H46Z'],
  arms: ['M8 40H25V46H8ZM9.500 37V20C9.500 13 12.500 7 16.500 3C20.500 7 23.500 13 23.500 20V37Z', 'M28 40H41V46H28ZM29 37V25C29 19 31.500 15 34.500 12C37.500 15 40 19 40 25V37Z'],
  traders: ['M24 3A10.500 10.500 0 1 0 24 24A10.500 10.500 0 1 0 24 3ZM3 45L9 28H22V45Z', 'M26 28H39L45 45H26Z'],
  journal: ['M4 6L22 11V44L4 39ZM8.500 16V20L17.500 22.500V18.500ZM8.500 24V28L17.500 30.500V26.500Z', 'M44 6L26 11V44L44 39Z'],
};
export const section = (name, size = 28) => s('svg', { class: 'section-mark', viewBox: '0 0 48 48', width: size, height: size, 'aria-hidden': 'true' },
  s('path', { d: ICONS[name][0], fill: 'currentColor', 'fill-rule': 'evenodd' }), s('path', { d: ICONS[name][1], fill: 'var(--second, var(--r))', 'fill-rule': 'evenodd', class: 'second' }));
