---
name: notevido
description: NoteVido 视觉笔记竖屏视频固定工作流。用户给一段视频/音频（口播）或一段文案，要把它做成 9:16 抖音竖屏、"一页持续往下写的笔记"式成片时使用；也用于"按上次那套视觉笔记规格再做一条"。关键词：notevido、视觉笔记、学霸笔记、竖屏、9:16、抖音、逐字高亮、贴纸笔记、手写笔记、HyperFrames。
---

# 视觉笔记竖屏视频

把一段口播做成 **一页一直往下写的笔记**：字一笔一划出现，名词旁贴着真实 App 图标，
素材被推近放大、在上面圈重点、写批注，然后镜头退回去接着写。

v3 起两条硬规矩：**能复用 lemo 的模板就复用，lemo 没有才自绘**；**页面上的字必须像人手写，
不能整字淡入**。模板映射与真笔画实现见 `references/11-v3-lemo.md`。

在**隔离工作区**里建工程（不要污染用户当前目录），把 skill 的 `engine/` `tools/`
`templates/` `assets/` 铺进工程根，片子放 `films/<slug>/`：

```
<工作区>/<工程名>/
  workflow/engine/   fast.mjs  hyperframes.mjs  sketch.js  serve.mjs  browser.mjs
  workflow/tools/    plan.py  glyphs.py  layout.py  voiceover.py  sfx.py  shot_plan.py  proptest.py  safecheck.py  capture_web.py …
  templates/         plan.example.md  note.example.py  ui_panels.html
  assets/fonts/      ZCOOLKuaiLe-Regular.ttf  PatrickHand-Regular.ttf
  films/<slug>/      plan.md  copy.txt  storyboard.json  note.json  film.json  media/  audio/  out/
```

下文命令里的 `workflow/...` 都相对工程根。

## 何时用

- 用户给 mp4/mov/mp3/wav，要竖屏知识/笔记类短视频。
- **用户只给一段文案**，要做成竖屏笔记视频（走 S0 配音）。
- 用户说"按视觉笔记那套再做一条"。

不适用：横屏知识片、无旁白的 MG 动画。

## 一条片子的形状

```
纸面（4251px 长，一页到底）
 ├ hero：lemo ribbon 横幅 + 小引题 + 两行真笔画 + 黄色马克笔，标题用整条文案的总结句
 ├ banner：章节用的撕边黄块 + 01 圆章（可选，不是每片都要）
 ├ 句子（≥18px 的页面文字按骨架一笔一笔写，不再整字淡入）
 ├ flow：lemo box 芯片 + fatArrow 箭头
 ├ 素材 window：截图装进 mac 窗口 → 推近 → 圈注/盖章 → 退回
 ├ compare：lemo 双栏纸卡 + VS 章
 ├ meter：lemo box 手绘进度条（3x 生产时间）
 ├ tags：lemo box + washi 胶带
 ├ seal：lemo 双线红章（重点/盖章/过），砸下 + 回弹 + 压痕
 └ check：lemo 纸卡清单（勾选逐条出现）
字幕纸条（962×168，y=-490）全片常驻，逐字变黄，换句不换框
```

**镜头 = 一支笔的视线**：元素出现时对准它，元素之间平滑插值，没有切场、没有翻页。
素材带 `focus` 时开一个注视窗口，窗口内不排别的内容。

## 八道工序（v3：plan 驱动 + 导演案）

v2 把「人写坐标」改成「人写一句话」。一条 `plan.md`（一行一个元素，零坐标、零时间码）→
`plan.py` 自动排出 `storyboard.json` / `note.json` / `words.json` → `layout.py` 算 `film.json`。
v3 在 plan 上加导演案字段（`why` / `verb` / `template` / `write`），并生成 `storyboard.md` 人读表。

