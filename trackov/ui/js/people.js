// The bills of everyone you would rather not meet. Flat masses in three inks; the fine work goes only into hands and weapons.
// Everything is drawn here, shape by shape: weapons and gloves are parts, and each person is put together from them.
const n = x => Math.round(x * 10) / 10;
const P = (ink, d) => `<path fill="var(--${ink})" d="${d}"/>`;
const L = (ink, w, d) => `<path fill="none" stroke="var(--${ink})" stroke-width="${w}" stroke-miterlimit="8" d="${d}"/>`;
const G = (t, ...k) => `<g transform="${t}">${k.join('')}</g>`;
// One cut of the gouge: pointed at both ends, widest in the middle. [x1, y1, bend x, bend y, x2, y2]
const cut = ([x1, y1, cx, cy, x2, y2], w) => { const a = Math.atan2(y2 - y1, x2 - x1) + Math.PI / 2, dx = Math.cos(a) * w, dy = Math.sin(a) * w; return `M${n(x1)} ${n(y1)}Q${n(cx + dx)} ${n(cy + dy)} ${n(x2)} ${n(y2)}Q${n(cx - dx)} ${n(cy - dy)} ${n(x1)} ${n(y1)}Z`; };
const cuts = (ink, w, ...list) => P(ink, list.map(c => cut(c, w)).join(''));
// Shade: strokes that start wide on one line and die before the other, some sooner than others.
const shade = (ink, count, w, [ax, ay, bx, by], [cx, cy, dx, dy], ragged = .3) => { let d = '';
  for (let i = 0; i < count; i++) { const t = (i + .5) / count, x = ax + (bx - ax) * t, y = ay + (by - ay) * t, k = 1 - ragged * (((i * 7) % 5) / 4), X = x + (cx + (dx - cx) * t - x) * k, Y = y + (cy + (dy - cy) * t - y) * k, a = Math.atan2(by - ay, bx - ax), ox = Math.cos(a) * w / 2, oy = Math.sin(a) * w / 2;
    d += `M${n(x - ox)} ${n(y - oy)}L${n(X)} ${n(Y)}L${n(x + ox)} ${n(y + oy)}Z`; }
  return P(ink, d); };
const dots = (ink, r, ...at) => P(ink, at.map(([x, y]) => `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0Z`).join(''));
let serial = 0;
const inside = (d, ...k) => { const id = `in${++serial}`; return `<clipPath id="${id}"><path d="${d}"/></clipPath><g clip-path="url(#${id})">${k.join('')}</g>`; };

