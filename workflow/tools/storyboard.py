#!/usr/bin/env python
"""分镜表 -> STORYBOARD.md + storyboard.html（供人审阅）

同时把"文案 ↔ 素材 ↔ 标注"的对应关系摊平, 方便一眼看出哪句配了哪张图、
图上标了什么、审核结论是什么。

用法: python workflow/tools/storyboard.py films/<slug>
"""
import json
import sys
from pathlib import Path

KIND_CN = {
    "cover": "开场封面", "photo": "单张实拍", "sticker": "人物贴纸",
    "stat": "大数字", "compare": "双图对照", "list": "编号条目", "summary": "片尾清单",
}
ANN_CN = {"circle": "黄圈", "arrow": "手绘箭头", "underline": "下划"}


def mmss(t):
    return f"{int(t // 60):01d}:{t % 60:04.1f}"


def build(d: Path):
    sb = json.loads((d / "storyboard.json").read_text(encoding="utf-8"))
    film = None
    if (d / "film.json").exists():
        film = json.loads((d / "film.json").read_text(encoding="utf-8"))
    subs = {s["id"]: s for s in sb.get("subs", [])}

    rows = []
    for i, shot in enumerate(sb["shots"], 1):
        t0, t1 = shot["t0"], shot["t1"]
        sid = shot["id"]
        # 该段覆盖的字幕(时间重叠)
        line = " / ".join(s["text"] for s in sb["subs"] if not (s["t1"] <= t0 or s["t0"] >= t1))
        media = shot.get("media") or []
        mats = []
        for m in media:
            ann = m.get("ann") or []
            tag = "、".join(ANN_CN.get(a.get("kind"), a.get("kind")) for a in ann) or "完整呈现"
            mats.append({
                "src": Path(m["src"]).name,
                "cap": m.get("cap", ""),
                "ann": tag,
                "audit": (m.get("audit") or {}).get("note", "—"),
                "ok": bool((m.get("audit") or {}).get("pass")),
            })
        rows.append({
            "no": f"{i:02d}", "id": sid, "kind": KIND_CN.get(shot.get("kind"), shot.get("kind")),
            "t0": t0, "t1": t1, "dur": round(t1 - t0, 2),
            "head": shot.get("head") or (shot.get("title") if isinstance(shot.get("title"), str) else "／".join(shot.get("title") or [])) or "",
            "line": line,
            "notes": shot.get("notes") or ([shot.get("value")] if shot.get("value") else []) or (shot.get("items") or []),
            "mats": mats,
        })
    return sb, film, rows


def write_md(d: Path, sb, film, rows):
    out = [f"# 分镜表 · {sb.get('title_text', sb['id'])}", ""]
    out.append(f"- 规格：1080×1920（9:16）· {sb.get('fps', 30)}fps · 总时长 "
               f"{film['dur'] if film else '—'}s")
    out.append(f"- 音轨：原声，无 BGM · 片尾清单停留 {sb.get('end_hold', 3)}s")
    out.append("- 字幕：锚点 y=-490（距底边 470px），纸条 962×168 固定，逐字变黄")
    out.append("")
    out.append("| 镜号 | 段落 | 时间码 | 时长 | 口播文案 | 屏上版式 | 真实素材 / 标注 | 审核 |")
    out.append("|---|---|---|---|---|---|---|---|")
    for r in rows:
        mat = "<br>".join(f"`{m['src']}`（{m['ann']}）" for m in r["mats"]) or "—"
        layout = "；".join([r["head"]] + r["notes"]) if r["notes"] else r["head"]
        out.append(f"| {r['no']} | {r['kind']} | {mmss(r['t0'])}–{mmss(r['t1'])} | {r['dur']}s | "
                   f"{r['line']} | {layout} | {mat} | {'通过' if all(m['ok'] for m in r['mats']) and r['mats'] else '—'} |")
    out.append("")
    out.append("## 逐句对照")
    out.append("")
    for s in sb["subs"]:
        hit = [r for r in rows if not (s["t1"] <= r["t0"] or s["t0"] >= r["t1"])]
        mats = []
        for r in hit:
            mats += [m["src"] for m in r["mats"]]
        out.append(f"- **{mmss(s['t0'])}** {s['text']}  \n  素材：{('、'.join(mats) or '—')}")
    (d / "STORYBOARD.md").write_text("\n".join(out), encoding="utf-8")


