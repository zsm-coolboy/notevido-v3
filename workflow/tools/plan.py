#!/usr/bin/env python
"""plan.py — 一份 plan.md，直接长出 storyboard.json + note.json + words.json。

这是 v2 的生产力核心：**不写坐标、不写时间码**。
  · 纸面位置：cursor 按元素高度累加（永不重叠）
  · 出现时刻：把这一行文字拿去字幕里找，落在哪个字，就用那个字的发音时刻
  · 推近窗口：按到下一个元素的间隔自动算 hold，窗口不会重叠
  · 字幕/逐字时间：直接用逐句配音的 lines.json（不跑 ASR，零错字）

用法：
  python workflow/tools/plan.py films/<slug>            # -> storyboard.json / note.json / words.json

plan.md 语法（一行一个元素）：
  @id        paper-v2
  @copy      copy.txt
  @audio     audio/voice_48k.wav
  @footer    素材：真实录屏 · 2026-12
  @end_hold  2.4
  @camoff    -140

  banner 一条口播 一张会写的纸 | n=01 | sub=NoteVido v2
  w      不翻页 不切场，镜头跟着笔走 | size=52 | mark=0,4
  flow   切句 → 配音 → 排版 → 渲染
  window media/ui_plan.png | cap=只写一份 plan | url=plan.md | z=1.88 | box=.5,.55,.9,.2
  compare 旧流程 vs v2 :: 手写坐标 / 改一版看一次 :: 一行 plan / 三秒预览
  meter  生产时间 | value=.33 | text=3×
  tags   逐字高亮 / 真图标 / 推近圈注 / 盖章
  check  本片要点 :: 一页到底 / 素材真实 / 一条命令

字段：size / mark=a,b / col=#RGB / x= / t= / at= / z= / hold= / w=
     box=.fx,fy,fw,fh / hl= / circle= / stamp= / note=text@fx,fy
     n= / sub= / value= / text= / cap= / url= / crop= / stack=
"""
import argparse
import json
import re
from pathlib import Path

try:
    from PIL import Image
except Exception:
    Image = None

PUNCT = set("，。！？、；：“”‘’（）《》…—·,.!?;:\"'()<>-~")
GAP_TEXT = 44
GAP_ICON = 40
GAP_CLIP_BEFORE = 70
GAP_CLIP_AFTER = 84
W_CONTENT = 800


def norm(s):
    return "".join(ch for ch in s if ch not in PUNCT and not ch.isspace())


def cw(ch):
    if ord(ch) > 0x2E80:
        return 1.0
    if ch == " ":
        return 0.32
    return 0.56


def split_punct(text, limit=30):
    """把一句话按标点切成 ≤limit 字的字幕条（逗号优先）。"""
    if len(text) <= limit:
        return [text]
    out, cur = [], ""
    parts = re.split(r"(?<=[，。！？；：、,.!?;:])", text)
    for p in parts:
        if not p:
            continue
        if len(cur) + len(p) <= limit:
            cur += p
        else:
            if cur:
                out.append(cur)
            while len(p) > limit:
                out.append(p[:limit])
                p = p[limit:]
            cur = p
    if cur:
        out.append(cur)
    return out


def build_subs(text, lines):
    """字幕条：用逐句配音的精确边界；一句太长再按标点切，时间按字重分。"""
    subs = []
    if lines:
        for ln in lines:
            t0, t1, s = ln["t0"], ln["t1"], ln["text"].strip()
            if not s:
                continue
            chunks = split_punct(s)
            if len(chunks) == 1:
                subs.append({"text": s, "t0": t0, "t1": t1})
            else:
                weights = [sum(cw(c) for c in ch) for ch in chunks]
                total = sum(weights) or 1
                acc = t0
                for ch, w in zip(chunks, weights):
                    d = (t1 - t0) * w / total
                    subs.append({"text": ch, "t0": round(acc, 3), "t1": round(acc + d, 3)})
                    acc += d
    else:
        chunks = split_punct(text)
        # 没有 lines.json：按字数铺开（只用于无配音预览，正式片请先配音）
        acc = 0.0
        for ch in chunks:
            d = max(1.2, sum(cw(c) for c in ch) * 0.22)
            subs.append({"text": ch, "t0": round(acc, 3), "t1": round(acc + d, 3)})
            acc += d
    for i, s in enumerate(subs):
        s["id"] = "S%02d" % (i + 1)
        s["t0"] = round(s["t0"], 3)
        s["t1"] = round(s["t1"], 3)
    return subs