const OWN = {
  bossKilla: { crop: '176 8 144 144', bill: '20 6 440 393', art: () => {
    const helmet = 'M172 82L182 50L208 28L246 23L276 36L292 64L295 92L292 128L264 152L216 152L184 128Z', torso = 'M176 140L214 148L262 150L318 176L342 262L330 356H176L150 262L116 214Z';
    const arm = 'M178 138L112 176L82 262L128 330L170 316L150 264L190 214Z', legs = 'M178 340L262 340L236 446L150 560H60L140 432ZM250 340H332L372 440L362 560H282L286 452Z';
    return [
      P('r', legs), P('r', torso),
      inside(legs, ...[0, 1, 2].map(i => L('p', 4.5, `M${194 + i * 12} 352L${158 + i * 14} ${440 + i * 3}L${78 + i * 15} 560`))),
      P('p', 'M200 142L214 148L236 176L262 150L276 154L240 196Z'), P('r', 'M207 146L214 150L236 180L262 153L268 155L239 189Z'), L('k', 2, 'M239 189V240'),
      P('r', helmet),
      inside(helmet,
        ...[0, 1, 2].map(i => L('p', 5.5, `M${212 + i * 17} 80C${210 + i * 16} 54 ${214 + i * 13} 36 ${222 + i * 12} 18`)),
        P('k', 'M206 86L300 80V108L208 113Z'), P('p', 'M213 91L287 86V103L214 107.500Z'), P('k', 'M232 89.700L241 89L229 107H220Z'),
        L('p', 3, 'M209 113L219 154'), P('k', 'M232 121L238.500 120.600V143H233ZM245 120L251.500 119.600L251 142.500H245ZM258 119L264 118.600L262.500 141H257.500Z')),
      // the near arm, with its three stripes
      P('r', arm),
      inside(arm, ...[0, 1, 2].map(i => L('p', 4.5, `M${164 - i * 13} ${148 + i * 8}L${114 - i * 8} ${250 + i * 5}L${142 - i * 6} ${312 + i * 7}`))),
      L('p', 3.4, 'M192 214L150 264L168 312'),
      // the machine gun
      G('rotate(-16 230 270)',
        P('k', 'M66 252L112 250L140 243H262V235H300V242H372V236H380V242H432V238H446V256H432V252H380V262H300V270H262L250 282H196L188 332H162L168 284H132L112 302H66Z'), P('k', 'M232 276a36 36 0 1 0 .1 0Z'),
        P('p', 'M74 260H108L94 292H74Z'), P('k', 'M79 265H100L90 287H79Z'),
        L('p', 2, 'M146 251H254M146 268H188M268 249H368M268 256H368'), P('p', 'M200 254H232V262H200Z'), P('k', 'M206 256H226V260H206Z'), P('p', 'M276 262H282V268H276ZM288 262H294V268H288Z'),
        L('r', 2.4, 'M232 282a30 30 0 1 0 .1 0Z'), L('r', 2, [...Array(12)].map((_, i) => { const a = i * Math.PI / 6, c = Math.cos(a), s = Math.sin(a); return `M${n(232 + 13 * c)} ${n(312 + 13 * s)}L${n(232 + 27 * c)} ${n(312 + 27 * s)}`; }).join('')), dots('r', 8, [232, 312]), dots('k', 3, [232, 312]),
        P('k', 'M404 226H410V264H404ZM150 235H156V244H150Z'), L('p', 1.800, 'M168 296L184 298M166 308L183 310M165 320L182 322')),
      // gloves
      P('p', 'M130 300L160 283L184 298L178 324L148 334Z'), P('p', 'M280 226L314 213L332 226L324 248L292 254Z'),
      L('k', 2.4, 'M140 308L166 294M144 317L172 302M150 326L176 313M294 224L300 246M306 219L312 243M317 217L322 238'),
      L('p', 3.4, 'M320 182L303 212'),
    ].join('');
  } },
  bossTagilla: { crop: '132 40 144 144', bill: '4 -36 440 393', art: () => {
    const hood = 'M148 80L176 48H232L260 80L262 130L240 168H168L146 130Z', torso = 'M168 150H240L306 176L330 250L300 362H122L98 262L110 178Z', near = 'M110 178L66 236L74 300L168 346L190 306L128 262L150 214Z', far = 'M306 176L352 226L340 276L262 256L254 214L286 212L272 186Z', legs = 'M122 344H212L196 450L176 560H70L104 450ZM204 344H300L330 450L372 560H262L232 452Z';
    return [
      P('r', legs), P('r', torso),
      inside(torso,
        P('k', 'M164 150L176 150L196 214H184ZM232 150H244L226 214H214Z'), L('p', 3, 'M178 214H232L262 256L268 362M178 214L150 262L140 362')),
      P('r', hood),
      P('k', 'M153 78L204 69L255 78L251 135L230 165L204 173L178 165L157 135Z'), P('p', 'M157 81.500L204 73.500L251 81.500L247.500 133.500L228 161.500L204 169L180 161.500L160.500 133.500Z'),
      P('k', 'M167 92L204 87L241 92L238 114L204 110L170 114Z'), P('p', 'M174 96L192 93.500L182 109L175 110Z'),
      P('k', 'M165 126L204 132L243 126L234 149L204 159L174 149Z'),
      P('p', 'M169 128.500L181 130.200L177 140ZM185 131L198 132.800L191.500 146ZM202 133H213.500L207.500 147ZM217 131.500L228.500 129.800L223.500 142ZM231 129.400L239.500 128L234.500 137.500Z'),
      // the hammer
      P('k', 'M124 400L143 411L338 80L319 69Z'), L('p', 2, 'M135 398L326 74'), L('r', 2.600, [...Array(7)].map((_, i) => `M${n(203 + i * 5.500)} ${n(268 - i * 9.300)}l17 10`).join('')),
      G('translate(340 44) rotate(30)', P('k', 'M-76 -41H76V41H-76Z'), P('p', 'M-62 -41H-56V41H-62ZM56 -41H60V41H56Z'), L('p', 2, 'M-46 -30H46V30H-46Z'), shade('p', 9, 3, [-46, 30, 46, 30], [-46, 4, 46, 4], .5), L('p', 2, 'M-72 -20L-66 -14M-71 6L-65 2M68 12L74 18'), P('k', 'M-14 34H14V54H-14Z'), L('p', 2, 'M-14 46H14')),
      // arms
      P('r', near), L('p', 3.600, 'M150 214L128 262L190 306L168 346L74 300'),
      P('r', far), L('p', 3.600, 'M264 254L340 276M300 188L288 214L276 219'),
      // gloves
      P('p', 'M158 306L186 294L206 311L200 340L176 354L154 337Z'), P('p', 'M230 208L258 200L276 219L268 247L242 258L224 237Z'),
      L('k', 2.600, 'M166 311L201 325M161 322L195 338M158 333L182 346M236 213L271 227M231 225L267 241M228 236L254 250'), L('k', 2, 'M186 296L180 306M258 202L252 212'),
    ].join('');
  } },
  bossBully: { crop: '148 14 144 144', bill: '78 8 480 429', art: () => {
    const coat = 'M160 144L204 130L262 138L306 172L322 270L316 400L330 470H132L142 380L112 330L104 240Z', arm = 'M262 140L400 116L402 162L300 196Z', hair = 'M174 102L166 76L170 54L186 34L214 25L244 29L262 46L258 66L240 62L212 64L202 84L199 106L187 109Z';
    return [
      P('r', coat),
      L('p', 3.600, 'M150 222L142 324L176 354'), P('p', 'M266 230L272 214L278 222L284 212L288 230Z'),
      // shirt, tie, lapels
      P('p', 'M200 148L226 172L238 144L256 166L232 264Z'), P('k', 'M226 170L239 166L236 182L246 214L232 262L219 214L229 182Z'),
      P('r', 'M200 148L186 202L210 210L206 220L232 264L214 200ZM256 164L270 204L252 214L256 222L232 264L248 200Z'), L('p', 3.400, 'M200 148L186 202L210 210L206 220L232 264V440M256 164L270 204L252 214L256 222L232 264'),
      // the arm held out
      P('r', arm), L('p', 3, 'M300 196L274 208M262 140L252 144'),
      P('p', 'M396 114L404 113L406 165L398 167Z'), L('k', 1.800, 'M402 116L404 164'),
      // hand, watch and pistol
      P('p', 'M404 118L432 110L450 122L448 152L420 168L406 161Z'), L('r', 3.400, 'M405 118L432 111L449 122L447 151L420 167L406 160'), L('r', 2.600, 'M424 128H447M423 139H447M422 150H445M424 122V158'), P('k', 'M404 122H411V158H405Z'), dots('p', 2, [407.500, 140]),
      G('translate(410 122) scale(.86) translate(-406 -118)',
        P('k', 'M406 78H524V106H472L464 119H446L440 110H424L420 128L402 124Z'), L('p', 2.200, 'M412 92H520'), L('p', 2.200, 'M412 82V89M417 82V89M422 82V89M427 82V89'), P('p', 'M450 82H478V88H450Z'), P('k', 'M516 72H521V80H516ZM408 73H416V80H408Z'), P('p', 'M450 109H460L457 114H452Z')),
      P('p', 'M408 116L426 109L446 111L445 121L424 124L410 130Z'), L('r', 2.800, 'M408 117L426 110L445 112L444 121L424 124'),
      // head
      P('p', 'M178 60L206 42L244 48L256 76L257 92L267 110L255 116L253 134L236 147L212 145L186 122Z'), P('p', 'M194 118L234 144L226 172L200 152Z'),
      L('r', 3, 'M257 91L266 110L255 115L253 133L236 146L212 144L190 125L187 106M191 126L199 150'), P('r', 'M238 119L256 117L252 122L256 126L240 127Z'), 
      P('p', 'M186 88L196 84L199 100L193 110L186 104Z'), L('r', 2.200, 'M188 90L195 88L196 100L191 106M191 94L193 100'),
      P('k', hair), inside(hair, cuts('p', 1.800, [184, 92, 184, 60, 222, 46], [172, 80, 176, 50, 210, 34])),
      P('k', 'M212 75L263 74L261 92L243 96L233 85L229 94L215 93ZM194 77H216V82H194Z'), P('p', 'M218 79L225 78.700L221 88L217 87ZM239 79L247 78.700L242 89L238 84Z'),
      // the other hand, in the pocket
      P('p', 'M163 339L170 344L142 374L133 368Z'), P('p', 'M172 346L201 345L176 384L145 376Z'), L('k', 2, 'M171 345L143 375'), L('r', 2.600, 'M193 350L169 361M187 360L164 370'), P('r', 'M203 336L214 342L182 396L168 392Z'), L('p', 3.600, 'M205 333L166 396'),
    ].join('');
  } },
};


