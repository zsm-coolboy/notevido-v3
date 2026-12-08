#!/usr/bin/env python
"""官方图标 -> 透明 PNG（笔记流里 App 图标用这个，不用截图里的二手图标）。

  # 扫一个目录，全部转（svg/ico/png/webp）
  make_icons.py --slug jianying-auto --src media/icons
  # 单个文件，指定填充色（simple-icons 的 SVG 是 currentColor，默认黑）
  make_icons.py --slug s --src jianying.svg --fill "#E8443A"
  # 多个上色规则
  make_icons.py --slug s --src icons --fill github=#1E1E22 --fill chrome=#2A7AE4

输出：<slug>/media/icons/ic_<stem>.png（边长 --size，默认 300，透明背景）
同名已存在的会覆盖；转换后打印 alpha 通道统计，纯不透明说明去背景失败。
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import _browser as B

RASTER = {".ico", ".png", ".webp", ".jpg", ".jpeg", ".bmp"}


def render_svg(page, svg_text, size, fill):
    if fill:
        svg_text = svg_text.replace("<svg ", '<svg fill="%s" ' % fill, 1)
        svg_text = svg_text.replace('fill="currentColor"', 'fill="%s"' % fill)
    doc = (
        '<!doctype html><html><head><meta charset="utf-8"><style>'
        'html,body{margin:0;background:transparent}'
        '#wrap{width:%dpx;height:%dpx;display:flex;align-items:center;justify-content:center}'
        '#wrap svg{width:88%%;height:88%%}'
        '</style></head><body><div id="wrap">%s</div></body></html>'
    ) % (size, size, svg_text)
    page.set_content(doc, wait_until="load")
    page.wait_for_timeout(250)


def main():
    ap = argparse.ArgumentParser(description="官方图标转透明 PNG")
    ap.add_argument("--slug", required=True)
    ap.add_argument("--src", required=True, help="目录或单个 svg/ico/png")
    ap.add_argument("--size", type=int, default=300)
    ap.add_argument("--fill", action="append", default=[],
                    help="上色：'#RRGGBB' 应用于全部，或 'name=#RRGGBB' 只对该文件")
    ap.add_argument("--prefix", default="ic_")
    a = ap.parse_args()

    src = Path(a.src)
    if not src.exists():
        raise SystemExit(f"找不到 {src}")
    out = B.media_dir(a.slug, "icons")

    # 目录模式下跳过已转好的成品（ic_xxx.png），否则会转出 ic_ic_xxx.png
    files = [src] if src.is_file() else sorted(
        f for f in src.iterdir()
        if f.is_file() and f.suffix.lower() in RASTER | {".svg"}
        and not f.name.startswith(a.prefix))
    if not files:
        raise SystemExit(f"{src} 里没有可转的图（svg/ico/png/webp，已排除 {a.prefix}* 成品）")

    global_fill, per_file = None, {}
    for spec in a.fill:
        if "=" in spec:
            k, v = spec.split("=", 1)
            per_file[k.strip().lower()] = v.strip()
        else:
            global_fill = spec.strip()

    svgs = [f for f in files if f.suffix.lower() == ".svg"]
    rest = [f for f in files if f.suffix.lower() != ".svg"]
    ok = 0

    if svgs:
        sync_playwright = B.need_playwright()
        with sync_playwright() as p:
            browser = B.launch(p)
            ctx = browser.new_context(viewport={"width": a.size, "height": a.size},
                                      device_scale_factor=2)
            page = ctx.new_page()
            for f in svgs:
                fill = per_file.get(f.stem.lower(), global_fill)
                render_svg(page, f.read_text(encoding="utf-8", errors="ignore"), a.size, fill)
                dst = out / f"{a.prefix}{f.stem}.png"
                page.screenshot(path=str(dst), omit_background=True)
                print(f"  OK   {dst.name}  <- {f.name}  {B.kb(dst)}KB  fill={fill or 'as-is'}")
                ok += 1
            browser.close()
    else:
        print("  (无 SVG，纯位图路径不需要浏览器)")

    if rest:
        if not B.have_pil():
            print("  SKIP 位图需要 pillow：pip install pillow")
        else:
            from PIL import Image
            for f in rest:
                dst = out / f"{a.prefix}{f.stem}.png"
                im = Image.open(f).convert("RGBA")
                im = im.resize((a.size, a.size), Image.LANCZOS)
                im.save(dst)
                print(f"  OK   {dst.name}  <- {f.name}  {B.kb(dst)}KB")
                ok += 1

    # 校验透明度：alpha 全部 255 说明背景没去掉
    if B.have_pil():
        from PIL import Image
        for f in sorted(out.glob(f"{a.prefix}*.png")):
            im = Image.open(f)
            if im.mode != "RGBA":
                print(f"  WARN {f.name} 无 alpha 通道")
                continue
            amin = im.getchannel("A").getextrema()[0]
            if amin == 255:
                print(f"  WARN {f.name} 全不透明（背景未去除）")
    print(f"[make_icons] {ok} 个 -> {out}")


if __name__ == "__main__":
    main()
