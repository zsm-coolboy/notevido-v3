#!/usr/bin/env python3
"""Final delivery module: master + phone preview + SRT, then QA.

Usage:
    python tools/deliver.py <film-dir> [--name <output-stem>]

Reads <film>/out/<id>.mp4 produced by `hyperframes mux`, writes into
<project>/output/:
    <name>_竖屏_1080x1920.mp4
    <name>_手机版_720x1280.mp4     (crf29 / AAC96k / +faststart, ~10 MB)
    <name>_字幕.srt
Then runs a compact QA (geometry, duration, decode, loudness, sensitive terms).
"""
import argparse, json, re, shutil, subprocess, sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent


def sh(*args):
    print('$', ' '.join(map(str, args)), flush=True)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'FAILED:\n{r.stdout[-1200:]}\n{r.stderr[-2000:]}')
    return r.stdout.strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('film')
    ap.add_argument('--name', default=None)
    a = ap.parse_args()
    film = Path(a.film).resolve()
    root = next((p for p in film.parents if (p / 'lemo-opuscar').exists()), film.parent.parent)
    out = root / 'output'
    out.mkdir(exist_ok=True)

    cands = sorted(film.glob('out/*.mp4'), key=lambda p: -p.stat().st_size)
    if not cands:
        sys.exit(f'no muxed mp4 in {film}/out -- run hyperframes mux first')
    master = cands[0]
    name = a.name or film.name
    big = out / f'{name}_竖屏_1080x1920.mp4'
    phone = out / f'{name}_手机版_720x1280.mp4'
    srt = out / f'{name}_字幕.srt'

    sh('ffmpeg', '-v', 'error', '-y', '-i', master,
       '-c:v', 'libx264', '-crf', '22', '-preset', 'slow', '-pix_fmt', 'yuv420p',
       '-c:a', 'copy', '-movflags', '+faststart', big)
    sh('ffmpeg', '-v', 'error', '-y', '-i', master,
       '-vf', 'scale=720:1280:flags=lanczos', '-c:v', 'libx264',
       '-profile:v', 'high', '-level', '4.0', '-pix_fmt', 'yuv420p',
       '-crf', '29', '-preset', 'slow', '-x264-params',
       'keyint=48:min-keyint=24:scenecut=0',
       '-c:a', 'aac', '-b:a', '96k', '-ar', '48000', '-ac', '2',
       '-movflags', '+faststart', phone)
    src_srt = film / 'out' / 'subtitles_zh.srt'
    if src_srt.exists():
        shutil.copy2(src_srt, srt)

    fail = []
    def ok(label, cond, detail=''):
        print(f'  [{"PASS" if cond else "FAIL"}] {label}  {detail}')
        if not cond:
            fail.append(label)

    for f, w, h in ((big, 1080, 1920), (phone, 720, 1280)):
        vals = sh('ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                  '-show_entries', 'stream=width,height', '-of', 'default=nw=1:nk=1', f).split()
        ok(f'{f.name} geometry', str(w) in vals and str(h) in vals, ' '.join(vals[:3]))
        ok(f'{f.name} decodes', subprocess.run(
            ['ffmpeg', '-v', 'error', '-i', f, '-f', 'null', '-'],
            capture_output=True).returncode == 0)
    r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', big,
                        '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, text=True)
    m = re.search(r'Integrated loudness:.*?I:\s+(-?[\d.]+) LUFS', r.stderr, re.S)
    lufs = float(m.group(1)) if m else None
    ok('loudness', lufs is not None and abs(lufs + 14) < 0.8, f'{lufs} LUFS')

    text = ''
    for p in (film / 'storyboard.json', srt):
        if p.exists():
            text += p.read_text(encoding='utf-8')
    hits = [t for t in ('台湾', '香港', '西藏', '新疆', '南海', '钓鱼岛', '六四', '法轮功') if t in text]
    ok('political terms', not hits, ','.join(hits) if hits else 'none')

    print('\nDELIVERED')
    for f in (big, phone, srt):
        if f.exists():
            print(f'  {f}  {f.stat().st_size / 1048576:.1f} MB')
    print('RESULT:', 'PASS' if not fail else 'FAIL: ' + ', '.join(fail))
    sys.exit(1 if fail else 0)


if __name__ == '__main__':
    main()
