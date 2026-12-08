#!/usr/bin/env python
"""proptest.py — 把修过的每个 bug 变成一条可执行的属性，并对随机输入做反例搜索。

为什么需要它：
  notevido 的几何层是「排版器算出一个 film.json，渲染器照着画」。这条链上有大量
  隐式约定（元素不重叠、圈注只画在素材内部、箭头不戳进字里…），它们既不在类型里，
  也不在常量表里，只活在「上次踩坑之后记得别这么干」里。每次改排版都可能悄悄破坏
  其中一条，而肉眼看 32 帧拼图是查不出来的。

  proptest 做两件事：
    1. 对真实 film.json 逐条断言性质（每条对应一个真实发生过的 bug，注释里写了现象）；
    2. `--fuzz N` 随机生成 N 份排版输入，跑排版器，检查同一批性质 —— 用来找新反例。

用法：
  python workflow/tools/proptest.py films/<slug>
  python workflow/tools/proptest.py films/<slug> --fuzz 60        # 随机反例搜索
  python workflow/tools/proptest.py films/<slug> --fuzz 60 --seed 7

退出码 0 = 全部通过；1 = 有反例（会打印最小的那个）。
"""
import argparse
import json
import math
import random
import re
import sys
from pathlib import Path

W, H = 1080, 1920
SUB_Y, SUB_H, SUB_W = -490, 168, 962
SUB_TOP, SUB_BOT = H / 2 - SUB_Y - SUB_H / 2, H / 2 - SUB_Y + SUB_H / 2   # 1332 / 1500
SAFE = (60, 180, 940, 1420)          # 屏幕像素：左 上 右 下
LIFE = {"wline": 3.4, "icon": 3.4, "clip": 3.6, "rel": 3.2, "check": 99.0}

CHECKS = []


def prop(pid, desc):
    def deco(fn):
        CHECKS.append((pid, desc, fn))
        return fn
    return deco


# ---------------------------------------------------------------- 几何工具
def cam_at(keys, t):
    """与 sketch.js 的 camAt 同构：线性插值 + smoothstep 之外的兜底。"""
    if not keys:
        return 0.0, 0.0, 1.0
    if t <= keys[0][0]:
        return keys[0][1], keys[0][2], keys[0][3]
    if t >= keys[-1][0]:
        return keys[-1][1], keys[-1][2], keys[-1][3]
    for i in range(len(keys) - 1):
        a, b = keys[i], keys[i + 1]
        if a[0] <= t <= b[0]:
            u = (t - a[0]) / max(1e-6, b[0] - a[0])
            s = u * u * (3 - 2 * u)          # smoothstep，与引擎一致
            return (a[1] + (b[1] - a[1]) * s,
                    a[2] + (b[2] - a[2]) * s,
                    a[3] + (b[3] - a[3]) * s)
    return keys[-1][1], keys[-1][2], keys[-1][3]


def screen_box(el, cam):
    """元素在世界坐标的外框 -> 屏幕像素外框。"""
    cx, cy, z = cam
    w, h = el.get("w") or 200, el.get("h") or 60
    if el["k"] == "wline":
        size = el.get("size") or 44
        w = el.get("w") or max(1, len(el.get("text", ""))) * size * 0.9
        h = el.get("h") or size * 1.25
    x0 = W / 2 + (el["x"] - w / 2 - cx) * z
    y0 = H / 2 - (el["y"] + h / 2 - cy) * z
    return x0, y0, x0 + w * z, y0 + h * z


def overlap_area(a, b):
    dx = min(a[2], b[2]) - max(a[0], b[0])
    dy = min(a[3], b[3]) - max(a[1], b[1])
    return dx * dy if dx > 0 and dy > 0 else 0.0


def visible(t, el):
    """笔记的特性：写上去就一直在纸上。只有连接线的流动光点有寿命。"""
    if t < el["t"]:
        return False
    if el["k"] == "rel":
        return t <= el["t"] + LIFE["rel"]
    return True


