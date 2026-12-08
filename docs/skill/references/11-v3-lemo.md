# 11 · v3：lemo 模板优先 + 全页真笔画

> v3 的两条硬规矩：**能复用 lemo 的模板，就不自己画**；**页面上的字必须像人手写，
> 不能整字淡入**。这条文档是 `engine/sketch.js` 与 `plan.md` 的实现对照表。

## 一、lemo 母版从哪来

`LEMO_ROOT/lemo-opuscar/`（本地参考，未随仓库分发）

| 源文件 | 取什么 |
|---|---|
| `styles/sketchnote/STYLE.md` | “Nothing fades in, nothing slides in”“Letters written stroke by stroke” |
| `styles/sketchnote/demo/index.html` | `textLayout()` 139、`textDraw()` 155、`dropShadow()` 206、`box()` 207、`ribbon()` 212、`fatArrow()` 233 |
| `styles/sketchnote/poster.jpg` | 标题 ribbon 的版式参考 |
| `styles/instruction-manual/demo/iso.js` | `cross()` 218、`tick()` 222 |
| `styles/microgame/demo/g_blue.js` | 双线框 `stamp()` 40 |

只借**构图和笔法**，不复制 demo 的文案/配色。

## 二、全页真笔画（v3 核心）

`drawText()` 对 `font === 'ZK' && size >= 18` 的页面文字默认走 `drawStrokeText()`；
`pen:false` 只留给印章文字、URL、meter 数字等必须正着的字。字幕由 `drawSubtitle()`
独立绘制，仍是印刷体，不受影响。

`drawStrokeText()` 的顺序：

1. `penLayout()` 按字体 `measureText` 排每一行，缓存每字骨架、各笔长度、抬笔停顿。
2. 按**总笔画长度**推进，一个字写完才进下一个字；不是按字数、不是按行。
3. 每个“写了一半”的字画在离屏画布，用沿骨架加粗的笔画做一次 `destination-in`，
   再一次 `drawImage` 合成。**不能多次 `destination-in`**，会互相裁掉。
4. 叠一条细墨“笔尖先行线” + 笔尖墨点/高光，让笔尖有落纸感。
5. `PEN_CACHE` 按字号/对齐/seed/文本缓存；同一行二次渲染不重算骨架。

字形永远是字体本身，骨架只负责**顺序**。骨架断笔不会把字写缺。

## 三、lemo 模板映射（先查这张表）

| 页面元素 | lemo 母版 | 本 skill 实现 | 备注 |
|---|---|---|---|
| 开场标题 | `ribbon()` | `drawLemoRibbon()` | 纸白横幅 + 两条灰飘带 + 折角 + 双层墨线 |
| 章节条 | 同上缩小 | `drawLemoRibbon()` 小尺寸 | 不另造章节块 |
| 纸卡/标签/对照/清单 | `box()` + `dropShadow()` | `drawLemoCard()` | 圆角纸卡 + 右下灰影 + 手绘墨线 |
| 流程芯片 + 箭头 | `box()` + `fatArrow()` | `drawLemoCard()` + `drawLemoFatArrow()` | 箭头只放间隙，不压字 |
| 勾/叉 | `tick()` / `cross()` | `inkPath` 两笔 | 绿勾、红叉 |
| 红章 | `stamp()` 双线框 | `drawSeal` 双线框 | 中文由 ZK 写，位置不歪 |
| 字幕纸条 | `sketchnote` 纸条 | `drawSubtitle` | 恒定 962×168 / y=−490 |
| 黄马克 | `markerDraw()` | `markerStroke` / `markerRect` | 半透明叠加，边缘不齐 |

**只有这四类允许自绘**：浏览器窗口、终端窗口、meter 内部进度条、红章里的中文。
其余一律先用 lemo 模板；模板不够用时才在 `sketch.js` 里加组件，并回写这张表。

## 四、标题 ribbon 的几何（踩过的坑）

`ribbonBodyPts()` 是上下微弧的闭合矩形；`ribbonTailPts()` 是**中线上的横条**，
不是整块三角：

```
tail = [内端上, 外端上, 外端 V 口, 外端下, 内端下]
th   = min(120, h*0.46)
tl   = clamp(440 - w/2 - 8, 34, 104)   // 保证不出安全区
```

- 飘带厚度 `th` 跟横幅高度走，不跟整高；早期版本用 `h*0.4` 做内缩，结果画出大三角。
- `tl` 必须按安全区反算；横幅越宽，飘带越短。
- 折角只是边缘 10px 的暗面三角，不要画成整块。
- `roundRectPts()` 四段圆弧必须**首尾相接、方向一致**；如果从“右边中点”起弧，
  会在四角拉出斜线小钩。v3 已按“底→右→顶→左→底”重写。

## 五、plan 导演案字段

每个元素可带：

| 字段 | 作用 |
|---|---|
| `why=` | 这一 element 为什么存在；`plan lint` 统计缺失 |
| `verb=` | 关键动作：`write` / `draw` / `push` / `stamp` / `stick` / `compare` / `measure` / `check` |
| `template=` | 用了哪个 lemo 模板，如 `box+fatArrow` / `box+tape` / `custom/browser` |
| `write=` | 书写策略，默认 `hand`；`write=print` 强制印刷体 |
| `frame=` | hero 的框型，默认 `ribbon`；`none` 为无框 fallback |

`plan.py` 会把这些写进 `note.json` 的 `anchor` / `meta`，并生成人读的 `storyboard.md`：
一行一元素，列出时间、元素、锚点、why、verb、lemo 模板。改稿先看这张表。

## 六、v3 实测（本机，1080×1920@30fps，3 worker）

| 环节 | 数字 |
|---|---|
| 片子 | 39.65s / 1190 帧 / 15 元素 / 13 字幕 / 4251px 纸面 |
| 字模 | 264 字 / 143KB，缓存命中 264，新算 0 |
| 整片渲染 | **7.0s / 170fps**（3 worker，veryfast） |
| 书写音 | 7 事件（hero + 5 重点句 + seal），37.17s |
| 一条命令 | `make` ≈ 10s（plan+glyphs+layout+video+sfx+mux） |
| 改稿预览 | `plan` + `stills` 约 3–4s |

相对“手工摆版 + 手写坐标”的旧路径，40 秒片约 **3×**；不要把它说成相对 v2 的 3×，
v3 因为全页手写，纯渲染比 v2 略慢（v2 8.1s / v3 9.2s）。

## 七、v3 验收清单

1. 抽 0.8/2.8/4.5/9/15.6/20.5/23/25/30/34/39 帧，标题框不裁字、飘带不出安全区。
2. 页面文字在 0.5 秒内能看出“正在写”，不是整行突然出现。
3. 字幕仍是印刷体，且不被任何窗口/卡片压住。
4. `proptest` 23 条全过 + 60 份 fuzz 0 反例。
5. `safecheck` 内容门禁通过；`voice_final.wav` 存在且 −14 LUFS。
6. 交付前删掉临时抽帧/补丁脚本，只留 `out/<slug>.mp4`。
