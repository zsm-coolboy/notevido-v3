#!/usr/bin/env node
/**
 * fast.mjs — notevido 快速渲染器
 *
 * 相对模板库 core/render/video.mjs 的三处改动，各自对应一个实测瓶颈：
 *   1. **多进程**：原实现 N 个 worker 都在同一个 Node 主线程里 await 循环，
 *      每帧 340KB 的 base64 -> Buffer 解码把主线程串行化了（8 并发只有 42% 效率）。
 *      这里每个 worker 是独立子进程 + 独立浏览器 + 独立 ffmpeg。
 *   2. **页内编码**：CDP screenshot 每帧要一次合成往返（33ms），页内 toDataURL 只要 19ms。
 *   3. **可调 preset**：medium 编 1080×1920 单进程就要 15.8s；veryfast 7.8s，ultrafast 6.7s。
 *
 * 用法：
 *   node workflow/engine/fast.mjs video  films/<slug> [--workers 8] [--preset veryfast] [--crf 20]
 *   node workflow/engine/fast.mjs video  films/<slug> --range 12.5:18.0     # 只重渲这一段（改稿迭代）
 *   node workflow/engine/fast.mjs stills films/<slug> 3.2,7.8
 *   node workflow/engine/fast.mjs probe  films/<slug>                       # 报分段耗时，不写文件
 */
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { spawn } from 'child_process';
import { createRequire } from 'module';
import { serve, pageURL } from './serve.mjs';
import { EXE, ARGS } from './browser.mjs';

const SELF = fileURLToPath(import.meta.url);
const HERE = path.dirname(SELF);
const ROOT = path.resolve(HERE, '../..');
// playwright-core 的三个落点：工程自己的 node_modules（推荐，12MB 自包含）、
// 老工程的 lemo-opuscar 依赖、或环境变量 PLAYWRIGHT_CORE 指过去。
const PW = [
  process.env.PLAYWRIGHT_CORE || '',
  path.join(ROOT, 'node_modules/playwright-core'),
  path.join(ROOT, 'lemo-opuscar/node_modules/playwright-core'),
  path.join(HERE, '../node_modules/playwright-core'),
].find(p => p && fs.existsSync(path.join(p, 'package.json')));
if (!PW) {
  console.error('找不到 playwright-core。装法：在工程根 npm i playwright-core（或设 PLAYWRIGHT_CORE=<dir>）');
  process.exit(1);
}
const { chromium } = createRequire(path.join(PW, 'package.json'))('playwright-core');

const argv = process.argv.slice(2);
const cmd = argv.shift();
const flag = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv.splice(i, 2)[1] : d; };
const WORKERS = +flag('--workers', 3);            // 拐点：3 最快，8 反而慢 30%（x264 争核）
const PRESET = flag('--preset', 'veryfast');
const CRF = flag('--crf', '20');
const Q = +flag('--q', '0.92');
const SHOT = flag('--shot', 'dataurl');            // dataurl | cdp
const ENC = flag('--enc', 'webcodecs');            // webcodecs | jpeg
const BITRATE = flag('--bitrate', '10000000');     // webcodecs 模式的目标码率
const LATENCY = flag('--latency', 'quality');      // quality | realtime（realtime 更省 CPU，压缩率略低）
const THREADS = flag('--threads', '2');            // 每段 ffmpeg 的编码线程
const CFLAGS = flag('--cflags', '').split(' ').filter(Boolean);
const LAUNCH = { executablePath: EXE, args: [...ARGS, ...CFLAGS] };
const RANGE = flag('--range', '');                 // "a:b" 秒
const SEG = flag('--seg', '');                     // 内部用：本段输出路径
const SPAN = flag('--span', '');                   // 内部用：本段 "f0:f1" 帧

const DIR = path.resolve(argv[0] || '');
if (!cmd || !DIR || !fs.existsSync(path.join(DIR, 'film.json'))) {
  console.error('usage: fast.mjs <video|stills|probe> <filmDir> [times] [--workers N] [--range a:b]');
  process.exit(2);
}
const film = JSON.parse(fs.readFileSync(path.join(DIR, 'film.json'), 'utf8'));
const FPS = film.fps || 30;

