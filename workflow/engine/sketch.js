/* ------------------------------------------------------------------
 * Sketchnote Runtime — 9:16 竖屏「学霸笔记」版式引擎
 * 坐标系: 画布中心为原点, +y 向上. x∈[-540,540], y∈[-960,960]
 * 屏幕像素: sx = 540 + x*zoom, sy = 960 - y*zoom
 *
 * 固定规则(不可由文案覆盖):
 *   SUB_Y   = -490   字幕锚点(距底边 470px), 两行固定槽位, 永不跳动
 *   SAFE    = x[-500,440] y[-600,880]
 *   CONTENT = x[-420,420] y[-390,860]
 * 视觉: 暖白点阵纸 / 一支黑针管笔 / 灰马克三档 / 一支黄马克
 * ------------------------------------------------------------------ */
(function () {
'use strict';

const W = 1080, H = 1920;
const SUB_Y = -490;
const SAFE = { l: -500, r: 440, t: 880, b: -600 };
const CONTENT = { l: -420, r: 420, t: 860, b: -390 };

const PL = {
  paper: '#FBFAF6',
  ink: [30, 30, 34],
  ink2: '#5B5852',
  acc: [255, 205, 40],
  gold: '#D99A0B',
  shd: [100, 100, 110],
  shd2: [80, 80, 92],
  shd3: [52, 52, 64],
  dot: [150, 144, 132],
};
const INK = '#1E1E22', INK2 = '#5B5852';
const YEL = 'rgba(255,205,40,0.80)', YEL_SOFT = 'rgba(255,205,40,0.42)';
// 到这个字号以上一律走「真笔画」；重点句子在 plan 里用 dur= 放慢
const STROKE_MIN = 46;
const GRY = 'rgba(100,100,110,0.16)', GRY2 = 'rgba(80,80,92,0.28)', GRYD = 'rgba(52,52,64,0.45)';
const TAU = Math.PI * 2;

/* ---------------- seeded random & easing ---------------- */
let SEED = 1, BOIL = 0;
const RESEED = s => { SEED = s | 0; };
function rnd() {
  SEED |= 0; SEED = SEED + 0x6D2B79F5 | 0;
  let t = Math.imul(SEED ^ SEED >>> 15, 1 | SEED);
  t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
  return ((t ^ t >>> 14) >>> 0) / 4294967296;
}
const rr = (a, b) => a + (b - a) * rnd();
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const lerp = (a, b, t) => a + (b - a) * t;
const eio = t => { t = clamp(t); return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };
const eo = t => 1 - Math.pow(1 - clamp(t), 3);
const ei = t => Math.pow(clamp(t), 3);
const backOut = t => { t = clamp(t); const c = 1.70158; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); };
const BO = [0, 1, -0.8];

/* ---------------- geometry helpers ---------------- */
function resample(pts, step = 4) {
  const out = [pts[0].slice()];
  for (let i = 1; i < pts.length; i++) {
    const [x0, y0] = pts[i - 1], [x1, y1] = pts[i];
    const n = Math.max(1, Math.ceil(Math.hypot(x1 - x0, y1 - y0) / step));
    for (let k = 1; k <= n; k++) out.push([x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n]);
  }
  return out;
}
function noiseFn(amp) {
  const ks = [
    [amp, rr(0.003, 0.008), rr(0, TAU), rr(0.35, 0.7)],
    [amp * 0.5, rr(0.012, 0.022), rr(0, TAU), rr(0.35, 0.7)],
    [amp * 0.22, rr(0.035, 0.06), rr(0, TAU), rr(0.35, 0.7)],
  ];
  const b = BO[BOIL];
  return s => ks.reduce((a, [A, f, p, d]) => a + A * Math.sin(f * s + p + d * b), 0);
}
function roundRectPts(x, y, w, h, r) {
  const pts = [], N = 6, PI = Math.PI;
  // 从底边左端起笔，顺时针，四段圆弧首尾相接，避免转角斜线/小钩
  pts.push([x + r, y + h]);
  pts.push([x + w - r, y + h]);
  const arcs = [
    [x + w - r, y + h - r, PI / 2, 0],          // 右下：底 → 右
    [x + w - r, y + r, 0, -PI / 2],             // 右上：右 → 顶
    [x + r, y + r, -PI / 2, -PI],               // 左上：顶 → 左
    [x + r, y + h - r, PI, PI / 2],             // 左下：左 → 底
  ];
  for (const [cx, cy, a0, a1] of arcs) {
    for (let i = 0; i <= N; i++) {
      const a = a0 + (a1 - a0) * i / N;
      pts.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r]);
    }
  }
  return pts;
}

/* ---------------- ink & marker ---------------- */
function inkPath(ctx, pts, prog, o = {}) {
  const w = o.w ?? 3.2, amp = o.amp ?? 1.4, closed = o.closed ?? false, alpha = o.alpha ?? 1;
  if (prog <= 0) return;
  const P = resample(pts, 3.2);
  if (closed && prog >= 1) P.push(P[0], P[1]);
  const n = Math.max(2, Math.ceil(P.length * clamp(prog)));
  const nz = noiseFn(amp);
  const baseA = ctx.globalAlpha;
  ctx.save();
  ctx.strokeStyle = o.col || INK;
  ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  for (let pass = 0; pass < 2; pass++) {
    ctx.globalAlpha = baseA * alpha * (pass ? 0.42 : 1);
    ctx.lineWidth = pass ? w * 0.62 : w;
    ctx.beginPath();
    let s = 0;
    for (let i = 0; i < n; i++) {
      const p = P[i];
      if (i) s += Math.hypot(p[0] - P[i - 1][0], p[1] - P[i - 1][1]);
      const d = nz(s);
      const px = p[0], py = p[1] + d * (pass ? 1.35 : 1);
      i ? ctx.lineTo(px, py) : ctx.moveTo(px, py);
    }
    ctx.stroke();
  }
  ctx.restore();
}

// 马克笔: 一条略带弓形的宽笔触, 半透明叠加出笔痕
function markerStroke(ctx, x0, y0, x1, y1, width, prog, col, ang = 0, op = 1) {
  if (prog <= 0) return;
  const dx = x1 - x0, dy = y1 - y0, len = Math.hypot(dx, dy);
  const cur = len * clamp(prog);
  const ux = dx / (len || 1), uy = dy / (len || 1);
  ctx.save();
  ctx.globalCompositeOperation = 'multiply';
  ctx.strokeStyle = col;
  ctx.globalAlpha *= op;
  ctx.lineCap = 'butt';
  const stripes = Math.max(3, Math.round(width / 9));
  for (let i = 0; i < stripes; i++) {
    const off = (i / (stripes - 1) - 0.5) * width;
    const nx = -uy, ny = ux;
    ctx.lineWidth = width / stripes + 3.2;
    ctx.beginPath();
    const bow = Math.sin(i * 1.7) * len * 0.004;
    for (let k = 0; k <= 8; k++) {
      const t = k / 8, px = x0 + ux * cur * t + nx * (off + bow * t * 2);
      const py = y0 + uy * cur * t + ny * (off + bow * t * 2);
      k ? ctx.lineTo(px, py) : ctx.moveTo(px, py);
    }
    ctx.stroke();
  }
  ctx.restore();
}

function markerRect(ctx, x, y, w, h, prog, col = YEL, ang = -3) {
  const a = ang * Math.PI / 180;
  const cx = x + w / 2, cy = y;
  // 一行一行的笔触, 从左到右推进
  const rows = Math.max(1, Math.round(h / 32));
  for (let r = 0; r < rows; r++) {
    const yy = cy + h / 2 - (r + 0.5) * (h / rows);
    const p = clamp(prog * rows - r);
    if (p <= 0) continue;
    markerStroke(ctx, cx - w / 2 * Math.cos(a), yy - w / 2 * Math.sin(a), cx + w / 2 * Math.cos(a), yy + w / 2 * Math.sin(a), h / rows * 1.1, p, col, a, 0.88);
  }
}

/* ---------------- text ---------------- */
function charJitter(seed, i) {
  RESEED(seed + i * 977);
  return { dx: rr(-0.6, 0.6), dy: rr(-1.0, 1.0), rot: rr(-0.012, 0.012) };
}
function drawText(ctx, text, x, y, size, o = {}) {
  const font = o.f || (/[^\x00-\x7F]/.test(text) ? 'ZK' : 'PH'), align = o.align || 'left', col = o.col || INK;
  const prog = o.prog ?? 1;           // 逐字出现进度 0..1
  const seed = o.seed ?? 11;
  // 页面上的中文字默认走真笔画；PH 的小标签、URL、印章文字仍走印刷体。
  // 字幕不在 drawText 里画，所以不会被这条规则改到手写。
  if (o.pen !== false && font === 'ZK' && size >= 18) {
    return drawStrokeText(ctx, text, x, y, size,
      { align, prog, col, f: 'ZK', weight: o.weight, seed, jitter: o.jitter });
  }
  ctx.save();
  const baseA = ctx.globalAlpha;
  ctx.translate(x, y);
  ctx.scale(1, -1);                   // 抵消世界坐标的 y 翻转, 否则字是倒的
  ctx.font = `${o.weight || ''} ${size}px ${font}`;
  ctx.textBaseline = o.base || 'alphabetic';
  const total = [...text].length;
  const widths = [...text].map(ch => ctx.measureText(ch).width);
  const tw = widths.reduce((a, b) => a + b, 0);
  let sx = align === 'center' ? -tw / 2 : align === 'right' ? -tw : 0;
  ctx.fillStyle = col;
  // 必须 center: 下面按 widths[ci]/2 把笔尖挪到「字身框中心」, 只有 textAlign=center
  // 才会把字形居中画在那个点上。写成 'left' 会让每个字整体右移半个字宽,
  // 等宽汉字看不出来, 窄字母紧跟宽字母时就会压在一起 —— "AI" 的 I 整个被 A 盖掉,
  // "OpenAI" 显示成 "OpenA"。(2026-12-07 修)
  ctx.textAlign = 'center';
  let ci = 0;
  for (const ch of text) {
    const t0 = total > 1 ? ci / total : 0;
    const p = clamp((prog - t0) * Math.min(total, 6));
    if (p > 0) {
      const j = o.jitter === false ? { dx: 0, dy: 0, rot: 0 } : charJitter(seed, ci);
      ctx.save();
      ctx.globalAlpha = baseA * (o.alpha ?? 1) * eo(p);
      // 本地 +y = 屏幕向下
      ctx.translate(sx + widths[ci] / 2 + j.dx, j.dy - (1 - eo(p)) * size * 0.22);
      ctx.rotate(j.rot);
      ctx.fillText(ch, 0, 0);
      ctx.restore();
    }
    sx += widths[ci];
    ci++;
  }
  ctx.restore();
  return tw;
}
function measure(ctx, text, size, font = 'ZK') { ctx.save(); ctx.font = `${size}px ${font}`; const w = ctx.measureText(text).width; ctx.restore(); return w; }

/* ---------------- assets ---------------- */
const IMG = {};
function loadImages(list) {
  return Promise.all(list.map(p => new Promise(res => {
    const im = new Image();
    im.onload = () => { IMG[p] = im; res(); };
    im.onerror = () => { console.warn('image missing', p); res(); };
    im.src = p;
  })));
}
function drawContain(ctx, im, x, y, w, h) {
  if (!im) return;
  const s = Math.min(w / im.width, h / im.height);
  const dw = im.width * s, dh = im.height * s;
  // 世界坐标 y 轴朝上, drawImage 默认朝下 -> 先翻回来, 否则图是倒的
  ctx.save(); ctx.imageSmoothingQuality = 'high';
  ctx.translate(x + w / 2, y + h / 2);
  ctx.scale(1, -1);
  ctx.drawImage(im, -dw / 2, -dh / 2, dw, dh);
  ctx.restore();
}