# ---------------------------------------------------------------- 性质
@prop("P01", "元素之间不重叠（小者重叠面积 < 10%）")
def p01(film, note):
    """现象：F001 标题压住 F003 图标、F022 仓库截图压住文字。
    根因：旧排版按「段」对齐 y，段内元素各自算位置。改成光标累加后不再发生。"""
    bad = []
    els = [e for e in film["els"] if e["k"] in ("wline", "icon", "clip", "check")]
    for i, a in enumerate(els):
        for b in els[i + 1:]:
            if min(a["t"], b["t"]) + 3.6 < max(a["t"], b["t"]):   # 出现时刻相差太远的不比
                continue
            cam = cam_at(film["cam"], max(a["t"], b["t"]))
            ba, bb = screen_box(a, cam), screen_box(b, cam)
            ov = overlap_area(ba, bb)
            if ov <= 0:
                continue
            small = min((ba[2] - ba[0]) * (ba[3] - ba[1]), (bb[2] - bb[0]) * (bb[3] - bb[1]))
            if small > 0 and ov / small > 0.10:
                bad.append(f"{a['id']}×{b['id']} 重叠 {ov / small:.0%}")
    return bad


@prop("P02", "元素时间单调不减（rel 可插队）")
def p02(film, note):
    """现象：GitHub 段整段闪成碎片、镜头被迫回退。
    根因：clip(22.90) 被写在一串 icon/wline 之后，t 倒序。"""
    bad, prev = [], None
    for e in film["els"]:
        if e["k"] == "rel":
            continue
        if prev and e["t"] < prev["t"] - 1e-6:
            bad.append(f"{e['id']} t={e['t']:.2f} < {prev['id']} t={prev['t']:.2f}")
        prev = e
    return bad


@prop("P03", "镜头关键帧时间严格递增")
def p03(film, note):
    """现象：画面整体错位 / 上下颠倒。根因：相机缺 hold 帧或关键帧重复。"""
    bad = []
    for a, b in zip(film["cam"], film["cam"][1:]):
        if b[0] <= a[0] + 1e-9:
            bad.append(f"cam {a[0]} -> {b[0]} 未递增")
    return bad


@prop("P04", "任意时刻没有元素钻进字幕带")
def p04(film, note):
    """现象：推近素材底边压住字幕纸条；片尾清单卡片下沿钻进纸条。
    根因：卡片比一行字高得多，机位没额外让位。"""
    bad = []
    ts = [i / 10 for i in range(int(film["dur"] * 10) + 1)]
    for t in ts:
        cam = cam_at(film["cam"], t)
        if cam[2] > 1.05:                    # 推近过程中与推近完成后由 P06/P07 单独管
            continue
        for el in film["els"]:
            if not visible(t, el) or el["k"] in ("rel",):
                continue
            b = screen_box(el, cam)
            if b[3] > SUB_TOP + 4 and b[1] < SUB_BOT - 4:
                bad.append(f"t={t:.1f} {el['id']} 底边 {b[3]:.0f} > {SUB_TOP:.0f}")
                break
    return bad[:6]


@prop("P05", "注视窗口内不排其它书写元素")
def p05(film, note):
    """现象：推近看素材时，旁边还在冒新字，注意力被撕开。"""
    bad = []
    for p in film.get("pauses", []):
        for el in film["els"]:
            if el.get("src") == p.get("src"):
                continue
            if p["a"] + 0.02 < el["t"] < p["b"] - 0.02:
                bad.append(f"窗口 {p['a']:.2f}-{p['b']:.2f} 内出现 {el['id']}@{el['t']:.2f}")
    return bad


@prop("P06", "推近素材完整入画且宽度足够看清（≥ 700px）")
def p06(film, note):
    """现象：整页网页截图缩到 520px，字只有 11px，放大等于没放。
    修复：crop 只截关键段 + 推近 z=1.88。"""
    bad = []
    for p in film.get("pauses", []):
        cam = cam_at(film["cam"], (p["zi"] + p["zb"]) / 2)
        el = next((e for e in film["els"] if e.get("src") == p.get("src")), None)
        if el is None:
            bad.append(f"窗口找不到素材 {p.get('src')}")
            continue
        b = screen_box(el, cam)
        w, h = b[2] - b[0], b[3] - b[1]
        if w < 698:                      # 容差：排版按 700 精确解，浮点会到 699.99
            bad.append(f"{el['id']} 推近后宽 {w:.0f}px < 700")
        if w > W - 20 or h > H - 120:
            bad.append(f"{el['id']} 推近后出画 {w:.0f}×{h:.0f}")
    return bad