// Weapons, pointing right, with the firing hand on 0,0. `fore` is where the other hand goes.
const bars = (x, y, count, dx, dy, tall) => [...Array(count)].map((_, i) => `M${n(x + i * dx)} ${n(y + i * dy)}v${tall}`).join('');
const GUNS = {
  ak: { fore: [112, -26], art: () => P('k', 'M-34 -46H80V-16H-34ZM-34 -42L-122 -36V6L-102 8L-34 -20ZM80 -42H146V-18H80ZM74 -54H150V-45H74ZM146 -35H240V-27H146ZM212 -56H219V-27H212ZM236 -39H262V-23H236ZM32 -16H64C66 10 74 34 88 52L62 66C46 44 36 16 32 -16ZM62 -58H80V-46H62Z')
    + L('p', 2, 'M-114 -26L-42 -34M-26 -36H54M-26 -26H24M88 -34H138M88 -26H138M42 4L68 -2M47 20L73 12M54 36L80 26') + P('p', 'M58 -40H74V-32H58Z') },
  m4: { fore: [120, -26], art: () => P('k', 'M-50 -44H70V-16H-50ZM-122 -44H-50V-32H-72L-84 -4H-122ZM70 -46H176V-18H70ZM-36 -53H172V-46H-36ZM176 -36H224V-28H176ZM220 -40H254V-24H220ZM24 -16H54L62 48H34ZM-6 -78H40V-53H-6ZM160 -66H168V-46H160Z')
    + L('p', 2, `M-112 -36H-80M-116 -14L-92 -14M-40 -34H18M78 -38H168M78 -26H168${bars(-28, -52, 14, 14, 0, 5)}M34 6L56 3M37 20L58 17M40 34L60 31`) + P('p', 'M28 -38H56V-30H28Z') + P('r', 'M30 -74H36V-57H30Z') },
  smg: { fore: [74, -8], art: () => P('k', 'M-40 -48H104V-18H-40ZM104 -38H134V-28H104ZM-40 -46H-104V-38H-40ZM-104 -52H-94V-4H-104ZM28 -18H48L52 54H30ZM66 -18H84V20H66ZM-4 -74H34V-48H-4Z') + L('p', 2, `M-30 -38H20M-30 -28H20M56 -38H96M56 -28H96${bars(-34, -47, 9, 16, 0, 4)}M31 4L48 3M32 18L49 17M33 32L50 31`) + P('r', 'M24 -70H30V-52H24Z') },
  shotgun: { fore: [112, -16], art: () => P('k', 'M-34 -48H66V-16H-34ZM-34 -44L-132 -30V12L-116 14L-58 -10L-34 -16ZM66 -48H262V-37H66ZM66 -31H238V-20H66ZM72 -36H158V-10H72ZM252 -56H258V-46H252Z') + L('p', 2, `M-124 -20L-44 -36M-124 -8L-66 -18M-24 -38H56M166 -26H232${bars(82, -30, 9, 8.6, 0, 15)}`) + P('p', 'M22 -34H50V-25H22Z') },
  svd: { fore: [118, -24], art: () => P('k', 'M-34 -46H76V-16H-34ZM-34 -44L-138 -40V6L-122 8L-70 -14H-34ZM76 -46H164V-18H76ZM164 -37H294V-29H164ZM262 -54H268V-29H262ZM288 -40H316V-26H288ZM36 -16H66L68 18H40ZM-14 -86H64V-66H-14ZM-34 -90H-14V-62H-34ZM64 -92H92V-60H64ZM4 -66H14V-46H4ZM46 -66H56V-46H46Z') + P('r', 'M-112 -28L-62 -32L-72 -22L-112 -8Z')
    + L('p', 2, `M-26 -36H60M-26 -26H30M84 -38H156M84 -26H156M-8 -79H58${bars(44, -4, 3, 8, 0, 18)}`) + P('p', 'M84 -87H89V-65H84Z') },
  bolt: { fore: [112, -20], art: () => P('k', 'M-34 -42H170V-16H-34ZM-34 -42L-60 -46L-146 -42V10H-128L-84 -10L-34 -16ZM170 -36H300V-27H170ZM280 -42H328V-21H280ZM30 -16H62V12H32ZM-10 -84H72V-64H-10ZM-32 -88H-10V-60H-32ZM72 -92H104V-56H72ZM6 -64H16V-42H6ZM50 -64H60V-42H50ZM-14 -36L-22 -58L-14 -61L-6 -38Z') + L('p', 2, 'M-134 -30L-60 -36M-134 -18L-92 -20M-24 -32H160M20 -24H160M-4 -77H66M288 -36V-27M298 -36V-27M308 -36V-27M318 -36V-27') + P('p', 'M95 -86H100V-62H95Z') },
  val: { fore: [104, -26], art: () => P('k', 'M-34 -46H72V-16H-34ZM-34 -42L-116 -38V8H-106L-96 -28L-34 -30ZM72 -46H244V-20H72ZM34 -16H62L74 30L48 36ZM-8 -80H58V-60H-8ZM8 -60H18V-46H8ZM42 -60H52V-46H42Z') + L('p', 2, `M-26 -36H62M-26 -26H26M80 -38H236M80 -28H236${bars(150, -44, 8, 11, 0, 22)}M44 6L66 1M50 20L70 14`) + P('p', 'M48 -76H53V-64H48Z') },
  heavy: { fore: [104, -26], art: () => P('k', 'M-128 -50H70V-14H-128ZM-128 -50V12H-114V-14H-128ZM70 -48H150V-16H70ZM150 -42H262V-22H150ZM-92 -14H-54L-50 54H-88ZM-60 -78H60V-68H-60ZM-52 -68H-42V-50H-52ZM40 -68H50V-50H40Z') + L('p', 2, `M-118 -38H60M-118 -26H-10M78 -38H142M78 -26H142${bars(160, -40, 9, 11, 0, 16)}M-86 2H-58M-85 18H-57M-84 34H-56`) + P('p', 'M-34 -34H4V-24H-34Z') },
  lmg: { fore: [130, -26], art: () => P('k', 'M-34 -52H104V-12H-34ZM-34 -46L-136 -40V12H-120L-78 -10L-34 -14ZM104 -44H172V-16H104ZM172 -40H288V-26H172ZM284 -46H316V-20H284ZM18 -12H92V54H18ZM80 -74H138V-66H80ZM88 -66H96V-52H88ZM244 -58H251V-40H244ZM176 -26L268 -12L266 -5L174 -18Z') + P('r', 'M-120 -26L-66 -34L-80 -20L-120 -8Z')
    + L('p', 2, `M-24 -42H94M-24 -22H14M112 -36H164M112 -25H164${bars(182, -38, 9, 11, 0, 10)}M26 4H84M26 18H84M26 32H84M26 46H84`) + P('p', [...Array(8)].map((_, i) => `M${22 + i * 9} -34h5v18h-5Z`).join('')) },
  launcher: { fore: [128, -12], art: () => P('k', 'M-34 -48H20V-16H-34ZM-34 -44H-128V-34H-34ZM-132 -54H-118V8H-132ZM96 -46H196V-14H96ZM118 -14H138V22H118ZM190 -50H206V-10H190ZM-10 -74H40V-56H-10ZM58 -76a46 46 0 1 0 .1 0Z') + L('p', 2.4, 'M58 -68a38 38 0 1 0 .1 0Z') + P('p', [0, 1, 2, 3, 4, 5].map(i => { const a = i * Math.PI / 3 + .5; return `M${n(58 + 23 * Math.cos(a) - 8)} ${n(-30 + 23 * Math.sin(a))}a8 8 0 1 0 16 0a8 8 0 1 0 -16 0Z`; }).join('')) + dots('r', 5, [58, -30]) + L('p', 2, 'M106 -38H184M106 -24H184M-26 -38H8M-120 -46V0') + P('r', 'M30 -70H36V-60H30Z') },
};
// Gloves: the one on the grip, the one on the fore-end and a fist.
const grip = P('p', 'M-27 -8L3 -25L27 -10L21 16L-9 26Z') + L('k', 2.4, 'M-17 0L9 -14M-13 9L15 -6M-7 18L19 5');
const hold = P('p', 'M-26 -8L8 -21L26 -8L18 14L-14 20Z') + L('k', 2.4, 'M-12 -10L-6 12M0 -15L6 9M11 -17L16 4');
const fist = P('p', 'M-25 -6L-15 -23L12 -26L27 -12L25 14L12 27H-14L-25 12Z') + L('r', 3, 'M-25 -6L-15 -23L12 -26L27 -12L25 14L12 27H-14L-25 12Z') + L('k', 2.6, 'M-14 -10L24 -12M-16 1L25 0M-14 12L23 12') + P('p', 'M-22 -14L-8 -18L-4 6L-18 12Z') + L('k', 2, 'M-5 -14L-3 5L-14 11');
const edged = (ink, w, art) => `<g stroke="var(--${ink})" stroke-width="${w}" stroke-linejoin="round">${art}</g>${art}`;
const turned = p => ({ ...p, art: () => G(`translate(${2 * Number(p.bill.split(' ')[0]) + 440} 0) scale(-1 1)`, p.art()) });
// The same drawing with black and red changed over.
const negative = p => ({ ...p, art: () => p.art().replace(/--([rk])\)/g, (_, ink) => `--${ink === 'r' ? 'k' : 'r'})`) });
const rear = art => `<svg x="-160" y="-100" width="126" height="200" viewBox="-160 -100 126 200" stroke="var(--r)" stroke-width="5" stroke-linejoin="round">${art}</svg>${art}`;