/* ---------------- paper ---------------- */
let GRAIN = null;
function buildGrain() {
  const c = document.createElement('canvas'); c.width = 256; c.height = 256;
  const g = c.getContext('2d');
  const d = g.createImageData(256, 256);
  RESEED(7);
  for (let i = 0; i < d.data.length; i += 4) {
    const v = 244 + rnd() * 11;
    d.data[i] = v; d.data[i + 1] = v - 2; d.data[i + 2] = v - 8; d.data[i + 3] = 26;
  }
  g.putImageData(d, 0, 0);
  GRAIN = c;
}
function drawPaper(ctx, cam, t) {
  ctx.fillStyle = PL.paper;
  ctx.fillRect(0, 0, W, H);
  // 点阵纸(world 空间, 26px)
  const pitch = 26;
  const z = cam.zoom;
  const x0 = cam.cx - W / 2 / z, x1 = cam.cx + W / 2 / z;
  const y0 = cam.cy - H / 2 / z, y1 = cam.cy + H / 2 / z;
  ctx.save();
  ctx.fillStyle = 'rgba(150,144,132,0.34)';
  const r = Math.max(0.9, 1.3 * z);
  for (let gx = Math.ceil(x0 / pitch) * pitch; gx <= x1; gx += pitch) {
    for (let gy = Math.ceil(y0 / pitch) * pitch; gy <= y1; gy += pitch) {
      ctx.beginPath();
      ctx.arc(W / 2 + (gx - cam.cx) * z, H / 2 - (gy - cam.cy) * z, r, 0, TAU);
      ctx.fill();
    }
  }
  ctx.restore();
  if (GRAIN) { const p = ctx.createPattern(GRAIN, 'repeat'); ctx.save(); ctx.globalAlpha = 0.55; ctx.fillStyle = p; ctx.fillRect(0, 0, W, H); ctx.restore(); }
}

/* ---------------- camera ---------------- */
// 关键帧是 layout 以 0.15s 采样出来的「已经平滑」的曲线。
// 这里再对每一小段做 ease-in-out 会让速度在每个采样点归零（6.7Hz 的顿挫，肉眼看就是"卡"）。
// 用单调三次插值（PCHIP）：过点、C1 连续、不会过冲，速度一路带着走。
function _pchip(ts, ys) {
  const n = ts.length, h = [], d = [], m = new Array(n).fill(0);
  for (let i = 0; i < n - 1; i++) {
    h[i] = Math.max(1e-6, ts[i + 1] - ts[i]);
    d[i] = (ys[i + 1] - ys[i]) / h[i];
  }
  if (n === 2) { m[0] = m[1] = d[0]; return { ts, ys, h, m }; }
  for (let i = 1; i < n - 1; i++) {
    if (d[i - 1] * d[i] <= 0) { m[i] = 0; continue; }
    const w1 = 2 * h[i] + h[i - 1], w2 = h[i] + 2 * h[i - 1];
    m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i]);
  }
  // 端点：三点公式，再按 Fritsch–Carlson 限幅，保证不过冲
  let e0 = ((2 * h[0] + h[1]) * d[0] - h[0] * d[1]) / (h[0] + h[1]);
  if (e0 * d[0] <= 0) e0 = 0;
  else if (d[0] * d[1] < 0 && Math.abs(e0) > Math.abs(3 * d[0])) e0 = 3 * d[0];
  m[0] = e0;
  let e1 = ((2 * h[n - 2] + h[n - 3]) * d[n - 2] - h[n - 2] * d[n - 3]) / (h[n - 2] + h[n - 3]);
  if (e1 * d[n - 2] <= 0) e1 = 0;
  else if (d[n - 2] * d[n - 3] < 0 && Math.abs(e1) > Math.abs(3 * d[n - 2])) e1 = 3 * d[n - 2];
  m[n - 1] = e1;
  return { ts, ys, h, m };
}
function _pchipAt(P, t) {
  const { ts, ys, h, m } = P, n = ts.length;
  if (t <= ts[0]) return ys[0];
  if (t >= ts[n - 1]) return ys[n - 1];
  let lo = 0, hi = n - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (ts[mid] <= t) lo = mid; else hi = mid; }
  const u = (t - ts[lo]) / h[lo], u2 = u * u, u3 = u2 * u;
  const h00 = 2 * u3 - 3 * u2 + 1, h10 = u3 - 2 * u2 + u, h01 = -2 * u3 + 3 * u2, h11 = u3 - u2;
  return h00 * ys[lo] + h10 * h[lo] * m[lo] + h01 * ys[lo + 1] + h11 * h[lo] * m[lo + 1];
}
function camAt(keys, t) {
  if (!keys || !keys.length) return { cx: 0, cy: 0, zoom: 1 };
  if (!keys.__pchip) {
    keys.__pchip = [1, 2, 3].map(ci => _pchip(keys.map(k => k[0]), keys.map(k => k[ci])));
  }
  const P = keys.__pchip;
  return { cx: _pchipAt(P[0], t), cy: _pchipAt(P[1], t), zoom: _pchipAt(P[2], t) };
}

/* ---------------- element renderers ---------------- */
function enterAmount(el, t) {
  const d = el.dIn ?? 0.55;
  return clamp((t - el.t) / d);
}
function exitAmount(el, t) {
  if (el.t1 == null) return 0;
  const d = el.dOut ?? 0.42;
  return clamp((t - el.t1) / d);
}
function applyEnter(ctx, el, t) {
  const p = enterAmount(el, t);
  if (p <= 0) return false;
  const e = backOut(p);
  const s = lerp(0.93, 1, e);
  ctx.save();
  ctx.globalAlpha = eo(clamp(p * 1.6));
  ctx.translate(el.x || 0, (el.y || 0) + (1 - eo(p)) * 16);
  ctx.rotate((el.rot || 0) * Math.PI / 180);
  ctx.scale(s, s);
  return true;
}
function applyExit(ctx, el, t) {
  const q = exitAmount(el, t);
  if (q > 0) {
    ctx.globalAlpha *= (1 - eo(q));
    ctx.translate(0, eo(q) * 18);
  }
  return q < 1;
}

// 胶带
function tape(ctx, x, y, w, h, rot, kind = 'grey') {
  ctx.save(); ctx.translate(x, y); ctx.rotate(rot * Math.PI / 180);
  const col = kind === 'yellow' ? 'rgba(255,214,80,0.55)' : 'rgba(178,176,168,0.42)';
  ctx.fillStyle = col;
  ctx.beginPath();
  const jag = 4;
  ctx.moveTo(-w / 2, -h / 2);
  for (let i = 0; i <= jag; i++) ctx.lineTo(-w / 2 + w * i / jag, -h / 2 + (i % 2 ? 2.5 : 0));
  for (let i = 0; i <= jag; i++) ctx.lineTo(w / 2 - (i % 2 ? 2.5 : 0), h / 2 - h * i / jag * 0 + 0);
  ctx.lineTo(w / 2, h / 2);
  for (let i = 0; i <= jag; i++) ctx.lineTo(w / 2 - w * i / jag, h / 2 - (i % 2 ? 2.5 : 0));
  ctx.lineTo(-w / 2, -h / 2);
  ctx.closePath();
  ctx.fill();
  ctx.globalCompositeOperation = 'multiply';
  ctx.fillStyle = 'rgba(120,118,110,0.10)';
  for (let i = 0; i < 5; i++) ctx.fillRect(-w / 2, -h / 2 + h * (i + 0.4) / 5, w, 1.4);
  ctx.restore();
}

// 笔记贴纸: 图片直接贴在笔记纸上, 淡手绘细框, 无白纸相框/无粗边/无投影

// 标注: 圈 / 箭头 / 下划 / 标签

/* ---------------- headline block ---------------- */


/* ---------------- foley events ---------------- */
const EV = [];
const ev = (t, type, o) => EV.push(Object.assign({ t, type }, o));