| # | 做什么 | 命令 | 通过标准 |
|---|---|---|---|
| S0 | **配音**（仅纯文案）：先反问音色 → mp3 + 逐句 lines | `python workflow/tools/voiceover.py --text-file copy.txt --voice <音色> --speed 1.2 --jobs 4 --out films/<slug>/audio/voice.mp3` | 用户确认音色；`audio/lines.json` 有每句 t0/t1 |
| S1 | **写 plan.md**（唯一人写，15 行左右，带导演案） | 复制 `templates/plan.example.md` → `films/<slug>/plan.md` | 一行一个元素，锚点用 `at=<口播里的词>`；每行有 `why=`/`verb=` |
| S2 | 字模：骨架化手写字 | `node workflow/engine/hyperframes.mjs glyphs <slug>` | `assets/glyphs.json` 增量缓存，只补新字 |
| S3 | 自动排版 + 导演案 | `node workflow/engine/hyperframes.mjs plan <slug>` | 产出 `storyboard.json` / `note.json` / `words.json` / `storyboard.md` / `film.json`；lint 15/15 有 why/verb |
| S4 | 素材 + 抽帧审 | 见「素材三件套」；`hyperframes stills <slug> 3,9,18,29,38` | 抽帧无重叠、推近看得清、标题不裁字 |
| S5 | 版面性质检查 | `node workflow/engine/hyperframes.mjs check <slug>` | 23 条性质全过、60 份 fuzz 0 反例 |
| S6 | 整片渲染 | `node workflow/engine/hyperframes.mjs video <slug>` | 约 9–11 秒 / 1190 帧（100+ fps） |
| S7 | **书写音 + 合音 + 交付**（重点句笔尖声，盖章"啪"） | `python workflow/tools/sfx.py films/<slug>` → `hyperframes mux <slug>` | `audio/voice_final.wav` 生成；全 PASS 才交付 |

**一条命令出片**：`node workflow/engine/hyperframes.mjs make <slug>` = plan + glyphs + layout + video + sfx + mux。
改一行 plan 后只想看画面：`hyperframes plan <slug> && hyperframes stills <slug> 9,18`，三秒预览。

## plan.md 语法（v3）

```
@id     paper-v3
@copy   copy.txt
@audio  audio/voice_48k.wav
@footer 真实截图 · 自制 UI · 2026-12
@end_hold 2.4

hero   一条口播 / 一张会写的纸 | frame=ribbon | sub=NoteVido | size=96 | dur=3.2 | why=开场就把会写立住 | verb=write | at=一条口播
w      不翻页 不切场，镜头跟着笔走 | size=50 | why=一条规则先说清楚 | verb=write | at=不翻页
flow   切句 → 配音 → 排版 → 渲染 | why=四步一眼看完 | verb=draw | template=box+fatArrow | at=第一步
window media/ui_plan_v3.jpg | cap=只写一份 plan | url=plan.md | z=1.70 | w=620 | crop=.02,.10,.90,.66 | at=plan
compare 旧流程 vs v3 :: 手写坐标 / 改一版看一次 :: 一行 plan / 三秒预览 | at=改一行 plan
meter  生产时间 | value=.33 | text=3x | at=快三倍
tags   真实图标 / 箭头流程 / 重点盖章 | why=名词贴真图标 | verb=stick | template=box+tape | at=名词贴真实图标
seal   重点 | size=180 | why=重点要有盖章动作 | verb=stamp | at=重点直接盖章
check  本片要点 :: 一页到底 / 素材真实 / 一条命令 | at=一张会写的纸
```

- `at=` 是时间锚点：`plan.py` 在配音逐句里找这几个字，找到哪句就落在哪句的 t0，不用手写秒数。
- `why=` / `verb=` / `template=` 是导演案字段，写进 `storyboard.md` 和 `note.json.meta`；
  `plan lint` 会统计缺失，交付片要求 100% 覆盖。