/* ================= 子进程：渲染一段 ================= */
// 两条编码路径，实测差 3.3 倍：
//   webcodecs — 页内 VideoEncoder 直接出 H.264 裸流，ffmpeg 只做容器封装（-c copy，无二次编码，画质更好）
//   jpeg      — 逐帧 JPEG 喂 ffmpeg（兼容路径，老机器/无 WebCodecs 时用）
async function renderSpan(f0, f1, segPath) {
  const { port } = await serve(ROOT);
  const url = pageURL(ROOT, port, DIR);
  const browser = await chromium.launch(LAUNCH);
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  page.on('pageerror', e => { console.error('[page error]', e.message); process.exit(1); });
  await page.goto(url, { waitUntil: 'load' });
  await page.waitForFunction(() => window.READY === true, null, { timeout: 60000 });
  const N = f1 - f0;

  if (ENC === 'webcodecs') {
    // 页内编码：渲染一帧 -> 送进 VideoEncoder -> chunk 攒在 window.__chunks
    await page.evaluate(async ({ f0, N, fps, bitrate, LAT }) => {
      const cv = document.getElementById('c');
      window.__chunks = [];
      window.__encErr = null;
      const enc = new VideoEncoder({
        output: ch => {
          const a = new Uint8Array(ch.byteLength);
          ch.copyTo(a);
          window.__chunks.push(a);
        },
        error: e => { window.__encErr = String(e && e.message || e); },
      });
      enc.configure({
        codec: 'avc1.4d0028', width: 1080, height: 1920,
        bitrate, framerate: fps, latencyMode: LAT, avc: { format: 'annexb' },
      });
      window.__encodeSpan = async () => {
        for (let f = 0; f < N; f++) {
          window.render((f0 + f) / fps);
          const vf = new VideoFrame(cv, { timestamp: Math.round(f * 1e6 / fps), duration: Math.round(1e6 / fps) });
          enc.encode(vf, { keyFrame: f % fps === 0 });   // 每段至少一个 IDR
          vf.close();
          // 每帧都 setTimeout(0) 会让出 1-4ms，实测把吞吐从 100+ 拖到 72fps；
          // 攒够 4 帧再看队列，既不让编码器积压也不空转。
          if ((f & 3) === 3 && enc.encodeQueueSize > 8) await new Promise(r => setTimeout(r, 0));
        }
        await enc.flush();
        if (window.__encErr) throw new Error(window.__encErr);
        return window.__chunks.length;
      };
    }, { f0, N, fps: FPS, bitrate: +BITRATE, LAT: LATENCY });

    const n = await page.evaluate(() => window.__encodeSpan());
    if (n !== N) console.error(`[warn] 编码块数 ${n} != 帧数 ${N}`);

    // 一次取回整段裸流（base64），8 worker 各一份，约 7MB
    const b64 = await page.evaluate(() => {
      let len = 0; for (const a of window.__chunks) len += a.length;
      const all = new Uint8Array(len); let o = 0;
      for (const a of window.__chunks) { all.set(a, o); o += a.length; }
      let s = ''; const CH = 0x8000;
      for (let i = 0; i < all.length; i += CH) s += String.fromCharCode.apply(null, all.subarray(i, i + CH));
      return btoa(s);
    });
    const h264 = path.join(path.dirname(segPath), path.basename(segPath, '.mp4') + '.h264');
    fs.writeFileSync(h264, Buffer.from(b64, 'base64'));
    // 只做封装：不重编码，所以这一段是毫秒级
    await new Promise((res, rej) => spawn('ffmpeg', ['-y', '-loglevel', 'error',
      '-f', 'h264', '-r', String(FPS), '-i', h264,
      '-c', 'copy', '-f', 'mpegts', segPath.replace(/\.mp4$/, '.ts')],
    { stdio: ['ignore', 'inherit', 'inherit'] }).on('close', c => (c === 0 ? res() : rej(new Error('remux failed')))));
    fs.unlinkSync(h264);
    await browser.close();
    return segPath.replace(/\.mp4$/, '.ts');
  }

  // —— 兼容路径：逐帧 JPEG ——
  const grab = SHOT === 'cdp'
    ? () => page.screenshot({ type: 'jpeg', quality: Math.round(Q * 100) })
    : () => page.evaluate(q => {
        const d = document.getElementById('c').toDataURL('image/jpeg', q);
        return d.slice(d.indexOf(',') + 1);
      }, Q).then(b64 => Buffer.from(b64, 'base64'));

  const ff = spawn('ffmpeg', ['-y', '-loglevel', 'error',
    '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
    '-c:v', 'libx264', '-preset', PRESET, '-crf', CRF, '-threads', String(THREADS),
    '-pix_fmt', 'yuv420p', segPath],
  { stdio: ['pipe', 'inherit', 'inherit'] });
  let dead = null;
  const closed = new Promise(r => ff.on('close', r));
  ff.on('error', () => { dead = 'ffmpeg missing'; });
  ff.stdin.on('error', () => { dead ??= 'ffmpeg closed input'; });
  for (let f = f0; f < f1 && !dead; f++) {
    await page.evaluate(t => window.render(t), f / FPS);
    const buf = await grab();
    if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
  }
  ff.stdin.end();
  await closed;
  await browser.close();
  if (dead) throw new Error(dead);
  return segPath;
}

