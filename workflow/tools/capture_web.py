#!/usr/bin/env python
"""抓真实网页截图入库：一句一图、记来源、可只截关键区域。

  # 单条
  capture_web.py --slug jianying-auto --url https://github.com/x/y --name gh_repo.jpg --height 1200
  # 只截视口里的关键区域（像素）
  capture_web.py --slug s --url U --name gh.jpg --height 1400 --clip 0,120,1440,760
  # 正文存成 markdown（省流量，素材是文字时用）
  capture_web.py --slug s --url U --name art.md --md
  # 批量（推荐：一次一条片子的所有素材）
  capture_web.py --slug s --batch pages.json

pages.json:
  [{"name":"gh.jpg","url":"https://...","height":1200,"clip":[0,120,1440,760],"note":"GitHub 仓库页"}]

每条成功抓取都会追加一行到 <slug>/media/sources.json（url / 标题 / 日期 / 文件），
storyboard 的 audit 直接从这里取，不用手抄。
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import _browser as B


def shot(ctx, outdir, item, default_h=1200):
    name = item["name"]
    url = item["url"]
    h = int(item.get("height") or default_h)
    clip = item.get("clip")
    is_md = name.endswith(".md")
    page = ctx.new_page()
    page.set_viewport_size({"width": int(item.get("width") or 1440), "height": h})
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=int(item.get("timeout") or 50000))
        page.wait_for_timeout(int(item.get("settle") or 3000))
        title = (page.title() or "").strip()
        head = page.locator("body").inner_text()[:400]
        if "404" in title or "Not Found" in head[:200] or "页面不存在" in head[:200]:
            print(f"  WARN 疑似 404: {title}")
        dst = outdir / name
        if is_md:
            dst.write_text(page.locator("body").inner_text(), encoding="utf-8")
        else:
            kw = dict(path=str(dst), type="jpeg", quality=int(item.get("quality") or 85))
            if clip:
                x, y, w, hh = [int(v) for v in clip]
                kw["clip"] = {"x": x, "y": y, "width": w, "height": hh}
            elif item.get("full"):
                kw["full_page"] = True
            page.screenshot(**kw)
        rec = {
            "file": name,
            "url": url,
            "title": title[:120],
            "fetched": dt.date.today().isoformat(),
            "note": item.get("note", ""),
            "clip": clip,
        }
        print(f"  OK   {name}  {B.kb(dst)}KB  [{title[:44]}]  {item.get('note','')}")
        return rec
    except Exception as e:
        print(f"  FAIL {name}  {str(e)[:150]}")
        return {"file": name, "url": url, "error": str(e)[:200],
                "fetched": dt.date.today().isoformat()}
    finally:
        page.close()


def main():
    ap = argparse.ArgumentParser(description="真实网页截图入库")
    ap.add_argument("--slug", required=True, help="片子名或目录")
    ap.add_argument("--url")
    ap.add_argument("--name", help="存盘名（.jpg / .png / .md）")
    ap.add_argument("--height", type=int, default=1200)
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--clip", help="只截该区域：x,y,w,h（视口像素）")
    ap.add_argument("--full", action="store_true", help="整页长截图")
    ap.add_argument("--md", action="store_true", help="正文存 markdown 而不是截图")
    ap.add_argument("--batch", help="批量清单 pages.json")
    ap.add_argument("--sub", default="", help="存到 media/ 的子目录")
    ap.add_argument("--no-record", action="store_true", help="不写 sources.json")
    a = ap.parse_args()

    outdir = B.media_dir(a.slug, a.sub)

    if a.batch:
        items = B.load_batch(a.batch)
    elif a.url:
        if not a.name:
            a.name = "web.jpg"
        if a.md and not a.name.endswith(".md"):
            a.name = Path(a.name).stem + ".md"
        items = [{"name": a.name, "url": a.url, "height": a.height, "width": a.width,
                  "clip": [int(v) for v in a.clip.split(",")] if a.clip else None,
                  "full": a.full, "note": ""}]
    else:
        ap.error("需要 --url 或 --batch")

    sync_playwright = B.need_playwright()
    records = []
    with sync_playwright() as p:
        browser = B.launch(p)
        ctx = browser.new_context(viewport={"width": a.width, "height": a.height},
                                  device_scale_factor=1,
                                  user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                              "AppleWebKit/537.36 (KHTML, like Gecko) "
                                              "Chrome/126.0 Safari/537.36"))
        print(f"[capture_web] {len(items)} 条 -> {outdir}")
        for it in items:
            records.append(shot(ctx, outdir, it, a.height))
        browser.close()

    ok = [r for r in records if "error" not in r]
    if not a.no_record:
        ledger = outdir / "sources.json"
        old = json.loads(ledger.read_text(encoding="utf-8")) if ledger.exists() else []
        old += records
        ledger.write_text(json.dumps(old, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[capture_web] 来源台账 -> {ledger}")
    print(f"[capture_web] 成功 {len(ok)} / 失败 {len(records)-len(ok)}")
    if len(ok) != len(records):
        sys.exit(1)


if __name__ == "__main__":
    main()
