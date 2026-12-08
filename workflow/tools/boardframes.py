#!/usr/bin/env python
"""为分镜表渲染每个段落的代表画面(缩略图), 并写入 frames.json 供 HTML 内嵌。

用法: python workflow/tools/boardframes.py films/<slug>

代表时间点: 段落开头 + 元素入场完成后的时刻; summary 段取靠后时刻让清单勾完。
"""
import base64
import io
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "lemo-opuscar"


def rep_time(s):
    t0, t1 = s["t0"], s["t1"]
    if s.get("kind") == "summary":
        return round(t0 + min(2.2, (t1 - t0) * 0.85), 2)
    return round(t0 + min(1.8, (t1 - t0) * 0.72), 2)


def main():
    d = Path(sys.argv[1]).resolve()
    sb = json.loads((d / "storyboard.json").read_text(encoding="utf-8"))
    shots = sb["shots"]
    times = [rep_time(s) for s in shots]

    # 一次调用渲染全部代表帧(复用浏览器与页面)
    out = d / "out"
    out.mkdir(exist_ok=True)
    cmd = ["node", str(LIB / "core/render/still.mjs"), str(d)]
    cmd += [str(t) for t in times]
    cmd += ["--size", "1080x1920", "--prefix", "board_", "--out", str(out)]
    subprocess.run(cmd, cwd=str(LIB), check=True)

    # 缩略 + base64
    from PIL import Image
    frames = {}
    for i, (s, t) in enumerate(zip(shots, times), 1):
        src = out / f"board_{t}.jpg"
        if not src.exists():
            print("missing frame:", src)
            continue
        im = Image.open(src).convert("RGB")
        im.thumbnail((230, 409), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=84)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        frames[s["id"]] = {
            "t": t,
            "data": "data:image/jpeg;base64," + b64,
        }
    (d / "board").mkdir(exist_ok=True)
    (d / "board" / "frames.json").write_text(
        json.dumps(frames, ensure_ascii=False), encoding="utf-8"
    )
    total = sum(len(v["data"]) for v in frames.values())
    print(f"boardframes -> {len(frames)} 帧, HTML 内嵌约 {total/1024:.0f} KB")


if __name__ == "__main__":
    main()