/* ---------------- subtitle ---------------- */
const SUB = { font: 48, lh: 60, maxW: 896, lines: [], chars: [] };
function layoutSubtitle(ctx, text, times) {
  ctx.save();
  ctx.font = `${SUB.font}px ZK`;
  const chars = [...text];
  const widths = chars.map(c => ctx.measureText(c).width);
  // 把连续的英文/数字视为一个整体, 不允许从单词中间断行(如 WorkBuddy 不能被拆成 WorkBu/ddy)
  const tokens = [];
  for (let i = 0; i < chars.length; i++) {
    if (/[A-Za-z0-9]/.test(chars[i])) {
      let j = i + 1;
      while (j < chars.length && /[A-Za-z0-9.'’\-]/.test(chars[j])) j++;
      tokens.push({ from: i, to: j });
      i = j - 1;
    } else {
      tokens.push({ from: i, to: i + 1 });
    }
  }
  const tokenW = tokens.map(tk => widths.slice(tk.from, tk.to).reduce((a, b) => a + b, 0));
  const lines = [[]]; let cur = 0;
  for (let ti = 0; ti < tokens.length; ti++) {
    const tk = tokens[ti];
    // 标点不出现在行首
    const lead = chars[tk.from];
    const noBreak = lead === '，' || lead === '。' || lead === '、';
    if (cur + tokenW[ti] > SUB.maxW && lines[lines.length - 1].length && !noBreak) {
      lines.push([]); cur = 0;
    }
    for (let k = tk.from; k < tk.to; k++) {
      lines[lines.length - 1].push({ ch: chars[k], w: widths[k], i: k });
    }
    cur += tokenW[ti];
  }
  // 最多两行, 超了就按 token 边界均分(不拆英文词)
  if (lines.length === 2 && lines[1].length < 8 && lines[0].length > 8) {
    // 找到第一行里一个靠近中点的 token 边界, 把后面的字符移到第二行
    const first = lines[0], second = lines[1];
    const target = Math.ceil(first.length / 2);
    let cut = -1;
    // 优先在靠近中点的标点处断：中文断行不能把「渲得快」拆成「渲得/快」
    const puncs = [];
    first.forEach((c, i) => { if ('，。、；：'.includes(c.ch)) puncs.push(i + 1); });
    const near = puncs
      .filter(p => p >= Math.max(4, target - 6) && p <= Math.min(first.length, target + 6))
      .sort((a, b) => Math.abs(a - target) - Math.abs(b - target))[0];
    if (near) cut = near;
    for (let i = 0; cut < 0 && i < tokens.length - 1; i++) {
      if (tokens[i].to >= target && tokens[i].to <= first.length) cut = tokens[i].to;
    }
    if (cut > 0 && cut < first.length) {
      // 行首不许是标点：把切点往后挪到标点之后
      while (cut < first.length && '，。、；：,.!?'.includes(first[cut].ch)) cut++;
      if (cut < first.length) second.unshift(...first.splice(cut));
    }
  }
  if (lines.length > 2) {
    // 按 token 边界拆成两半
    const flat = lines.flat();
    const target = Math.ceil(flat.length / 2);
    let cut = flat.length;
    for (const tk of tokens) {
      if (tk.to >= target && tk.to < flat.length) { cut = tk.to; break; }
    }
    while (cut < flat.length && '，。、；：,.!?'.includes(flat[cut].ch)) cut++;
    lines.length = 0;
    lines.push(flat.slice(0, cut), flat.slice(cut));
  }
  ctx.restore();
  // 固定槽位: 两行永远占同样高度, 单行时也居中在同一基线
  const out = [];
  lines.forEach((ln, li) => {
    const tw = ln.reduce((a, b) => a + b.w, 0);
    let x = -tw / 2;
    for (const c of ln) {
      const tm = times && times[c.i];
      out.push({
        ch: c.ch, x: x + c.w / 2, w: c.w,
        y: (lines.length === 1 ? 0 : (li === 0 ? SUB.lh / 2 : -SUB.lh / 2)),
        t0: tm ? tm[0] : 0, t1: tm ? tm[1] : 0,
      });
      x += c.w;
    }
  });
  return out;
}

function drawSubtitle(ctx, t) {
  // 字幕在屏幕空间绘制: 锚点 y=-490(世界) -> 距底边 470px, 换算成像素行 1450
  const SY = H / 2 - SUB_Y;
  const CX = W / 2;
  const cues = FILM.subs;
  if (!cues || !cues.length) return;
  const lastCue = cues[cues.length - 1];

  // 纸条全片常驻: 只在片头淡入、片尾给清单让位时淡出。
  // 句与句之间绝不消失 —— 框固定, 内容持续变换。
  const tailStart = lastCue.t1 + 1.0;
  const slipA = Math.min(
    clamp((t + 0.05) / 0.3),
    clamp((tailStart + 0.25 - t) / 0.32)
  );
  if (slipA <= 0) return;

  // 当前该显示哪一句: 句间空档保持上一句, 不空白、不淡出
  let idx = 0;
  for (let i = 0; i < cues.length; i++) if (t >= cues[i].t0 - 0.02) idx = i;
  const cue = cues[idx];
  const speaking = t >= cue.t0 - 0.02 && t <= cue.t1 + 0.02;

  const slipW = 962, slipH = 168;
  ctx.save();
  ctx.globalAlpha = slipA;
  ctx.fillStyle = GRY2;
  ctx.beginPath(); ctx.roundRect(CX - slipW / 2 + 7, SY - slipH / 2 - 8, slipW, slipH, 5); ctx.fill();
  ctx.fillStyle = '#FFFDF6';
  ctx.beginPath(); ctx.roundRect(CX - slipW / 2, SY - slipH / 2, slipW, slipH, 5); ctx.fill();
  ctx.restore();
  tape(ctx, CX - slipW / 2 + 44, SY + slipH / 2 - 6, 118, 34, -26, 'grey');
  tape(ctx, CX + slipW / 2 - 52, SY - slipH / 2 + 8, 108, 32, -22, 'grey');

  ctx.save();
  ctx.globalAlpha = slipA;
  ctx.font = `${SUB.font}px ZK`; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  for (const c of (cue.chars || [])) {
    const active = speaking && t >= c.t0 && t < c.t1 + 0.02;
    const done = !speaking || t >= c.t1 + 0.02;
    const px = CX + c.x;
    const py = SY - c.y;
    if (active) {
      // 当前字：只变金色 + 加粗下划线，不再盖黄块（黄块会吃掉字形）
      ctx.fillStyle = PL.gold;
    } else {
      ctx.fillStyle = INK;              // 未念到 / 已念过: 保持清晰可读
    }
    ctx.fillText(c.ch, px, py + 2);
    if (active || done) {                // 念过 / 正念: 一道淡黄细线, 形成音乐式拖尾
      ctx.strokeStyle = active ? 'rgba(217,154,11,0.95)' : 'rgba(217,154,11,0.45)';
      ctx.lineWidth = active ? 4 : 2.4;
      ctx.beginPath();
      ctx.moveTo(px - c.w / 2 + 2, py + SUB.font * 0.46); ctx.lineTo(px + c.w / 2 - 2, py + SUB.font * 0.46); ctx.stroke();
    }
  }
  ctx.restore();
}

/* ---------------- page frame ---------------- */
let FILM = null, ctx = null, CUR_ZOOM = 1;
let ALL = [];

function drawElement(el, t) {
  if (t < el.t) return;
  if (el.t1 != null && t > el.t1 + (el.dOut ?? 0.42)) return;
  // 流动笔记的四种元素自带笔画级动画, 不走整块弹入
  if (el.k === 'wline') { drawWLine(ctx, el, t); return; }
  if (el.k === 'icon')  { drawIcon(ctx, el, t); return; }
  if (el.k === 'rel')   { drawRel(ctx, el, t); return; }
  if (el.k === 'clip')  { drawClip(ctx, el, t); return; }
  if (el.k === 'banner') { drawBanner(ctx, el, t); return; }
  if (el.k === 'flow')   { drawFlow(ctx, el, t); return; }
  if (el.k === 'window') { drawWindow(ctx, el, t); return; }
  if (el.k === 'compare'){ drawCompare(ctx, el, t); return; }
  if (el.k === 'meter')  { drawMeter(ctx, el, t); return; }
  if (el.k === 'tags')   { drawTags(ctx, el, t); return; }
  if (el.k === 'seal')   { drawSeal(ctx, el, t); return; }
  if (el.k !== 'check') return;          // 只剩片尾清单还需要整块弹入
  ctx.save();
  if (!applyEnter(ctx, el, t)) { ctx.restore(); return; }
  if (!applyExit(ctx, el, t)) { ctx.restore(); return; }
  drawCheckCard(ctx, el, t);
  ctx.restore();
}


function drawCheckCard(ctx, el, t) {
  const items = el.items || [];
  const w = 860, rowH = 76;
  const h = 96 + items.length * rowH;
  ctx.save();
  // lemo box 片尾卡 + 两条黄胶带
  drawLemoCard(ctx, w, h, clamp((enterAmount(el, t) - 0.05) / 0.5), '#FFFEF9', 7);
  tape(ctx, -w / 2 + 70, h / 2 - 4, 150, 38, -8, 'yellow');
  tape(ctx, w / 2 - 70, h / 2 - 4, 150, 38, 7, 'yellow');
  drawText(ctx, el.title || '本片要点', 0, h / 2 - 28, 44, { align: 'center', prog: clamp((enterAmount(el, t) - 0.15) / 0.5), seed: 31 });
  inkPath(ctx, [[-160, h / 2 - 58], [0, h / 2 - 62], [160, h / 2 - 56]], clamp((enterAmount(el, t) - 0.3) / 0.4), { w: 3, amp: 1.8, col: GRYD });
  items.forEach((it, i) => {
    const p = clamp((enterAmount(el, t) - 0.25 - i * 0.12) / 0.35);
    if (p <= 0) return;
    const y = h / 2 - 98 - i * rowH;
    ctx.save(); ctx.globalAlpha *= eo(p);
    ctx.translate(-w / 2 + 58, y + (1 - eo(p)) * 10);
    ctx.save(); ctx.scale(1.15, 1.15);
    inkPath(ctx, [[-16, -3], [-4, -15], [19, 15]], clamp((p - 0.1) / 0.8), { w: 4.6, amp: 1.1 });
    ctx.restore();
    ctx.restore();
    drawText(ctx, it, -w / 2 + 96, y + 10, 32, { align: 'left', prog: clamp((p - 0.2) / 0.6), seed: 40 + i * 3 });
  });
  ctx.restore();
}

/* ================= 流动笔记元素 (flow-note mode) =================
 * 一支笔在长纸上持续往下写: 文字逐字浮现, 名词旁贴真实 App 图标,
 * 名词之间用动态连线(曲线画出 + 流动光点)表现关系。
 * ---------------------------------------------------------------- */
function drawWLine(ctx, el, t) {
  const p = clamp((t - el.t) / (el.dur ?? 0.9));
  if (p <= 0) return;
  const text = el.text || '';
  const chars = [...text];
  const align = el.align || 'center';
  const col = el.col || INK;
  const f = el.f || 'ZK';
  let size = el.size || 44;
  // 真笔画写字前先量一遍：英文/空格多时按实测宽度收字号，避免顶出安全区
  if (size >= STROKE_MIN) {
    ctx.save(); ctx.font = `${el.weight || ''} ${size}px ${f}`;
    const tw = ctx.measureText(text).width;
    ctx.restore();
    if (tw > 848) size = Math.max(38, size * 848 / tw);
  }
  ctx.save();
  ctx.translate(el.x, el.y);
  // 关键词黄马克: 在指定字符区间写出后划过
  if (el.mark && chars.length) {
    ctx.save();
    ctx.font = `${size}px ${f}`;
    const widths = chars.map(c => ctx.measureText(c).width);
    const totalW = widths.reduce((a, b) => a + b, 0);
    const [a, b] = el.mark;
    const pre = widths.slice(0, a).reduce((x, y) => x + y, 0);
    const mw = widths.slice(a, b).reduce((x, y) => x + y, 0);
    const sx = align === 'center' ? -totalW / 2 + pre : (align === 'right' ? -totalW + pre : pre);
    markerRect(ctx, sx - 4, 6, mw + 8, size * 0.62, clamp((p - a / chars.length) / 0.16), YEL_SOFT, -1.2);
    ctx.restore();
  }
  // 标题级/重点句走真笔画：骨架路径一笔一笔写；小字仍用逐字浮现（快）
  if (size >= STROKE_MIN && el.stroke !== false) {
    drawStrokeText(ctx, text, 0, 0, size, { align, prog: p, col, f, weight: el.weight });
  } else {
    drawText(ctx, text, 0, 0, size, { align, prog: p, seed: el.seed || 9, col, f, jitter: true });
  }
  // 笔尖墨点: 沿行移动, 强化"正在写"的感觉
  if (p < 1 && chars.length && size < STROKE_MIN) {
    ctx.save();
    ctx.font = `${size}px ${f}`;
    const totalW = chars.map(c => ctx.measureText(c).width).reduce((a, b) => a + b, 0);
    const sx = align === 'center' ? -totalW / 2 : (align === 'right' ? -totalW : 0);
    const px = sx + totalW * p;
    ctx.globalCompositeOperation = 'multiply';
    ctx.fillStyle = 'rgba(217,154,11,0.55)';
    ctx.beginPath(); ctx.arc(px, -size * 0.34, 5.5, 0, TAU); ctx.fill();
    ctx.fillStyle = 'rgba(30,30,34,0.75)';
    ctx.beginPath(); ctx.arc(px, -size * 0.34, 2.4, 0, TAU); ctx.fill();
    ctx.restore();
  }
  ctx.restore();
}

function drawIcon(ctx, el, t) {
  const p = clamp((t - el.t) / (el.dur ?? 0.6));
  if (p <= 0) return;
  const e = backOut(p);
  const base = el.size || 150;
  const s = base * lerp(0.66, 1, e);
  ctx.save();
  ctx.translate(el.x, el.y);
  ctx.globalAlpha = eo(clamp(p * 1.8));
  ctx.rotate((el.rot || 0) * Math.PI / 180 * (1 - e * 0.6));
  // 手绘圈: 图标浮现后随笔圈出
  if (p > 0.3) {
    const r = base * 0.66;
    RESEED(el.seed || 21);
    const pts = [];
    for (let i = 0; i <= 30; i++) {
      const a = -0.6 + TAU * 1.06 * i / 30;
      pts.push([Math.cos(a) * r * rr(0.96, 1.05), Math.sin(a) * r * rr(0.96, 1.05)]);
    }
    inkPath(ctx, pts, clamp((p - 0.3) / 0.55), { w: 3.2, amp: 1.6, col: el.ring || YEL });
  }
  const im = IMG[el.src];
  if (im) {
    ctx.save(); ctx.imageSmoothingQuality = 'high';
    ctx.scale(1, -1);
    ctx.drawImage(im, -s / 2, -s / 2, s, s);
    ctx.restore();
  }
  ctx.restore();
  if (el.label && p > 0.45) {
    ctx.save(); ctx.translate(el.x, el.y + base * 0.62);
    drawText(ctx, el.label, 0, 0, el.labelSize || 30,
      { align: 'center', prog: clamp((p - 0.45) / 0.4), col: el.labelCol || INK2, f: 'ZK' });
    ctx.restore();
  }
}

function drawRel(ctx, el, t) {
  const p = clamp((t - el.t) / (el.dur ?? 0.9));
  if (p <= 0) return;
  const { x1, y1, x2, y2 } = el;
  const mx = (x1 + x2) / 2, my = (y1 + y2) / 2 + (el.curve || 0);
  const bez = u => [
    (1 - u) ** 2 * x1 + 2 * (1 - u) * u * mx + u * u * x2,
    (1 - u) ** 2 * y1 + 2 * (1 - u) * u * my + u * u * y2,
  ];
  const pts = []; for (let i = 0; i <= 28; i++) pts.push(bez(i / 28));
  const col = el.col || INK;
  // 曲线随笔画出
  inkPath(ctx, pts, p, { w: el.w || 3.6, amp: 1.5, col });
  // 箭头
  if (p > 0.78) {
    const ang = Math.atan2(y2 - my, x2 - mx);
    const hp = clamp((p - 0.78) / 0.22);
    for (const s of [1, -1]) {
      inkPath(ctx, [[x2, y2], [x2 - Math.cos(ang + s * 0.48) * 28, y2 - Math.sin(ang + s * 0.48) * 28]],
        hp, { w: el.w || 3.6, amp: 1, col });
    }
  }
  // 流动光点: 沿曲线循环, 表现"关系在流动"
  if (el.flow !== false && p >= 1) {
    const u = ((t - el.t - (el.dur ?? 0.9)) * (el.speed || 0.4)) % 1;
    const q = bez(u);
    ctx.save(); ctx.globalCompositeOperation = 'multiply';
    ctx.fillStyle = 'rgba(217,154,11,0.9)';
    ctx.beginPath(); ctx.arc(q[0], q[1], 7, 0, TAU); ctx.fill();
    ctx.restore();
  }
  // 关系标签
  if (el.label && p > 0.5) {
    const lx = mx, ly = my + (el.labelDy || 30);
    ctx.save();
    ctx.font = `${el.labelSize || 26}px ZK`;
    const tw = ctx.measureText(el.label).width;
    ctx.fillStyle = PL.paper;
    ctx.beginPath(); ctx.roundRect(lx - tw / 2 - 9, ly - 20, tw + 18, 40, 7); ctx.fill();
    ctx.globalAlpha *= 0.5;
    inkPath(ctx, roundRectPts(lx - tw / 2 - 9, ly - 20, tw + 18, 40, 7),
      clamp((p - 0.5) / 0.4), { w: 2, amp: 1, closed: true, col: GRYD });
    ctx.restore();
    ctx.save(); ctx.translate(lx, ly);
    drawText(ctx, el.label, 0, 0, el.labelSize || 26,
      { align: 'center', prog: clamp((p - 0.5) / 0.35), col: el.labelCol || PL.gold, f: 'ZK' });
    ctx.restore();
  }
}

function drawClip(ctx, el, t) {
  const p = clamp((t - el.t) / (el.dur ?? 0.8));
  if (p <= 0) return;
  const w = el.w, h = el.h;
  ctx.save();
  ctx.translate(el.x, el.y);
  ctx.globalAlpha = eo(clamp(p * 1.5));
  ctx.rotate((el.rot || 0) * Math.PI / 180);
  const sc = lerp(0.95, 1, backOut(p));
  ctx.scale(sc, sc);
  ctx.fillStyle = 'rgba(90,88,80,0.09)';
  ctx.beginPath(); ctx.roundRect(-w / 2 + 5, -h / 2 + 6, w, h, 3); ctx.fill();
  ctx.save();
  ctx.beginPath(); ctx.roundRect(-w / 2, -h / 2, w, h, 3); ctx.clip();
  ctx.fillStyle = '#F5F3ED'; ctx.fillRect(-w / 2, -h / 2, w, h);
  const im = IMG[el.src];
  if (im) {
    // crop=[x,y,w,h] 相对比例: 只取素材的一块区域铺满画面,
    // 用于整页截图(百科/文档)放大后依然能看清正文, 而不是整页缩到看不清。
    const cr = el.crop;
    if (cr) {
      ctx.save(); ctx.imageSmoothingQuality = 'high';
      ctx.translate(0, 0); ctx.scale(1, -1);      // 同 drawContain: 世界 y 朝上, 先翻回来
      ctx.drawImage(im,
        cr[0] * im.width, cr[1] * im.height, cr[2] * im.width, cr[3] * im.height,
        -w / 2, -h / 2, w, h);
      ctx.restore();
    } else {
      drawContain(ctx, im, -w / 2, -h / 2, w, h);
    }
  }
  ctx.restore();
  ctx.globalAlpha *= 0.62;
  inkPath(ctx, roundRectPts(-w / 2, -h / 2, w, h, 3), clamp(p * 1.2),
    { w: 2, amp: 1, closed: true, col: '#5B5852' });
  ctx.restore();
  // 圈注: 镜头推近时, 像做笔记一样在素材上划荧光笔 / 圈重点 / 手写批注
  // 坐标用素材内的相对比例 (fx,fy 从左上角算), 与图片分辨率无关。
  drawClipMarks(ctx, el, t, w, h, sc);
  if (el.cap && p > 0.6) {
    ctx.save(); ctx.translate(el.x, el.y + h / 2 + 36);
    drawText(ctx, el.cap, 0, 0, 24, { align: 'center', prog: clamp((p - 0.6) / 0.3), col: INK2, f: 'ZK' });
    ctx.restore();
  }
}

/* ---------------- 圈注（clip / window 共用） ---------------- */
function drawClipMarks(ctx, el, t, w, h, sc) {
  // 圈注只在镜头推近时可见: 缩回全景后, 密密麻麻的小圈会变成一团糊, 不如隐去。
  const zA = clamp((CUR_ZOOM - 1.25) / 0.3);
  if (!el.marks || !el.marks.length || zA <= 0.01) return;
  ctx.save();
  ctx.globalAlpha *= zA;
  ctx.translate(el.x, el.y);
  ctx.rotate((el.rot || 0) * Math.PI / 180);
  ctx.scale(sc * (1 + (el.markZoom || 0)), sc * (1 + (el.markZoom || 0)));
  for (const m of el.marks) {
    const mp = clamp((t - m.t) / (m.dur ?? 0.55));
    if (mp <= 0) continue;
    const cx = (m.fx - 0.5) * w, cy = (0.5 - m.fy) * h;
    if (m.kind === 'hl') {
      const bw = (m.fw ?? 0.4) * w, bh = (m.fh ?? 0.1) * h;
      ctx.save();
      ctx.globalCompositeOperation = 'multiply';   // 叠在截图上, 压暗文字但不遮字
      markerRect(ctx, cx - bw / 2, cy, bw, bh, mp, m.col || 'rgba(255,208,45,0.62)', m.ang ?? -1.2);
      ctx.restore();
    } else if (m.kind === 'circle') {
      const rx = (m.fw ?? 0.3) * w / 2, ry = (m.fh ?? 0.12) * h / 2;
      RESEED(m.seed || 71);
      const pts = [], n = 46, a0 = m.a0 ?? -2.3;
      for (let i = 0; i <= n; i++) {
        const a = a0 + TAU * (m.turns ?? 1.1) * i / n;
        pts.push([cx + Math.cos(a) * rx * rr(0.93, 1.08), cy + Math.sin(a) * ry * rr(0.9, 1.1)]);
      }
      inkPath(ctx, pts, mp, { w: m.w || 2.8, amp: 1.9, col: m.col || PL.gold });
    } else if (m.kind === 'box') {
      // 手绘方框: 圈 UI 区域比椭圆更贴合, 起笔收笔略有出头
      const bw = (m.fw ?? 0.6) * w, bh = (m.fh ?? 0.2) * h;
      const r = m.r ?? 12;
      const pts = roundRectPts(cx - bw / 2, cy - bh / 2, bw, bh, r);
      inkPath(ctx, pts, mp, { w: m.w || 2.8, amp: 1.05, closed: true, col: m.col || PL.gold });
    } else if (m.kind === 'arrow') {
      const x2 = (m.fx2 - 0.5) * w, y2 = (0.5 - m.fy2) * h;
      const mx = (cx + x2) / 2 + (m.curve ?? 0), my = (cy + y2) / 2 + (m.curve ?? 0);
      const pts = [];
      for (let i = 0; i <= 24; i++) {
        const u = i / 24;
        pts.push([(1 - u) ** 2 * cx + 2 * (1 - u) * u * mx + u * u * x2,
                  (1 - u) ** 2 * cy + 2 * (1 - u) * u * my + u * u * y2]);
      }
      inkPath(ctx, pts, mp, { w: m.w || 2.8, amp: 1.3, col: m.col || PL.gold });
      const ang = Math.atan2(y2 - my, x2 - mx);
      for (const s of [1, -1]) {
        inkPath(ctx, [[x2, y2], [x2 - Math.cos(ang + s * 0.5) * 20, y2 - Math.sin(ang + s * 0.5) * 20]],
          clamp((mp - 0.82) / 0.18), { w: m.w || 2.8, amp: 1, col: m.col || PL.gold });
      }
    } else if (m.kind === 'note') {
      ctx.save(); ctx.translate(cx, cy);
      drawText(ctx, m.text, 0, 0, m.size || 30,
        { align: m.align || 'left', prog: mp, col: m.col || PL.gold, f: 'ZK', seed: m.seed || 73 });
      ctx.restore();
    } else if (m.kind === 'stamp') {
      // 盖章：1.65 -> 1 的砸下 + 轻微回弹，纸面留一圈压痕
      const e = backOut(clamp(mp / 0.55));
      const rw = (m.fw ?? 0.46) * w, rh = (m.fh ?? 0.16) * h;
      ctx.save();
      ctx.translate(cx, cy); ctx.rotate((m.rot ?? -11) * Math.PI / 180);
      ctx.scale(lerp(1.65, 1, e), lerp(1.65, 1, e));
      ctx.globalAlpha *= clamp(mp * 3);
      ctx.strokeStyle = m.col || '#C0392B'; ctx.fillStyle = m.col || '#C0392B';
      ctx.lineWidth = Math.max(2.6, rh * 0.055);
      ctx.beginPath(); ctx.roundRect(-rw / 2, -rh / 2, rw, rh, 8); ctx.stroke();
      ctx.lineWidth = Math.max(1.6, rh * 0.030);
      ctx.beginPath(); ctx.roundRect(-rw / 2 + 7, -rh / 2 + 7, rw - 14, rh - 14, 5); ctx.stroke();
      ctx.globalAlpha *= 0.94;
      const ascii = /^[\x00-\x7F]+$/.test(m.text || '');
      drawText(ctx, m.text, 0, -rh * 0.22, m.size || rh * 0.58,
        { align: 'center', prog: clamp((mp - 0.2) / 0.5), col: m.col || '#C0392B',
          weight: 'bold', f: ascii ? 'PH' : 'ZK', jitter: false });
      ctx.restore();
      // 压痕
      ctx.save(); ctx.globalAlpha *= 0.18 * clamp((mp - 0.5) / 0.5);
      ctx.strokeStyle = '#2B2B30'; ctx.lineWidth = 1.2;
      ctx.beginPath(); ctx.roundRect(cx - rw / 2 + 3, cy - rh / 2 - 3, rw, rh, 8); ctx.stroke();
      ctx.restore();
    }
  }
  ctx.restore();
}

/* ================= v2 海报层：更形象的元素 =================
 * banner / flow / window / compare / meter / tags + 真笔画标题
 * 全部由 note.json 驱动，不需要手写 HTML；每个元素自带 w/h，几何检查照旧。
 * ---------------------------------------------------------------- */

// 真·笔画写字（顺序来自 lemo sketchnote 的 textDraw）：
// 字体负责字形，骨架负责笔顺；按笔画总长度顺序写，单字写完才进下一字。
// 行内先按骨架总长度分时间，抬笔处留 0.10em 的停顿；小字不再整字淡入。
const GLYPHS = () => (FILM && FILM.glyphs) || null;
const PEN_CACHE = new Map();

function polyLen(pts) {
  let L = 0;
  for (let i = 1; i < pts.length; i++) L += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
  return L;
}

// 版面缓存：同一行字每帧都重算骨架会拖慢 1080p，按「字号+对齐+文本」缓存。
function penLayout(text, size, align, seed, jitter) {
  const key = `${size}|${align}|${seed}|${jitter ? 1 : 0}|${text}`;
  const hit = PEN_CACHE.get(key);
  if (hit) return hit;
  const G = GLYPHS();
  ctx.save(); ctx.font = `${size}px ZK`;
  const chars = [...text], items = [];
  let x = 0, L = 0;
  for (let i = 0; i < chars.length; i++) {
    const ch = chars[i];
    const cw = ctx.measureText(ch).width;
    const j = jitter === false ? { dx: 0, dy: 0, rot: 0 } : charJitter(seed, i);
    const sk = ((G && G.g && G.g[ch]) || []).map(st => {
      const P = [];
      for (let k = 0; k < st.length; k += 2) P.push([st[k] * size, st[k + 1] * size]);
      return P;
    });
    const lens = sk.map(polyLen);
    // 每个字之间留一点抬笔时间；没有骨架的字符快速掠过，但不淡入。
    const len = lens.reduce((a, b) => a + b, 0) + (sk.length ? size * 0.10 : size * 0.16);
    items.push({ ch, ox: x, cw, sk, lens, len, L0: L,
                 dx: j.dx * 0.6, dy: j.dy * 0.6, rot: j.rot * 0.6 });
    L += len; x += cw;
  }
  ctx.restore();
  const T = { items, L, x, align };
  if (PEN_CACHE.size > 240) PEN_CACHE.clear();
  PEN_CACHE.set(key, T);
  return T;
}

let _STC = null, _STM = null;
function _stCanvas() {
  if (!_STC) { _STC = document.createElement('canvas'); _STC.width = 512; _STC.height = 256; }
  return _STC;
}
function _stMask() {
  if (!_STM) { _STM = document.createElement('canvas'); _STM.width = 512; _STM.height = 256; }
  return _STM;
}

function drawStrokeText(ctx, text, x, y, size, o = {}) {
  const prog = o.prog ?? 1;
  if (prog <= 0 || !text) return;
  const align = o.align || 'left';
  const col = o.col || INK;
  const weight = o.weight || '';
  const jitter = o.jitter !== false;
  const T = penLayout(text, size, align, o.seed || 7, jitter);
  const sx = align === 'center' ? -T.x / 2 : align === 'right' ? -T.x : 0;
  const target = prog * T.L;
  const G = GLYPHS();
  const off = _stCanvas(), g = off.getContext('2d');
  const maskW = Math.max(1.4, ((G && G.hw) || 0.05) * size * 2.6 + 1.2);
  const trailW = Math.max(1.1, size * 0.028);

  for (const C of T.items) {
    if (C.L0 >= target && C.sk.length) break;
    const part = Math.min(C.len, target - C.L0);
    if (part <= 0) break;
    const full = part >= C.len - 0.001;
    const tx = x + sx + C.ox + C.dx, ty = y + C.dy;

    if (full) {
      ctx.save();
      ctx.translate(tx, ty); ctx.rotate(C.rot); ctx.scale(1, -1);
      ctx.font = `${weight} ${size}px ZK`; ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
      ctx.fillStyle = col; ctx.fillText(C.ch, 0, 0);
      ctx.restore();
      continue;
    }

    // 1) 当前字先画到离屏，沿骨架加粗的笔画只露出笔已经走过的那一段
    const W = Math.min(off.width, Math.ceil(C.cw + size * 0.18));
    const H = Math.min(off.height, Math.ceil(size * 1.85));
    const base = Math.min(H - size * 0.28, size * 1.28);
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.globalCompositeOperation = 'source-over';
    g.clearRect(0, 0, off.width, off.height);
    g.font = `${weight} ${size}px ZK`;
    g.textAlign = 'left'; g.textBaseline = 'alphabetic';
    g.fillStyle = col;
    g.fillText(C.ch, 0, base);

    g.globalCompositeOperation = 'destination-in';
    g.lineCap = 'round'; g.lineJoin = 'round';
    g.lineWidth = maskW; g.strokeStyle = '#000';
    let left = part;
    g.beginPath();
    let px = 0, py = 0;
    if (C.sk.length) {
      for (let si = 0; si < C.sk.length && left > 0; si++) {
        const P = C.sk[si];
        if (!P.length) continue;
        g.moveTo(P[0][0], base + P[0][1]);
        px = P[0][0]; py = P[0][1];
        for (let k = 1; k < P.length && left > 0; k++) {
          const a = P[k - 1], b = P[k];
          const d = Math.hypot(b[0] - a[0], b[1] - a[1]);
          if (d <= left) {
            g.lineTo(b[0], base + b[1]); left -= d; px = b[0]; py = b[1];
          } else {
            const u = left / (d || 1);
            px = a[0] + (b[0] - a[0]) * u; py = a[1] + (b[1] - a[1]) * u;
            g.lineTo(px, base + py); left = 0;
          }
        }
        left -= size * 0.10;   // 抬笔停顿，下一笔从下一段起笔
      }
    } else {
      // 没有字模的字符：从左到右擦出，仍不是整字淡入
      g.fillRect(0, base - size * 1.02, Math.max(1, C.cw * (part / C.len)), size * 1.34);
    }
    g.stroke();
    g.globalCompositeOperation = 'source-over';

    // 2) 把当前字贴回主画布
    ctx.save();
    ctx.translate(tx, ty); ctx.rotate(C.rot); ctx.scale(1, -1);
    ctx.drawImage(off, 0, 0, W, H, 0, -base, W, H);
    ctx.restore();

    // 3) 笔尖先行：沿骨架再压一条细墨线，让「笔在走」看得见
    ctx.save();
    ctx.translate(tx, ty); ctx.rotate(C.rot); ctx.scale(1, -1);
    ctx.strokeStyle = col; ctx.globalAlpha *= 0.78;
    ctx.lineWidth = trailW; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    let l2 = part;
    ctx.beginPath();
    if (C.sk.length) {
      let ex = 0, ey = 0;
      for (const P of C.sk) {
        if (l2 <= 0 || !P.length) break;
        ctx.moveTo(P[0][0], P[0][1]); ex = P[0][0]; ey = P[0][1];
        for (let k = 1; k < P.length && l2 > 0; k++) {
          const a = P[k - 1], b = P[k];
          const d = Math.hypot(b[0] - a[0], b[1] - a[1]);
          if (d <= l2) { ctx.lineTo(b[0], b[1]); l2 -= d; ex = b[0]; ey = b[1]; }
          else {
            const u = l2 / (d || 1);
            ex = a[0] + (b[0] - a[0]) * u; ey = a[1] + (b[1] - a[1]) * u;
            ctx.lineTo(ex, ey); l2 = 0;
          }
        }
        l2 -= size * 0.10;
      }
      ctx.stroke();
      // 笔尖：小墨点 + 一点冷高光
      ctx.globalAlpha = 1;
      ctx.fillStyle = '#222226';
      ctx.beginPath(); ctx.arc(ex, ey, Math.max(1.8, size * 0.030), 0, TAU); ctx.fill();
      ctx.fillStyle = 'rgba(255,255,255,0.55)';
      ctx.beginPath(); ctx.arc(ex - size * 0.006, ey - size * 0.007, Math.max(0.7, size * 0.010), 0, TAU); ctx.fill();
    } else {
      const ex = C.cw * (part / C.len);
      ctx.strokeStyle = col; ctx.globalAlpha *= 0.55;
      ctx.beginPath(); ctx.moveTo(0, -size * 0.34); ctx.lineTo(ex, -size * 0.34); ctx.stroke();
      ctx.globalAlpha = 1; ctx.fillStyle = '#222226';
      ctx.beginPath(); ctx.arc(ex, -size * 0.34, Math.max(1.6, size * 0.026), 0, TAU); ctx.fill();
    }
    ctx.restore();
  }
}

// 撕纸边：上下边缘带随机齿口，左右是直边
function tornPts(w, h, seed, jag = 7, amp = 5) {
  RESEED(seed || 7);
  const pts = [], N = Math.max(6, Math.round(w / 46));
  pts.push([-w / 2, -h / 2]);
  for (let i = 1; i <= N; i++) pts.push([-w / 2 + w * i / N, -h / 2 + rr(-amp, amp) * (i % 2 ? 1 : 0.4)]);
  pts.push([w / 2, -h / 2]);
  pts.push([w / 2 + rr(-jag, jag), 0]);
  pts.push([w / 2, h / 2]);
  for (let i = N - 1; i >= 0; i--) pts.push([-w / 2 + w * i / N, h / 2 + rr(-amp, amp) * (i % 2 ? 1 : 0.4)]);
  pts.push([-w / 2 + rr(-jag, jag), 0]);
  return pts;
}

/* ===== lemo 模板组件（只借构图，不复制 demo 内容） ===== */
function pathPoly(ctx, pts) {
  ctx.beginPath();
  pts.forEach((q, i) => i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]));
  ctx.closePath();
}
function ribbonBodyPts(cx, cy, w, h, arc = 2.5) {
  const pts = [], N = 36;
  for (let i = 0; i <= N; i++) { const u = i / N; pts.push([cx - w / 2 + w * u, cy + h / 2 - arc * Math.sin(Math.PI * u)]); }
  for (let i = N; i >= 0; i--) { const u = i / N; pts.push([cx - w / 2 + w * u, cy - h / 2 + arc * Math.sin(Math.PI * u)]); }
  return pts;
}
function ribbonTailPts(cx, cy, w, th, sd, tl) {
  const xe = cx + sd * w / 2;
  // 飘带是横幅中线上的横条，不是整块三角；V 口在远端
  return [
    [xe - sd * 10, cy + th / 2],
    [xe + sd * tl, cy + th / 2],
    [xe + sd * (tl - th * 0.45), cy],
    [xe + sd * tl, cy - th / 2],
    [xe - sd * 10, cy - th / 2],
  ];
}
// 纸白横幅 + 两条灰色折角飘带；lemo sketchnote ribbon() 的同构
function drawLemoRibbon(ctx, cx, cy, w, h, prog) {
  const fp = clamp(prog);
  if (fp <= 0) return;
  const arc = 2.5, th = Math.min(120, h * 0.46), tl = Math.max(34, Math.min(104, 440 - w / 2 - 8));
  ctx.save();
  // 阴影：纸面右下，灰马克笔
  ctx.save(); ctx.globalAlpha *= 0.30 * clamp(fp * 2); ctx.fillStyle = '#4F4D55';
  const sh = ribbonBodyPts(cx + 9, cy - 11, w, h, arc);
  pathPoly(ctx, sh); ctx.fill(); ctx.restore();
  // 两条飘带：先灰底，再斜纹，再墨线
  for (const sd of [-1, 1]) {
    const tp = ribbonTailPts(cx, cy, w, th, sd, tl);
    ctx.save();
    ctx.globalAlpha *= clamp((fp - 0.05) / 0.55);
    ctx.fillStyle = '#D8D5CB'; pathPoly(ctx, tp); ctx.fill();
    ctx.globalAlpha *= 0.42; ctx.strokeStyle = '#8E8B82'; ctx.lineWidth = 1.8;
    for (let k = -2; k <= 2; k++) {
      const yy = cy + k * th * 0.18;
      ctx.beginPath();
      ctx.moveTo(cx + sd * (w / 2 - 8), yy);
      ctx.lineTo(cx + sd * (w / 2 + tl - 8), yy + sd * 3);
      ctx.stroke();
    }
    ctx.restore();
    inkPath(ctx, tp, clamp((fp - 0.10) / 0.65), { w: 2.8, amp: 1.0, closed: true, col: '#2A2A2E' });
    // 折角：横幅边缘的竖向暗面
    const fold = [[cx + sd * w / 2, cy + th / 2], [cx + sd * w / 2, cy - th / 2], [cx + sd * (w / 2 - 10), cy + th / 2]];
    ctx.save(); ctx.globalAlpha *= 0.30; ctx.fillStyle = '#7D7A72'; pathPoly(ctx, fold); ctx.fill(); ctx.restore();
  }
  // 横幅纸面
  const bp = ribbonBodyPts(cx, cy, w, h, arc);
  ctx.save();
  ctx.globalAlpha *= clamp((fp - 0.18) / 0.20);
  ctx.fillStyle = '#FBFAF4'; pathPoly(ctx, bp); ctx.fill();
  ctx.restore();
  inkPath(ctx, bp, clamp((fp - 0.20) / 0.75), { w: 3.2, amp: 1.1, closed: true, col: '#252529' });
  // 内圈一条很细的复描，像手画框时的第二遍
  ctx.save(); ctx.globalAlpha *= 0.30;
  inkPath(ctx, ribbonBodyPts(cx, cy - 3, w - 8, h - 8, arc), clamp((fp - 0.55) / 0.45),
    { w: 1.2, amp: 0.7, closed: true, col: '#4A4A50' });
  ctx.restore();
  ctx.restore();
}

