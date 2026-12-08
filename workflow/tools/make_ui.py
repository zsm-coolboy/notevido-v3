#!/usr/bin/env python
"""自制 UI 面板 -> 素材图（真实界面拿不到时的兜底）。

  # 默认：把 templates/ui_panels.html 里所有 .panel 各截一张
  make_ui.py --slug jianying-auto
  # 只截其中几个
  make_ui.py --slug s --ids ui_permission,ui_timeline
  # 用自己改过的模板
  make_ui.py --slug s --html my_panels.html

输出：<slug>/media/ui_<id>.jpg，device_scale_factor=2（推近 1.88 倍仍清晰）
"""
import argparse
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).parent))
import _browser as B


def main():
    ap = argparse.ArgumentParser(description="自制 UI 面板截图")
    ap.add_argument("--slug", required=True)
    ap.add_argument("--html", default=str(SKILL / "templates" / "ui_panels.html"))
    ap.add_argument("--ids", help="逗号分隔的面板 id；默认扫全部 .panel")
    ap.add_argument("--scale", type=int, default=2)
    ap.add_argument("--quality", type=int, default=90)
    a = ap.parse_args()

    html = Path(a.html)
    if not html.exists():
        raise SystemExit(f"找不到模板：{html}")
    if not html.is_absolute():
        html = (Path.cwd() / html).resolve()

    out = B.media_dir(a.slug)
    sync_playwright = B.need_playwright()
    ok = 0
    with sync_playwright() as p:
        browser = B.launch(p)
        ctx = browser.new_context(viewport={"width": 1000, "height": 700},
                                  device_scale_factor=a.scale)
        page = ctx.new_page()
        page.goto(html.as_uri(), wait_until="load")
        page.wait_for_timeout(500)

        if a.ids:
            ids = [s.strip() for s in a.ids.split(",") if s.strip()]
            panels = [(i, page.locator(f"#{i}")) for i in ids]
        else:
            loc = page.locator(".panel")
            ids = page.eval_on_selector_all(
                ".panel", "els => els.map(e => e.id).filter(Boolean)")
            panels = [(i, loc.nth(n)) for n, i in enumerate(ids)]

        if not panels:
            raise SystemExit(f"{html} 里没有 .panel 元素")

        print(f"[make_ui] {len(panels)} 个面板 -> {out}")
        for pid, el in panels:
            if el.count() == 0:
                print(f"  SKIP #{pid} 不存在")
                continue
            dst = out / f"ui_{pid.replace('ui_', '')}.jpg"
            el.screenshot(path=str(dst), type="jpeg", quality=a.quality)
            box = el.bounding_box() or {}
            print(f"  OK   {dst.name}  {B.kb(dst)}KB  "
                  f"{int(box.get('width', 0))}x{int(box.get('height', 0))}  #{pid}")
            ok += 1
        browser.close()
    print(f"[make_ui] {ok}/{len(panels)} -> {out}")


if __name__ == "__main__":
    main()
