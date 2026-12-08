#!/usr/bin/env node
/**
 * hyperframes.mjs — 统一入口（工位：<工程>/workflow/engine/）
 *
 *   init    <slug>            建 films/<slug>/ 骨架
 *   flow    <slug>            排版：note.json -> film.json（并打印注视窗口）
 *   stills  <slug> 1,5,9      抽帧（并行，走 fast.mjs）
 *   video   <slug> [--range]  整片渲染（走 fast.mjs，WebCodecs，~9s/1617 帧）
 *   mux     <slug>            合原声（-14 LUFS，不加 BGM）
 *   boards  <slug>            带真实画面的分镜表 HTML（渲染前的确认门禁）
 *   check   <slug>            safecheck + proptest（内容门禁 + 版面性质）
 */
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { spawnSync } from 'child_process';

const HERE = path.dirname(fileURLToPath(import.meta.url));
// 两种铺法都能跑：
//   工程内  <工程>/workflow/engine/hyperframes.mjs  -> ROOT=<工程>   TOOLS=<工程>/workflow/tools
//   skill 内 <skill>/engine/hyperframes.mjs         -> ROOT=<skill>  TOOLS=<skill>/tools
const ROOT = fs.existsSync(path.join(HERE, '../../workflow/tools'))
  ? path.resolve(HERE, '../..')
  : path.resolve(HERE, '..');
const TOOLS = fs.existsSync(path.join(ROOT, 'workflow/tools'))
  ? path.join(ROOT, 'workflow/tools')
  : path.join(ROOT, 'tools');
const PY = process.env.PYTHON || process.env.PY || 'python';

const [cmd, arg, ...rest] = process.argv.slice(2);
if (!cmd || !arg) {
  console.error('usage: hyperframes.mjs <init|plan|glyphs|sfx|flow|build|stills|video|mux|make|boards|check> <slug|dir> [args]');
  console.error('  make = plan + glyphs + flow + video + sfx + mux 一条命令出片');
  console.error('  底层 fast.mjs 仍可直调：node workflow/engine/fast.mjs video <dir> --range 12:17');
  process.exit(2);
}
// 片子目录：显式路径 > 当前目录的 films/<slug> > 工程根的 films/<slug>
const DIR = [path.resolve(arg), path.join(process.cwd(), 'films', arg), path.join(ROOT, 'films', arg)]
  .find(p => fs.existsSync(p)) || path.join(ROOT, 'films', arg);
const script = n => path.join(TOOLS, n);
const engine = n => path.join(HERE, n);

const run = (file, args, cwd = ROOT) => {
  const r = spawnSync(file, args, { stdio: 'inherit', cwd });
  if (r.status !== 0) process.exit(r.status || 1);
};
const film = () => JSON.parse(fs.readFileSync(path.join(DIR, 'film.json'), 'utf8'));

function ensureAssets() {
  const f = path.join(DIR, 'fonts');
  fs.mkdirSync(f, { recursive: true });
  const copies = [
    [engine('sketch.js'), path.join(DIR, 'sketch.js')],
    [path.join(ROOT, 'assets/fonts/ZCOOLKuaiLe-Regular.ttf'), path.join(f, 'ZK.ttf')],
    [path.join(ROOT, 'assets/fonts/PatrickHand-Regular.ttf'), path.join(f, 'PH.ttf')],
  ];
  for (const [a, b] of copies) {
    if (!fs.existsSync(a)) { console.error(`missing ${a}`); process.exit(1); }
    if (!fs.existsSync(b) || fs.statSync(a).mtimeMs > fs.statSync(b).mtimeMs) fs.copyFileSync(a, b);
  }
  fs.writeFileSync(path.join(DIR, 'index.html'), `<!doctype html>
<html><head><meta charset="utf-8"><title>${path.basename(DIR)}</title>
<style>
@font-face{font-family:ZK;src:url(fonts/ZK.ttf);font-display:block}
@font-face{font-family:PH;src:url(fonts/PH.ttf);font-display:block}
html,body{margin:0;background:#FBFAF6;overflow:hidden}canvas{display:block}
</style></head><body><canvas id="c"></canvas>
<script src="film.js"></script><script src="sketch.js"></script>
</body></html>
`);
}