// lemo box：圆角纸卡 + 右下灰影 + 手绘墨线
function drawLemoCard(ctx, w, h, prog, fill = '#FFFDF6', r = 10) {
  const p = clamp(prog);
  if (p <= 0) return;
  const pts = roundRectPts(-w / 2, -h / 2, w, h, r);
  ctx.save(); ctx.globalAlpha *= 0.16; ctx.fillStyle = '#4F4D55';
  pathPoly(ctx, pts.map(q => [q[0] + 5, q[1] - 7])); ctx.fill(); ctx.restore();
  ctx.save(); ctx.globalAlpha *= clamp(p * 2.2); ctx.fillStyle = fill; pathPoly(ctx, pts); ctx.fill(); ctx.restore();
  inkPath(ctx, pts, p, { w: 2.8, amp: 1.2, closed: true, col: '#303034' });
}

// lemo sketchnote fatArrow：黄箭头 + 墨线 + 灰影
function drawLemoFatArrow(ctx, x1, x2, y, prog) {
  const p = clamp(prog);
  if (p <= 0 || x2 - x1 < 18) return;
  const h = 26, hh = 32, hl = Math.min(28, (x2 - x1) * 0.38);
  const pts = [[x1, y - h / 2], [x2 - hl, y - h / 2], [x2 - hl, y - hh], [x2, y],
               [x2 - hl, y + hh], [x2 - hl, y + h / 2], [x1, y + h / 2]];
  ctx.save(); ctx.globalAlpha *= 0.15; ctx.fillStyle = '#4F4D55';
  pathPoly(ctx, pts.map(q => [q[0] + 4, q[1] - 5])); ctx.fill(); ctx.restore();
  ctx.save(); ctx.globalAlpha *= clamp(p * 2.0); ctx.fillStyle = YEL; pathPoly(ctx, pts); ctx.fill(); ctx.restore();
  inkPath(ctx, pts, p, { w: 2.6, amp: 0.9, closed: true, col: '#2A2A2E' });
}

