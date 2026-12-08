# 02 · 取材、真实性与政治审核

## 取材优先级

1. **真实网页/仓库/文档的现场截图**（`tools/capture_web.py`）—— 最贴题，且"像真的"
2. 口播视频本身的截帧
3. 用户提供的原始素材
4. 官方 App 图标转透明 PNG（`tools/make_icons.py`）
5. 自制 UI 面板（`templates/ui_panels.html`）—— 没有真实素材时的兜底
6. 公开图库：Unsplash / Pexels / Wikimedia（CC0 / CC BY）
7. 社交平台：X / 抖音 / 小红书 —— 必须记录原帖链接与作者

**每条素材必须能回答三个问题**：来源、授权、与这句文案的对应关系。答不上就不用。

## 四条硬要求（都是踩过坑定下的）

### 1. 一句话一张图，不重复

`films/<slug>/media/` 里每张图只用一次。同一张截图在 30 秒里出现两次，
观众立刻意识到"这是在凑素材"。

### 2. 要一手、最新，不要二手转述

优先抓现场：GitHub 仓库页、官方文档、官网首页、应用商店条目。
**不要**用"某篇文章里转述的截图"——那通常是几年前的旧版界面，
而且带别人的水印。

抓取时记录：URL、抓取日期、页面标题。写进 `storyboard.json` 的 `media[].src` 旁。

### 3. 截图要看得出内容（这条最容易被忽略）

整页截图缩到 520px 宽时，正文只有 **11px** —— 等于没放。
两个解法，优先第一个：

```python
# ① 排版时裁（整张已入库，只显示关键段）
clip(11.30, "media/baike.jpg", 540, 137,
     crop=[0.250, 0.552, 0.650, 0.203],   # 相对比例 x,y,w,h
     focus={"z": 1.88})
```

```bash
# ② 抓的时候就裁（更省事，也避免裁到浏览器 UI 边角）
python workflow/tools/capture_web.py --slug <slug> --url <URL> \
  --name baike.jpg --height 1400 --clip 100,200,1200,600   # x,y,w,h 视口像素
```

`--clip` 输出尺寸就是 `w×h`（实测 1200,600 → 1200×600），`crop` 就不用再写了。
如果内容在首屏之外，先 `--full` 整页截，再用 `crop` 按比例取——`full` 的长图
直接进排版会被压成一条线。

判据：推近后正文 ≥ 18px 才叫"看得清"。`proptest` P06 强制推近后宽度 ≥ 700px。

### 4. 名词用官方图标，不用截图里的二手图标

WorkBuddy / 剪映 / GitHub / Chrome 这类产品名，用官方 logo 转的透明 PNG：

```bash
# 官方 logo（svg/ico/png）放在某一处，目录一把转成透明 PNG
python workflow/tools/make_icons.py --slug <slug> --src media/icons
# simple-icons 的 SVG 是 currentColor，转出来默认黑，要指定品牌色
python workflow/tools/make_icons.py --slug <slug> --src video.svg --fill "#E8443A"
# 一个目录里多个要分别上色
python workflow/tools/make_icons.py --slug <slug> --src icons \
  --fill github=#1E1E22 --fill chrome=#2A7AE4
```

输出 `<slug>/media/icons/ic_<文件名>.png`，300px，透明背景。
脚本最后会报每个文件的 alpha 最小值——**全不透明说明背景没去掉**，换一个带
透明背景的源（官方 press kit / simple-icons），不要拿带白底的 png 硬抠。

图标尺寸 130–140，配上方标签。列表里出现两个产品时用 `icons_row()` 并排。

## 自制 UI 兜底

真实的界面拿不到（需要登录、需要付费、页面已改版）时，做一张**规格一致**的自制面板：

- 画布 1800×1120（推近后刚好铺满）
- 暖白底 `#FBFAF6`，墨线 `#1E1E22`，只用一处黄
- 手写体 ZCOOL KuaiLe，标题 44 / 正文 30
- 必须有真实的界面结构（侧栏、卡片、按钮），不要做成"示意图"

`templates/ui_panels.html` 里有 5 个现成面板（权限弹窗、新建任务、技能选择、时间轴、通用列表），
改文案即可：

```bash
python workflow/tools/make_ui.py --slug <slug>                                  # 全部 5 个
python workflow/tools/make_ui.py --slug <slug> --ids ui_permission,ui_timeline  # 挑着用
python workflow/tools/make_ui.py --slug <slug> --html my_panels.html            # 自己的模板
```

输出 `<slug>/media/ui_<id>.jpg`，`device_scale_factor=2`（推近 1.88 倍仍然清晰）。
脚本会自动扫 `.panel` 的 id，所以模板里加面板不用改脚本。

**自制面板必须在 `storyboard.json` 里标 `audit.note: "自制 UI"`**，不要让观众误以为
是真的 App 截图。

## 落盘规范

```
<工程>/assets/raw/       原始下载（按内容命名，不要 img1.jpg）
<工程>/assets/cut/       抠图贴纸
films/<slug>/media/      本片实际用到的（拷进来，片子可整体搬走）
films/<slug>/media/icons/  官方图标透明 PNG
```

## 平台通道

| 目标 | 手段 |
|---|---|
| 公开网页、图片检索 | WebSearch 定位 → WebFetch 抓取 |
| 需要登录态的页面（GitHub 私有页、抖音、小红书） | `capture_web.py`：CDP 复用本机已登录的 Chrome |
| 视频内容取帧 | CDP 操控 `<video>` seek + 截图 |
| 省流量的正文提取 | `r.jina.ai/<url>` |

## 政治审核（逐条过，缺一不可）

| 检查项 | 不通过的处理 |
|---|---|
| 国家领导人、党政军机关、国旗国徽、领土版图 | 直接不用 |
| 敏感事件、地区、民族宗教话题 | 直接不用 |
| 地图类画面是否完整准确（含九段线、台湾岛、南海诸岛） | 不用，或换非地图素材 |
| 人物是否可识别、是否公众人物、是否被丑化/断章取义 | 不用，或换背影/手部/物件 |
| 水印、台标、其他平台 logo | 不用 |
| 文字错别字、谐音敏感、地域歧视 | 改文案或换素材 |

结论写进 `storyboard.json` 的 `media[].audit`：

```json
"audit": { "pass": true, "note": "GitHub 公开仓库页，2026-12-07 抓取，无水印" }
```

没有 `audit` 或 `pass:false` 的素材，`safecheck.py` 直接判不通过。

## 素材上的圈注

圈注不在 `storyboard.json` 里写，而在 `note.json` 的 `clip(marks=[...])`：

```python
marks=[{"kind": "box", "fx": 0.50, "fy": 0.465, "fw": 0.90, "fh": 0.29, "at": 0.10}]
```

坐标系是**素材内相对比例，原点左上，fx/fy 是中心**。
五种形态（box / circle / hl / arrow / note）与标定方法见 `05-storyboard.md`。

## 许可

只用 CC0 / CC BY / OFL 或自有素材，全部列入 `CREDITS`。
"no known restrictions" 不算授权。自制 UI 与官方图标（用于说明性引用）单独注明。