const bust = (ink, head) => P(ink, 'M-120 110L-64 54L-26 46H26L64 54L120 110Z') + head;

// The weapon across the chest.
function port(head, gun, { ink = 'r', line = 'p', tilt = -16, size = 1, more = '', wide = false } = {}) {
  const g = GUNS[gun], art = g.art(), a = tilt * Math.PI / 180, [fx, fy] = g.fore.map(x => x * size), fore = [157 + fx * Math.cos(a) - fy * Math.sin(a), 308 + fx * Math.sin(a) + fy * Math.cos(a)];
  return { face: bust(ink, head), bill: '20 6 440 393', art: () => [
    wide ? P(ink, 'M170 146H276L352 172L392 270L372 460H108L84 290L96 196Z') : '', P(ink, 'M178 340L262 340L236 446L150 560H60L140 432ZM250 340H332L372 440L362 560H282L286 452Z'),
    P(ink, 'M176 142L214 150L266 150L320 176L344 262L330 356H176L150 262L116 214Z'), L(line, 3, 'M206 150L240 184L274 150M240 184V260'), more,
    G('translate(240 92)', head),
    P(ink, 'M178 140L112 176L82 262L128 330L170 316L150 264L190 214Z'), L(line, 3.4, 'M192 214L150 264L168 312M322 184L304 216'),
    G(`translate(157 308) rotate(${tilt}) scale(${size})`, ink === 'k' ? edged('p', 6, art) : rear(art)),
    G('translate(157 308)', grip), G(`translate(${n(fore[0])} ${n(fore[1])})`, hold),
  ].join('') };
}
// The weapon at the shoulder.
function aim(head, gun, { ink = 'r', line = 'p', more = '', tilt = -5 } = {}) {
  const g = GUNS[gun], art = g.art(), k = .84, a = tilt * Math.PI / 180, [fx, fy] = g.fore.map(x => x * k), at = [196, 196], fore = [at[0] + fx * Math.cos(a) - fy * Math.sin(a), at[1] + fx * Math.sin(a) + fy * Math.cos(a)];
  return { face: bust(ink, head), bill: '10 10 440 393', art: () => [
    P(ink, `M176 196L${n(fore[0] - 16)} ${n(fore[1] - 2)}L${n(fore[0] + 8)} ${n(fore[1] + 26)}L214 270Z`),
    P(ink, 'M62 204L104 168H176L212 214L226 300L236 420H28L40 300Z'), more,
    G('translate(150 104) rotate(5)', head),
    G(`translate(${at[0]} ${at[1]}) rotate(${tilt}) scale(${k})`, ink === 'k' ? edged('p', 6, art) : art),
    P(ink, 'M66 200L104 184L150 246L178 198L206 214L176 300L138 316Z'), L(line, 3.4, 'M104 186L150 246L176 202M66 204L136 314'),
    G(`translate(${at[0]} ${at[1] + 2})`, grip), G(`translate(${n(fore[0])} ${n(fore[1])})`, hold),
  ].join('') };
}
// One arm up with something in it, the other down with something else.
function raise(head, up, down = '', { ink = 'r', line = 'p', more = '' } = {}) {
  return { face: bust(ink, head), bill: '-14 -56 484 432', art: () => [
    P(ink, 'M122 344H212L196 450L176 560H70L104 450ZM204 344H300L330 450L372 560H262L232 452Z'),
    P(ink, 'M168 150H240L304 172L322 250L300 362H122L98 262L110 178Z'), more, G('translate(204 98)', head),
    G('translate(146 304)', down), P(ink, 'M112 176L68 222L54 290L88 336L128 322L118 280L146 214Z'), L(line, 3.4, 'M146 214L118 280L128 316'), G('translate(142 306)', fist),
    G('translate(350 74)', up), P(ink, 'M268 162L304 170L336 160L330 94L372 88L390 186L354 220L300 234Z'), L(line, 3.4, 'M300 234L286 214M330 96L372 90'), G('translate(350 72)', fist),
  ].join('') };
}
// At attention, the rifle upright beside them.
function guard(head, gun, { ink = 'r', line = 'p', more = '' } = {}) {
  const art = GUNS[gun].art();
  return { face: bust(ink, head), bill: '4 -16 440 393', art: () => [
    P(ink, 'M122 344H212L196 450L176 560H70L104 450ZM204 344H300L330 450L372 560H262L232 452Z'), P(ink, 'M168 150H240L304 172L322 250L300 362H122L98 262L110 178Z'), more, G('translate(204 98)', head),
    P(ink, 'M112 176L74 236L68 340L118 344L124 268L146 214Z'), L(line, 3.4, 'M146 214L124 268L120 340'),
    G('translate(322 290) rotate(-90) scale(.92 -.92)', ink === 'k' ? edged('p', 6, art) : rear(art)),
    P(ink, 'M262 162L304 172L336 238L330 292L296 288L262 240Z'), L(line, 3.4, 'M286 214L296 288'), G('translate(326 276) rotate(-64)', grip),
  ].join('') };
}