function drawHero(ctx, el, t) {
  // 开场大标题：lemo sketchnote 的 ribbon banner，标题用整条文案的总结句。
  const p = clamp((t - el.t) / (el.dur ?? 2.8));
  if (p <= 0) return;
  const lines = el.lines && el.lines.length ? el.lines : [el.text || ''];
  const size = el.size || 92;
  const gap = size * 1.06;
  ctx.save(); ctx.font = `bold ${size}px ZK`;
  let widest = 1;
  for (const s of lines) widest = Math.max(widest, ctx.measureText(s).width);
  ctx.restore();
  // 标题外加框，字号按「框内宽 700」自缩，末字不贴边
  const fs = Math.max(40, Math.min(size, size * 700 / Math.max(1, widest)));
  const yc = (el.y ?? 0) - 38;   // 标题整体上提，给下一行留呼吸
  const yTop = yc + (lines.length - 1) * gap / 2;
  const yLast = yTop - (lines.length - 1) * gap;
  const blockTop = yTop + fs * 0.76;
  const blockBot = yLast - fs * 0.30;
  const frameH = (blockTop - blockBot) + 76;
  const frameW = Math.min(780, Math.max(620, widest * (fs / size) + 92));
  const frameCy = (blockTop + blockBot) / 2;
  const frameTop = frameCy + frameH / 2;
  const frameX = el.x;

  if (el.frame !== 'none') {
    drawLemoRibbon(ctx, frameX, frameCy, frameW, frameH, clamp(p / 0.24));
    // 小引题：贴在横幅上沿的黄色纸标签（不是淡入）
    if (el.sub) {
      const kw = measure(ctx, el.sub, 26, 'ZK') + 30;
      const ky = frameTop - 16;
      ctx.save();
      ctx.translate(frameX - frameW / 2 + 44 + kw / 2, ky);
      ctx.rotate(-0.035);
      drawLemoCard(ctx, kw, 38, clamp((p - 0.13) / 0.10), '#FFE59B', 5);
      drawText(ctx, el.sub, 0, -9, 26, { align: 'center', prog: clamp((p - 0.15) / 0.10), f: 'ZK', col: '#3A3833' });
      ctx.restore();
    }
  } else if (el.sub) {
    ctx.save(); ctx.translate(el.x, frameTop + 22);
    drawText(ctx, el.sub, 0, 0, 28, { align: 'center', prog: clamp(p / 0.14), col: '#55555C', f: 'ZK' });
    ctx.restore();
  }

  // 两行标题：一行写完再下一行；每行按自身字数分进度
  const totalChars = Math.max(1, lines.reduce((a, s) => a + [...s].length, 0));
  let done = 0;
  for (let li = 0; li < lines.length; li++) {
    const s = lines[li], n = Math.max(1, [...s].length);
    const a = 0.15 + 0.61 * (done / totalChars), b = 0.15 + 0.61 * ((done + n) / totalChars);
    done += n;
    const lp = clamp((p - a) / Math.max(0.08, b - a));
    const y = yTop - li * gap;
    // 黄马克笔：最后一行字写完后从中间刷开
    if (li === lines.length - 1) {
      ctx.save();
      ctx.font = `${fs}px ZK`;
      const tw = ctx.measureText(s).width;
      const mx = el.x - tw / 2;
      markerRect(ctx, mx - fs * 0.06, y + fs * 0.09, tw + fs * 0.12, fs * 0.54,
        clamp((p - 0.80) / 0.16), 'rgba(255,206,45,0.58)', -0.8);
      ctx.restore();
    }
    drawStrokeText(ctx, s, el.x, y, fs,
      { align: 'center', prog: lp, col: '#1A1A1E', weight: 'bold', seed: 17 + li * 31 });
  }
}