@prop("P07", "推近构图：素材不压字幕带、不顶出画面")
def p07(film, note):
    """现象：推近素材底边压字幕、顶部被切一半。"""
    bad = []
    for p in film.get("pauses", []):
        cam = cam_at(film["cam"], (p["zi"] + p["zb"]) / 2)
        el = next((e for e in film["els"] if e.get("src") == p.get("src")), None)
        if el is None:
            continue
        b = screen_box(el, cam)
        if b[3] > SUB_TOP:
            bad.append(f"{el['id']} 底边 {b[3]:.0f} > 字幕带 {SUB_TOP:.0f}")
        if b[1] < 60:
            bad.append(f"{el['id']} 顶边 {b[1]:.0f} < 60")
    return bad


@prop("P08", "圈注坐标落在素材内部（相对 0..1）")
def p08(film, note):
    """现象：圈注画到素材外/纸面原点。根因：marks 坐标是素材内相对比例，
    绘制前必须重新套素材的 translate/rotate/scale。"""
    bad = []
    for el in film["els"]:
        for m in el.get("marks") or []:
            fx, fy = m.get("fx", 0), m.get("fy", 0)
            fw, fh = m.get("fw", 0), m.get("fh", 0)
            if not (0 <= fx <= 1 and 0 <= fy <= 1):
                bad.append(f"{el['id']} {m['kind']} 锚点 ({fx},{fy}) 越界")
            # fx/fy 是标记中心（引擎里 cx=(fx-0.5)*w），半宽才计入边界
            if fw and fx + fw / 2 > 1.02:
                bad.append(f"{el['id']} {m['kind']} 右边界 {fx + fw / 2:.2f} > 1")
            if fw and fx - fw / 2 < -0.02:
                bad.append(f"{el['id']} {m['kind']} 左边界 {fx - fw / 2:.2f} < 0")
            if fh and fy + fh / 2 > 1.02:
                bad.append(f"{el['id']} {m['kind']} 下边界 {fy + fh / 2:.2f} > 1")
            if fh and fy - fh / 2 < -0.02:
                bad.append(f"{el['id']} {m['kind']} 上边界 {fy - fh / 2:.2f} < 0")
    return bad


@prop("P09", "圈注只在推近时可见（zoom > 1.25）")
def p09(film, note):
    """现象：缩回全景后素材上一团密密麻麻的小圈，糊成噪点。
    修复：绘制时按 zoom 淡入 (zoom-1.25)/0.3。"""
    bad = []
    focused = {p.get("src") for p in film.get("pauses", [])}
    for el in film["els"]:
        if el.get("marks") and el.get("src") not in focused:
            bad.append(f"{el['id']} 有圈注但没有 focus 注视窗口，全景下会糊成一团")
    # 有 focus 的元素，窗口外 zoom 必须回到 1
    for p in film.get("pauses", []):
        if p["a"] > 0.2 and cam_at(film["cam"], p["a"] - 0.15)[2] > 1.25:
            bad.append(f"窗口 {p['a']:.2f} 之前 zoom 仍 {cam_at(film['cam'], p['a'] - 0.15)[2]:.2f}")
    return bad


@prop("P10", "关系箭头指向目标外侧，不戳进字里")
def p10(film, note):
    """现象：'安装' 那条箭头插进 'clean editor 技能' 文字中间。
    修复：wline 目标的 dy2 取 +0.62*size（指向上方）。"""
    bad = []
    by_id = {e["id"]: e for e in film["els"]}
    for el in film["els"]:
        if el["k"] != "rel":
            continue
        dst = by_id.get(el.get("to"))
        if not dst:
            continue
        size = dst.get("size") or 44
        reach = abs(el.get("ty", 0) - dst["y"])
        limit = size * (0.75 if dst["k"] == "wline" else 0.62)
        if reach < limit * 0.85:
            bad.append(f"{el['id']} 箭头终点距目标中心 {reach:.0f}，会戳进字里（应 ≥ {limit * 0.85:.0f}）")
    return bad


