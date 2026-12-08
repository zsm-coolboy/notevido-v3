#!/usr/bin/env python
"""sfx.py — 给「正在写」的句子配笔尖摩擦声，给盖章配"啪"的一声。

读 film.json 的元素时间，写一条 48k 的合成音轨，和原声混成 audio/voice_final.wav。
只给重点句（hero / 大字号 wline）和盖章，不给字幕、小标签——多了就吵。

用法：
  python workflow/tools/sfx.py films/<slug>          # -> audio/voice_final.wav + audio/sfx.json
  python workflow/tools/sfx.py films/<slug> --dry    # 只打印事件，不合成
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

SR = 48000
RNG = np.random.default_rng(20261208)

# 笔尖：1200–5200Hz 的窄带噪声 + 逐笔的短包络；盖章：低频撞击 + 纸面"啪"
PEN_GAIN = 0.030
STAMP_GAIN = 0.170


def read_voice(p: Path):
    sr, x = wavfile.read(p)
    if x.dtype == np.int16:
        x = x.astype(np.float32) / 32768.0
    elif x.dtype == np.int32:
        x = x.astype(np.float32) / 2147483648.0
    if x.ndim == 2:
        x = x.mean(axis=1)
    if sr != SR:
        raise SystemExit(f"voice 采样率 {sr}，需要 {SR}")
    return x


def pen(dur: float):
    n = max(1, int(dur * SR))
    t = np.arange(n) / SR
    noise = RNG.standard_normal(n)
    sos = butter(4, [1200, 5200], btype="bandpass", fs=SR, output="sos")
    hiss = sosfilt(sos, noise)
    # 一笔一笔：每 55–95ms 一笔，笔程 35–60ms，起笔重、收笔轻
    env = np.zeros(n)
    pos = 0.02
    while pos < dur - 0.03:
        ln = RNG.uniform(0.030, 0.058)
        a = RNG.uniform(0.55, 1.0)
        i0 = int(pos * SR)
        m = min(n - i0, int(ln * SR))
        if m <= 4:
            break
        u = np.linspace(0, 1, m)
        env[i0:i0 + m] += a * np.sin(np.pi * u) ** 1.4
        pos += ln + RNG.uniform(0.010, 0.035)
    # 纸面底噪
    env += 0.10
    sig = hiss * env
    # 整体淡入淡出，避免咔哒
    fi = min(int(0.03 * SR), n // 4)
    sig[:fi] *= np.linspace(0, 1, fi)
    sig[-fi:] *= np.linspace(1, 0, fi)
    peak = np.max(np.abs(sig)) or 1
    return (sig / peak) * PEN_GAIN


def thump(dur=0.30):
    n = int(dur * SR)
    t = np.arange(n) / SR
    body = np.sin(2 * np.pi * 92 * t) * np.exp(-t / 0.075)
    click = RNG.standard_normal(n) * np.exp(-t / 0.006)
    slap = sosfilt(butter(2, 900, btype="lowpass", fs=SR, output="sos"), click) * 2.2
    sig = body * 0.75 + slap
    sig *= np.exp(-t / 0.16)
    peak = np.max(np.abs(sig)) or 1
    return (sig / peak) * STAMP_GAIN


def collect(film):
    ev = []
    for e in film["els"]:
        k, t = e["k"], float(e["t"])
        d = float(e.get("dur") or 0)
        if k == "banner" and e.get("plain"):
            # hero：两行字在 0.10..0.92 的进度里依次写完
            ev.append({"kind": "pen", "t": round(t + 0.10 * d, 3),
                       "dur": round(d * 0.82, 3), "why": "hero"})
        elif k == "wline" and (e.get("size") or 0) >= 46 and e.get("stroke") is not False:
            ev.append({"kind": "pen", "t": round(t + 0.02 * d, 3),
                       "dur": round(max(0.3, d * 0.94), 3), "why": "key-line"})
        elif k == "seal":
            ev.append({"kind": "stamp", "t": round(t + 0.30 * max(d, 0.4), 3),
                       "why": "seal"})
        for m in (e.get("marks") or []):
            if m.get("kind") == "stamp":
                ev.append({"kind": "stamp", "t": round(float(m["t"]) + 0.22, 3),
                           "why": "window-stamp"})
    ev.sort(key=lambda x: x["t"])
    return ev


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("film_dir")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    D = Path(a.film_dir).resolve()
    film = json.loads((D / "film.json").read_text(encoding="utf-8"))
    voice_p = D / film.get("audio", "audio/voice_48k.wav")
    voice = read_voice(voice_p)
    ev = collect(film)
    for e in ev:
        print(f"  {e['t']:6.2f}s  {e['kind']:<5}  {e.get('dur', 0):.2f}s  {e['why']}")
    if a.dry:
        return
    sig = np.zeros(len(voice), dtype=np.float32)
    for e in ev:
        i0 = int(e["t"] * SR)
        if i0 >= len(sig):
            continue
        if e["kind"] == "pen":
            s = pen(e["dur"])
        else:
            s = thump()
        i1 = min(len(sig), i0 + len(s))
        sig[i0:i1] += s[: i1 - i0]
    mix = voice + sig
    peak = float(np.max(np.abs(mix))) or 1
    if peak > 0.97:
        mix = mix / peak * 0.97
    out = D / "audio" / "voice_final.wav"
    wavfile.write(out, SR, (mix * 32767).astype(np.int16))
    (D / "audio" / "sfx.json").write_text(
        json.dumps({"events": ev, "gain": {"pen": PEN_GAIN, "stamp": STAMP_GAIN}},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[sfx] {len(ev)} 个事件 / {len(voice)/SR:.2f}s -> {out}")


if __name__ == "__main__":
    main()