// Heads, drawn around the bridge of the nose.
const both = d => `<path d="${d}"/><path d="${d}" transform="scale(-1 1)"/>`;
const pair = (ink, d) => `<g fill="var(--${ink})">${both(d)}</g>`;
const FACE = 'M-38 -34H38V18L26 48L10 60H-10L-26 48L-38 18Z';
const face = P('p', FACE) + P('r', 'M38 -34V18L26 48L10 60H0L14 40L8 22L18 6L14 -34Z') + L('r', 3, FACE);
const eyes = pair('k', 'M10 -2L30 -6V3L12 6Z'), brows = pair('k', 'M8 -10L34 -20V-12L10 -4Z');
const ears = pair('p', 'M36 -8L48 -12L46 14L36 18Z') + L('r', 3, 'M-37 -8L-48 -12L-46 14L-37 18M37 -8L48 -12L46 14L37 18');
const shades = P('k', 'M-42 -14H42V-4L36 12L20 18L8 12L3 0H-3L-8 12L-20 18L-36 12L-42 -4Z') + P('p', 'M-32 -8H-18L-26 8L-33 4ZM12 -8H24L16 8L11 4Z');
const beard = P('k', 'M-40 6L-28 14L-12 20L0 15L12 20L28 14L40 6L38 44L24 70L0 82L-24 70L-38 44Z') + P('p', 'M-12 30H12L6 37H-6Z');
const muffs = pair('k', 'M40 -26H58L62 -16V14L56 24H40Z') + L('p', 2, 'M-52 -14V12M52 -14V12');
const helmet = P('k', 'M-54 -6L-50 -44L-28 -68L0 -74L28 -68L50 -44L54 -6L38 -14V-24H-38V-14Z') + L('p', 2.2, 'M-42 -32L-24 -58M42 -32L24 -58M-14 -30V-42H14V-30');
const balaclava = P('r', 'M-46 -30H46V22L30 58L12 70H-12L-30 58L-46 22Z') + P('k', 'M-38 -20H38L32 8H-32Z') + P('p', 'M-32 -12L-8 -8L-12 3H-28ZM32 -12L8 -8L12 3H28Z') + dots('k', 4, [-18, -4], [18, -4]);
const dark = balaclava.replace(/--r/g, '--K').replace(/--k/g, '--r').replace(/--K/g, '--k');
const cowl = (out, back) => P(out, 'M0 -84L40 -56L62 6L54 58L30 76H-30L-54 58L-62 6L-40 -56Z') + P(back, 'M0 -58L30 -36L43 10L32 48L0 60L-32 48L-43 10L-30 -36Z');
const tube = (x, y, r) => P('k', `M${x - r - 3} ${y - 26}H${x + r + 3}V${y}H${x - r - 3}Z`) + dots('k', r + 3, [x, y]) + dots('r', r - 1, [x, y]) + P('p', `M${x - r + 3} ${y - 2}L${x - 1} ${y - r + 2}L${x + 1} ${y - r + 5}L${x - r + 6} ${y + 1}Z`);
const gasmask = P('k', 'M-50 -40L-28 -62H28L50 -40V18L30 54H-30L-50 18Z') + dots('p', 18, [-22, -10], [22, -10]) + dots('r', 13, [-22, -10], [22, -10]) + P('p', 'M-32 -14L-22 -21L-19 -18L-30 -9ZM12 -14L22 -21L25 -18L14 -9Z') + dots('k', 24, [0, 44]) + dots('p', 18, [0, 44]) + L('k', 2.6, 'M-10 36H10M-13 44H13M-10 52H10');
const cap = P('k', 'M-46 -20L-44 -46L-24 -66H24L44 -46L46 -20ZM-46 -20H46L56 -10L40 -14H-40L-56 -10Z') + L('p', 2, 'M-40 -28H40');
const HEADS = {
  knight: P('k', 'M-62 -4L-52 -48L-22 -72H22L52 -48L62 -4L56 42L34 66H-34L-56 42Z') + P('p', 'M-40 -40L-20 -50H20L40 -40L47 -2L36 22L27 27V52L13 59H-13L-27 52V27L-36 22L-47 -2Z') + pair('k', 'M9 -2L36 -10L33 15L16 19Z') + P('k', 'M0 16L9 34H-9Z') + L('k', 2.8, 'M-17 40V55M-7 41V58M7 41V58M17 40V55') + L('r', 3, 'M12 -48L6 -32L15 -24L8 -12') + P('r', 'M-10 -72H10V-54H-10Z'),
  pipe: ears + face + beard + shades + P('r', 'M-44 -16L-42 -46L-22 -66H22L42 -46L44 -16Q0 -30 -44 -16ZM40 -40L66 -52L60 -34L72 -22L44 -26Z') + L('p', 2.4, 'M-43 -22Q0 -37 43 -22') + dots('p', 3.4, [-24, -48], [0, -54], [24, -48], [-10, -40], [12, -40]) + L('k', 7, 'M8 33L52 44') + P('k', 'M46 20H76L71 56H52Z') + P('p', 'M50 25H72V30H50Z') + P('r', 'M52 20Q61 8 70 20Z'),
  birdeye: ears + face + P('r', 'M-38 -20L-8 -6L-14 6L-38 -4ZM6 26L30 40L24 50L2 38ZM-30 26L-10 34L-14 44L-28 40Z') + eyes + P('k', 'M-10 40H12V45H-10Z') + P('k', 'M-40 -26L-32 -56L-10 -66H14L34 -56L42 -26ZM-74 -16L-40 -32H42L76 -16L40 -20H-40Z') + L('p', 2.4, 'M-37 -34H38'),
  shturman: cowl('r', 'k') + P('p', 'M-33 -20H33L36 6H-36Z') + P('r', 'M12 -20H33L36 6H8L16 -4Z') + brows + eyes + P('r', 'M-40 6Q0 -4 40 6L31 47L0 58L-31 47Z') + L('p', 2.4, 'M-38 14Q0 4 38 14M-34 30Q0 20 34 30M-28 45Q0 36 28 45') + L('p', 3, 'M-28 -34L0 -54L28 -34'),
  sanitar: ears + face + brows + eyes + P('p', 'M-40 12Q0 2 40 12L34 44L12 60H-12L-34 44Z') + L('r', 3, 'M-40 12Q0 2 40 12L34 44L12 60H-12L-34 44ZM-32 24Q0 15 32 24M-29 36Q0 28 29 36') + P('k', 'M-46 -4L-46 -44L-24 -66H28L46 -44V-4L38 -10L30 -34H-30L-38 -10Z') + P('r', 'M-46 -42H46V-32H-46Z') + dots('k', 21, [10, -48]) + dots('p', 16, [10, -48]) + dots('k', 5, [10, -48]),
  glukhar: face + beard + P('r', 'M14 -14L22 -14L28 20L22 22Z') + brows + eyes + cap + muffs,
  kaban: pair('p', 'M46 -12L60 -14L58 14L46 20Z') + P('p', 'M-50 -20L-44 -54L-20 -72H20L44 -54L50 -20L54 24L34 58L12 70H-12L-34 58L-54 24Z') + P('r', 'M14 -72H20L44 -54L50 -20L54 24L34 58L12 70H4L26 48L30 18L24 -20L30 -48Z') + L('r', 3, 'M-50 -20L-44 -54L-20 -72H20L44 -54L50 -20L54 24L34 58L12 70H-12L-34 58L-54 24ZM-24 -46Q0 -52 22 -46M-22 -36Q0 -42 20 -36') + pair('k', 'M8 -12L38 -26V-14L10 -4ZM10 0L30 -4V5L12 8Z') + P('k', 'M-13 14H13L10 24H-10ZM-32 46L-28 30L-6 27H6L28 30L32 46L22 40H-22ZM-14 52H14L8 66H-8Z'),
  kollontay: ears + face + eyes + P('k', 'M-16 36H16V41H-16Z') + P('r', 'M-74 -46L-40 -76L0 -82L40 -76L74 -46L46 -26H-46Z') + P('k', 'M-46 -34H46V-18H-46ZM-46 -18H46L38 -4Q0 6 -38 -4Z') + P('p', 'M0 -62L12 -46L0 -30L-12 -46Z') + P('k', 'M0 -54L6 -46L0 -38L-6 -46Z') + L('p', 2.4, 'M-66 -48L-36 -70M-30 -9Q0 -2 30 -9'),
  zryachiy: cowl('k', 'k') + L('p', 3, 'M0 -58L30 -36L43 10L32 48L0 60L-32 48L-43 10L-30 -36Z') + pair('p', 'M8 2L34 -10L30 4L14 10Z') + pair('r', 'M18 0L26 -4L25 3L20 5Z') + P('p', 'M-24 -34Q0 -56 24 -34Q0 -16 -24 -34Z') + dots('r', 8.5, [0, -35]) + dots('k', 4, [0, -35]),
  partisan: face + brows + eyes + P('p', 'M-40 8L-26 16L0 12L26 16L40 8L46 50L30 96L0 118L-30 96L-46 50Z') + L('r', 3, 'M-40 8L-26 16L0 12L26 16L40 8L46 50L30 96L0 118L-30 96L-46 50Z') + L('r', 2.6, 'M-20 34L-12 88M0 40V100M20 34L12 88') + P('k', 'M-15 24L0 19L15 24L8 32H-8Z') + pair('k', 'M36 -30H58L66 10L56 40L40 34Z') + P('k', 'M-54 -22L-48 -60L-20 -78H20L48 -60L54 -22Z') + P('r', 'M-54 -44L-28 -52H28L54 -44V-20H-54Z') + L('p', 2.2, bars(-44, -42, 9, 11, 0, 15)),
  priest: cowl('k', 'r') + P('k', 'M0 -50L25 -31L37 10L27 42L0 53L-27 42L-37 10L-25 -31Z') + pair('p', 'M7 4L31 -8L26 6L12 11Z') + L('p', 2.6, 'M0 24V44M-9 28V40M9 28V40') + L('r', 3.4, 'M0 -78V-60M-10 -72L10 -64M10 -72L-10 -64'),
  warrior: cowl('k', 'r') + P('k', 'M0 -50L25 -31L37 10L27 42L0 53L-27 42L-37 10L-25 -31Z') + P('p', 'M-30 -8L-7 -2L-12 8L-26 6ZM30 -8L7 -2L12 8L26 6Z') + P('r', 'M-36 14Q0 4 36 14L27 42L0 53L-27 42Z') + L('p', 2.2, 'M-32 24Q0 14 32 24M-27 36Q0 27 27 36'),
  povadyr: gasmask + P('r', 'M-60 -22L-54 -56L-26 -80H26L54 -56L60 -22L40 -32H-40Z') + L('p', 2.6, 'M-34 -36L-26 -76M34 -36L26 -76') + dots('k', 20, [0, -54]) + dots('p', 15, [0, -54]) + L('k', 2.4, 'M-9 -54H9M0 -63V-45'),
  wedge: P('k', 'M-46 -30H46V22L30 58L12 70H-12L-30 58L-46 22Z') + helmet + muffs + P('k', 'M-24 -52H24V-26H-24Z') + tube(-44, 2, 11) + tube(44, 2, 11) + tube(-16, 6, 12) + tube(16, 6, 12) + L('p', 2.6, 'M-22 46H22M-16 54H16'),
  wedgeLab: P('p', 'M-50 -30H50V22L34 62L12 74H-12L-34 62L-50 22Z') + L('r', 3, 'M-50 -30H50V22L34 62L12 74H-12L-34 62L-50 22Z') + helmet + P('k', 'M-24 -52H24V-26H-24ZM-26 22H26L18 54H-18Z') + dots('k', 17, [-32, 48], [32, 48]) + dots('r', 11, [-32, 48], [32, 48]) + tube(-44, 0, 11) + tube(44, 0, 11) + tube(-16, 4, 12) + tube(16, 4, 12),
  army: face + brows + eyes + P('k', 'M-14 38H14V43H-14Z') + P('r', 'M-58 -10L-54 -50L-28 -76L0 -82L28 -76L54 -50L58 -10L40 -18H-40Z') + L('p', 2, 'M-50 -34L-16 -78M-46 -18L20 -80M-20 -20L44 -62M10 -20L55 -40M50 -34L16 -78M46 -18L-20 -80M20 -20L-44 -62M-10 -20L-55 -40') + L('k', 5, 'M-44 -16L-34 30L-14 58H14L34 30L44 -16'),
  black: P('k', 'M-46 -30H46V22L30 58L12 70H-12L-30 58L-46 22Z') + P('p', 'M-34 -16H34L30 4H-30Z') + helmet + muffs + P('k', 'M-18 -54H18V-26H-18Z') + tube(-18, -2, 14) + tube(18, -2, 14) + L('r', 3, 'M-28 34L0 44L28 34'),
  raider: balaclava + helmet + muffs + P('k', 'M-44 -24H44V-8L34 8H8L0 0L-8 8H-34L-44 -8Z') + P('p', 'M-36 -18H-14L-26 0L-34 -6Z'),
  rogue: ears + face + beard + shades + P('r', 'M-46 -16L-44 -48L-22 -66H22L44 -48L46 -16ZM-46 -18H20L-62 -4L-70 -10Z') + L('p', 2.4, 'M-44 -26H44M0 -66V-26') + muffs,
  santa: face + eyes + P('p', 'M-42 4L-26 14L0 9L26 14L42 4L48 44L32 84L0 100L-32 84L-48 44Z') + L('r', 3, 'M-42 4L-26 14L0 9L26 14L42 4L48 44L32 84L0 100L-32 84L-48 44Z') + L('r', 2.6, 'M-18 40L-12 78M0 44V88M18 40L12 78') + P('k', 'M-13 23L0 18L13 23L7 30H-7Z') + P('r', 'M-46 -26L-30 -70L20 -92L74 -62L82 -22L62 -48L44 -26Z') + P('p', 'M-54 -36H54V-14H-54Z') + L('r', 3, 'M-54 -36H54V-14H-54Z') + dots('p', 13, [81, -16]) + `<circle cx="81" cy="-16" r="13" fill="none" stroke="var(--r)" stroke-width="3"/>`,
  // guards
  helmet: balaclava + P('k', 'M-58 -4L-54 -50L-28 -74L0 -80L28 -74L54 -50L58 -4L44 -10V-22H-44V-10Z') + L('p', 2.2, 'M-46 -32H46M-20 -32L-14 -74M20 -32L14 -74'),
  bare: dark,
  visor: balaclava + P('k', 'M-58 -14L-54 -54L-28 -76L0 -82L28 -76L54 -54L58 -14Z') + P('p', 'M-54 -16H54L48 28Q0 44 -48 28Z') + L('k', 5, 'M-54 -16H54L48 28Q0 44 -48 28Z') + P('k', 'M-34 -4H-10L-20 14H-33ZM10 -4H34L33 14H20Z') + L('r', 3, 'M22 -10L36 24M34 -10L43 14'),
  hooded: cowl('r', 'k') + P('p', 'M-33 -20H33L36 8H-36Z') + brows + eyes + P('k', 'M-40 8H40L31 47L0 58L-31 47Z') + L('p', 2.4, 'M-34 22H34M-28 36H28'),
  gas: gasmask + P('r', 'M-54 -24L-48 -56L-24 -74H24L48 -56L54 -24L34 -40H-34Z'),
  ghost: L('p', 0, '') + cowl('k', 'k') + L('p', 3, 'M0 -84L40 -56L62 6L54 58L30 76H-30L-54 58L-62 6L-40 -56Z') + pair('p', 'M10 -14L30 -20L32 10L20 18L10 8Z') + L('p', 2.6, 'M-18 38H18'),
  medic: ears + face + brows + eyes + P('p', 'M-40 12Q0 2 40 12L34 44L12 60H-12L-34 44Z') + L('r', 3, 'M-40 12Q0 2 40 12L34 44L12 60H-12L-34 44ZM-32 24Q0 15 32 24M-29 36Q0 28 29 36') + helmet,
  beard: ears + face + beard + brows + eyes + P('k', 'M-48 -18L-44 -54L-24 -70H24L44 -54L48 -18Z') + P('r', 'M-48 -34H48V-18H-48Z'),
  dome: P('k', 'M-64 4L-58 -46L-32 -74L0 -82L32 -74L58 -46L64 4L56 44L30 66H-30L-56 44Z') + P('r', 'M-50 -24H50L46 10H-46Z') + P('k', 'M-44 -16H44L41 2H-41Z') + P('p', 'M-38 -12H-10L-18 -2H-36Z') + L('p', 2.4, 'M-22 28H22M-18 38H18M-13 48H13'),
  heavy: P('r', 'M-46 -30H46V22L30 58L12 70H-12L-30 58L-46 22Z') + helmet + muffs + P('k', 'M-46 -22H46V-6L36 14H-36L-46 -6Z') + P('p', 'M-38 -16H38V-8L31 7H-31L-38 -8Z') + P('k', 'M0 -16H16L4 7H-12Z') + L('k', 3, 'M-14 34H14M-10 43H10'),
};