@prop("P11", "字幕纸条几何恒定")
def p11(film, note):
    """现象：字幕框随句子长短变大小/位置，换句就跳。
    规则：纸条恒 962×168，锚点恒 y=1450。常量写死在引擎，这里防回归。"""
    bad = []
    if (SUB_W, SUB_H) != (962, 168):
        bad.append(f"纸条尺寸被改：{SUB_W}×{SUB_H}")
    if abs((H / 2 - SUB_Y) - 1450) > 0.5:
        bad.append(f"锚点像素行 {H / 2 - SUB_Y} != 1450")
    return bad


@prop("P12", "逐字时间单调且落在所属字幕窗口内")
def p12(film, note):
    """现象：高亮不动 / 整句一起变黄。根因：layoutSubtitle 覆盖了 film.json 的逐字时间。"""
    bad = []
    for c in film["subs"]:
        prev = -1e9
        for ch in c.get("chars") or []:
            t0, t1 = ch[0], ch[1]
            if t0 < prev - 1e-6:
                bad.append(f"{c['id']} 字序时间回退 {t0:.2f} < {prev:.2f}")
            if t0 < c["t0"] - 0.25 or t1 > c["t1"] + 0.25:
                bad.append(f"{c['id']} 字 '{ch}' 时间 {t0:.2f}-{t1:.2f} 超出句窗口 {c['t0']:.2f}-{c['t1']:.2f}")
            prev = t0
    return bad


@prop("P13", "安全区：元素外框不越界")
def p13(film, note):
    """现象：F023 右边界 1011、F037 触底。根因：safecheck 用 len*size 高估英文宽度，
    反而把中文判错。这里按实际元素 w（已由排版器写入）判。"""
    bad = []
    for el in film["els"]:
        if el["k"] == "rel":
            continue
        # 直接判世界坐标：z=1 时屏幕 x = 540 + x，安全区屏幕 [60,940] => 世界 [-480,400]
        w = el.get("w") or (el.get("size") or 100)
        x0, x1 = el["x"] - w / 2, el["x"] + w / 2
        if x0 < -484 or x1 > 404:
            bad.append(f"{el['id']} 世界 x[{x0:.0f},{x1:.0f}] 超出 [-480,400]")
        cam = cam_at(film["cam"], el["t"] + 0.1)
        if cam[2] <= 1.05:
            b = screen_box(el, cam)
            if b[1] < SAFE[1] - 8 or b[3] > SAFE[3] + 8:
                bad.append(f"{el['id']} y[{b[1]:.0f},{b[3]:.0f}] 越界（字幕带另判）")
    return bad


@prop("P14", "文字宽度用加权估算，不用 len×size")
def p14(film, note):
    """反例记录：F022 / F037 是含大量英文和空格的句子，
    `len(text)*size` 相对加权估算高估到 1.70 倍 —— 拿它判安全区会把没出画的元素判成越界。
    规则：排版器写进 el.w 的宽度必须与加权估算（中文 1.0 / 英文 0.56 / 空格 0.32 em）一致。"""
    bad = []
    for el in film["els"]:
        if el["k"] != "wline":
            continue
        text, size = el.get("text", ""), el.get("size") or 44
        cjk = sum(1 for c in text if ord(c) > 0x2E80)
        ascii_ = sum(1 for c in text if ord(c) < 128 and c != " ")
        sp = len(text) - cjk - ascii_
        weighted = cjk * size + ascii_ * size * 0.56 + sp * size * 0.32
        w = el.get("w")
        if w and weighted > 0:
            ratio = w / weighted
            if not (0.85 <= ratio <= 1.25):
                bad.append(f"{el['id']} el.w={w:.0f} 与加权估算 {weighted:.0f} 差 {ratio:.2f}x")
    return bad


