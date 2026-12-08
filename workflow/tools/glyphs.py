#!/usr/bin/env python
"""glyphs.py — 生成「真笔画」字模：每个字的骨架路径（em 单位，y 向下）。

为什么要它：v2 的标题不再用 fillText 逐字淡入，而是沿骨架一笔一笔描出来，
看起来才像真的有人拿着笔在写。字模是 **跨片缓存** 的：
  assets/glyphs.json 里已有的字直接复用，只给新字现算（增量）。

用法：
  python workflow/tools/glyphs.py films/<slug>          # 只补这条片子用到的字
  python workflow/tools/glyphs.py films/<slug> --all    # 按 copy.txt 全量预生成
输出：<工程根>/assets/glyphs.json = {hw, g:{char:[[x,y,...],...]}}

依赖：scikit-image（尾迹骨架化，C 速度）。没有它就走内置 Zhang-Suen 回退。
"""
import argparse
import json
import string
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent.parent
FONT = ROOT / "assets/fonts/ZCOOLKuaiLe-Regular.ttf"
OUT = ROOT / "assets/glyphs.json"
S = 176
NB = [(-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1)]

try:
    from skimage.morphology import skeletonize as _skel
except Exception:
    _skel = None


def thin(img):
    """骨架化：优先 skimage（快 20 倍），否则回退 Zhang-Suen。"""
    if _skel is not None:
        return _skel(img)
    I = np.pad(img.astype(np.uint8), 1)
    while True:
        changed = False
        for step in (0, 1):
            P2 = I[:-2, 1:-1]; P3 = I[:-2, 2:]; P4 = I[1:-1, 2:]; P5 = I[2:, 2:]
            P6 = I[2:, 1:-1]; P7 = I[2:, :-2]; P8 = I[1:-1, :-2]; P9 = I[:-2, :-2]
            nb = [P2, P3, P4, P5, P6, P7, P8, P9]
            B = sum(n.astype(int) for n in nb)
            seq = nb + [P2]
            A = sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(int) for i in range(8))
            c = ((P2 * P4 * P6 == 0) & (P4 * P6 * P8 == 0)) if step == 0 else \
                ((P2 * P4 * P8 == 0) & (P2 * P6 * P8 == 0))
            m = (I[1:-1, 1:-1] == 1) & (B >= 2) & (B <= 6) & (A == 1) & c
            if m.any():
                I[1:-1, 1:-1][m] = 0; changed = True
        if not changed:
            break
    return I[1:-1, 1:-1].astype(bool)


def trace(sk):
    """把骨架拆成若干条折线。分支不丢：走完一条，回头再从剩下的端点起笔。"""
    pts = set((int(x), int(y)) for y, x in np.argwhere(sk))

    def nbrs(p):
        return [(p[0] + dx, p[1] + dy) for dx, dy in NB if (p[0] + dx, p[1] + dy) in pts]

    strokes, cur = [], None
    while pts:
        ends = [p for p in pts if len(nbrs(p)) <= 1]
        if ends:
            start = min(ends, key=lambda p: (p[0] - (cur or (0, 0))[0]) ** 2 + (p[1] - (cur or (0, 0))[1]) ** 2) if cur else min(ends, key=lambda p: p[1] * 9 + p[0])
        else:
            start = min(pts, key=lambda p: (p[0] - (cur or (0, 0))[0]) ** 2 + (p[1] - (cur or (0, 0))[1]) ** 2) if cur else min(pts)
        path = [start]; pts.discard(start)
        while True:
            cand = nbrs(path[-1])
            if not cand:
                break
            if len(cand) > 1 and len(path) >= 4:
                d = (path[-1][0] - path[-4][0], path[-1][1] - path[-4][1])
                cand.sort(key=lambda p: -((p[0] - path[-1][0]) * d[0] + (p[1] - path[-1][1]) * d[1]) /
                          max(1e-6, np.hypot(p[0] - path[-1][0], p[1] - path[-1][1])))
            q = cand[0]
            path.append(q); pts.discard(q)
        cur = path[-1]
        if len(path) >= 3:
            strokes.append(path)
        elif strokes:
            strokes[-1].extend(path)
        else:
            strokes.append(path)
    return strokes


def rdp(P, eps):
    if len(P) < 3:
        return P
    a, b = np.array(P[0], float), np.array(P[-1], float)
    ab = b - a; L = np.hypot(*ab)
    d = [abs(ab[0] * (p[1] - a[1]) - ab[1] * (p[0] - a[0])) / L if L else np.hypot(*(np.array(p, float) - a)) for p in P]
    i = int(np.argmax(d))
    if d[i] > eps:
        return rdp(P[:i + 1], eps)[:-1] + rdp(P[i:], eps)
    return [P[0], P[-1]]


def one(font, ch):
    pad = S
    img = Image.new('L', (S * 3, S * 3), 0)
    ImageDraw.Draw(img).text((pad, pad * 2), ch, font=font, fill=255, anchor='ls')
    a = np.array(img) > 110
    if not a.any():
        return None, None, None
    sk = thin(a)
    from scipy.ndimage import distance_transform_edt
    dt = distance_transform_edt(a)
    hw = float(np.median(dt[sk])) / S if sk.any() else 0.05
    strokes = []
    for st in trace(sk):
        st = rdp(st, 1.0)
        strokes.append([round(v, 3) for p in st for v in ((p[0] - pad) / S, (p[1] - pad * 2) / S)])
    return hw, strokes, len(strokes)


def collect_chars(film, all_chars=False):
    chars = set()
    plan = film / "plan.md"
    note = film / "note.json"
    if plan.exists():
        raw = plan.read_text(encoding="utf-8-sig")
        # v3：所有页面中文都走真笔画（含 captions / flow / tags / check / 批注），
        # 不再只看 ≥56px 的 w 行；why= 里的字也顺手补齐，代价只有几个骨架。
        chars |= {c for c in raw if ord(c) > 0x2E80}
    if note.exists():
        for e in json.loads(note.read_text(encoding="utf-8-sig"))["els"]:
            for k in ("text", "title", "label", "cap"):
                chars |= set(e.get(k) or "")
            for it in e.get("items") or []:
                chars |= set(it)
            for m in e.get("marks") or []:
                chars |= set(m.get("text") or "")
    if all_chars:
        copy = film / "copy.txt"
        if copy.exists():
            chars |= set(copy.read_text(encoding="utf-8-sig"))
    chars |= set(string.printable.strip()) - set("\t\n\r\x0b\x0c")
    return sorted(c for c in chars if c.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("film_dir")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    film = Path(a.film_dir).resolve()
    if not FONT.exists():
        sys.exit(f"缺字体：{FONT}")
    font = ImageFont.truetype(str(FONT), S)
    data = json.loads(OUT.read_text(encoding="utf-8-sig")) if OUT.exists() else {"hw": 0.05, "g": {}}
    chars = collect_chars(film, a.all)
    need = [c for c in chars if c not in data["g"]]
    print(f"[glyphs] 需要 {len(chars)} 字，缓存命中 {len(chars) - len(need)}，现算 {len(need)}")
    hws = []
    for i, ch in enumerate(need, 1):
        hw, strokes, n = one(font, ch)
        if strokes:
            data["g"][ch] = strokes
            hws.append(hw)
        if i % 50 == 0:
            print(f"  {i}/{len(need)}")
    if hws:
        data["hw"] = round(float(np.median(hws)), 4)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')), encoding="utf-8")
    print(f"[glyphs] -> {OUT}  共 {len(data['g'])} 字  {OUT.stat().st_size // 1024}KB")


if __name__ == '__main__':
    main()
