#!/usr/bin/env python
"""storyboard.json  ->  film.json / film.js

分镜表(语义层)负责"讲什么、用哪张素材、标注什么";
本脚本负责"画在哪一页、镜头怎么走、哪个字什么时候变黄"(几何层)。
两者分离, 分镜表可读可审, 几何结果可复现。

坐标: 画布中心为原点, +y 向上。x∈[-540,540], y∈[-960,960]。
内容区 CONTENT = x[-420,420] y[-390,860]; 字幕锚点 SUB_Y = -490 (固定)。
"""
import argparse
import json
import re
from pathlib import Path

W, H = 1080, 1920
SUB_Y = -490
ZONE_T, ZONE_B = 860, -390          # 内容区上下边
ZONE_MID = (ZONE_T + ZONE_B) / 2    # 235

try:
    from PIL import Image as _Image
except Exception:
    _Image = None
FILM_DIR = None


def fit(src, maxw, maxh, crop=None):
    """按真实图片比例算出卡片尺寸: 图完整, 不裁切, 也不留信箱边。
    crop=[x,y,w,h] 时按"被裁出的那块"的比例算。"""
    if _Image is None or not FILM_DIR:
        return maxw, maxh
    p = Path(FILM_DIR) / src
    if not p.exists():
        return maxw, maxh
    try:
        with _Image.open(p) as im:
            w, h = im.size
    except Exception:
        return maxw, maxh
    if crop:
        w, h = w * crop[2], h * crop[3]
    if src.lower().endswith('.png'):
        # 贴纸类抠图: 透明外框已留白, 直接按框走
        return maxw, maxh
    k = min(maxw / w, maxh / h)
    return round(w * k, 1), round(h * k, 1)


PUNCT = set("，。！？、；：“”‘’（）《》…—·,.!?;:\"'()<>-~")


def _text_w(text, size):
    """中文 1.0em / 英文 0.56em / 空格 0.32em。用 len*size 会高估到 1.7 倍。"""
    cjk = sum(1 for c in text if ord(c) > 0x2E80)
    asc = sum(1 for c in text if ord(c) < 128 and c != " ")
    sp = len(text) - cjk - asc
    return cjk * size + asc * size * 0.56 + sp * size * 0.32


def norm(s):
    return "".join(ch for ch in s if ch not in PUNCT and not ch.isspace())


# ---------------------------------------------------------------- 字幕对齐
def align_chars(subs, words):
    """把「原文」的每个字对上 ASR 的时间轴。

    关键原则: 文案以原文为准, 时间轴以语音为准。
    ASR 会把"下肚"听成"下渡"、把"半衰期"听成"半摔漆", 所以不能直接用转写文本,
    而要用 difflib 在【转写流】和【原文流】之间做模糊对齐: 对得上的字取词级时间,
    对不上的字(同音误写)取左右邻居插值。这样既不改原文, 也不会错位。
    """
    import difflib

    stream = []           # [(char, t0, t1)]
    for w in words:
        t = norm(w["text"])
        if not t:
            continue
        n = len(t)
        d = max(1e-3, w["t1"] - w["t0"])
        for i, ch in enumerate(t):
            stream.append((ch, w["t0"] + d * i / n, w["t0"] + d * (i + 1) / n))
    flat = "".join(c[0] for c in stream)

    # 原文流: 把所有字幕条的目标字连起来
    target_all, owner = [], []      # owner: 该字属于第几条字幕、在条内的第几个字(含标点)
    for si, s in enumerate(subs):
        for ci, ch in enumerate(s["text"]):
            if ch in PUNCT or ch.isspace():
                continue
            target_all.append(ch)
            owner.append((si, ci))
    target = "".join(target_all)

    # 模糊对齐: target 的第 j 个字 -> flat 的第 map[j] 个字
    mapping = [None] * len(target)
    sm = difflib.SequenceMatcher(None, flat, target, autojunk=False)
    for a, b, size in sm.get_matching_blocks():
        for k in range(size):
            mapping[b + k] = a + k
    # 未匹配(误写)的字: 用最近的已匹配邻居插值
    last = None
    for j in range(len(target)):
        if mapping[j] is None:
            nxt = next((mapping[x] for x in range(j + 1, len(target)) if mapping[x] is not None), None)
            if last is not None and nxt is not None:
                mapping[j] = round((last + nxt) / 2)
            elif last is not None:
                mapping[j] = min(last + 1, len(stream) - 1)
            elif nxt is not None:
                mapping[j] = max(nxt - 1, 0)
            else:
                mapping[j] = 0
        last = mapping[j]

    # 逐字取时间
    seq = []
    for j, ch in enumerate(target):
        idx = max(0, min(mapping[j], len(stream) - 1))
        seq.append((stream[idx][1], stream[idx][2]))

    out = []
    gi = 0                      # 全局游标: seq 是全部字幕连起来的一条流
    for si, s in enumerate(subs):
        text = s["text"]
        chars = []
        for ci, ch in enumerate(text):
            if ch in PUNCT or ch.isspace():
                j = max(0, gi - 1)
                t = seq[j][1] if seq else s["t1"]
                chars.append([round(t, 3), round(t, 3), ch])
            else:
                t0_, t1_ = seq[gi] if gi < len(seq) else (s["t0"], s["t1"])
                chars.append([round(t0_, 3), round(t1_, 3), ch])
                gi += 1
        # 单调钳制: ASR 模糊对齐在中英交界处可能产生微小回退,
        # 逐字时间必须单调递增(自检硬规则)。仅修正时间数值, 不改文案与视觉。
        prev_t0 = -1.0
        for c in chars:
            if c[0] < prev_t0:
                c[0] = round(prev_t0, 3)
            if c[1] < c[0]:
                c[1] = c[0]
            prev_t0 = c[0]
        out.append({"id": s["id"], "t0": s["t0"], "t1": s["t1"], "text": text, "chars": chars})
    return out