- `size` 只给大标题；`w` 默认 860（内容区宽），`window` 默认 620。
- `hero` 的正文用 ` / ` 分两行（第一行在上）；`sub=` 是上面的小引题；`frame=ribbon` 用 lemo 横幅，`frame=none` 无框；`dur=` 控制写完时间。
- `window` 额外支持 `h=` 定高（≤400，防压字幕带）、`stack=` 叠窗、`hl=` 高亮区、`stamp=` 盖章。
- `seal` 是纸上盖章，`size=180` 左右，`at=` 锚到「盖章」这个词。
- `w` ≥18px 自动走真笔画；`mark=a,b` 是黄马克的字符区间；`dur=` 放慢重点句的书写速度；`pen=false` 只用于印章/URL/数字。

## v3 视觉元素（sketch.js）

| 元素 | 画法 | 关键约束 |
|---|---|---|
| `hero` | lemo ribbon 横幅 + 小引题 + 两行真笔画 + 末行黄色马克笔 | 标题用整条文案的总结句；按框内宽 700 自缩；`frame=none` 可退无框 |
| `banner` | 撕边黄色块 + 编号圆章 01/02/03 + 真笔画标题 + 副行 | 章节用；标题按实测宽度自缩，不顶出色块 |
| `w / wline` | 一行手写；**≥18px 全走骨架笔画顺序**，不再整字淡入 | 字宽 >848px 自动缩字号；`dur=` 放慢；`pen=false` 只给印章/URL/数字 |
| `flow` | lemo box 芯片 + fatArrow 四头黄箭头，逐个弹出 | 箭头只放芯片间隙，不压字 |
| `window` | mac 标题条 + 真实截图 + 圆点/地址 + 可选堆叠 | `h ≤ 400`，推近后宽 ≥700px |
| `compare` | lemo 双栏纸卡 + VS 圆章 + 勾/叉 | 面板高度按条目数收紧 |
| `meter` | lemo box 手绘进度条 + 斜纹填充 + 右端数字（PH 字体） | 数字右对齐、不越安全区 |
| `tags` | lemo 纸卡排 + 两条 washi 胶带 | 一行最多 4 个；字号随卡宽缩 |
| `seal` | 双线红章砸下 1.85→1、回弹、冲击圈、纸面压痕 | 只在关键动词处用；一章一处 |
| `clip.stamp` | 圈注 + 盖章（数字走 PH，不歪） | 只在推近时可见；`sw/sh` 别盖住正文 |

**真笔画写法（v3 关键）**：字体负责字形，骨架只负责**顺序**。整行字先按
`measureText` 排好，缓存每字骨架、各笔长度和抬笔停顿；再按**总笔画长度**推进，
一个字写完才进下一个字。写了一半的字画到离屏画布，用沿骨架加粗的笔画做一次
`destination-in`，再一次 `drawImage` 合成——**不能多次 `destination-in`**，会互相裁掉。
字形永远是字体本身，骨架断笔不会把字写缺。
（踩坑：先按行/按字淡入会像 PPT；必须按笔画长度分流。）

## 两个入口，什么时候用哪个

两套命令都保留，因为它们服务两种节奏：

| 入口 | 用途 |
|---|---|
| `hyperframes.mjs <cmd> <slug>` | **默认走这个**。自动 `ensureAssets`（拷 sketch.js / 字体 / index.html）、自动先跑 `layout.py` 再渲染，少踩一次"改了 gen_note 忘了重排版"的坑 |
| `fast.mjs`、`layout.py` 等底层脚本 | 只在需要**非默认参数**时直调：`fast.mjs video <dir> --range 12:17 --workers 3 --enc jpeg`、`layout.py <dir>` 单跑看注视窗口 |

规则：**同样的活只走一条路**。`hyperframes video` 和 `fast.mjs video` 不要连着跑——
前者会先重排 `layout.py`，后者不会，混用会让你分不清 `film.json` 是哪个版本的。
改稿看片段用 `fast.mjs --range`，交付整片用 `hyperframes video`。

