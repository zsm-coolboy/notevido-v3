#!/usr/bin/env python
"""shot_plan.py — 把 plan.md 拍成一张编辑器截图（media/ui_plan.jpg）。

片段里的 "只写一份 plan" 需要一张真实截图；plan 改了以后重拍一次，
避免画面里还写着上一版的 banner/w 语法。

用法：
  python workflow/tools/shot_plan.py films/<slug> [--out media/ui_plan.jpg] [--size 1000x700]
"""
import argparse
import html
import re
import subprocess
import tempfile
from pathlib import Path

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

CSS = """
*{box-sizing:border-box}body{margin:0;background:#FDFDFC;font-family:Consolas,'Cascadia Mono',monospace;
color:#24292F;-webkit-font-smoothing:antialiased}
.bar{height:46px;display:flex;align-items:center;justify-content:center;color:#A8ACB2;font-size:14px;
border-bottom:1px solid #EFEFEC;letter-spacing:.04em}
.code{padding:14px 0 20px 0;font-size:13px;line-height:27px}
.row{display:flex;white-space:pre}
.no{width:78px;text-align:right;padding-right:18px;color:#B9BDC3;font-size:13px;user-select:none}
.tx{flex:1;padding-right:24px}
.meta{color:#2F6FEB}.ty{color:#C7254E;font-weight:600}.kw{color:#8250DF}
.fld{color:#8A8F98}.val{color:#0A7D33}.dim{color:#B0B4BA}.cmt{color:#9AA0A6;font-style:italic}
"""


def esc(s):
    return html.escape(s).replace(" ", "&nbsp;")


def line_html(s):
    if not s.strip():
        return ""
    if s.lstrip().startswith("#"):
        return f'<span class="cmt">{esc(s)}</span>'
    if s.startswith("@"):
        m = re.match(r"(@\w+)(\s*)(.*)", s)
        if m:
            return f'<span class="meta">{m.group(1)}</span>{m.group(2)}<span class="val">{esc(m.group(3))}</span>'
        return f'<span class="meta">{esc(s)}</span>'
    ty, _, rest = s.partition(" ")
    out = f'<span class="ty">{esc(ty)}</span>'
    if not rest:
        return out
    out += " "
    # | 之后是字段：k=v 灰+值绿
    parts = rest.split("|")
    out += esc(parts[0].rstrip())
    for p in parts[1:]:
        out += '<span class="fld"> |' + esc(p.rstrip()) + "</span>"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("film_dir")
    ap.add_argument("--out", default="media/ui_plan.jpg")
    ap.add_argument("--size", default="1000x700")
    ap.add_argument("--title", default="plan.md — 视觉笔记稿")
    a = ap.parse_args()
    D = Path(a.film_dir).resolve()
    plan = (D / "plan.md").read_text(encoding="utf-8-sig").splitlines()
    rows = []
    for i, s in enumerate(plan, 1):
        rows.append(f'<div class="row"><div class="no">{i}</div><div class="tx">{line_html(s)}</div></div>')
    doc = f"""<!doctype html><meta charset="utf-8"><style>{CSS}</style>
<div class="bar">{html.escape(a.title)}</div><div class="code">{''.join(rows)}</div>"""
    w, h = [int(x) for x in a.size.lower().split("x")]
    tmp = Path(tempfile.gettempdir()) / "shot_plan.html"
    tmp.write_text(doc, encoding="utf-8")
    out = D / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    f"--window-size={w},{h}", f"--screenshot={out}", tmp.as_uri()],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"[shot_plan] -> {out}")


if __name__ == "__main__":
    main()