switch (cmd) {
  case 'init': {
    for (const d of ['audio', 'media', 'media/icons', 'out']) fs.mkdirSync(path.join(DIR, d), { recursive: true });
    const tpl = path.join(ROOT, 'templates/plan.example.md');
    if (fs.existsSync(tpl) && !fs.existsSync(path.join(DIR, 'plan.md'))) {
      fs.copyFileSync(tpl, path.join(DIR, 'plan.md'));
      console.log(`[init] plan.md 模板 -> ${path.join(DIR, 'plan.md')}`);
    }
    console.log(`[init] ${DIR}`);
    break;
  }
  case 'plan': {
    run(PY, [script('plan.py'), DIR]);
    break;
  }
  case 'glyphs': {
    run(PY, [script('glyphs.py'), DIR, ...rest]);
    break;
  }
  case 'sfx': {
    run(PY, [script('sfx.py'), DIR, ...rest]);
    break;
  }
  case 'make': {
    // 一条命令：plan.md -> storyboard/note/words -> 字模 -> film.json -> 整片 -> 书写音 -> 合音
    ensureAssets();
    run(PY, [script('plan.py'), DIR]);
    run(PY, [script('glyphs.py'), DIR]);
    run(PY, [script('layout.py'), DIR]);
    run('node', [engine('fast.mjs'), 'video', DIR, ...rest]);
    run(PY, [script('sfx.py'), DIR]);
    const mix = path.join(DIR, 'audio/voice_final.wav');
    const a = fs.existsSync(mix) ? mix : path.join(DIR, film().audio);
    run('ffmpeg', ['-y', '-v', 'error', '-i', path.join(DIR, 'out/video.mp4'),
      '-i', a,
      '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy',
      '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2',
      '-af', 'apad,loudnorm=I=-14:TP=-1.0:LRA=11',
      '-shortest', '-movflags', '+faststart', path.join(DIR, 'out', `${film().id}.mp4`)]);
    console.log('[make] ->', path.join(DIR, 'out', `${film().id}.mp4`));
    break;
  }
  case 'flow':
  case 'build': {  // build：老名（2026-12-07 前的脚本里写的是这个），保留为别名
    if (cmd === 'build') console.log('[build] 已更名为 flow，此别名继续可用');
    run(PY, [script('layout.py'), DIR]);
    const f = film();
    console.log(`[flow] ${f.els.length} 元素 / ${f.pauses?.length || 0} 个注视窗口 / ${f.cam.length} 镜头帧 / ${f.dur}s`);
    for (const p of f.pauses || []) {
      console.log(`   ${p.a.toFixed(2)}-${p.b.toFixed(2)}s  z=${p.z}  ${p.src}`);
    }
    break;
  }
  case 'stills': {
    ensureAssets();
    run(PY, [script('layout.py'), DIR]);
    run('node', [engine('fast.mjs'), 'stills', DIR, rest[0] || '1,5,9']);
    break;
  }
  case 'video': {
    ensureAssets();
    run(PY, [script('layout.py'), DIR]);
    run('node', [engine('fast.mjs'), 'video', DIR, ...rest]);
    break;
  }
  case 'mux': {
    const f = film();
    // 有书写/盖章音效时优先生效（sfx.py 混好的 voice_final.wav），否则用原声
    const sfxMix = path.join(DIR, 'audio/voice_final.wav');
    const audio = fs.existsSync(sfxMix) ? sfxMix : path.join(DIR, f.audio);
    if (!fs.existsSync(audio)) { console.error(`missing audio: ${audio}`); process.exit(1); }
    const vid = path.join(DIR, 'out/video.mp4');
    if (!fs.existsSync(vid)) { console.error('no out/video.mp4: run video first'); process.exit(1); }
    const out = path.join(DIR, 'out', `${f.id}.mp4`);
    // 不混 BGM：只有原声 + 重点句的书写声/盖章声。loudnorm 到 −14 LUFS，音频短于画面时补静音到片尾
    run('ffmpeg', ['-y', '-v', 'error', '-i', vid, '-i', audio,
      '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy',
      '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2',
      '-af', 'apad,loudnorm=I=-14:TP=-1.0:LRA=11',
      '-shortest', '-movflags', '+faststart', out]);
    console.log('[mux] ->', out);
    break;
  }
  case 'boards': {
    ensureAssets();
    run(PY, [script('layout.py'), DIR]);
    run(PY, [script('boardframes.py'), DIR]);
    run(PY, [script('storyboard.py'), DIR]);
    console.log('[boards] ->', path.join(DIR, 'storyboard.html'));
    break;
  }
  case 'check': {
    run(PY, [script('layout.py'), DIR]);   // 先重排：否则门禁查的是上一版 film.json
    run(PY, [script('safecheck.py'), DIR]);
    run(PY, [script('proptest.py'), DIR, '--fuzz', '60']);
    break;
  }
  default:
    console.error(`unknown command: ${cmd}`);
    process.exit(2);
}