// Things to hold up.
const dagger = P('k', 'M-6 60L-8 14H8L6 60L0 70Z') + P('k', 'M-24 -28H24V-18L8 -14H-8L-24 -18Z') + P('r', 'M-10 -28L-13 -72L0 -112L13 -72L10 -28Z') + L('k', 3, 'M-10 -28L-13 -72L0 -112L13 -72L10 -28Z') + L('p', 2.4, 'M0 -100V-36') + dots('p', 3.4, [0, -22]);
const baton = P('k', 'M-9 58V-116L0 -122L9 -116V58Z') + L('p', 2.2, 'M-3 -108V-34M-8 34H8M-8 42H8M-8 50H8') + P('k', 'M8 -34H40V-20H8Z');
const syringe = P('k', 'M-3 -122H3V-88H-3ZM-10 -92H10V-82H-10ZM-22 44H22V52H-22ZM-4 20H4V46H-4Z') + P('p', 'M-14 -82H14V24H-14Z') + P('r', 'M-14 -52H14V24H-14Z') + L('k', 3.4, 'M-14 -82H14V24H-14Z') + L('k', 2.2, 'M4 -70H14M4 -60H14M4 -50H14M4 -40H14M4 -30H14');
const grenade = P('k', 'M-22 -58L-14 -76H14L22 -58V-26L12 -14H-12L-22 -26ZM-9 -92H9V-76H-9ZM7 -90L30 -84L32 -40L25 -40L22 -76L7 -80Z') + L('p', 2.2, 'M-22 -58H22M-22 -44H22M-22 -30H22M-8 -76V-16M8 -76V-16') + `<circle cx="-22" cy="-88" r="11" fill="none" stroke="var(--k)" stroke-width="4"/>`;
const parcel = P('r', 'M-46 -92H46V-20H-46Z') + L('k', 3.4, 'M-46 -92H46V-20H-46Z') + P('p', 'M-8 -92H8V-20H-8ZM-46 -64H46V-49H-46Z') + P('k', 'M0 -92L-28 -112L-24 -88ZM0 -92L28 -112L24 -88Z');
const kitbag = P('k', 'M-46 10H46V100H-46Z') + L('p', 2.4, 'M-40 17H40') + P('p', 'M-6 26H6V36H16V48H6V58H-6V48H-16V36H-6Z');
const slung = gun => G('rotate(24) scale(.8)', GUNS[gun].art());