function drawBanner(ctx, el, t) {
  if (el.plain) { drawHero(ctx, el, t); return; }
  const p = clamp((t - el.t) / (el.dur ?? 1.15));
  if (p <= 0) return;
  const w = el.w, h = el.h;
  const rev = eo(clamp(p / 0.32));
  const pad = 26;
  ctx.save();
  ctx.translate(el.x, el.y);
  ctx.rotate((el.rot || 0) * Math.PI / 180);
  // 阴影
  ctx.save(); ctx.globalAlpha *= 0.30; ctx.fillStyle = '#50505C';
  ctx.translate(10, 12);
  ctx.beginPath();
  const sp = tornPts(w, h, (el.seed || 9) + 5);
  sp.forEach((q, i) => i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]));
  ctx.closePath(); ctx.fill();
  ctx.restore();
  // 黄色色块：从左往右刷出来
  ctx.save();
  ctx.beginPath(); ctx.rect(-w / 2 - 12, -h / 2 - 12, (w + 24) * rev, h + 24); ctx.clip();
  const pts = tornPts(w, h, el.seed || 9);
  ctx.fillStyle = el.fill || '#FFCB1F';
  ctx.beginPath(); pts.forEach((q, i) => i ? ctx.lineTo(q[0], q[1]) : ctx.moveTo(q[0], q[1]));
  ctx.closePath(); ctx.fill();
  // 马克笔痕：几道更亮的横条
  ctx.save(); ctx.globalCompositeOperation = 'multiply'; ctx.globalAlpha *= 0.16; ctx.fillStyle = '#fff';
  for (let i = 0; i < 3; i++) ctx.fillRect(-w / 2, -h / 2 + 8 + i * (h / 3), w, 2.2);
  ctx.restore();
  ctx.restore();
  // 手绘粗边
  ctx.globalAlpha *= 0.9;
  inkPath(ctx, tornPts(w, h, (el.seed || 9) + 1), clamp((p - 0.12) / 0.45), { w: 3.4, amp: 1.2, closed: true, col: '#2B2B30' });
  ctx.restore();

  // 编号圆章（01/02/03）在色块左侧
  const nTxt = el.n == null ? '' : String(el.n).padStart(2, '0');
  let textX = 0, avail = w - pad * 2;
  if (nTxt) {
    const nx = -w / 2 + 78;
    const r = Math.min(h * 0.30, 46);
    ctx.save(); ctx.translate(el.x, el.y); ctx.rotate((el.rot || 0) * Math.PI / 180);
    ctx.globalAlpha *= eo(clamp((p - 0.18) / 0.3));
    ctx.fillStyle = '#FFFDF6'; ctx.beginPath(); ctx.arc(nx, 0, r, 0, TAU); ctx.fill();
    ctx.strokeStyle = '#2B2B30'; ctx.lineWidth = 3.2; ctx.beginPath();
    RESEED((el.seed || 9) + 40);
    for (let i = 0; i <= 40; i++) {
      const a = TAU * i / 40, rr2 = r * (1 + rr(-0.02, 0.02));
      i ? ctx.lineTo(nx + Math.cos(a) * rr2, Math.sin(a) * rr2) : ctx.moveTo(nx + Math.cos(a) * rr2, Math.sin(a) * rr2);
    }
    ctx.stroke();
    ctx.save(); ctx.translate(nx, 0);
    drawText(ctx, nTxt, 0, 0, r * 1.02, { align: 'center', prog: clamp((p - 0.25) / 0.4), col: '#2B2B30', weight: 'bold' });
    ctx.restore(); ctx.restore();
    textX = 46; avail = w - 78 - 36 - pad;
  }

  // 标题：真笔画逐字写（先按可用宽度缩字号，绝不顶出色块）
  const size = el.size || 62;
  ctx.save(); ctx.font = `bold ${size}px ZK`;
  const tw = ctx.measureText(el.text).width;
  ctx.restore();
  const avail2 = w - (nTxt ? 150 : 46);
  const fs = Math.max(30, Math.min(size, size * (avail2 - 52) / Math.max(1, tw)));
  const sub = el.sub;
  const ty = sub ? h * 0.10 : -fs * 0.30;
  drawStrokeText(ctx, el.text, el.x + textX, el.y + ty, fs,
    { align: 'center', prog: clamp((p - 0.26) / 0.62), col: '#1B1B1F', weight: 'bold' });
  if (sub) {
    ctx.save(); ctx.translate(el.x + textX, el.y - h * 0.27);
    drawText(ctx, sub, 0, 0, 26, { align: 'center', prog: clamp((p - 0.6) / 0.35), col: '#3B3B40' });
    ctx.restore();
  }
}