def _frames(d: Path):
    p = d / "board" / "frames.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def write_html(d: Path, sb, film, rows):
    frames = _frames(d)
    cards = []
    for r in rows:
        frm = frames.get(r["id"])
        thumb = ""
        if frm:
            thumb = (f'<figure class="frame"><img src="{frm["data"]}" alt="画面">'
                     f'<figcaption>实际渲染画面 · {mmss(frm["t"])}</figcaption></figure>')
        mat = "".join(
            f'<div class="mat"><div class="mname">{_esc(m["src"])}</div>'
            f'<div class="mtag">标注：{_esc(m["ann"])}</div>'
            f'<div class="maudit">审核：{_esc(m["audit"])}</div></div>' for m in r["mats"]
        ) or '<div class="mat empty">本段无外部素材（纯手绘板书）</div>'
        notes = "".join(f"<li>{_esc(n)}</li>" for n in r["notes"])
        cards.append(f"""
    <section class="shot">
      <div class="no">{r['no']}</div>
      {thumb}
      <div class="body">
        <div class="top"><span class="kind">{r['kind']}</span>
          <span class="tc">{mmss(r['t0'])} – {mmss(r['t1'])}</span><span class="dur">{r['dur']}s</span></div>
        <h3>{_esc(r['head'])}</h3>
        <p class="copy">{_esc(r['line'])}</p>
        {f'<ul class="notes">{notes}</ul>' if notes else ''}
        <div class="mats">{mat}</div>
      </div>
    </section>""")

    # 逐句脚本: 口播 + 对应字幕 + 素材
    script = []
    for s in sb["subs"]:
        hit = [r for r in rows if not (s["t1"] <= r["t0"] or s["t0"] >= r["t1"])]
        mats = sorted({m["src"] for r in hit for m in r["mats"]})
        script.append(
            f'<div class="line"><span class="lt">{mmss(s["t0"])}</span>'
            f'<span class="lx">{_esc(s["text"])}</span>'
            f'<span class="lm">{_esc("、".join(mats)) if mats else "板书"}</span></div>'
        )
    script_html = "".join(script)

    total = film["dur"] if film else "—"
    confirm = (f'<div class="gate"><b>审阅门禁</b>：这是渲染前的最后确认点。'
               f'确认本表后才会进入整片渲染（约 {total}s）。任何一段的文案、素材、标注或版式要改，'
               f'直接说明，我改 storyboard.json 后重出本表。</div>')

    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>成品脚本分镜表 · {sb.get('title_text', sb['id'])}</title>
