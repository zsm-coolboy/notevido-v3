#!/usr/bin/env python
"""safecheck.py — 交付门禁：内容与音轨（几何交给 proptest）

分工变了。以前这个脚本既查内容也查版面，17 项里有一半是几何，和 proptest
重复；两边判据还各自演化过（安全区那项曾用 len*size 估宽度，把没出画的英文
判成越界）。现在：

  · **safecheck** 管「这条片子能不能发」：音轨、字幕、素材合规、片尾、时长。
  · **proptest** 管「版面有没有破性质」：重叠、越界、推近构图、圈注坐标等 20 条。

交付前两个都要过。

用法：python workflow/tools/safecheck.py films/<slug>
退出码 0 = 可交付。
"""
import json
import sys
from pathlib import Path

W, H, SUB_Y = 1080, 1920, -490
OK = [True]


def chk(cond, name, detail=""):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}" + (f"   ({detail})" if detail else ""))
    if not cond:
        OK[0] = False


def main():
    d = Path(sys.argv[1])
    film = json.loads((d / "film.json").read_text(encoding="utf-8"))
    sb = json.loads((d / "storyboard.json").read_text(encoding="utf-8"))
    print(f"== {film.get('id')}  {film['dur']}s ==")

    # 1 画幅与时长
    chk((film["w"], film["h"]) == (W, H), "画幅 9:16 1080×1920", f"{film['w']}x{film['h']}")
    last_sub = max(s["t1"] for s in film["subs"])
    chk(film["dur"] >= last_sub + 2.0, "片尾留白 ≥ 2s",
        f"音频止于 {last_sub:.2f}s / 片长 {film['dur']}s")

    # 2 音轨：只用原声，不配 BGM
    audio = d / film.get("audio", "")
    chk(audio.exists(), "原声音轨存在", str(film.get("audio")))
    chk("bgm" not in sb and "music" not in sb, "未配置 BGM")

    # 3 逐字时间：单调且落在句窗口内（高亮不跳的关键）
    bad = []
    for s in film["subs"]:
        prev = -1e9
        for t0, t1, ch in s["chars"]:
            if t0 < prev - 1e-3 or t1 < t0 - 1e-3:
                bad.append((s["id"], ch, t0, t1))
            if t0 < s["t0"] - 0.3 or t1 > s["t1"] + 0.3:
                bad.append((s["id"], ch, "越界"))
            prev = t0
    chk(not bad, "逐字时间戳单调且落在句内",
        f"{len(film['subs'])} 条字幕" if not bad else str(bad[:3]))

    # 4 字幕几何：纸条固定，换句不换框
    src = Path(__file__).parent.parent / "engine/sketch.js"
    txt = src.read_text(encoding="utf-8") if src.exists() else ""
    chk("const SUB_Y = -490;" in txt, "字幕锚点写死 y=-490（距底 470px）")
    chk(all(len(s["text"]) <= 38 for s in film["subs"]), "单句 ≤ 38 字（两行上限）",
        f"最长 {max(len(s['text']) for s in film['subs'])} 字")

    # 5 素材：文件在、审核过
    miss, unaudit = [], []
    for s in sb.get("shots", []):
        for m in s.get("media", []) or []:
            p = d / m.get("src", "")
            if not m.get("src") or not p.exists():
                miss.append(m.get("src"))
            if not (m.get("audit") or {}).get("pass"):
                unaudit.append(m.get("src"))
    chk(not miss, "素材文件齐全", f"{len(miss)} 个缺失" if miss else "")
    chk(not unaudit, "素材政治审核逐条通过", f"{len(unaudit)} 个未审" if unaudit else "")

    # 6 片尾清单
    chk(any(el["k"] == "check" for el in film["els"]), "片尾总结清单存在")

    print("\n" + ("内容门禁通过" if OK[0] else "存在未通过项，不要交付"))
    return 0 if OK[0] else 1


if __name__ == "__main__":
    sys.exit(main())