function drawFlow(ctx, el, t) {
  const p = clamp((t - el.t) / (el.dur ?? 1.1));
  if (p <= 0) return;
  const items = el.items || [];
  const n = items.length;
  if (!n) return;
  const w = el.w, size = el.size || 27;
  const gap = el.gap || 54;
  ctx.save();
  ctx.font = `${size}px ZK`;
  const tw = items.map(s => ctx.measureText(s).width);
  ctx.restore();
  const raw = tw.map(x => Math.max(126, Math.min(300, x + 46)));
  const total = raw.reduce((a, b) => a + b, 0) + gap * (n - 1);
  const k = Math.min(1, w / total);
  const widths = raw.map(x => x * k);
  const gw = gap * k;
  let cx = -w / 2;
  ctx.save();
  ctx.translate(el.x, el.y);
  for (let i = 0; i < n; i++) {
    const bw = widths[i], bh = 68;
    const pi = clamp((p - i * 0.11) / 0.46);
    if (pi <= 0) break;
    const e = backOut(pi);
    const cxx = cx + bw / 2;
    ctx.save();
    ctx.globalAlpha *= eo(clamp(pi * 1.5));
    ctx.translate(cxx, (1 - e) * -10); ctx.scale(lerp(0.92, 1, e), lerp(0.92, 1, e));
    // lemo box 芯片：纸卡 + 灰影 + 手绘墨线
    drawLemoCard(ctx, bw, bh, clamp(pi * 1.35), i % 2 ? '#FFFDF6' : '#FFF8E4', 9);
    drawText(ctx, items[i], 0, -size * 0.34, size,
      { align: 'center', prog: clamp((pi - 0.18) / 0.55), col: '#1B1B1F', f: 'ZK' });
    ctx.restore();
    // lemo fatArrow：四头黄箭头替换原来的细箭头
    if (i < n - 1) {
      const pa = clamp((p - (i + 1) * 0.11) / 0.30);
      if (pa > 0) drawLemoFatArrow(ctx, cx + bw + gw * 0.16, cx + bw + gw * 0.84, 0, pa);
    }
    cx += bw + gw;
  }
  ctx.restore();
  if (el.label) {
    ctx.save(); ctx.translate(el.x, el.y + el.h / 2 - 12);
    drawText(ctx, el.label, 0, 0, 24, { align: 'center', prog: clamp((p - 0.75) / 0.25), col: INK2, f: 'ZK' });
    ctx.restore();
  }
}

function drawWindow(ctx, el, t) {
  const p = clamp((t - el.t) / (el.dur ?? 0.85));
  if (p <= 0) return;
  const w = el.w, h = el.h, bar = el.bar || 46;
  const e = backOut(p);
  ctx.save();
  ctx.translate(el.x, el.y);
  ctx.globalAlpha *= eo(clamp(p * 1.6));
  ctx.rotate((el.rot || 0) * Math.PI / 180);
  ctx.scale(lerp(0.94, 1, e), lerp(0.94, 1, e));
  // 多窗口堆叠：后面的窗只画标题条+缩略图，错位垫在下面
  const stack = el.stack || [];
  for (let i = stack.length - 1; i >= 0; i--) {
    const off = stack[i] || {};
    const dx = off.dx ?? -(26 * (stack.length - i)), dy = off.dy ?? (20 * (stack.length - i));
    ctx.save(); ctx.globalAlpha *= 0.55 + 0.15 * (stack.length - i);
    ctx.translate(dx, dy);
    drawWinBox(ctx, w * 0.96, h * 0.96, bar, el.url, IMG[off.src] || null, off.crop, '#E9E6DD');
    ctx.restore();
  }
  drawWinBox(ctx, w, h, bar, el.url, IMG[el.src], el.crop, '#FFFDF7');
  ctx.restore();
  drawClipMarks(ctx, el, t, w, h, 1);
  if (el.cap) {
    ctx.save(); ctx.translate(el.x, el.y - h / 2 - 58);
    drawText(ctx, el.cap, 0, 0, 23, { align: 'center', prog: clamp((p - 0.55) / 0.4), col: INK2, f: 'ZK' });
    ctx.restore();
  }
}

function drawWinBox(ctx, w, h, bar, url, im, crop, bodyCol) {
  // 阴影
  ctx.save(); ctx.globalAlpha *= 0.26; ctx.fillStyle = '#4B4B55';
  ctx.beginPath(); ctx.roundRect(-w / 2 + 8, -h / 2 - 10, w, h, 8); ctx.fill(); ctx.restore();
  // 机身
  ctx.fillStyle = bodyCol || '#FFFDF7';
  ctx.beginPath(); ctx.roundRect(-w / 2, -h / 2, w, h, 7); ctx.fill();
  // 标题条
  ctx.fillStyle = '#EFEDE6';
  ctx.beginPath(); ctx.roundRect(-w / 2, h / 2 - bar, w, bar, 7); ctx.fill();
  ctx.fillStyle = '#EFEDE6'; ctx.fillRect(-w / 2, h / 2 - bar, w, 1);
  // 三个圆点
  const dotY = h / 2 - bar / 2, r0 = Math.min(7, bar * 0.12);
  for (const [i, c] of [['#FF5F57'], ['#FEBC2E'], ['#28C840']]) {
    ctx.fillStyle = c;
    ctx.beginPath(); ctx.arc(-w / 2 + 22 + i * (r0 * 2.6), dotY, r0, 0, TAU); ctx.fill();
  }
  // 地址：灰字居中，不再画一个会压住圆点的白胶囊
  if (url) {
    ctx.save(); ctx.translate(0, dotY - bar * 0.07);
    drawText(ctx, url, 0, 0, Math.max(14, bar * 0.22),
      { align: 'center', prog: 1, col: '#6B6B70', f: 'PH', jitter: false });
    ctx.restore();
  }
  // 画面
  ctx.save();
  ctx.beginPath(); ctx.roundRect(-w / 2 + 2, -h / 2 + 2, w - 4, h - bar - 3, 4); ctx.clip();
  ctx.fillStyle = '#F6F4EE'; ctx.fillRect(-w / 2, -h / 2, w, h - bar);
  if (im) {
    ctx.save(); ctx.imageSmoothingQuality = 'high'; ctx.scale(1, -1);
    const iw = im.width, ih = im.height;
    if (crop) ctx.drawImage(im, crop[0] * iw, crop[1] * ih, crop[2] * iw, crop[3] * ih, -w / 2, -h / 2 + bar, w, h - bar);
    else {
      const s = Math.min(w / iw, (h - bar) / ih);
      ctx.drawImage(im, -(iw * s) / 2, -(ih * s) / 2 + bar / 2, iw * s, ih * s);
    }
    ctx.restore();
  }
  ctx.restore();
  // 外框
  ctx.strokeStyle = 'rgba(43,43,48,0.55)'; ctx.lineWidth = 1.6;
  ctx.beginPath(); ctx.roundRect(-w / 2, -h / 2, w, h, 7); ctx.stroke();
}

function drawCompare(ctx, el, t) {
  const p = clamp((t - el.t) / (el.dur ?? 1.1));
  if (p <= 0) return;
  const w = el.w;
  const L = el.left || { title: '之前', items: [] };
  const R = el.right || { title: '之后', items: [] };
  const nMax = Math.max((L.items || []).length, (R.items || []).length);
  const h = Math.min(el.h, 100 + nMax * 62);
  const colW = w / 2 - 92;
  ctx.save(); ctx.translate(el.x, el.y);
  // 两栏底板
  for (const [side, d, fill, good] of [[-1, L, el.leftFill || '#F1EFE8', false], [1, R, el.rightFill || '#FFF3C4', true]]) {
    const pi = clamp((p - (side < 0 ? 0 : 0.14)) / 0.5);
    if (pi <= 0) continue;
    ctx.save();
    ctx.globalAlpha *= eo(pi);
    ctx.translate(side * (colW / 2 + 46), (1 - eo(pi)) * 14);
    // lemo box 双栏（纸卡 + 灰影 + 手绘墨线）
    drawLemoCard(ctx, colW, h, pi, fill, 9);
    // 标题条：马克笔横向刷出，不再是干净矩形
    markerRect(ctx, -colW / 2 + 1, h / 2 - 31, colW - 2, 46,
      clamp((pi - 0.25) / 0.45), good ? 'rgba(255,203,31,0.88)' : 'rgba(201,197,186,0.72)', -0.8);
    drawText(ctx, d.title, 0, h / 2 - 42, 30, { align: 'center', prog: clamp(pi / 0.5), col: '#1B1B1F' });
    // 条目
    (d.items || []).forEach((it, i) => {
      const q = clamp((pi - 0.35 - i * 0.12) / 0.4);
      if (q <= 0) return;
      const y = h / 2 - 100 - i * 58;
      ctx.save(); ctx.translate(0, y); ctx.globalAlpha *= eo(q);
      // 勾/叉
      const bx = -colW / 2 + 30;
      if (good) inkPath(ctx, [[bx - 11, 0], [bx - 3, -10], [bx + 13, 10]], q, { w: 3.6, amp: 0.9, col: '#1E8E3E' });
      else {
        inkPath(ctx, [[bx - 9, -9], [bx + 9, 9]], q, { w: 3.0, amp: 0.8, col: '#A84B4B' });
        inkPath(ctx, [[bx + 9, -9], [bx - 9, 9]], q, { w: 3.0, amp: 0.8, col: '#A84B4B' });
      }
      drawText(ctx, it, -colW / 2 + 54, -10, 27, { align: 'left', prog: clamp((q - 0.2) / 0.6), col: good ? '#26262A' : '#5B5852' });
      ctx.restore();
    });
    ctx.restore();
  }
  // 中间 VS 圆章
  const pv = clamp((p - 0.42) / 0.35);
  if (pv > 0) {
    ctx.save(); ctx.globalAlpha *= eo(pv); ctx.scale(backOut(pv), backOut(pv));
    ctx.fillStyle = '#FFFDF6'; ctx.beginPath(); ctx.arc(0, 0, 30, 0, TAU); ctx.fill();
    ctx.strokeStyle = '#2B2B30'; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(0, 0, 30, 0, TAU); ctx.stroke();
    drawText(ctx, el.vs || 'VS', 0, -10, 25, { align: 'center', prog: 1, col: '#2B2B30', weight: 'bold' });
    ctx.restore();
  }
  ctx.restore();
}

