'use strict';

const byId = id => document.getElementById(id);
const slider = byId('frame');
const params = new URLSearchParams(location.search);
const requested = Number(params.get('frame'));
let frame = params.has('frame') && Number.isInteger(requested) && requested >= 0 && requested <= 24 ? requested : 18;
let variant = params.get('variant') === 'A' ? 'A' : 'B';
let timer;
const origin = 288;
const mmPerUnit = 6;
const accent = '#c4fb63';

function ankleX(f) {
  const t = Math.max(0, Math.min(1, (f - 6) / 12));
  return origin + (variant === 'B' ? 80 * t * t * (3 - 2 * t) / mmPerUnit : 0);
}

// Intersect two circles to keep thigh and shin lengths constant.
function knee([x, y], [ax, ay]) {
  const dx = ax - x, dy = ay - y;
  const scale = Math.sqrt(84 ** 2 / (dx * dx + dy * dy) - 0.25);
  return [x + dx / 2 + dy * scale, y + dy / 2 - dx * scale];
}
function offset([x, y], length, angle) {
  return [x + length * Math.sin(angle), y + length * Math.cos(angle)];
}
function line(a, b, color, width = 1) {
  return `<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" stroke="${color}" stroke-width="${width}" stroke-linecap="round"/>`;
}
function joint([x,y], color, r = 4) {
  return `<circle cx="${x}" cy="${y}" r="${r}" fill="#10191f" stroke="${color}" stroke-width="2"/>`;
}

function pose(f, opacity) {
  const t = f / 24;
  const swing = Math.cos(t * Math.PI);
  const hip = [215 + 155 * t, 165 + 18 * Math.sin(t * Math.PI)];
  const shoulder = offset(hip, 82, Math.PI - .30);
  const neck = offset(shoulder, 15, Math.PI - .38);
  const head = offset(neck, 23, Math.PI - .36);
  const ankle = [ankleX(f), 302];
  const kneeNear = knee(hip, ankle);
  const kneeFar = offset(hip, 84, .39 - .86 * swing);
  const footFar = offset(kneeFar, 84, -1.49 - .73 * swing);
  const farElbow = offset(shoulder, 53, -.23 + swing * .96);
  const nearElbow = offset(shoulder, 53, -.23 - swing * .96);
  const farHand = offset(farElbow, 52, 1.65 + swing * .91);
  const nearHand = offset(nearElbow, 52, 1.65 - swing * .91);
  const dim = '#729098', light = '#ecf5f2';
  const limb = (a,b,c,color,w) => line(a,b,color,w) + line(b,c,color,w*.78) + joint(b,color) + joint(c,color,3);
  const shoe = (a, angle, color) => {
    const sole = offset(a, 9, angle);
    return line(a, sole, color, 9) + line(offset(sole, 6, angle-Math.PI/2), offset(sole, 27, angle+Math.PI/2),color,8);
  };
  return `<g opacity="${opacity}">
    ${limb(shoulder,farElbow,farHand,dim,11)}
    ${limb(hip,kneeFar,footFar,dim,15)}
    ${shoe(footFar,-.8,dim)}
    ${line(hip,shoulder,light,17)}
    ${line(offset(hip,60,Math.PI-.3),shoulder,light,28)}
    ${line(shoulder,head,light,9)}
    ${line(head,offset(head,9,.52),light,32)}
    ${line(offset(head,8,1.3),offset(head,17,1.3),'#162329',3)}
    ${limb(shoulder,nearElbow,nearHand,light,12)}
    ${joint(shoulder,light,6)}
    ${limb(hip,kneeNear,ankle,accent,16)}
    ${shoe(ankle,0,accent)}
    ${joint(hip,accent,7)}${joint(ankle,accent,5)}
  </g>`;
}

byId('floor').innerHTML = Array.from({length: 21}, (_,i) =>
  line([i*35-50,315], [i*49-190,365], '#303f47')).join('');

function draw() {
  const x = ankleX(frame);
  const drift = Math.round(Math.abs(x - origin) * mmPerUnit);
  slider.value = frame;
  byId('counter').value = String(frame).padStart(2, '0') + ' / 24';
  byId('drift').textContent = drift + ' mm';
  byId('fixed').setAttribute('aria-pressed', variant === 'A');
  byId('sliding').setAttribute('aria-pressed', variant === 'B');
  byId('poses').innerHTML = [18,12,6,0].filter(d => frame >= d)
    .map(d => pose(frame-d, d ? .27 - d*.011 : 1)).join('');
  byId('marker').innerHTML =
    line([origin,292],[origin,325],'#91dcff',2) + line([origin-7,315],[origin+7,315],'#91dcff',2) +
    line([x,302],[x+61,268],accent) + line([x+61,268],[x+119,268],accent) +
    `<text x="${x+126}" y="274" font-family="Consolas, monospace" font-size="21" fill="${accent}">${drift} mm</text>`;
  byId('poseTitle').textContent = `Stride ${variant}, frame ${frame}. Support ankle drift ${drift} millimetres.`;
  byId('feedback').textContent = '';
  byId('url').hidden = true;
}

function pause() {
  clearInterval(timer);
  timer = undefined;
  byId('play').setAttribute('aria-label', 'Play example');
  byId('play').querySelector('path').setAttribute('d','M4 2L16 9 4 16Z');
}
byId('play').onclick = () => {
  if (timer !== undefined) return pause();
  if (frame === 24) { frame = 0; draw(); }
  byId('play').setAttribute('aria-label', 'Pause example');
  byId('play').querySelector('path').setAttribute('d','M3 2H7V16H3ZM11 2H15V16H11Z');
  timer = setInterval(() => {
    frame++;
    draw();
    if (frame === 24) pause();
  }, 1000 / 12);
};
slider.oninput = () => { pause(); frame = Number(slider.value); draw(); };
byId('fixed').onclick = () => { pause(); variant = 'A'; draw(); };
byId('sliding').onclick = () => { pause(); variant = 'B'; draw(); };
byId('copy').onclick = async () => {
  pause();
  const url = new URL(location.href);
  url.search = new URLSearchParams({frame, variant});
  url.hash = 'demo';
  const local = url.protocol === 'file:' || ['127.0.0.1','localhost','[::1]'].includes(url.hostname);
  try {
    await navigator.clipboard.writeText(url.href);
    byId('feedback').textContent = local ? 'Local link copied. Only share hosted URLs publicly.' : 'Frame link copied.';
  } catch {
    const field = byId('url');
    field.value = url.href;
    field.hidden = false;
    field.select();
    byId('feedback').textContent = local ? 'Copy the selected local link for use on this device.' : 'Copy the selected link.';
  }
};
draw();