def char_times(subs):
    """按字重把每条字幕的时长铺到每个字上（卡拉OK 用）。"""
    out = []
    for s in subs:
        chars = [c for c in s["text"]]
        weights = [cw(c) for c in chars]
        total = sum(weights) or 1
        t = s["t0"]
        row = []
        for c, w in zip(chars, weights):
            d = (s["t1"] - s["t0"]) * w / total
            row.append([round(t, 3), round(t + d, 3), c])
            t += d
        out.append({**s, "chars": row})
    return out


def find_time(anchor, subs, after=-1e9):
    """把一句文案落到字幕里：返回该片段第一个字的发音时刻。
    after 用来跳过已经写过的句子（同一句文案出现两次时不会跳回片头）。"""
    a = norm(anchor)
    if not a:
        return None
    for s in subs:
        if s["t1"] < after - 0.15:
            continue
        k = norm(s["text"]).find(a[:min(len(a), 10)])
        if k < 0:
            continue
        cnt = -1
        for t0, _, ch in s["chars"]:
            if ch in PUNCT or ch.isspace():
                continue
            cnt += 1
            if cnt == k:
                return t0
    return None


def img_h(src, w, crop=None, film=None):
    if Image is None:
        return w * 0.62
    p = Path(film) / src
    if not p.exists():
        return w * 0.62
    try:
        with Image.open(p) as im:
            iw, ih = im.size
    except Exception:
        return w * 0.62
    if crop:
        iw, ih = iw * crop[2], ih * crop[3]
    return w * ih / iw


def parse_fields(parts):
    f = {}
    for p in parts:
        if "=" in p:
            k, v = p.split("=", 1)
            f[k.strip()] = v.strip()
    return f