/* ================= stills：并行抽帧 ================= */
async function stills(list, outDir) {
  fs.mkdirSync(outDir, { recursive: true });
  let i = 0;
  const { port } = await serve(ROOT);
  const url = pageURL(ROOT, port, DIR);
  // 抽帧时浏览器启动比渲染本身贵：8 帧开 8 个浏览器要 3.5s，开 2 个只要 1.4s
  await Promise.all([...Array(Math.min(WORKERS, list.length, Math.ceil(list.length / 2)))].map(async () => {
    const browser = await chromium.launch(LAUNCH);
    const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
    await page.goto(url, { waitUntil: 'load' });
    await page.waitForFunction(() => window.READY === true, null, { timeout: 60000 });
    while (i < list.length) {
      const t = list[i++];
      await page.evaluate(tt => window.render(tt), t);
      const b64 = await page.evaluate(q => document.getElementById('c').toDataURL('image/jpeg', q), Q);
      fs.writeFileSync(path.join(outDir, `t_${t}.jpg`), Buffer.from(b64.slice(b64.indexOf(',') + 1), 'base64'));
    }
    await browser.close();
  }));
}

/* ================= 主流程 ================= */
const t0 = Date.now();

if (cmd === 'stills') {
  const list = (argv[1] || '').split(',').filter(Boolean).map(Number);
  await stills(list, path.join(DIR, 'out'));
  console.log(`[stills] ${list.length} 帧 / ${((Date.now() - t0) / 1000).toFixed(1)}s`);
  process.exit(0);
}

if (cmd === 'probe') {
  // 单帧成本拆解：render / 页内 jpeg / CDP 截图
  const { port } = await serve(ROOT);
  const url = pageURL(ROOT, port, DIR);
  const browser = await chromium.launch(LAUNCH);
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
  await page.goto(url, { waitUntil: 'load' });
  await page.waitForFunction(() => window.READY === true, null, { timeout: 60000 });
  for (let i = 0; i < 20; i++) await page.evaluate(t => window.render(t), 5 + i / 30);
  const N = 40;
  let s = Date.now();
  for (let i = 0; i < N; i++) await page.evaluate(t => window.render(t), 5 + i / 30);
  const tRender = (Date.now() - s) / N;
  s = Date.now();
  for (let i = 0; i < N; i++) {
    const b64 = await page.evaluate(q => document.getElementById('c').toDataURL('image/jpeg', q), Q);
    Buffer.from(b64.slice(b64.indexOf(',') + 1), 'base64');
  }
  const tData = (Date.now() - s) / N;
  s = Date.now();
  for (let i = 0; i < 20; i++) await page.screenshot({ type: 'jpeg', quality: 92 });
  const tCdp = (Date.now() - s) / 20;
  console.log(JSON.stringify({
    render_ms: +tRender.toFixed(2), 页内jpeg_ms: +tData.toFixed(2), CDP截图_ms: +tCdp.toFixed(2),
    单worker_fps: Math.round(1000 / (tRender + tData)),
  }));
  await browser.close();
  process.exit(0);
}