## 素材三件套

S3 只有三个脚本，都是一句话一条、可批量、把来源写进 `media/sources.json`：

```bash
# ① 真实网页/仓库截图（优先。--clip 抓的时候就只截关键区域，省掉后面 crop 的猜）
python workflow/tools/capture_web.py --slug <slug> --batch pages.json
python workflow/tools/capture_web.py --slug <slug> --url <URL> --name gh.jpg --height 1400 --clip 100,200,1200,600

# ② 官方 logo -> 透明 PNG（不用截图里的二手图标）
python workflow/tools/make_icons.py --slug <slug> --src media/icons --fill video=#E8443A

# ③ 自制 UI 兜底（真实界面拿不到时）
python workflow/tools/make_ui.py --slug <slug>            # 5 个现成面板
python workflow/tools/make_ui.py --slug <slug> --ids ui_permission,ui_timeline
```

`capture_web` 会往 `<slug>/media/sources.json` 追加 `url / 标题 / 抓取日期 / 文件名`，
`storyboard.json` 的 `audit` 直接从这里取，不用手抄 URL。

## 不可协商的规则

1. **一页纸持续往下写**：所有元素排在绝对纸面坐标上，`y` 由 `plan.py` 的 `cursor`
   累加，镜头按锚点 smoothstep 跟随。没有段落、没有翻页、没有转场。
2. **lemo 模板优先**：hero 用 `ribbon`，卡片/标签/对照/清单用 `box`，流程用 `box+fatArrow`，
   勾叉用 `tick/cross`，红章用 `stamp`；只有浏览器窗、终端窗、meter 内条、章内中文允许自绘。
3. **页面字必须真笔画**：ZK 字体且 `size ≥ 18` 一律走 `drawStrokeText`，按笔画顺序推进；
   不允许整行/整字淡入。字幕保持印刷体。
4. **元素永不消失**：写上去就在纸上（只有关系连线的流动光点有寿命）。
5. **素材必须能看清**：推近后宽度 ≥ 700px。整页网页截图要用 `crop` 只截关键段，
   否则缩到 520px 时正文只有 11px，等于没放大。
6. **推近 → 圈注 → 退回** 是一个节拍：`focus={z:1.88, hold:1.5}` + `marks`。
   窗口内不许排别的内容。
7. **圈注只画在素材内部**（`fx/fy` 是中心，0..1），且只在推近时可见。
8. **不重叠**：任何两个元素、图标、连线、素材都不能压在一起（`proptest` P01 守）。
9. **素材高度硬上限 400px**（窗口和推近素材都按它裁）。推近后底边不许钻进字幕带
   （P07 守）；要更高就减 `w` 或改 `crop`，不要抬 `h`。
10. **字幕纸条恒定** 962×168 / 锚点 y=-490；逐字变黄，已念过加淡黄下划线。
11. **文案以原文为准，时间轴以语音为准**（ASR 会把"下肚"听成"下渡"）。
12. **素材真实、最新、不重复**：一句话对应一张图；没有真实素材就用自制 UI 兜底；
    App 用官方 logo 转透明 PNG，不用截图里的二手图标。
13. **素材政治审核**逐条过，`audit.pass` 不为 true 不许用。
14. **默认不生成 BGM**，只用原声；重点句的笔尖摩擦声和盖章声属于音效（`sfx.py`），不是 BGM，保持 −14 LUFS。
15. **书写声只给重点句**：`hero` + 重点 `wline` + 盖章；每片 7–8 个事件，多了就吵。

## 质检分两层

| 层 | 工具 | 管什么 |
|---|---|---|
| 内容门禁 | `safecheck.py` | 音轨、字幕、素材合规、片尾、时长（能不能发） |
| 版面性质 | `proptest.py` | 23 条几何/时间/渲染/一致性性质（版面有没有破） |
| 不变量文档 | `references/08-invariants.md` | 每条性质的形式化陈述 + 证明或反例 |