@prop("P15", "无空白秒（任意时刻画面上至少有一个元素）")
def p15(film, note):
    """现象：50.0s 画面上方全空，只剩底部字幕——最后一句写完、片尾清单还没出现，
    镜头在两者之间空转。注意不能用「写过就可见」判：写过的字虽然还在纸上，
    但镜头已经移走，画面里就没了。必须做一次镜头变换再看有没有东西在画框内。"""
    bad = []
    t = 0.3          # 开场前 0.3s 是纸面淡入, 还没有内容, 属设计
    while t < film["dur"] - 0.6:
        cam = cam_at(film["cam"], t)
        on = False
        for e in film["els"]:
            if e["t"] > t or e["k"] == "rel":      # rel 依附于两端元素, 不单独计
                continue
            b = screen_box(e, cam)
            if b[3] > 60 and b[1] < H - 60:      # 与画框有实质交集
                on = True
                break
        if not on:
            bad.append(f"t={t:.2f} 画面上无任何元素（镜头空转）")
            t += 0.6
        else:
            t += 0.25
    return bad[:6]


@prop("P16", "元素 ID 唯一、素材路径都有登记")
def p16(film, note):
    bad = []
    ids = [e["id"] for e in film["els"]]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        bad.append(f"重复 ID: {sorted(dup)[:4]}")
    imgs = set(film.get("images") or [])
    for el in film["els"]:
        if el.get("src") and el["src"] not in imgs:
            bad.append(f"{el['id']} 素材 {el['src']} 未登记在 images")
    return bad


@prop("P17", "注视窗口互不重叠")
def p17(film, note):
    """现象：两个 focus 窗口挨太近，镜头连续推拉像抽搐。"""
    bad = []
    ps = sorted(film.get("pauses", []), key=lambda p: p["a"])
    for a, b in zip(ps, ps[1:]):
        if b["a"] < a["b"] - 1e-6:
            bad.append(f"窗口 {a['a']:.2f}-{a['b']:.2f} 与 {b['a']:.2f}-{b['b']:.2f} 重叠")
    return bad


@prop("P18", "圈注屏幕位置落在素材渲染区内（坐标系回归）")
def p18(film, note):
    """最隐蔽的一个 bug：drawClip 里 marks 的绘制写在 ctx.restore() 之后，
    translate/rotate/scale 已丢失，于是所有圈注都画到了纸面原点（世界 0,0），
    素材上干干净净，看上去像「圈注没生效」。这里用坐标反算来守住它。"""
    bad = []
    for el in film["els"]:
        if el["k"] != "clip" or not el.get("marks"):
            continue
        w, h = el.get("w") or 400, el.get("h") or 300
        for m in el["marks"]:
            # 素材内相对坐标 -> 世界坐标（与 drawClip 的变换同构）
            wx = el["x"] + (m["fx"] - 0.5) * w
            wy = el["y"] - (m["fy"] - 0.5) * h
            # 粗判：必须在素材外框内（留 6% 余量给笔迹抖动）
            if not (el["x"] - w / 2 * 1.06 <= wx <= el["x"] + w / 2 * 1.06
                    and el["y"] - h / 2 * 1.06 <= wy <= el["y"] + h / 2 * 1.06):
                bad.append(f"{el['id']} {m['kind']} 反算后落到素材外 ({wx:.0f},{wy:.0f})")
            # 落到世界原点 = 坐标系丢失的特征
            if abs(wx) < w * 0.05 and abs(wy) < h * 0.05:
                bad.append(f"{el['id']} {m['kind']} 落在纸面原点，疑似坐标系丢失")
    return bad


@prop("P19", "每个元素都有合法的时间与尺寸")
def p19(film, note):
    bad = []
    for e in film["els"]:
        if not (e["t"] >= 0 and e["t"] <= film["dur"] + 0.5):
            bad.append(f"{e['id']} t={e['t']} 超出片长")
        if e["k"] == "clip" and (not e.get("w") or not e.get("h")):
            bad.append(f"{e['id']} clip 缺宽高")
        if e["k"] == "icon" and not e.get("size"):
            bad.append(f"{e['id']} icon 缺 size")
        if e["k"] == "wline" and not e.get("text"):
            bad.append(f"{e['id']} 空文本")
    return bad