/* ---- video（含子进程分支）---- */
let [ta, tb] = RANGE ? RANGE.split(':').map(Number) : [0, film.dur];
ta = Math.max(0, ta || 0); tb = Math.min(film.dur, tb || film.dur);
const F0 = Math.round(ta * FPS), F1 = Math.round(tb * FPS);
const TOTAL = F1 - F0;
if (TOTAL <= 0) { console.error('empty range'); process.exit(2); }

if (cmd === '__seg') {
  const [s0, s1] = SPAN.split(':').map(Number);
  const made = await renderSpan(s0, s1, SEG);
  fs.writeFileSync(SEG + '.real', made);   // webcodecs 模式产出 .ts，回传给父进程
  process.exit(0);
}

const outPath = path.join(DIR, 'out', RANGE ? `video_${ta}-${tb}.mp4` : 'video.mp4');
fs.mkdirSync(path.dirname(outPath), { recursive: true });
const segDir = fs.mkdtempSync(path.join(path.dirname(outPath), '.segs-'));
const per = Math.ceil(TOTAL / WORKERS);
const jobs = [];
for (let w = 0; w < WORKERS; w++) {
  const a = F0 + w * per, b = Math.min(F1, a + per);
  if (a >= b) continue;
  const seg = path.join(segDir, `s${w}.mp4`);
  jobs.push({ seg, a, b });
}

const tSpawn = Date.now();
await Promise.all(jobs.map(j => new Promise((res, rej) => {
  const p = spawn(process.execPath, [SELF, '__seg', DIR, '--span', `${j.a}:${j.b}`, '--seg', j.seg,
    '--q', String(Q), '--shot', SHOT, '--preset', PRESET, '--crf', String(CRF), '--threads', THREADS,
    '--enc', ENC, '--bitrate', String(BITRATE)],
  { stdio: ['ignore', 'inherit', 'inherit'] });
  p.on('close', c => {
    if (c !== 0) return rej(new Error(`seg ${j.a}-${j.b} failed`));
    try { j.seg = fs.readFileSync(j.seg + '.real', 'utf8').trim(); } catch {}
    res();
  });
})));

try {
  if (jobs.length > 1) {
    fs.writeFileSync(path.join(segDir, 'l.txt'), jobs.map(j => `file '${path.basename(j.seg)}'`).join('\n'));
    await new Promise((res, rej) => spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0',
      '-i', path.join(segDir, 'l.txt'), '-c', 'copy', '-movflags', '+faststart', outPath],
    { stdio: ['ignore', 'inherit', 'inherit'] })
      .on('close', c => (c === 0 ? res() : rej(new Error('concat failed')))));
  } else {
    await new Promise((res, rej) => spawn('ffmpeg', ['-y', '-loglevel', 'error', '-i', jobs[0].seg,
      '-c', 'copy', '-movflags', '+faststart', outPath], { stdio: ['ignore', 'inherit', 'inherit'] })
      .on('close', c => (c === 0 ? res() : rej(new Error('single remux failed')))));
  }
  const secs = (Date.now() - t0) / 1000;
  console.log(`[video] ${TOTAL} 帧 @${FPS}fps -> ${path.basename(outPath)}  ` +
    `${secs.toFixed(1)}s  ${(TOTAL / secs).toFixed(0)} fps  ` +
    `(workers=${jobs.length} preset=${PRESET} 渲染${((Date.now() - tSpawn) / 1000).toFixed(1)}s)`);
} finally {
  try { fs.rmSync(segDir, { recursive: true, force: true }); } catch {}
}
process.exit(0);