**交付前两个都要过。** `proptest --fuzz N` 会随机生成 N 份排版输入做反例搜索——
这不是可选项：改过 `layout.py` 就必须跑。

## 性能（v3 实测，Windows / Chrome / 3 worker）

| 环节 | v1（手写坐标） | v2（plan + glyphs） | v3（plan + 全页手写 + lemo） |
|---|---|---|---|
| 配音 13 句 | 7.6s（单路） | 9.2s（4 路并发） | 9.2s（4 路并发） |
| 字模 | 111 字 81.9s（Zhang-Suen） | 111 字 3.8s | **264 字 / 143KB，缓存命中 264，新算 0** |
| 排版 | 手写 index.html + 手调 timeline | 15 元素 / 4325px | **瞬时**：15 元素 / 13 字幕 / 4251px |
| 整片 1190 帧 | 手工调 + 多轮返修 | 7.3–9.8s（121–164 fps） | **7.0s / 170fps**（全页手写，3 worker） |
| 书写音 | — | 8 事件约 1.2s | **7 事件 / 37.17s** |
| 改稿预览 | 重排 + 重渲 | plan + stills 3–4s | plan + stills 3–4s，先看 `storyboard.md` |
| `make` 端到端 | — | 17.7s | **约 10s**（15 元素，含浏览器启动） |

一条 40 秒片：**从写 plan 到成片 ≈ 1 次对话**；纯渲染 7 秒，一条命令 10 秒内。
相对“手工摆版 + 手写坐标”的旧路径约 **3×**；不要把它说成相对 v2 的 3×。
细节与失败方案见 `references/09-performance.md`。

## 改稿与复现

改稿只动 `plan.md`（v2）或 `gen_note.py`（老片），然后 `hyperframes plan` + `stills` 抽帧看。
`layout.py` 每次覆写前会把上一版 `film.json` 存成 `film.prev.json`：

```bash
cp films/<slug>/film.prev.json films/<slug>/film.json   # 退回上一版
node workflow/engine/fast.mjs video films/<slug>        # 直接重渲，不重排版
```

复现靠 `film.json`，不靠保留老代码。渲染器只读 `film.json`（`els` / `cam` / `subs` / `glyphs`），
不读 `note.json`；只要片子目录里存着当时的 `film.json`，用哪一版渲染器都出同一帧。
字幕时间来自 `audio/lines.json`（配音逐句），不跑 ASR，所以改文案要重跑 voiceover。

老的分页卡片路径（`build()`，2026-12-07 前的形态）归档在 `legacy/layout-block.py`，
**只用于重放"有 `storyboard.blocks`、没 `note.json`、又丢了 `film.json`"的老片子**。
`legacy/README.md` 里写了触发条件、用法，以及为什么不把它放回主路径（250 行分支
`proptest` 一条都覆盖不到）。

## 常见故障

