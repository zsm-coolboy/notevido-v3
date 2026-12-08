#!/usr/bin/env python
"""note.example.py — 流动笔记的几何层模板

复制到 `films/<slug>/gen_note.py`，把"示例内容"换成你的文案，然后：

    python films/<slug>/gen_note.py        # -> note.json
    python workflow/tools/layout.py films/<slug>   # -> film.json

排版模型：光标式。只有一个状态 `cursor` = "下一行写在哪"，它只减不增，
所以纸面上元素永不重叠（不变量 I1）。元素的出现时刻 t 由文案节奏决定，
纸面位置由 cursor 决定，镜头在 t 时刻对准 y —— 时间与空间解耦。
"""
import json
from pathlib import Path

D = Path(__file__).parent / "films/jianying-auto"      # 改成你的 slug
ICON = "media/icons/"
els = []

cursor = 900.0            # 纸面顶部
GAP_TEXT = 44
GAP_ICON = 40
GAP_CLIP_BEFORE = 70
GAP_CLIP_AFTER = 86
SCALE = 1.12              # 整体字号放大：笔记要占满视野


def _tw(text, size):
    """加权字宽：中文 1.0em / 英文 0.56em / 空格 0.32em。
    用 len*size 会把含英文的句子高估到 1.7 倍（反例 F022/F037）。"""
    cjk = sum(1 for c in text if ord(c) > 0x2E80)
    asc = sum(1 for c in text if ord(c) < 128 and c != " ")
    return cjk * size + asc * size * 0.56 + (len(text) - cjk - asc) * size * 0.32


def w(t, text, size=44, x=0, col=None, mark=None, dur=None, gap=GAP_TEXT):
    """手写一行。mark=[起,止] 给这段字加黄色马克。"""
    global cursor
    size = round(size * SCALE)
    est = _tw(text, size)
    if est > 860:                                  # 超宽缩字号，绝不越界
        size = int(size * 860 / est)
    y = round(cursor - size * 0.82, 1)
    e = {"t": t, "type": "wline", "text": text, "x": x, "y": y, "size": size,
         "dur": dur or round(min(1.5, 0.5 + len(text) * 0.045), 3),
         "seed": 100 + len(els)}
    if col:
        e["col"] = col
    if mark:
        e["mark"] = mark
    els.append(e)
    cursor = round(y - size * 0.30 - gap, 1)
    return e


def icon(t, src, x, label=None, size=130, dur=0.6, gap=GAP_ICON):
    """真实 App 图标 + 上方标签。同一时刻两个图标请用 icons_row()。"""
    global cursor
    y = round(cursor - size / 2 - 42, 1)
    e = {"t": t, "type": "icon", "src": ICON + src, "x": x, "y": y, "size": size,
         "label": label, "seed": 200 + len(els), "dur": dur}
    els.append(e)
    cursor = round(y - size / 2 - gap, 1)
    return e


def icons_row(t, specs, gap=GAP_ICON):
    """同一时刻并排的图标必须共用一行，否则 cursor 会把它们叠成上下两个。"""
    global cursor
    mh = max(sp[3] for sp in specs)
    y = round(cursor - mh / 2 - 42, 1)
    out = []
    for src, x, label, size in specs:
        e = {"t": t, "type": "icon", "src": ICON + src, "x": x, "y": y, "size": size,
             "label": label, "seed": 200 + len(els), "dur": 0.6}
        els.append(e)
        out.append(e)
    cursor = round(y - mh / 2 - gap, 1)
    return out


def rel(t, a, b, label, at=None, curve=-32, dur=0.85):
    """两元素之间的关系连线。端点自动吸附，箭头指向文字**上方**不戳进字里。"""
    dy1 = -0.45 * a.get("size", 130) if a["type"] == "icon" else 6
    dy2 = -0.45 * b.get("size", 130) if b["type"] == "icon" else b.get("size", 44) * 0.62
    els.append({"t": t, "type": "rel", "at": at if at is not None else t - 0.5,
                "x1": a["x"], "y1": round(a["y"] + dy1, 1),
                "x2": b["x"], "y2": round(b["y"] + dy2, 1),
                "label": label, "curve": curve, "dur": dur, "labelDy": 44})
    return els[-1]


def clip(t, src, w_, h_, cap=None, focus=None, marks=None, crop=None, rot=0, dur=0.8):
    """真实素材卡片。focus 开注视窗口，marks 是素材上的圈注。"""
    global cursor
    cursor -= GAP_CLIP_BEFORE
    y = round(cursor - h_ / 2, 1)
    e = {"t": t, "type": "clip", "src": src, "x": 0, "y": y, "w": w_, "h": h_,
         "cap": cap, "rot": rot, "dur": dur}
    if crop:
        e["crop"] = crop            # [x,y,w,h] 相对比例：整页截图只取重点段放大
    if focus:
        e["focus"] = focus          # {"z": 1.88, "hold": 1.5}
    if marks:
        e["marks"] = marks
    els.append(e)
    cursor = round(y - h_ / 2 - GAP_CLIP_AFTER, 1)
    return e


# ======================= 示例内容（替换成你的文案）=======================
w(0.05, "示例标题", size=84, mark=[0, 2], dur=1.3)
w(1.15, "一句话副标题", size=44, col="#5B5852", dur=0.7)

i1, i2 = icons_row(2.05, [("ic_a.png", -250, "产品 A", 138),
                          ("ic_b.png", 250, "产品 B", 138)])
rel(2.95, i1, i2, "连接")

# 素材：推近 → 圈重点 → 批注 → 退回
clip(4.20, "media/shot.jpg", 520, 361, cap="真实截图 · 说明",
     focus={"z": 1.88, "hold": 1.5},
     marks=[{"kind": "box", "fx": 0.50, "fy": 0.50, "fw": 0.80, "fh": 0.22, "at": 0.10},
            {"kind": "note", "fx": 0.80, "fy": 0.80, "text": "看这里", "size": 30, "at": 0.55}])

w(7.30, "继续往下写", size=52, mark=[0, 2])

# check 卡片的高由 title+items 决定，y 必须由 cursor 推算 —— 写 0 会跑到纸面顶端
_ch = 150 + 88 * len(_items)
cursor = round(cursor - 60, 1)
_check_y = round(cursor - _ch / 2, 1)
_items = ["第一点", "第二点", "第三点"]
els.append({"t": 9.0, "type": "check", "x": 0, "y": _check_y, "dur": 1.2,
            "title": "本片要点", "items": ["第一点", "第二点", "第三点"]})

# 场景：按字幕句边界切。layout.py 的 blocks 依赖它，缺了直接 KeyError
sb = json.loads((D / "storyboard.json").read_text(encoding="utf-8"))
scenes = [{"id": "S%02d" % (i + 1), "t0": s["t0"], "t1": s["t1"]}
          for i, s in enumerate(sb["subs"])]

out = {"scroll": {"top": 900, "camOff": -200}, "scenes": scenes, "els": els}
(D / "note.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"note.json  {len(els)} 元素 / {len(scenes)} 场景  纸面 {round(900 - cursor)}px")
