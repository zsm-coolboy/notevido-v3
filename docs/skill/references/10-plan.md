# 10 · plan.md：一行一个元素的排版 DSL

> v2 起，人只写这一份文件。`plan.py` 负责把「一句话」翻成 `storyboard.json` / `note.json` /
> `words.json`，`layout.py` 再算 `film.json`。不写坐标、不写秒数、不写 index.html。
> v3 在每行加导演案字段（`why` / `verb` / `template` / `write`），并输出 `storyboard.md`。

## 文件头（`@` 指令）

| 指令 | 说明 |
|---|---|
| `@id` | 片子 slug |
| `@copy` | 口播文案（一句一行），配音用 |
| `@audio` | 成片音轨，通常 `audio/voice_48k.wav` |
| `@footer` | 片尾小字（素材来源/日期） |
| `@end_hold` | 音频结束后保留的静帧秒数（默认 2.4） |
| `@camoff` | 镜头锚点偏移（默认 −140；越负，元素越靠画面上方） |
| `@source` | 素材来源说明，写进 audit |

## 元素行

格式：`<类型> <正文> | k=v | k=v ...`

`|` 后面是字段；`::` 分隔复合内容（compare 的三段、check 的标题与条目）。

| 类型 | 正文写法 | 常用字段 |
|---|---|---|
| `hero` | 两行标题，用 ` / ` 分开 | `sub=` 小引题、`size=`、`dur=`、`frame=ribbon|none` |
| `banner` | 章节标题 | `n=01` 编号、`sub=` 副行、`size=`、`fill=` |
| `w` / `wline` | 一行字 | `size=`（≥18 自动真笔画）、`dur=`、`mark=a,b`、`at=`、`why=`、`verb=` |
| `flow` | `切句 → 配音 → 排版 → 渲染` | `w=`、`size=`、`gap=` |
| `tags` | `真实图标 / 箭头流程 / 重点盖章` | `size=` |
| `seal` | `重点` | `size=` 章体边长、`tsize=` 字号、`rot=`、`col=` |
| `window` | `media/xxx.jpg` | `cap=`、`url=`、`z=` 推近倍率、`w=`、`h=`（≤400）、`crop=x,y,w,h`、`stack=` 叠窗、`box=/hl=` 圈注、`note=文字@fx,fy`、`stamp=9s` + `sfx=.70 sfy=.80 sw=.26 sh=.12 ssize=28 atstamp=.55` |
| `compare` | `旧 vs 新 :: 左条/左条 :: 右条/右条` | `w=`、`vs=`、`leftFill=`、`rightFill=` |
| `meter` | `生产时间` | `value=0..1`、`text=3x`、`label=` |
| `check` | `本片要点 :: 一 / 二 / 三` | 无（高度自动） |

## 导演案字段（v3）

每个元素行都可以在 `|` 后面追加：

| 字段 | 取值 | 作用 |
|---|---|---|
| `why=` | 一句话 | 这个元素为什么存在；缺失会被 `plan lint` 统计 |
| `verb=` | `write/draw/push/stamp/stick/compare/measure/check` | 关键动作，决定动效与音效语义 |
| `template=` | `ribbon / box+tape / box+fatArrow / box+tick / stamp / custom/browser / custom/terminal` | 用了哪个 lemo 模板，写进 `storyboard.md` |
| `write=` | `hand`（默认）/ `print` | `print` 强制印刷体，只给印章、URL、数字 |
| `frame=` | `ribbon`（默认）/ `none` | hero 的框型 |

`plan.py` 会把 `why/verb/template` 写进 `note.json` 的 `anchor` 和 `meta`；同时生成
`films/<slug>/storyboard.md`，一行一元素列出「时间 / 元素 / 锚点 / 为什么 / 动作 / lemo 模板」。
改稿先看这张表，不用读 JSON。

## 时间：`at=` 锚点

`at=一条口播` 会拿这串字去 `audio/lines.json` 的每一句里找；命中句的 `t0` 就是元素出现时间。
`at` 允许只写半句、写关键词；找不到就退化为上一元素 + 0.6s（并在日志里 warning）。

`focus.hold`（推近停留）不写死：`plan.py` 取「下一元素 t − 本元素 t」自动算，
保证推近后不会被下一行顶走。

## 字号与宽度

- 内容区宽 860；`banner` 可用宽再减编号章 150。
- `w`/`wline` 字号 ≥46 时先按 `measureText` 实测，超过 848px 自动等比缩；重点句加 `dur=1.3~1.6` 放慢。
- `hero` 正文用 ` / ` 分两行，第一行在上；`sub=` 是上方小引题；标题要用整条文案的总结句。
- `banner` 标题再按色块可用宽二次缩，末字不会贴边/出块。

## 书写声：只跟重点句

`sfx.py` 从 `film.json` 反推事件，不需要在 plan 里写音效字段：

| 元素 | 事件 | 时长 |
|---|---|---|
| `hero` | 笔尖摩擦 | `dur × 0.82`，从 `t+0.10·dur` 开始 |
| `wline` ≥46px | 笔尖摩擦 | `dur × 0.94` |
| `seal` | 盖章"啪" | 固定 0.3s，落在 `t+0.30·dur` |
| `window.stamp` | 盖章"啪" | 落在 `m.t+0.22` |

增益：笔 `0.030`、章 `0.170`（相对原声，约 −30 / −15 dBFS）。想更轻就调 `sfx.py` 顶部常量。

## 常见坑

| 现象 | 原因 | 处理 |
|---|---|---|
| 元素出现太早/太晚 | `at` 在字幕里没命中 | 换一个更靠前的词；看 `plan.py` 日志 |
| 推近还没看清就切走 | 下一元素 t 太近 | 把下一元素 `at` 往后挪，或缩短本段文案 |
| 标题被黄色块裁掉 | 字号没缩够 | 减小 `size` 或 `n` 留更宽；v2 已自动缩 |
| 窗口压字幕 | `h` > 400 | 减 `h`/`w`，或改 `crop` 只取关键段 |
| 数字看起来歪 | ZK 的数字是手写倾斜体 | `text=3x` 用 PH 字体（v2 已内置） |
| 印章太大盖住正文 | `sw/sh` 默认 0.46/0.17 | `sw=.26 sh=.12 ssize=28`，放到右下角 |
| 标题第一行跑到下面 | 世界坐标 y 向上 | 第一行 `yTop`，往下减 `gap` |
| 标题框飘带变成大三角 | 飘带厚度用了整高 `h` | v3 用中线横条：`th=min(120,h*.46)`，`tl` 按安全区反算 |
| 卡片四角有小钩 | 圆角路径首尾没接上 | `roundRectPts()` 四段弧按底→右→顶→左重写 |
| 页面小字仍然淡入 | 字号 <18 或 `pen=false` | 检查 `drawText` 的 `pen` 分支；页面字默认手写 |
| 标签第三张被裁 | 字号没随卡宽缩 | `drawTags` 用 `fs = size * min(1,k*1.04)` |

## 一条命令

```bash
node workflow/engine/hyperframes.mjs make <slug>     # plan + glyphs + layout + video + sfx + mux
node workflow/engine/hyperframes.mjs sfx <slug>      # 只重算书写音/盖章声
node workflow/engine/hyperframes.mjs plan <slug>     # 只重排
node workflow/engine/hyperframes.mjs stills <slug> 3,9,18,29,38
```
