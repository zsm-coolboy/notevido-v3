#!/usr/bin/env python
"""素材政治审核工单：扫描 -> 生成待审清单 -> 回填校验。

本工具不做"自动判定政治敏感"（视觉判断必须由人/AI 逐张过目），
它做三件事：
  1. 扫描 films/<slug>/media 与 storyboard.json，列出每张待审素材
  2. 生成 AUDIT.md 工单（每张一行，结论待填）
  3. 校验：所有被引用的素材是否都已回填 audit.pass

用法:
  python audit.py films/<slug>            # 生成工单 + 校验
  python audit.py films/<slug> --sheet    # 同时拼一张接触表供逐张过目
"""
import argparse
import json
import subprocess
from pathlib import Path

CHECKS = [
    ("leader", "国家领导人 / 党政军机关 / 国旗国徽党徽"),
    ("map", "地图是否完整（台湾、海南、南海九段线、钓鱼岛）"),
    ("event", "敏感事件 / 敏感地区 / 民族宗教"),
    ("person", "可识别人物是否公众人物、是否被丑化或断章取义"),
    ("uniform", "涉军警 / 涉制服 / 涉执法"),
    ("logo", "境外势力标识 / 政治标语 / 竞选物料"),
    ("watermark", "水印 / 台标 / 其他平台 logo / 二维码 / 引流"),
    ("text", "画面内文字：错别字 / 谐音敏感 / 地域歧视"),
]


def collect(d: Path):
    sb = json.loads((d / "storyboard.json").read_text(encoding="utf-8"))
    rows = []
    for s in sb.get("shots", []):
        for m in s.get("media", []) or []:
            src = m.get("src")
            if not src:
                continue
            rows.append({
                "shot": s.get("id"), "src": src,
                "cap": m.get("cap", ""),
                "text": " ".join(s.get("notes", [])) or s.get("head", ""),
                "audit": m.get("audit"),
            })
    return sb, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("film_dir")
    ap.add_argument("--sheet", action="store_true", help="拼接触表供逐张过目")
    a = ap.parse_args()
    d = Path(a.film_dir)
    sb, rows = collect(d)

    seen, uniq = set(), []
    for r in rows:
        if r["src"] in seen:
            continue
        seen.add(r["src"])
        uniq.append(r)

    lines = [f"# 素材审核工单 · {sb.get('title_text', d.name)}", ""]
    lines.append(f"共 {len(uniq)} 张素材。逐张过下面 {len(CHECKS)} 项，任一不通过即 `BLOCK`。")
    lines.append("")
    lines.append("| # | 素材 | 出处段落 | 图注 | 结论 | 说明 |")
    lines.append("|---|---|---|---|---|---|")
    for i, r in enumerate(uniq, 1):
        ok = r["audit"] and r["audit"].get("pass")
        verdict = "PASS" if ok else "**待审**"
        note = (r["audit"] or {}).get("note", "")
        lines.append(f"| {i:02d} | `{r['src']}` | {r['shot']} | {r['cap']} | {verdict} | {note} |")
    lines.append("")
    lines.append("## 检查项")
    lines.append("")
    for k, txt in CHECKS:
        lines.append(f"- `{k}` {txt}")
    lines.append("")
    lines.append("回填格式（`storyboard.json` 的 `media[]`）：")
    lines.append("")
    lines.append('```json')
    lines.append('"audit": { "pass": true, "note": "公开图库 CC0，无人脸，无水印，无地图" }')
    lines.append('```')
    out = d / "AUDIT.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[audit] 工单 -> {out}")

    if a.sheet:
        imgs = [str(d / r["src"]) for r in uniq if (d / r["src"]).exists()]
        if imgs:
            lib = d.parents[1] / "lemo-opuscar"
            sheet = lib / "core/render/sheet.py"
            if sheet.exists():
                subprocess.run(["python", str(sheet), str(d / "out/audit_sheet.jpg"), *imgs,
                                "--cols", "4", "--w", "420"], check=False)
                print(f"[audit] 接触表 -> {d / 'out/audit_sheet.jpg'}")
            else:
                print("[audit] 跳过接触表：找不到 core/render/sheet.py")

    missing = [r["src"] for r in uniq if not (r["audit"] and r["audit"].get("pass"))]
    if missing:
        print(f"[audit] FAIL  未通过审核 {len(missing)} 张：")
        for m in missing:
            print(f"        - {m}")
        raise SystemExit(1)
    print(f"[audit] PASS  {len(uniq)} 张素材全部通过")


if __name__ == "__main__":
    main()
