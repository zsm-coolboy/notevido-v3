# 05 · note.json：几何层的唯一人写文件

## 两层分工

| 文件 | 回答什么 | 谁写 |
|---|---|---|
| `storyboard.json` | 讲什么、用哪张素材、审核结论 | 人（语义层） |
| **`note.json`** | 每个元素在纸面哪里、什么时候出现、素材怎么推近和圈注 | 人（几何层，由 `gen_note.py` 生成） |
| `film.json` | 镜头关键帧、逐字时间（由上面两者推导） | `layout.py` 自动生成 |

**不要手写 `note.json`**。用 `templates/note.example.py` 复制成 `films/<slug>/gen_note.py`，
改文案后 `python gen_note.py` 重新生成——因为 `y` 必须由 `cursor` 累加，手写必然重叠。

## 四个构造器

```python
cursor = 900.0          # 纸面顶部
w(t, text, size=44, x=0, mark=None, col=None)      # 手写一行
icon(t, src, x, label, size=130)                   # 单个图标 + 上方标签
icons_row(t, [(src, x, label, size), ...])         # 同一时刻并排的图标（**必须用它**）
rel(t, a, b, label, curve=-32)                     # 两个元素之间的关系连线
clip(t, src, w, h, cap, focus=None, marks=None, crop=None)   # 真实素材卡片
```

### `w()` 手写一行

| 参数 | 说明 |
|---|---|
| `t` | 出现时刻（贴字幕的句内位置） |
| `text` | 文案。**超宽会自动缩字号**（est > 860） |
| `size` | 基准字号，实际乘 `SCALE=1.12` |
| `x` | 横向位置。居中时是**中心**（可带偏移），左对齐时是**起点** |
| `mark` | `[起, 止]` 字符下标，给这段字加黄色马克 |
| `col` | 覆盖墨色（次要说明用 `#5B5852`） |

### `icon()` / `icons_row()`

```python
i1, i2 = icons_row(2.05, [("ic_workbuddy.png", -250, "WorkBuddy", 138),
                          ("ic_jianying.png",  250, "剪映",      138)])
```

**同一时刻的两个图标必须用 `icons_row()`**：`icon()` 每次都会推进 `cursor`，
连着调两次会把它们叠成上下两个（真实踩过的坑）。

图标是官方 logo 转的透明 PNG（`tools/make_icons.py`），尺寸 130–140。
标签画在图标**上方**，别放下面——会撞到下一行。

### `rel()`

```python
rel(2.95, i1, i2, "连接", curve=-52)
```

端点自动吸附：箭头终点取 `目标.y + 0.62*size`（文字）或 `+0.45*size`（图标）。
**不要手动给负的 `dy2`**——那会把箭头戳进字里（`P10` 守）。
`curve` 为负=上凸，正=下凹。

### `clip()` 素材卡片

| 字段 | 说明 |
|---|---|
| `w, h` | 卡片尺寸。真实图片按比例反算，**不裁切** |
| `crop` | `[x, y, w, h]` 相对比例。整页截图只取这一段放大（见下） |
| `cap` | 图注，画在素材**下方** |
| `focus` | `{z: 1.88, hold: 1.5}` — 开注视窗口推近 |
| `marks` | 圈注列表，见下 |

**`crop` 是"看得清"的关键**：百度百科整页缩到 520px 时正文只有 11px，
推近 1.88 倍也才 20px。用 `crop` 只截"定义段"（`[0.25, 0.552, 0.65, 0.203]`）
铺满卡片，再推近就是 21px，能读了。

## 圈注 marks

```python
marks=[
  {"kind": "box",    "fx": 0.50, "fy": 0.465, "fw": 0.90, "fh": 0.29, "at": 0.10},
  {"kind": "hl",     "fx": 0.50, "fy": 0.786, "fw": 0.80, "fh": 0.10, "at": 0.35},
  {"kind": "circle", "fx": 0.21, "fy": 0.305, "fw": 0.28, "fh": 0.20, "at": 0.05, "seed": 301},
  {"kind": "note",   "fx": 0.145, "fy": 0.615, "text": "AI 自己剪", "size": 32, "at": 0.55},
]
```