function drawMeter(ctx, el, t) {
  const p = clamp((t - el.t) / (el.dur ?? 1.2));
  if (p <= 0) return;
  const w = el.w, h = el.h;
  const v = clamp(el.value ?? 0.5) * eo(clamp((p - 0.15) / 0.7));
  ctx.save(); ctx.translate(el.x, el.y);
  if (el.label) drawText(ctx, el.label, -w / 2, h / 2 - 10, 28, { align: 'left', prog: clamp(p / 0.4), col: INK2 });
  const tw = w, th = 46, ty = -8;
  // 轨道
  ctx.fillStyle = '#FFFDF6';
  ctx.beginPath(); ctx.roundRect(-tw / 2, ty - th / 2, tw, th, th / 2); ctx.fill();
  ctx.save(); ctx.globalAlpha *= 0.85;
  inkPath(ctx, roundRectPts(-tw / 2, ty - th / 2, tw, th, th / 2), clamp(p / 0.5), { w: 2.6, amp: 1.1, closed: true, col: '#2B2B30' });
  ctx.restore();
  // 填充
  if (v > 0) {
    ctx.save(); ctx.globalCompositeOperation = 'multiply';
    ctx.fillStyle = el.fill || '#FFCB1F';
    ctx.beginPath(); ctx.roundRect(-tw / 2 + 4, ty - th / 2 + 4, Math.max(0, (tw - 8) * v), th - 8, (th - 8) / 2); ctx.fill();
    // 斜纹
    ctx.globalAlpha *= 0.22; ctx.fillStyle = '#fff';
    for (let x = -tw / 2 + 4; x < -tw / 2 + 4 + (tw - 8) * v; x += 18) {
      ctx.save(); ctx.translate(x, ty); ctx.rotate(-0.5); ctx.fillRect(0, -th, 5, th * 2); ctx.restore();
    }
    ctx.restore();
  }
  // 刻度
  for (let i = 1; i < 10; i++) {
    const x = -tw / 2 + tw * i / 10;
    ctx.save(); ctx.globalAlpha *= 0.5;
    inkPath(ctx, [[x, ty - th / 2 - 6], [x, ty - th / 2 - 12]], clamp((p - 0.2) / 0.5), { w: 1.8, amp: 0.4, col: GRYD });
    ctx.restore();
  }
  // 数字：放在右端上方，右对齐，绝不越出安全区
  if (el.text) {
    ctx.save(); ctx.translate(w / 2, h / 2 - 6);
    drawText(ctx, el.text, 0, 0, el.textSize || 52,
      { align: 'right', prog: clamp((p - 0.1) / 0.25), col: '#1B1B1F', weight: 'bold', jitter: false, f: 'PH' });
    ctx.restore();
  }
  ctx.restore();
}

function drawSeal(ctx, el, t) {
  // 纸上盖章：砸下 + 回弹 + 墨迹压痕；用于「盖章」这类关键动词
  const p = clamp((t - el.t) / (el.dur ?? 0.5));
  if (p <= 0) return;
  const e = backOut(clamp(p / 0.72));
  const s = lerp(1.85, 1, e);
  const w = el.w || 170, h = el.h || 170, red = el.col || '#B7352B';
  ctx.save();
  ctx.translate(el.x, el.y + (1 - e) * 10);
  ctx.rotate((el.rot ?? -7) * Math.PI / 180);
  ctx.scale(s, s);
  ctx.globalAlpha *= clamp(p * 3.2);
  // 纸面压痕
  ctx.save(); ctx.globalAlpha *= 0.22;
  ctx.fillStyle = '#6B6257';
  ctx.beginPath(); ctx.roundRect(-w / 2 - 4, -h / 2 + 5, w, h, 10); ctx.fill();
  ctx.restore();
  // 双线框（带一点点抖，像胶章）
  ctx.strokeStyle = red;
  ctx.lineWidth = Math.max(3, w * 0.038);
  ctx.beginPath(); ctx.roundRect(-w / 2, -h / 2, w, h, 9); ctx.stroke();
  ctx.lineWidth = Math.max(1.4, w * 0.016);
  ctx.beginPath(); ctx.roundRect(-w / 2 + 9, -h / 2 + 9, w - 18, h - 18, 5); ctx.stroke();
  // 墨点（固定 seed，渲染可复现）
  RESEED(el.seed || 501);
  ctx.fillStyle = red;
  for (let i = 0; i < 9; i++) {
    const a = rr(0, TAU), r = rr(0.36, 0.5) * w;
    ctx.globalAlpha = 0.10 + rr(0, 0.14);
    ctx.beginPath(); ctx.arc(Math.cos(a) * r, Math.sin(a) * r * (h / w), rr(1.2, 3.2), 0, TAU); ctx.fill();
  }
  ctx.globalAlpha = clamp(p * 3.2);
  drawText(ctx, el.text || '盖章', 0, -h * 0.06, el.size || w * 0.34,
    { align: 'center', prog: clamp((p - 0.22) / 0.38), col: red, weight: 'bold', pen: false });
  // 砸下瞬间的冲击圈
  const q = clamp((p - 0.12) / 0.24);
  if (q > 0 && q < 1) {
    ctx.save(); ctx.globalAlpha *= (1 - q) * 0.5;
    ctx.strokeStyle = red; ctx.lineWidth = 2;
    const rr2 = lerp(Math.min(w, h) * 0.5, Math.min(w, h) * 0.86, eo(q));
    ctx.beginPath(); ctx.arc(0, 0, rr2, 0, TAU); ctx.stroke();
    ctx.restore();
  }
  ctx.restore();
}

function drawTags(ctx, el, t) {
  const p = clamp((t - el.t) / (el.dur ?? 1.0));
  if (p <= 0) return;
  const items = el.items || [];
  const size = el.size || 30;
  ctx.save();
  ctx.font = `${size}px ZK`;
  const tw = items.map(s => ctx.measureText(s).width);
  ctx.restore();
  const padX = 40, gap = 18;
  const raw = tw.map(x => x + padX * 2);
  const total = raw.reduce((a, b) => a + b, 0) + gap * (items.length - 1);
  const k = Math.min(1.12, el.w / total);
  const fs = Math.max(22, size * Math.min(1, k * 1.04));
  let x = -total * k / 2;
  const cols = ['#FFF3C4', '#FFFDF6', '#FFD98A', '#FFFDF6', '#FFF3C4'];
  ctx.save(); ctx.translate(el.x, el.y);
  items.forEach((s, i) => {
    const bw = raw[i] * k, bh = 62;
    const pi = clamp((p - i * 0.11) / 0.44);
    if (pi <= 0) return;
    const e = backOut(pi);
    const rot = (i % 2 ? -1 : 1) * (3 + (i % 3));
    ctx.save();
    ctx.globalAlpha *= eo(clamp(pi * 1.5));
    ctx.translate(x + bw / 2, (1 - e) * 34);
    ctx.rotate(rot * Math.PI / 180);
    ctx.scale(lerp(0.88, 1, e), lerp(0.88, 1, e));
    // lemo box + 两条 washi 胶带
    drawLemoCard(ctx, bw, bh, clamp(pi * 1.3), cols[i % cols.length], 6);
    tape(ctx, -bw / 2 + 18, bh / 2 - 2, 54, 17, -12, 'grey');
    tape(ctx, bw / 2 - 18, bh / 2 - 2, 54, 17, 10, 'grey');
    drawText(ctx, s, 0, -fs * 0.34, fs,
      { align: 'center', prog: clamp((pi - 0.2) / 0.55), col: '#1B1B1F', f: 'ZK' });
    ctx.restore();
    x += bw + gap * k;
  });
  ctx.restore();
}

function resize() {}
async function boot() {
  const cv = document.getElementById('c');
  cv.width = W; cv.height = H;
  ctx = cv.getContext('2d');
  FILM = window.FILM;
  buildGrain();
  await Promise.all([
    document.fonts.load('54px ZK'), document.fonts.load('30px PH'), document.fonts.load('bold 60px ZK'),
  ]);
  await loadImages(FILM.images || []);
  // 预排版字幕(位置固定, 永不重排)
  for (const c of FILM.subs) c.chars = layoutSubtitle(ctx, c.text, c.chars);   // 保留 film.json 里的逐字时间
  ALL = FILM.els.slice().sort((a, b) => (a.z || 0) - (b.z || 0));
  EV.length = 0;
  for (const c of FILM.subs) ev(c.t0, 'line', { id: c.id });
  window.DUR = FILM.dur;
  window.EV = EV;
  window.SUB_Y = SUB_Y;
  window.render = render;
  window.BOXES = boxes;
  window.READY = true;
}
function focusClipEl(t) {
  const ps = FILM.pauses || [];
  for (const p of ps) {
    if (t >= p.a - 0.01 && t <= p.b + 0.01) {
      return ALL.find(e => e.k === 'clip' && e.src === p.src && Math.abs(e.t - p.t) < 0.02) || null;
    }
  }
  return null;
}
function render(t) {
  BOIL = (Math.floor(t * 12) % 3 + 3) % 3;
  const cam = camAt(FILM.cam, t);
  CUR_ZOOM = cam.zoom;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  drawPaper(ctx, cam, t);
  // world -> screen
  ctx.setTransform(cam.zoom, 0, 0, -cam.zoom, W / 2 - cam.cx * cam.zoom, H / 2 + cam.cy * cam.zoom);
  for (const el of ALL) drawElement(el, t);
  // 推近看素材时: 其它内容统一蒙一层纸, 只把聚焦素材重新画在最前面。
  // 否则镜头一放大, 上下的邻接文字/图标会被放大成一团"水印", 抢走注意力。
  const fz = clamp((cam.zoom - 1.0) / 0.42);
  if (fz > 0.01) {
    const foc = focusClipEl(t);
    if (foc) {
      ctx.globalAlpha = 0.86 * fz;
      ctx.fillStyle = '#FBFAF6';
      ctx.fillRect(0, 0, W, H);
      ctx.globalAlpha = 1;
      ctx.setTransform(cam.zoom, 0, 0, -cam.zoom, W / 2 - cam.cx * cam.zoom, H / 2 + cam.cy * cam.zoom);
      drawElement(foc, t);
    }
  }
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  // 上下边缘柔和融入纸面: 推近看素材时, 被画面裁切的邻接内容不会出现硬切口;
  // 平时也让写过的内容自然"淡出上沿", 而不是一刀切掉。
  // 前 40% 完全不透明 -> 恰好被裁掉一半的邻接图标/截图不会露出半个身子。
  const fadeH = 330;
  let gd = ctx.createLinearGradient(0, 0, 0, fadeH);
  gd.addColorStop(0, 'rgba(251,250,246,1)');
  gd.addColorStop(0.48, 'rgba(251,250,246,1)');
  gd.addColorStop(1, 'rgba(251,250,246,0)');
  ctx.fillStyle = gd; ctx.fillRect(0, 0, W, fadeH);
  gd = ctx.createLinearGradient(0, H, 0, H - fadeH);
  gd.addColorStop(0, 'rgba(251,250,246,1)');
  gd.addColorStop(0.48, 'rgba(251,250,246,1)');
  gd.addColorStop(1, 'rgba(251,250,246,0)');
  ctx.fillStyle = gd; ctx.fillRect(0, H - fadeH, W, fadeH);
  drawSubtitle(ctx, t);
  // 页脚页码
  ctx.save();
  ctx.globalAlpha = 0.5;
  drawText(ctx, FILM.footer || '', 0, -600, 24, { align: 'center', col: INK2, f: 'PH', jitter: false, prog: 1 });
  ctx.restore();
}
function boxes(t) {
  const cam = camAt(FILM.cam, t);
  const out = [];
  for (const el of ALL) {
    if (t < el.t) continue;
    const w = el.w || 100, h = el.h || 60;
    const x0 = W / 2 + (el.x - w / 2 - cam.cx) * cam.zoom, y0 = H / 2 - (el.y + h / 2 - cam.cy) * cam.zoom;
    out.push({ id: el.id, k: el.k, x0, y0, x1: x0 + w * cam.zoom, y1: y0 + h * cam.zoom });
  }
  return out;
}
window.addEventListener('load', boot);
})();