@prop("P20", "镜头在注视窗口外的纵向位移单调向下（书写不回退）")
def p20(film, note):
    """现象：镜头在注视窗口退回时越过原位置，导致「写过的地方又出现一遍」。"""
    bad = []
    ps = film.get("pauses", [])
    ts = [i / 10 for i in range(int(film["dur"] * 10) + 1)]
    prev = None
    for t in ts:
        if any(p["a"] - 0.1 <= t <= p["b"] + 0.1 for p in ps):
            prev = None
            continue
        cy = cam_at(film["cam"], t)[1]
        if prev is not None and cy > prev + 40:
            bad.append(f"t={t:.1f} 镜头倒退 {prev:.0f} -> {cy:.0f}")
        prev = cy
    return bad[:6]


# ---------------------------------------------------------------- 元性质：代码与文档一致
def _engine_root():
    """找到放 engine/ 的那层。两种铺法：<skill>/ 或 <工程>/workflow/。"""
    here = Path(__file__).resolve().parent          # tools/
    for cand in (here.parent, here.parent.parent):
        if (cand / "engine" / "fast.mjs").exists():
            return cand
    return here.parent


SKILL = _engine_root()


@prop("P21", "fast.mjs 的 --workers 默认值 = 文档实测最优点")
def p21(film, note):
    """现象：09-performance 写明 3 worker 最快，fast.mjs 默认却是 8，整片从 8.6s 拖到 14.0s。
    规则：默认值必须等于文档表里吞吐最高那档；文档不在时退化为硬上界 ≤ 4
    （超过 4 一定更慢，见 09-performance 的拐点表）——不留静默通过的缺口。"""
    eng = SKILL / "engine" / "fast.mjs"
    if not eng.exists():
        return [f"找不到 {eng}（P21 无法检查，不当通过处理）"]
    m = re.search(r"flag\('--workers',\s*(\d+)\)", eng.read_text(encoding="utf-8"))
    if not m:
        return ["fast.mjs 里找不到 flag('--workers', N) 默认值"]
    default = int(m.group(1))

    doc = SKILL / "references" / "09-performance.md"
    if not doc.exists():
        return [f"默认 workers={default} > 4（文档不在时按硬上界判）"] if default > 4 else []

    rows = re.findall(r"^\|\s*\*{0,2}(\d+)\*{0,2}\s*\|\s*\*{0,2}([\d.]+)\s*fps",
                      doc.read_text(encoding="utf-8"), re.M)
    if len(rows) < 2:
        return [f"默认 workers={default} > 4（09-performance 拐点表缺失）"] if default > 4 else []
    best = max(rows, key=lambda r: float(r[1]))
    if int(best[0]) != default:
        return [f"默认 workers={default}，但文档实测最优是 {best[0]}（{best[1]} fps）"]
    return []


@prop("P22", "hyperframes 的 usage 里每个命令都有 case 分支")
def p22(film, note):
    """现象：合并入口时把老命令 build 删了，脚本里还写着 hyperframes build，直接 unknown command。
    规则：usage 里列出的命令 == switch 里的 case，别名也要能命中。"""
    h = SKILL / "engine" / "hyperframes.mjs"
    if not h.exists():
        return [f"找不到 {h}（P22 无法检查，不当通过处理）"]
    src = h.read_text(encoding="utf-8")
    m = re.search(r"<(init\|[a-z|]+)>", src)
    if not m:
        return ["hyperframes.mjs 的 usage 里找不到 <cmd|cmd|…> 清单"]
    listed = [c.strip() for c in m.group(1).split("|") if c.strip()]
    cases = set(re.findall(r"case '([a-z]+)'", src))
    missing = [c for c in listed if c not in cases]
    if missing:
        return [f"usage 列了但没实现：{', '.join(missing)}"]
    extra = sorted(cases - set(listed))
    if extra:
        return [f"实现了但 usage 没列：{', '.join(extra)}（用户不知道能用）"]
    return []