| kind | 形态 | 用途 |
|---|---|---|
| `box` | 手绘方框 | 圈 UI 区域、段落、字幕轨（比椭圆贴合） |
| `circle` | 手绘椭圆 | 圈按钮、数字、单个选项 |
| `hl` | 荧光笔条（multiply） | 划一整行文字 |
| `arrow` | 手绘箭头 | 指向局部 |
| `note` | 手写批注 | 在素材空白处写一句话 |

**坐标系**：`fx/fy` 是标记**中心**，`0..1`，原点在素材**左上角**。
`fw/fh` 是宽高比例。实际像素 `cx = (fx−0.5)·w`。
（旧文档写的是"原点左下、y 向上"，那是错的——`sketch.js` 里已经翻转过。）

**三条硬规则**：

1. 圈注必须落在**关键内容**上，不能圈在空白处，也不能压住关键文字。
   标定方法是抽帧看图，一次改一个。
2. 有 `marks` 的 clip **必须**有 `focus`，否则缩回全景后小圈会糊成噪点（`P09`）。
3. `at` 是相对注视窗口起点的秒数，批注放在 0.5 之后（等推近完成再写）。

## 一段完整示例

```python
# 推近 → 圈重点 → 批注 → 退回
clip(11.30, "media/v3_jianying_baike.jpg", 540, 137, cap="剪映专业版 · 多轨编辑",
     crop=[0.250, 0.552, 0.650, 0.203],
     focus={"z": 1.88, "hold": 1.5},
     marks=[{"kind": "box", "fx": 0.50, "fy": 0.465, "fw": 0.90, "fh": 0.29, "at": 0.10}])
```

## 自检

```bash
python films/<slug>/gen_note.py                      # 产出 note.json
python workflow/tools/layout.py films/<slug>          # 产出 film.json
python workflow/tools/proptest.py films/<slug> --fuzz 60
```

`proptest` 会抓：`t` 倒序、圈注越界、素材高度超限、文字出画、注视窗重叠。

---

## v2：不写 note.py，写 plan.md

v2 起，几何层不再由人写 `gen_note.py`。`plan.md` 一行一个元素，`plan.py` 直接生成
`storyboard.json` / `note.json` / `words.json`，`layout.py` 算 `film.json`。

```
hero   一条口播 / 一张会写的纸 | frame=ribbon | sub=NoteVido | size=96 | dur=3.2 | at=一条口播
w      不翻页 不切场，镜头跟着笔走 | size=50 | dur=2.2 | at=不翻页
flow   切句 → 配音 → 排版 → 渲染 | at=第一步
window media/ui_plan_v3.jpg | cap=只写一份 plan | url=plan.md | z=1.70 | w=620 | crop=.02,.10,.90,.66 | at=plan
compare 旧流程 vs v3 :: 手写坐标 / 改一版看一次 :: 一行 plan / 三秒预览 | at=改一行 plan
meter  生产时间 | value=.33 | text=3x | at=快三倍
tags   真实图标 / 箭头流程 / 重点盖章 | at=名词贴真实图标
seal   重点 | size=180 | at=重点直接盖章
check  本片要点 :: 一页到底 / 素材真实 / 一条命令 | at=一张会写的纸
```

规则：

- **时间靠锚点**：`at=` 里的字在配音逐句 `audio/lines.json` 里查，落在该句 t0；不写秒数。
- `window` 的 `h` 硬上限 **400**（`P07` 守），超过就压字幕带；`h=` 显式给值时也按此截。
- `compare` 面板高度按条目数收紧（`100 + n*62`），条目不再吊在面板上半空。
- `meter` 数字走 PH 字体（ZK 的数字是倾斜手写体），且 `jitter:false`。
- 新元素 `hero/banner/flow/window/compare/meter/tags/seal` 的几何由 `layout.py` 统一接管，
  `proptest` P01/P13 已覆盖外框；新元素内部装饰不参与重叠判定。
- v3 的 `why/verb/template` 不参与几何，只写进 `storyboard.md` 和 `note.json.meta`；
  但它们是交付要求：`plan lint` 要求 100% 覆盖。