| 现象 | 原因 | 处理 |
|---|---|---|
| 圈注完全看不到 | marks 绘制在 `ctx.restore()` 之后，变换丢失 → 画到纸面原点 | 重新包 `save/translate/rotate/scale`；`proptest` P18 守 |
| 镜头回退、画面闪成碎片 | `note.json` 里 `t` 倒序（某个 clip 写在一串 icon 之后） | 检查 `P02`，改 clip 的 `t` |
| 两个图标上下叠住 | 同一时刻两次 `icon()` 各自推了 cursor | 用 `icons_row()` |
| 素材底边压字幕条 | 素材太高，超过 `2·(406+camOff)` | 缩高度或抬高 camOff，`P04/P07` 守 |
| 全景下素材上一团小圈 | 圈注没按 zoom 隐去 | 有 marks 的 clip 必须有 focus 窗口，`P09` 守 |
| 文字顶出安全区 | 用了 `len*size` 估宽度（英文/空格句子高估 1.7 倍） | 用加权估算；`layout` 已自动缩字号 |
| 片尾清单钻进字幕纸条 | 卡片比一行字高得多 | 镜头对 `check` 额外让 170px |
| 关系箭头戳进字里 | `dy2` 取负值 | 指向 `+0.62*size`（文字上方），`P10` 守 |
| 渲染慢 | worker 超过 4，或用了 x264 medium | 3 worker + WebCodecs，见 09-performance |
| 标题末字缺一半 | 骨架蒙版的整格矩形只按 advance 宽，字身超出被裁 | 整格矩形放 `size*0.16` 余量（v2 已内置） |
| 写完的字全消失 | 蒙版用了多次 `destination-in`，后一次把前一次保留区裁掉 | 蒙版画在独立画布，只 `drawImage` 合成一次 |
| 数字/英文看起来歪 | ZK 字体的数字是手写倾斜体 | 数字走 `f:'PH'` + `jitter:false` |
| 镜头滑动一顿一顿 | 渲染端对 0.15s 采样帧又做了一次 ease，速度在每个采样点归零 | `camAt` 用 PCHIP，不要再 eio |
| 字幕第二行只有两三个字 | 宽度断行后没做「靠近中点的标点」再平衡 | `layoutSubtitle` 在 target±6 内找标点，标点留在上一行 |
| 字幕行首是逗号/句号 | 再平衡时切点落在标点前 | 切点后移到标点之后 |
| 标题框飘带变成大三角 | 飘带厚度用了整高 `h`，V 口几何交叉 | v3 用中线横条：`th=min(120,h*.46)`，`tl` 按安全区反算 |
| 卡片四角有小钩 | `roundRectPts()` 圆弧首尾没接上 | 按底→右→顶→左→底重写，四段弧首尾相接 |
| 页面小字仍然淡入 | `size<18` 或 `pen=false` | 页面字默认手写；`pen=false` 只给印章/URL/数字 |
| 标签最后一张被裁 | 标签字号没随卡宽缩 | `drawTags` 用 `fs=size*min(1,k*1.04)` |
| 推近窗口右边被切 | `w*z` 超过安全区 | 按 `w*z ≤ 920` 反算 `w`，或降 `z`；`P07` 守 |
| 印章盖住正文 / 只显示 "9" | `sw=0.46` 太大、`ssize` 太小；进度只到第一个字 | `sw=.26 sh=.12 ssize=28`，`atstamp` 别太早 |
| 开场标题第二行跑到第一行上面 | 世界坐标 y 向上，行序写反 | 第一行 `yTop`，往下 `yTop - i*gap` |
| 推近素材压字幕 | 窗口 `h` 超过 400 | 减 `h`/`w` 或改 `crop`，P07 守 |

## 参考文档

| 文件 | 内容 |
|---|---|
| `references/01-intake.md` | 摄入：音频、ASR、模糊对齐 |
| `references/02-sourcing-audit.md` | 找素材：优先级、审核、真实截图与自制 UI |
| `references/03-layout.md` | 光标式坐标系、间距常量、字号策略 |
| `references/04-caption.md` | 字幕纸条与逐字高亮 |
| `references/05-storyboard.md` | `note.json` 的 5 个构造器与字段 |
| `references/06-motion.md` | 锚点镜头、注视窗口、推拉节拍 |
| `references/07-review.md` | 两层质检、抽帧方法、返修表 |
| `references/08-invariants.md` | **17 条不变量：形式化陈述 + 证明/反例** |
| `references/09-performance.md` | **性能实测、瓶颈拆解、失败方案档案** |
| `references/10-plan.md` | **plan.md DSL：字段、锚点、字号、常见坑** |
| `references/11-v3-lemo.md` | **v3 lemo 模板映射、全页真笔画、ribbon 几何与验收清单** |
| `legacy/README.md` | 老 `build()` 分页路径何时用、为什么不在主路径 |