@prop("P23", "drawText 逐字绘制用 textAlign=center")
def p23(film, note):
    """现象：标题 "AI圈这周" 渲染成 "A圈这周"、要点卡 "OpenAI" 变成 "OpenA"。
    drawText 把笔尖挪到「字身框中心」(sx + w/2) 再 fillText，只有 textAlign=center
    才会把字形居中画在那个点上；写成 left 时每个字形整体右移半个字宽，等宽汉字之间
    刚刚好，窄字母紧跟宽字母就会压进前一个字里 —— 整片所有英文单词的 I 都被吃掉。
    规则：drawText 里 fillText(ch) 之前最近的一次 textAlign 赋值必须是 center。"""
    eng = SKILL / "engine" / "sketch.js"
    if not eng.exists():
        return [f"找不到 {eng}（P23 无法检查，不当通过处理）"]
    src = eng.read_text(encoding="utf-8")
    m = re.search(r"function drawText\([\s\S]*?\n\}", src)
    if not m:
        return ["sketch.js 里找不到 drawText 函数体"]
    body = m.group(0)
    fi = body.find("ctx.fillText(ch")
    if fi < 0:
        return ["drawText 里找不到 ctx.fillText(ch, …) 逐字绘制"]
    aligns = re.findall(r"textAlign\s*=\s*['\"](\w+)['\"]", body[:fi])
    if not aligns:
        return ["drawText 逐字绘制前没有设 textAlign（默认 start，同 left，会让字形右移半个字宽）"]
    if aligns[-1] != "center":
        return [f"drawText 逐字绘制用的是 textAlign={aligns[-1]}，应为 center（否则 I/l 这类窄字被前一个字盖掉）"]
    return []


# ---------------------------------------------------------------- 反例搜索
def fuzz_notes(base_note, rng, n):
    """随机扰动排版输入：文字长短、素材尺寸、元素间隔。用来找排版器的反例。"""
    for _ in range(n):
        note = json.loads(json.dumps(base_note))
        cur = note["scroll"].get("top", 900)
        for el in note["els"]:
            if el["type"] == "wline":
                el["text"] = el["text"] * rng.choice([1, 1, 1, 2])
            if el["type"] == "clip":
                el["w"] = int(el["w"] * rng.uniform(0.7, 1.4))
                el["h"] = int(el["h"] * rng.uniform(0.7, 1.4))
            if el["type"] == "icon":
                el["size"] = int(el.get("size", 130) * rng.uniform(0.8, 1.25))
        yield note


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("film_dir")
    ap.add_argument("--fuzz", type=int, default=0)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    d = Path(a.film_dir)
    film = json.loads((d / "film.json").read_text(encoding="utf-8"))
    note = json.loads((d / "note.json").read_text(encoding="utf-8")) if (d / "note.json").exists() else {}

    total = fail = 0
    print(f"== {film.get('id')}  {film['dur']}s  {len(film['els'])} 元素  {len(film['cam'])} 镜头帧 ==")
    for pid, desc, fn in CHECKS:
        try:
            bad = fn(film, note)
        except Exception as e:
            bad = [f"检查自身报错: {e}"]
        total += 1
        if bad:
            fail += 1
            print(f"  {pid}  FAIL  {desc}")
            for b in bad[:4]:
                print(f"        · {b}")
        else:
            print(f"  {pid}  ok    {desc}")

    if a.fuzz:
        sys.path.insert(0, str(Path(__file__).parent))
        import layout
        layout.FILM_DIR = d
        sb = json.loads((d / "storyboard.json").read_text(encoding="utf-8"))
        wf = d / "words.json"
        words = json.loads(wf.read_text(encoding="utf-8")) if wf.exists() else []
        rng = random.Random(a.seed)
        print(f"\n== 反例搜索：{a.fuzz} 份随机排版输入 ==")
        found = 0
        for k, nn in enumerate(fuzz_notes(note, rng, a.fuzz)):
            try:
                f2 = layout.build_flow(sb, nn, words)
            except Exception as e:
                print(f"  #{k} 排版器崩溃: {e}")
                found += 1
                continue
            for pid, desc, fn in CHECKS:
                if pid in ("P11", "P16"):        # 常量类，与输入无关
                    continue
                try:
                    bad = fn(f2, nn)
                except Exception:
                    continue
                if bad:
                    found += 1
                    print(f"  #{k} {pid} 反例: {bad[0]}")
                    break
        print(f"  反例 {found} / {a.fuzz}")
        fail += found

    print(f"\n{'全部通过' if fail == 0 else f'未通过 {fail} 项'}  ({total} 条性质)")
    sys.exit(0 if fail == 0 else 1)


if __name__ == "__main__":
    main()