const seams = L('p', 3, 'M188 196H298M198 196V152M284 196V154'), straps = P('k', 'M186 146L204 150L212 214H194ZM290 160L272 152L266 214H284Z');
const coat = P('p', 'M178 150L204 190L230 150L240 156L212 252L204 266L196 252L168 156Z') + P('k', 'M204 186L213 198L208 210L215 244L204 260L193 244L200 210L195 198Z') + L('p', 3.4, 'M160 152L148 202L170 208L166 220L204 268L242 220L238 208L260 202L248 152M204 268V362');
const robe = L('r', 3.4, 'M168 156L204 212L240 156M204 212V362');
export const people = {
  ...OWN,
  bossKillaAgro: negative(OWN.bossKilla),
  bossTagillaAgro: negative(OWN.bossTagilla),
  bossKnight: port(HEADS.knight, 'm4', { more: straps }),
  followerBigPipe: turned(port(HEADS.pipe, 'launcher', { more: seams, tilt: -10 })),
  followerBirdEye: turned(aim(HEADS.birdeye, 'bolt')),
  bossKojaniy: aim(HEADS.shturman, 'svd'),
  bossSanitar: raise(HEADS.sanitar, syringe, kitbag, { more: coat }),
  bossGluhar: port(HEADS.glukhar, 'heavy', { more: seams, tilt: -26 }),
  bossBoar: port(HEADS.kaban, 'lmg', { wide: true, tilt: -12, more: L('p', 5, 'M186 156Q240 220 294 156') + dots('p', 7, [240, 192]) }),
  bossKolontay: raise(HEADS.kollontay, baton, '', { more: L('p', 3.4, 'M180 150L204 178L228 150M204 178V362') + dots('p', 4.5, [218, 206], [218, 236], [218, 266], [218, 296]) + P('p', 'M120 180L150 166L154 174L124 188ZM288 180L258 166L254 174L284 188Z') }),
  bossZryachiy: aim(HEADS.zryachiy, 'svd', { ink: 'k', line: 'r' }),
  bossPartisan: raise(HEADS.partisan, grenade, slung('ak'), { more: L('p', 3, 'M120 250H176V300H120M288 250H232V300H288') }),
  sectantPriest: raise(HEADS.priest, dagger, '', { ink: 'k', line: 'r', more: robe }),
  sectantWarrior: port(HEADS.warrior, 'ak', { ink: 'k', line: 'r' }),
  bossPovadyr: turned(port(HEADS.povadyr, 'shotgun', { more: straps, tilt: -22 })),
  bossWedge: port(HEADS.wedge, 'm4', { more: seams, tilt: -30 }),
  bossWedgeLab: port(HEADS.wedgeLab, 'smg', { more: straps }),
  Sentry: guard(HEADS.army, 'svd', { more: L('p', 3, 'M168 154L204 196L240 154M204 196V362M130 216H180V252H130Z') }),
  bossBullyBlackDiv: turned(port(HEADS.black, 'm4', { ink: 'k', line: 'r', tilt: -24 })),
  PmcBot: port(HEADS.raider, 'smg', { more: straps }),
  ExUsec: turned(port(HEADS.rogue, 'm4', { more: seams, tilt: -8 })),
  gifter: raise(HEADS.santa, parcel, '', { more: P('p', 'M196 190H212V362H196Z') + P('k', 'M112 318H300V338H110Z') + P('p', 'M192 314H216V342H192Z') }),
};
export const guards = {
  helmet: port(HEADS.helmet, 'ak', { more: straps }),
  bare: turned(port(HEADS.bare, 'smg', { more: seams, tilt: -28 })),
  visor: port(HEADS.visor, 'shotgun', { more: straps }),
  hooded: aim(HEADS.hooded, 'bolt'),
  gas: turned(port(HEADS.gas, 'val', { more: straps })),
  ghost: port(HEADS.ghost, 'val', { ink: 'k', line: 'p' }),
  medic: port(HEADS.medic, 'ak', { more: P('p', 'M96 214L142 226L137 252L87 240Z') }),
  beard: port(HEADS.beard, 'ak', { more: L('p', 3.4, 'M196 156L262 300') }),
  dome: port(HEADS.dome, 'shotgun', { more: straps, wide: true, tilt: -10 }),
  heavy: turned(port(HEADS.heavy, 'm4', { more: straps, tilt: -30 })),
};

