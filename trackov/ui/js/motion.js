// All movement goes through here, so one switch can calm it down.
export const calm = matchMedia('(prefers-reduced-motion: reduce)');
export const GO = 'cubic-bezier(.2, .8, .2, 1)';
export const LEAVE = 'cubic-bezier(.5, 0, .8, .3)';
export const SPRING = 'linear(0, .009, .037 2%, .153 4.5%, .775 13.4%, .938 17%, 1.05 21%, 1.09 24.4%, 1.098 28%, 1.081 32.6%, 1.012 45%, .994 54%, .991 62%, 1)';

export function move(node, frames, options = {}) {
  const { duration = 320, easing = GO, delay = 0, fill = 'backwards', ...rest } = options;
  return node.animate(frames, {
    duration: calm.matches ? 1 : duration, delay: calm.matches ? 0 : delay, easing, fill, ...rest,
  });
}

export function enter(nodes, { y = 10, x = 0, step = 22, limit = 16, delay = 0 } = {}) {
  [...nodes].slice(0, limit).forEach((node, i) => move(node,
    { opacity: [0, 1], transform: [`translate(${x}px, ${y}px)`, 'none'] },
    { duration: 380, delay: delay + i * step }));
}

// Remember where keyed nodes are, change the page, then let them travel to the new place.
export function travel(root, change, { selector = '[data-id]', duration = 460, stagger = 0 } = {}) {
  const before = new Map([...root.querySelectorAll(selector)].map(n => [n.dataset.id, n.getBoundingClientRect()]));
  change();
  if (calm.matches) return;
  let i = 0;
  for (const node of root.querySelectorAll(selector)) {
    const from = before.get(node.dataset.id), to = node.getBoundingClientRect();
    if (to.bottom < -200 || to.top > innerHeight + 200) continue;
    if (!from) { move(node, { opacity: [0, 1], transform: ['scale(.9)', 'none'] }, { duration: 300, delay: 120 }); continue; }
    const dx = from.left - to.left, dy = from.top - to.top;
    if (Math.abs(dx) + Math.abs(dy) < 1) continue;
    move(node, { transform: [`translate(${dx}px, ${dy}px)`, 'none'] }, { duration, delay: stagger * i++ });
  }
}

export function tween(duration, frame, ease = t => 1 - (1 - t) ** 3) {
  if (calm.matches) { frame(1); return () => {}; }
  const start = performance.now();
  let id = requestAnimationFrame(function tick(now) {
    const t = Math.min(1, Math.max(0, (now - start) / duration));
    frame(ease(t));
    if (t < 1) id = requestAnimationFrame(tick);
  });
  return () => cancelAnimationFrame(id);
}

// A number that rolls to its new value.
export function roll(node, value) {
  const old = node.dataset.value;
  node.dataset.value = value;
  if (old === undefined || old === String(value)) { node.textContent = value; return; }
  const up = Number(value) >= Number(old) ? 1 : -1;
  node.textContent = value;
  move(node, { transform: [`translateY(${up * 45}%)`, 'none'], opacity: [0, 1] }, { duration: 260 });
}

// Slides the bar under the chosen option of a .pick.
export function settle(pick, animate = true) {
  const bar = pick.querySelector('i'), chosen = pick.querySelector('[aria-pressed="true"]');
  if (!bar || !chosen) return;
  const to = `translateX(${chosen.offsetLeft}px) scaleX(${chosen.offsetWidth / 100})`;
  const from = bar.style.transform;
  bar.style.transform = to;
  if (animate && from) move(bar, { transform: [from, to] }, { duration: 340 });
}