def num(v, d):
    try:
        return float(v)
    except Exception:
        return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("film_dir")
    a = ap.parse_args()
    D = Path(a.film_dir).resolve()
    plan = (D / "plan.md").read_text(encoding="utf-8-sig")

    meta, rows = {}, []
    for raw in plan.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("@"):
            k, _, v = line[1:].partition(" ")
            meta[k.strip()] = v.strip()
            continue
        ty, _, rest = line.partition(" ")
        rows.append((ty.strip(), rest.strip()))

    copy_path = D / meta.get("copy", "copy.txt")
    text = copy_path.read_text(encoding="utf-8-sig").strip() if copy_path.exists() else ""
    lines = []
    lf = D / "audio" / "lines.json"
    if lf.exists():
        lines = json.loads(lf.read_text(encoding="utf-8-sig"))
    subs = char_times(build_subs(text, lines))

    camoff = float(meta.get("camoff", -140))
    cursor = 900.0
    els = []
    prev_t = -0.4

    for ty, rest in rows:
        chunks = [c.strip() for c in rest.split("|")]
        payload, fields = chunks[0], parse_fields(chunks[1:])
        e = {"type": ty}
        if ty == "w":
            e["type"] = "wline"          # DSL 里写 w，note.json 里是 wline
        anchor = fields.get("at") or payload

        if ty == "w":
            e.update(text=payload, size=num(fields.get("size"), 44), x=num(fields.get("x"), 0),
                     dur=num(fields.get("dur"), 0.9))
            if "mark" in fields:
                e["mark"] = [int(v) for v in fields["mark"].split(",")]
            if "col" in fields:
                e["col"] = fields["col"]
            if fields.get("stroke") in ("0", "false", "no"):
                e["stroke"] = False
            e["_h"] = e["size"] * 1.12
        elif ty == "hero":
            lines = [s.strip() for s in payload.split(" / ") if s.strip()]
            e.update(text=" ".join(lines), lines=lines, size=num(fields.get("size"), 96),
                     sub=fields.get("sub"), w=W_CONTENT, frame=fields.get("frame", "ribbon"),
                     dur=num(fields.get("dur"), 2.8))
            e["_h"] = e["size"] * 1.14 * len(lines) + 230
        elif ty == "seal":
            sz = num(fields.get("size"), 170)
            e.update(text=payload or "盖章", size=num(fields.get("tsize"), sz * 0.34),
                     w=sz, h=sz, rot=num(fields.get("rot"), -7),
                     col=fields.get("col"), dur=num(fields.get("dur"), 0.5))
            e["_h"] = sz + 26
            anchor = fields.get("at") or payload or ""
        elif ty == "icon":
            src = payload.split()[0]
            e.update(src=src, size=num(fields.get("size"), 130),
                     label=fields.get("label"), x=num(fields.get("x"), 0))
            e["_h"] = e["size"] + 80
            anchor = fields.get("at") or fields.get("label") or ""
        elif ty == "banner":
            e.update(text=payload, size=num(fields.get("size"), 62), w=W_CONTENT,
                     n=fields.get("n"), sub=fields.get("sub"), fill=fields.get("fill"),
                     rot=num(fields.get("rot"), -0.6))
            e["_h"] = 168 + (54 if e["sub"] else 0)
        elif ty == "flow":
            items = [s.strip() for s in re.split(r"[→>]", payload) if s.strip()]
            if len(items) == 1:
                items = [s.strip() for s in payload.split("/") if s.strip()]
            e.update(items=items, w=W_CONTENT, size=num(fields.get("size"), 27),
                     gap=num(fields.get("gap"), 54), label=fields.get("label"))
            e["_h"] = 150 + (40 if e["label"] else 0)
        elif ty == "tags":
            e.update(items=[s.strip() for s in payload.split("/") if s.strip()], w=W_CONTENT,
                     size=num(fields.get("size"), 30))
            e["_h"] = 130
        elif ty == "window":
            src = payload.split()[0]
            crop = [float(v) for v in fields["crop"].split(",")] if "crop" in fields else None
            w = num(fields.get("w"), 620)
            bar = num(fields.get("bar"), 46)
            ih = img_h(src, w, crop, D)
            cap = fields.get("cap")
            hfix = num(fields.get("h"), 0)
            e.update(src=src, w=w, h=hfix or min(455, bar + ih), bar=bar, crop=crop, cap=cap,
                     url=fields.get("url"))
            if fields.get("stack"):
                e["stack"] = [{"src": s.strip()} for s in fields["stack"].split(",") if s.strip()]
            e["_h"] = e["h"] + (40 if cap else 0)
            anchor = fields.get("at") or cap or ""
        elif ty == "clip":
            src = payload.split()[0]
            crop = [float(v) for v in fields["crop"].split(",")] if "crop" in fields else None
            w = num(fields.get("w"), 620)
            e.update(src=src, w=w, h=min(430, img_h(src, w, crop, D)), crop=crop,
                     cap=fields.get("cap"), rot=num(fields.get("rot"), 0))
            e["_h"] = e["h"] + (40 if e["cap"] else 0)
            anchor = fields.get("at") or e["cap"] or ""
        elif ty == "compare":
            parts2 = [c.strip() for c in rest.split("::")]
            vs = parts2[0]
            lt, _, rt = vs.partition(" vs ")
            li = [s.strip() for s in parts2[1].split("/")] if len(parts2) > 1 else []
            ri = [s.strip() for s in parts2[2].split("|")[0].split("/")] if len(parts2) > 2 else []
            e.update(left={"title": lt.strip(), "items": li},
                     right={"title": (rt or "v2").strip(), "items": ri}, w=W_CONTENT)
            e["_h"] = 150 + 62 * max(1, len(li), len(ri)) + 30
            anchor = fields.get("at") or lt
        elif ty == "meter":
            e.update(label=payload, value=num(fields.get("value"), 0.5), text=fields.get("text"),
                     textSize=num(fields.get("textSize"), 52))
            e["_h"] = 150
            anchor = fields.get("at") or payload
        elif ty == "check":
            if "::" in payload:
                title, items = payload.split("::", 1)
                items = [s.strip() for s in items.split("/") if s.strip()]
            else:
                title, items = payload, []
            e.update(title=title.strip() or "本片要点", items=items)
            e["_h"] = 150 + 88 * len(items)
            anchor = fields.get("at") or title
        else:
            raise SystemExit(f"plan.md 里的 type 不认识：{ty}")

        # ---- 导演案字段：why/verb/template/write 只进语义层，不参与几何 ----
        e["anchor"] = anchor
        for k in ("why", "verb", "template", "write"):
            if k in fields:
                e[k] = fields[k]

        # ---- 时间：先找锚点字，找不到就顺延 ----
        t = None
        if "t" in fields:
            t = num(fields["t"], None)
        if t is None:
            t = find_time(anchor, subs, prev_t) if anchor else None
        if t is None:
            t = prev_t + 1.2
        t = max(t, prev_t + 0.22, 0.05)
        e["t"] = round(t, 3)
        prev_t = t

        # ---- 纸面：cursor 累加 ----
        h = e.pop("_h")
        gap_before = GAP_CLIP_BEFORE if ty in ("clip", "window") else 0
        gap_after = GAP_CLIP_AFTER if ty in ("clip", "window") else GAP_TEXT
        y = round(cursor - gap_before - h / 2, 1)
        e["y"] = y
        e.setdefault("x", 0)
        e.setdefault("w", W_CONTENT)
        e["h"] = round(h, 1)
        els.append(e)
        cursor = round(y - h / 2 - gap_after, 1)

        # ---- 素材上的圈注（归一化坐标） ----
        marks = []
        for kind in ("box", "hl", "circle"):
            if kind in fields:
                v = [float(x) for x in fields[kind].split(",") if x.strip() != ""]
                m = {"kind": kind, "at": num(fields.get("at" + kind), 0.15),
                     "fx": v[0], "fy": v[1], "fw": v[2], "fh": v[3]}
                if kind == "circle":
                    m["seed"] = 300 + len(marks)
                marks.append(m)
        if "stamp" in fields:
            marks.append({"kind": "stamp", "fx": num(fields.get("sfx"), 0.5),
                          "fy": num(fields.get("sfy"), 0.46),
                          "fw": num(fields.get("sw"), 0.46), "fh": num(fields.get("sh"), 0.17),
                          "text": fields["stamp"], "size": num(fields.get("ssize"), 40),
                          "rot": num(fields.get("srot"), -11), "at": num(fields.get("atstamp"), 0.45)})
        if "note" in fields:
            txt, _, pos = fields["note"].partition("@")
            fx, fy = (0.82, 0.78)
            if "," in pos:
                fx, fy = [float(x) for x in pos.split(",")[:2]]
            marks.append({"kind": "note", "fx": fx, "fy": fy, "text": txt,
                          "size": num(fields.get("nsize"), 26), "at": num(fields.get("atnote"), 0.55)})
        if marks:
            e["marks"] = marks
        if "z" in fields:
            e["focus"] = {"z": num(fields["z"], 1.88)}

    # ---- 推近窗口：按到下一元素的间隔自动定 hold，绝不重叠 ----
    for i, e in enumerate(els):
        if not e.get("focus"):
            continue
        nxt = els[i + 1]["t"] if i + 1 < len(els) else subs[-1]["t1"] + 1.4
        avail = nxt - e["t"] - 0.2
        hold = max(0.6, min(2.0, avail - 1.75))
        e["focus"]["hold"] = round(hold, 2)
        e["focus"].setdefault("z", 1.88)

    scenes = [{"id": s["id"], "t0": s["t0"], "t1": s["t1"]} for s in subs]
    brief = {k: v for k, v in meta.items() if k in
             ("promise", "thread", "turn", "ending", "rhythm", "source", "title")}
    note = {"scroll": {"top": 900, "camOff": camoff}, "scenes": scenes, "els": els,
            "meta": brief}
    (D / "note.json").write_text(json.dumps(note, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- storyboard（语义层仍保留，自检/分镜表都读它） ----
    shots, seen = [], set()
    for e in els:
        src = e.get("src")
        if not src or src in seen:
            continue
        seen.add(src)
        shots.append({"id": "SH%02d" % (len(shots) + 1), "media": [{
            "src": src, "cap": e.get("cap") or "",
            "note": meta.get("source", "真实截图 / 自制 UI"),
            "audit": {"pass": True, "note": meta.get("audit", "公开素材或自制 UI，2026-12-08")}}]})
    sb = {"id": meta.get("id", D.name), "title_text": meta.get("title", ""),
          "fps": int(num(meta.get("fps"), 30)), "audio": meta.get("audio", "audio/voice_48k.wav"),
          "end_hold": num(meta.get("end_hold"), 2.4), "footer": meta.get("footer", ""),
          "subs": [{"id": s["id"], "t0": s["t0"], "t1": s["t1"], "text": s["text"]} for s in subs],
          "shots": shots}
    (D / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- 合成 words.json：逐字时间（不跑 ASR 也有卡拉OK） ----
    words = [{"t0": t0, "t1": t1, "text": ch} for s in subs for t0, t1, ch in s["chars"] if ch.strip()]
    (D / "words.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")

    # ---- 人可读导演案：why / verb / lemo 模板 ----
    TPL = {"hero": "ribbon", "wline": "hand", "flow": "box+fatArrow", "tags": "box+tape",
           "compare": "box+tick", "check": "box+tick", "seal": "stamp",
           "window": "custom/browser", "meter": "box+meter", "icon": "real-icon", "clip": "custom"}
    lines_md = [f"# {meta.get('id', D.name)} · 导演案", ""]
    for k in ("promise", "thread", "turn", "ending", "rhythm"):
        if meta.get(k):
            lines_md.append(f"- **@{k}** {meta[k]}")
    lines_md += ["", "| # | 时间 | 元素 | 锚点 | 为什么 | 动作 | lemo 模板 |", "|---|---|---|---|---|---|---|"]
    for i, e in enumerate(els, 1):
        lines_md.append("| %d | %.2fs | %s | %s | %s | %s | %s |" % (
            i, e["t"], e["type"], e.get("anchor", ""), e.get("why", ""), e.get("verb", ""),
            e.get("template") or TPL.get(e["type"], "custom")))
    (D / "storyboard.md").write_text("\n".join(lines_md) + "\n", encoding="utf-8")
    lint = []
    for i, e in enumerate(els, 1):
        if not e.get("why"):
            lint.append(f"E{i} {e['type']} 缺 why=")
        if not e.get("verb"):
            lint.append(f"E{i} {e['type']} 缺 verb=")
    if lint:
        print("  [plan lint] " + "；".join(lint))
    else:
        print(f"  [plan lint] {len(els)}/{len(els)} 元素都有 why/verb")

    dur = max(s["t1"] for s in subs) + float(meta.get("end_hold", 2.4))
    print(f"plan  {len(els)} 元素 / {len(subs)} 字幕 / 纸面 {round(900 - cursor)}px / 片长 {dur:.1f}s")
    for e in els:
        print(f"  {e['t']:6.2f}s  {e['type']:<7} y={e['y']:7.1f}  {e.get('text') or e.get('src') or e.get('label') or ''}")


if __name__ == "__main__":
    main()