// Behind them, the place where they live. Two groups, left and right, because the person stands in the middle.
const stacks = (...list) => list.map(([x, y]) => P('k', `M${x - 4} 430L${x} ${y}H${x + 26}L${x + 30} 430Z`) + L('p', 2.6, `M${x - 1} ${y + 15}H${x + 27}`)).join('');
const roofs = 'M-60 430V288L0 240V288L70 238V286L140 238V430ZM352 430V346L402 312V346L452 312V246H480L540 210V430Z';
const pine = (x, y, k) => `M${x} ${y}${[[17, 40, 8], [27, 78, 12], [36, 120, 14], [46, 168, 0]].map(([out, down, back]) => `L${n(x + out * k)} ${n(y + down * k)}${back ? `H${n(x + (out - back) * k)}` : ''}`).join('')}V430H${n(x - 46 * k)}V${n(y + 168 * k)}${[[36, 120, 14], [27, 78, 12], [17, 40, 8]].map(([out, down, back]) => `L${n(x - (out - back) * k)} ${n(y + down * k)}H${n(x - out * k)}`).join('')}Z`;
const block = (x, y, w, lit) => P('k', `M${x} 430V${y}H${x + w}V430Z`) + P('p', lit.map(([i, j]) => `M${x + 10 + i * 18} ${y + 14 + j * 24}h9v13h-9Z`).join(''));
const PLACES = {
  works: () => P('k', roofs) + stacks([58, 136], [98, 178]),
  yard: () => P('k', roofs) + stacks([338, 222], [374, 262]),
  woods: () => P('k', [[-6, 176, 1.1], [62, 118, 1.25], [122, 236, .8], [366, 262, .8], [420, 150, 1.2], [476, 206, 1]].map(p => pine(...p)).join('') + 'M-60 396H540V430H-60Z'),
  coast: () => P('k', 'M-60 430V330L20 300L150 344V430ZM340 430V352L430 312L540 336V430ZM52 330L62 150H96L106 330ZM48 150V138H58V112L79 96L100 112V138H110V150Z') + P('p', 'M64 118H94V136H64ZM60 196H98L100 224H58ZM56 262H102L104 290H54Z') + P('k', 'M74 118H78V136H74ZM84 118H88V136H84Z'),
  town: () => block(-24, 168, 72, [[0, 0], [2, 1], [1, 3], [3, 4], [0, 6], [2, 7]]) + block(56, 104, 62, [[1, 0], [0, 2], [2, 3], [1, 5], [2, 7], [0, 9]]) + block(120, 260, 40, [[0, 1], [1, 3]]) + block(360, 232, 54, [[0, 0], [2, 2], [1, 4]]) + block(420, 140, 80, [[1, 1], [3, 2], [0, 4], [2, 6], [1, 8], [3, 9]]),
  port: () => P('k', 'M-60 430V356H160V430ZM340 430V356H540V430ZM52 356V150H66V356ZM112 356V150H126V356ZM-60 150V134H214V150ZM60 134L88 92H94L122 134ZM60 212H118V222H60ZM-20 150H-14V232H-34V262H0V232H-20ZM352 356V310H408V356ZM412 356V310H468V356ZM384 306V262H440V306ZM472 356V262H540V356Z') + L('p', 2.2, 'M362 318V348M374 318V348M386 318V348M398 318V348M422 318V348M434 318V348M446 318V348M458 318V348M394 270V298M406 270V298M418 270V298M430 270V298'),
  tunnel: () => P('k', 'M-60 430V-20H150C70 40 40 120 40 230V430ZM540 430V-20H330C410 40 440 120 440 230V430Z') + L('r', 3, 'M120 0C56 60 20 140 20 240V430M360 0C424 60 460 140 460 240V430') + P('p', 'M-8 130H14L10 160H-12ZM-20 250H4V280H-20ZM466 130H488L492 160H470ZM476 250H500V280H476Z'),
};
const LIVES = { bossBully: 'yard', followerBully: 'yard', bossKojaniy: 'woods', followerKojaniy: 'woods', bossPartisan: 'woods', sectantPriest: 'woods', sectantWarrior: 'woods', gifter: 'woods', bossZryachiy: 'coast', bossKnight: 'coast', followerBigPipe: 'coast', followerBirdEye: 'woods', ExUsec: 'coast', bossSanitar: 'coast', followerSanitar: 'coast',
  bossBoar: 'town', followerBoar: 'town', followerBoarClose1: 'town', followerBoarClose2: 'town', bossBoarSniper: 'town', bossKolontay: 'town', followerKolontayAssault: 'town', followerKolontaySecurity: 'town', Sentry: 'coast', bossBullyBlackDiv: 'port', followerBullyBlackDiv: 'port', bossWedge: 'port', bossPovadyr: 'tunnel', followerPovadyr: 'tunnel', followerPovadyrPhantom: 'tunnel' };
export const yard = id => P('p', 'M130 396H360V440H130Z') + PLACES[LIVES[id] || 'works']();