# ---------------------------------------------------------------- 流动笔记模式
def build_flow(sb, note, words):
    """光标式流动笔记。

    内容按时间顺序排在长纸上, 每个元素的 y 由 note.json 里的 cursor 决定(绝对纸面坐标),
    因此纸面永不重叠。镜头在元素出现的时刻对准它, 元素之间平滑插值 —— 书写速度
    随内容疏密自然变化, 而不是匀速平移。

    素材带 focus 时开一个"注视窗口" [a,b]: 镜头推近到素材中心(zoom 1→z), 圈注画完
    再退回到书写位置继续写; 窗口内不排其它元素, 所以退回来的落点就是下一行内容。
    """
    sc = note["scroll"]
    camOff = sc.get("camOff", 260)

    pauses = []
    for ne in note["els"]:
        if ne["type"] not in ("clip", "window") or not ne.get("focus"):
            continue
        f = ne["focus"]
        a = round(ne["t"] + f.get("lead", 0.40), 3)
        zi = round(a + f.get("in", 0.50), 3)
        zb = round(zi + f.get("hold", 1.6), 3)
        b = round(zb + f.get("out", 0.75), 3)
        pauses.append({"a": a, "b": b, "zi": zi, "zb": zb, "clip": ne,
                       "z": f.get("z", 1.95), "cyOff": f.get("cyOff", 0),
                       "cxOff": f.get("cxOff", 0)})
    pauses.sort(key=lambda p: p["a"])
    for p, q in zip(pauses, pauses[1:]):
        assert q["a"] >= p["b"] - 0.02, f"注视窗口重叠: {p['a']}-{p['b']} / {q['a']}-{q['b']}"

    els = []
    for i, ne in enumerate(note["els"]):
        t = ne["t"]
        ty = ne["type"]
        y = ne.get("y")
        base = {"id": "F%03d" % (i + 1), "z": 10, "t": t, "t1": ne.get("t1")}
        if ty == "wline":
            # 句子超宽时会顶出安全区：按可用宽度反算字号，宁小勿出画
            size = ne.get("size", 44)
            est = _text_w(ne["text"], size)
            align = ne.get("align", "center")
            # 可用宽度按对齐方式算：居中 800；左对齐是「从起点到安全区右沿」；右对齐反之。
            if align == "center":
                # 居中元素以 x 为中心：可用宽度 = 2×(安全区半宽 400 − |x|)
                avail = max(160, 2 * (400 - abs(ne["x"])))
            elif align == "left":
                avail = max(160, 400 - ne["x"])
            else:
                avail = max(160, 400 + ne["x"])
            if est > avail:
                size = max(24, round(size * avail / est, 1))
                if _text_w(ne["text"], size) > avail:
                    # 缩到最小字号还是放不下：退回居中，绝不让文字顶出安全区
                    align = "center"
                    ne = dict(ne, x=0)
            base.update(k="wline", x=ne["x"], y=y, text=ne["text"], size=size,
                        w=round(_text_w(ne["text"], size), 1), h=round(size * 1.3, 1),
                        align=ne.get("align", "center"), col=ne.get("col"), mark=ne.get("mark"),
                        dur=ne.get("dur", 0.9), seed=ne.get("seed", 9),
                        stroke=ne.get("stroke", True), weight=ne.get("weight"))
        elif ty == "icon":
            base.update(k="icon", x=ne["x"], y=y, src=ne["src"], size=ne.get("size", 140),
                        label=ne.get("label"), labelSize=ne.get("labelSize", 30),
                        seed=ne.get("seed", 21), dur=ne.get("dur", 0.6),
                        ring=ne.get("ring"), rot=ne.get("rot", 0))
        elif ty == "rel":
            base.update(k="rel", x1=ne["x1"], y1=ne["y1"], x2=ne["x2"], y2=ne["y2"],
                        label=ne.get("label"), labelSize=ne.get("labelSize", 26),
                        curve=ne.get("curve", 0), labelDy=ne.get("labelDy", 30),
                        col=ne.get("col"), dur=ne.get("dur", 0.9), flow=ne.get("flow", True))
        elif ty == "clip":
            win = next((p for p in pauses if p["clip"] is ne), None)
            # 推近(constructed)素材的尺寸必须同时满足两条硬约束，否则 fuzz 一测就露：
            #   ① 推近后不出画：w·z ≤ W-100、h·z ≤ H-340（下边要给字幕带留净空）
            #   ② 推近后看得清：w·z ≥ 700（整页截图缩到 520 时字只有 11px，等于没放大）
            z = win["z"] if win else 1.0
            maxw = min(ne["w"], (W - 100) / z)
            # 书写线锚定后，屏幕底边 = 1160 + h/2（camOff=-200 时），字幕带上沿 1366
            # => h ≤ 412。这条约束不是审美，是几何恒等式，fuzz 一放大就露。
            h_cap = 400
            maxh = min(ne["h"], (H - 340) / z, h_cap)
            w, h = fit(ne["src"], maxw, maxh, ne.get("crop"))
            if win:
                z = min(z, (W - 100) / w, (H - 340) / h)
                if w * z < 700:                       # 抬倍率凑够清晰度，上限 2.6
                    z = min(2.6, 700 / w)
                if w * z < 700:                       # 素材实在太小：把卡片本身放大
                    k = 700 / (w * z)
                    w, h = w * k, h * k
                win["z"] = round(z, 3)
            marks = []
            for m in ne.get("marks", []) or []:
                mm = dict(m)
                mm["t"] = round((win["zi"] if win else t) + m.get("at", 0.15), 3)
                marks.append(mm)
            base.update(k="clip", x=ne.get("x", 0), y=y, w=w, h=h, src=ne["src"],
                        cap=ne.get("cap"), rot=ne.get("rot", 0), dur=ne.get("dur", 0.8),
                        crop=ne.get("crop"), marks=marks)
        elif ty == "check":
            base.update(k="check", x=ne["x"], y=y, title=ne.get("title", "本片要点"),
                        items=ne.get("items", []), dIn=ne.get("dur", 1.2))
        elif ty in ("banner", "hero"):
            base.update(k="banner", x=ne.get("x", 0), y=y, w=ne.get("w", 860), h=ne.get("h", 190),
                        text=ne.get("text", ""), size=ne.get("size", 62), n=ne.get("n"),
                        sub=ne.get("sub"), fill=ne.get("fill"), rot=ne.get("rot", 0),
                        seed=ne.get("seed", 9), dur=ne.get("dur", 1.15),
                        plain=(ty == "hero"), lines=ne.get("lines"), frame=ne.get("frame", "ribbon"))
        elif ty == "seal":
            base.update(k="seal", x=ne.get("x", 0), y=y, w=ne.get("w", 170), h=ne.get("h", 170),
                        text=ne.get("text", "盖章"), size=ne.get("size", 58), col=ne.get("col"),
                        rot=ne.get("rot", -7), seed=ne.get("seed", 501),
                        dur=ne.get("dur", 0.5))
        elif ty in ("flow", "tags"):
            base.update(k=ty, x=ne.get("x", 0), y=y, w=ne.get("w", 860), h=ne.get("h", 150),
                        items=ne.get("items", []), label=ne.get("label"), size=ne.get("size", 27),
                        gap=ne.get("gap"), fill=ne.get("fill"), dur=ne.get("dur", 1.0))
        elif ty == "window":
            win = next((p for p in pauses if p["clip"] is ne), None)
            w, h = ne.get("w", 620), ne.get("h", 440)
            if win:
                z = win["z"]
                w = min(w, (W - 100) / z)
                h = min(h, (H - 340) / z, 400)
                if w * z < 700:
                    z = min(2.6, 700 / w); win["z"] = round(z, 3)
            marks = []
            for m in ne.get("marks", []) or []:
                mm = dict(m)
                mm["t"] = round((win["zi"] if win else t) + m.get("at", 0.15), 3)
                marks.append(mm)
            base.update(k="window", x=ne.get("x", 0), y=y, w=w, h=h, src=ne.get("src"),
                        url=ne.get("url"), crop=ne.get("crop"), cap=ne.get("cap"),
                        rot=ne.get("rot", 0), bar=ne.get("bar", 46), marks=marks,
                        stack=ne.get("stack"), dur=ne.get("dur", 0.85))
        elif ty == "compare":
            base.update(k="compare", x=ne.get("x", 0), y=y, w=ne.get("w", 860), h=ne.get("h", 420),
                        left=ne.get("left", {}), right=ne.get("right", {}),
                        leftFill=ne.get("leftFill"), rightFill=ne.get("rightFill"),
                        vs=ne.get("vs", "VS"), dur=ne.get("dur", 1.1))
        elif ty == "meter":
            base.update(k="meter", x=ne.get("x", 0), y=y, w=ne.get("w", 760), h=ne.get("h", 120),
                        label=ne.get("label"), value=ne.get("value", 0.5), text=ne.get("text"),
                        fill=ne.get("fill"), textSize=ne.get("textSize", 52), dur=ne.get("dur", 1.2))
        else:
            raise SystemExit(f"未知元素类型: {ty}")
        els.append(base)

    dur = sb.get("end_hold", 0) + max(s["t1"] for s in sb["subs"])

    # ---- 镜头路径: 锚点 = 每个元素"被写出来的那一刻"应当位于画面的位置 ----
    # 片尾清单比一行字高得多, 镜头要再往下留一点, 否则卡片下沿会钻进字幕纸条。
    def _anchor_y(e):
        if e["k"] == "check":
            return e["y"] - camOff - 170
        if e["k"] in ("banner", "compare", "window", "flow", "meter", "tags"):
            return e["y"] - camOff - 26          # 大块头多留一点，别让下沿贴住字幕带
        return e["y"] - camOff
    anchors = [[e["t"], _anchor_y(e)]
               for e in els if e["k"] in ("wline", "icon", "clip", "check",
                                          "banner", "flow", "window", "compare", "meter", "tags")]
    anchors.sort(key=lambda x: x[0])
    anchors.insert(0, [-0.5, anchors[0][1]])
    for i in range(1, len(anchors)):                       # 镜头只向下, 不允许回退
        anchors[i][1] = min(anchors[i][1], anchors[i - 1][1] - 8)

    def scroll_cy(t):
        if t <= anchors[0][0]:
            return anchors[0][1]
        for i in range(1, len(anchors)):
            if t <= anchors[i][0]:
                a0, a1 = anchors[i - 1], anchors[i]
                u = (t - a0[0]) / max(1e-6, a1[0] - a0[0])
                s = u * u * (3 - 2 * u)                    # smoothstep, 段间不顿挫
                return a0[1] + (a1[1] - a0[1]) * s
        return anchors[-1][1]

    def focused(t):
        return any(p["a"] < t < p["b"] for p in pauses)

    cam = []
    t = 0.0
    while t <= dur + 0.01:
        if not focused(t):
            cam.append([round(t, 3), 0.0, round(scroll_cy(t), 1), 1.0])
        t += 0.15
    for p in pauses:
        ne = p["clip"]
        cyc = round(ne["y"] + p["cyOff"], 1)
        cxc = round(ne.get("x", 0) + p["cxOff"], 1)
        cam.append([p["a"], 0.0, round(scroll_cy(p["a"]), 1), 1.0])
        cam.append([p["zi"], cxc, cyc, p["z"]])
        cam.append([p["zb"], cxc, cyc, p["z"]])
        cam.append([p["b"], 0.0, round(scroll_cy(p["b"]), 1), 1.0])
    cam.sort(key=lambda k: k[0])
    ded = []
    for k in cam:
        if ded and abs(k[0] - ded[-1][0]) < 1e-6:
            ded[-1] = k
        else:
            ded.append(k)
    cam = ded
    cam.append([round(dur, 3), 0.0, round(scroll_cy(dur), 1), 1.0])

    subs = align_chars(sb["subs"], words)

    # 真笔画字模：工程根 assets/glyphs.json（或片子目录自己的 glyphs.json）
    glyphs = {}
    for gp in (Path(FILM_DIR) / "glyphs.json", Path(FILM_DIR).parent.parent / "assets" / "glyphs.json"):
        if gp.exists():
            glyphs = json.loads(gp.read_text(encoding="utf-8"))
            break

    # images: 笔记元素引用的图片 + storyboard media
    images = []
    for ne in note["els"]:
        src = ne.get("src")
        if src and src not in images:
            images.append(src)
        for st in (ne.get("stack") or []):
            s2 = st.get("src") if isinstance(st, dict) else None
            if s2 and s2 not in images:
                images.append(s2)
    for s in sb["shots"]:
        for m in s.get("media", []) or []:
            if m.get("src") and m["src"] not in images:
                images.append(m["src"])

    # blocks: 供分镜表/自检按段落归属
    blocks = []
    for s in note["scenes"]:
        mid = (s["t0"] + s["t1"]) / 2
        blocks.append({"id": s["id"], "t0": s["t0"], "t1": s["t1"],
                       "cy": round(scroll_cy(mid) + ZONE_MID, 1),
                       "h": round(165 * (s["t1"] - s["t0"]), 1)})

    film = {
        "id": sb.get("id", "film"), "title": sb.get("title_text", ""),
        "w": W, "h": H, "fps": sb.get("fps", 30), "dur": round(dur, 2),
        "audio": sb.get("audio", "audio/voice_48k.wav"),
        "footer": sb.get("footer", ""), "images": images, "cam": cam,
        "els": els, "subs": subs, "blocks": blocks, "mode": "flow",
        "pauses": [{"a": p["a"], "b": p["b"], "zi": p["zi"], "zb": p["zb"], "z": p["z"],
                    "src": p["clip"].get("src"), "t": p["clip"]["t"]}
                   for p in pauses],
        "focus_clips": [p["clip"].get("src") for p in pauses],
        "glyphs": glyphs,
    }
    return film


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("film_dir")
    a = ap.parse_args()
    d = Path(a.film_dir)
    global FILM_DIR
    FILM_DIR = d
    sb = json.loads((d / "storyboard.json").read_text(encoding="utf-8"))
    wf = d / "words.json"
    words = json.loads(wf.read_text(encoding="utf-8")) if wf.exists() else []
    if not words:                      # 无 ASR 结果: 用字幕条端点均分
        words = [{"text": s["text"], "t0": s["t0"], "t1": s["t1"]} for s in sb["subs"]]
    nf = d / "note.json"
    if not nf.exists():
        raise SystemExit(f"{d}/note.json 缺失：notevido 只有流动笔记一种模式，note.json 是几何层，必需")
    note = json.loads(nf.read_text(encoding="utf-8"))
    film = build_flow(sb, note, words)
    fj = d / "film.json"
    new_text = json.dumps(film, ensure_ascii=False, indent=1)
    # 覆写前留住上一版：渲染只吃 film.json，回滚它就是回滚成片观感
    if fj.exists():
        old = fj.read_text(encoding="utf-8")
        if old != new_text:
            (d / "film.prev.json").write_text(old, encoding="utf-8")
    fj.write_text(new_text, encoding="utf-8")
    (d / "film.js").write_text("window.FILM = " + json.dumps(film, ensure_ascii=False) + ";\n",
                               encoding="utf-8")
    print(f"film.json  mode={film.get('mode','block')}  dur={film['dur']}s  els={len(film['els'])}  subs={len(film['subs'])}  cam={len(film['cam'])}")


if __name__ == "__main__":
    main()