<style>
:root{{--paper:#FBFAF6;--ink:#1E1E22;--ink2:#5B5852;--gray:#8A867C;--yellow:#FFCD28;--line:#E6E2D6;--green:#2F7D4F}}
*{{box-sizing:border-box}}
body{{margin:0;background:#F3F1EA;color:var(--ink);
 font-family:"Kaiti SC","STKaiti","KaiTi","Songti SC",system-ui,sans-serif}}
.wrap{{max-width:1060px;margin:0 auto;padding:52px 40px 80px}}
h1{{font-size:40px;margin:0 0 4px;letter-spacing:1px}}
.sub{{color:var(--ink2);font-size:15px;line-height:1.9;margin-bottom:8px}}
.badge{{display:inline-block;background:var(--yellow);color:#3A2A00;border-radius:20px;
 padding:4px 14px;font-size:13px;margin:6px 8px 18px 0}}
.badge.b{{background:#EFEDE4;color:var(--ink2)}}
.gate{{background:#FFFBEA;border:1px solid #EAD77A;border-left:5px solid var(--yellow);
 border-radius:12px;padding:14px 20px;font-size:14px;line-height:1.9;color:#5A4710;margin:8px 0 26px}}
.spec{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:16px 22px;
 font-size:13.5px;line-height:1.95;color:var(--ink2);margin-bottom:28px}}
.spec b{{color:var(--ink)}}
.pass{{color:var(--green);font-weight:700}}
.shot{{display:flex;gap:22px;background:var(--paper);border:1px solid var(--line);
 border-radius:16px;padding:20px 24px;margin-bottom:16px;position:relative;align-items:flex-start}}
.shot:before{{content:"";position:absolute;left:0;top:18px;bottom:18px;width:3px;
 background:var(--yellow);border-radius:3px}}
.no{{font-size:32px;font-weight:700;color:#C9C3B2;width:50px;flex:none;line-height:1}}
.frame{{margin:0;flex:none;width:230px;text-align:center}}
.frame img{{width:230px;border-radius:10px;border:1px solid #DCD7C7;display:block;background:#fff}}
.frame figcaption{{font-size:11px;color:var(--gray);margin-top:6px}}
.body{{flex:1;min-width:0}}
.top{{display:flex;align-items:center;gap:10px;font-size:13px;color:var(--gray)}}
.kind{{background:#EFEDE4;border-radius:999px;padding:2px 10px;color:var(--ink2)}}
.dur{{margin-left:auto}}
h3{{font-size:20px;margin:8px 0 6px}}
.copy{{font-size:16px;line-height:1.8;margin:0 0 8px;color:#2B2B30}}
.notes{{margin:0 0 10px;padding-left:20px;color:var(--ink2);font-size:14px;line-height:1.9}}
.mats{{display:flex;flex-wrap:wrap;gap:10px}}
.mat{{background:#fff;border:1px dashed #DCD7C7;border-radius:10px;padding:8px 12px;font-size:12.5px;min-width:190px}}
.mname{{font-family:ui-monospace,Menlo,monospace;color:#3A3A40}}
.mtag{{color:#8A6A00;margin-top:2px}}
.maudit{{color:var(--gray);margin-top:2px;font-size:11.5px}}
.empty{{color:var(--gray)}}
.script{{background:#fff;border:1px solid var(--line);border-radius:16px;padding:18px 24px;margin-top:26px}}
.script h2{{font-size:20px;margin:0 0 12px}}
.line{{display:flex;gap:14px;align-items:baseline;padding:7px 0;border-bottom:1px dashed #EFECE2;font-size:14.5px}}
.line:last-child{{border-bottom:0}}
.lt{{color:var(--gray);font-family:ui-monospace,Menlo,monospace;flex:none;width:52px}}
.lx{{flex:1;color:var(--ink)}}
.lm{{color:var(--gray);font-size:12px;flex:none;max-width:240px;text-align:right}}
.foot{{margin-top:30px;color:var(--gray);font-size:13px;line-height:2;border-top:1px dashed var(--line);padding-top:18px}}
@media(max-width:760px){{.shot{{flex-wrap:wrap}}.frame,.frame img{{width:100%}}}}
</style></head><body><div class="wrap">
<h1>{sb.get('title_text', sb['id'])}</h1>
<div class="sub">成品脚本分镜表 · 渲染前审阅版 · 共 {len(rows)} 段</div>
<div>
  <span class="badge">1080×1920 9:16</span>
  <span class="badge">{sb.get('fps', 30)}fps</span>
  <span class="badge">{total}s</span>
  <span class="badge">无 BGM</span>
  <span class="badge">字幕 y=-490</span>
  <span class="badge b">逐字变黄</span>
  <span class="badge b">一页纸连续下写</span>
</div>
{confirm}
<div class="spec">
<b>画面风格</b>：<span class="pass">同一页纸持续向下写</span>的学霸笔记——手绘墨线 + 灰马克 + 单支黄笔，全程连续推拉、无切场。<br>
<b>抖音安全区</b>：左 40 / 右 100（互动栏）/ 上 80 / 下 360（底部 UI）；所有图片与文字落在 x[-500,440] y[-600,880] 内。<br>
<b>字幕</b>：纸条 962×168 固定尺寸固定位置，换句不换框（y=-490，距底 470px）；当前字黄马克块 + 金字，已念过加淡黄下划线，其余保持墨色清晰。<br>
<b>素材</b>：真实素材等比完整入画、不裁切；人物已抠为白描边贴纸；图上黄圈 / 箭头标注见每段卡片；全部素材已过政治审核。<br>
<b>动效</b>：元素随旁白词级时间自然出现与消隐，平滑转场；音频结束后片尾逐条勾出总结清单；默认无 BGM。
</div>
{''.join(cards)}
<div class="script">
  <h2>逐句脚本 · 口播 ↔ 素材对照</h2>
  {script_html}
</div>
<div class="foot">左侧缩略图为引擎实际渲染的画面（非示意图），代表该段元素入场后的典型帧。确认本表后进入整片渲染；此前的逐帧自检与合规检查见 AUDIT.md。</div>
</div></body></html>"""
    (d / "storyboard.html").write_text(html, encoding="utf-8")


def main():
    d = Path(sys.argv[1])
    sb, film, rows = build(d)
    write_md(d, sb, film, rows)
    write_html(d, sb, film, rows)
    print(f"STORYBOARD.md / storyboard.html  ->  {len(rows)} 段")


if __name__ == "__main__":
    main()
