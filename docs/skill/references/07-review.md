# 07 · 质检：两层门禁与返修

## 两层，缺一不可

| 层 | 命令 | 管什么 | 判据 |
|---|---|---|---|
| **内容门禁** | `python tools/safecheck.py films/<slug>` | 能不能发：音轨、字幕、素材合规、片尾、时长 | 10 项全 PASS |
| **版面性质** | `python tools/proptest.py films/<slug> --fuzz 60` | 版面有没有破：22 条几何/时间/渲染/一致性性质 | 0 反例 |

分工的由来：以前 `safecheck` 一个人查 17 项，几何部分和 `proptest` 重复，
两边判据还各自演化过——安全区那项曾用 `len*size` 估文字宽度，
把没出画的英文句子判成越界。现在职责切开：**内容归 safecheck，几何归 proptest**。

`flowcheck.py` 已删除，它的 4 项（重叠、连线压素材、空白秒、同屏密度）并进了 `proptest`。

## 内容门禁（safecheck）

| 项 | 判据 |
|---|---|
| 画幅 | 1080×1920 |
| 片尾留白 | `dur ≥ 最后一句 + 2s` |
| 原声音轨 | 文件存在 |
| 无 BGM | `storyboard` 里没有 `bgm` / `music` 键 |
| 逐字时间 | 单调递增且落在句窗口 ±0.3s |
| 字幕锚点 | `sketch.js` 里写死 `SUB_Y = -490` |
| 单句长度 | ≤ 38 字（两行上限） |
| 素材齐全 | 每个 `media[].src` 文件存在 |
| 政治审核 | 每个 `media[].audit.pass === true` |
| 片尾清单 | 存在 `k === "check"` 的元素 |

## 版面性质（proptest）

22 条，每条对应一个真实修过的 bug，注释里写了现象。分五组：

| 组 | 性质 |
|---|---|
| 几何 | P01 不重叠 / P06 推近够大 / P07 推近构图 / P08 圈注在素材内 / P13 安全区 / P18 圈注坐标系 / P19 尺寸合法 |
| 时间 | P02 元素 t 单调 / P03 镜头帧递增 / P12 逐字单调 / P20 书写不回退 |
| 结构 | P04 不压字幕带 / P05 窗口内无元素 / P09 圈注仅在推近 / P17 窗口不重叠 |
| 其他 | P10 箭头不戳字 / P11 字幕恒定 / P14 宽度加权 / P15 无空白 / P16 ID 唯一 |
| 一致性 | P21 默认值 == 文档最优点 / P22 usage == case 分支 |

最后两条不检查画面，检查**代码与文档是否对得上**。它们来自两个真实事故：
`--workers` 默认 8 而文档写 3（慢 1.63 倍）、合并入口时删掉老命令 `build`。
这类偏差不影响正确性，所以几何测试永远不会红——必须单独守。

```bash
python workflow/tools/proptest.py films/<slug>              # 真实成片
python workflow/tools/proptest.py films/<slug> --fuzz 60    # 60 份随机排版输入
python workflow/tools/proptest.py films/<slug> --fuzz 60 --seed 7
```

`--fuzz` 会随机扰动文字长度（×1/×2）、素材尺寸（0.7–1.4×）、图标大小，
交给 `layout.build_flow` 重排，再跑同一批性质。**改过 `layout.py` 就必须跑。**

已经靠它抓到的真缺陷：

| 反例 | 缺陷 |
|---|---|
| `F020` 底边 1377 > 1366 | 素材高度没有代数上限 → 加 `h ≤ 2(406+camOff)` |
| `F013` 推近后 1098px | 推近没约束"不出画" → 加 `z ≤ (W−100)/w` |
| `F008` 推近后 697px | 没约束"看得清" → 加 `z ≥ 700/w` |
| `F027` 右边界 1015 | 居中元素没考虑 `|x|`，可用宽度算成 800 → 改 `2(400−|x|)` |

## 抽帧审

```bash
node workflow/engine/fast.mjs stills films/<slug> 3,8,13,18,23,28,33,38
```

自动按帧数决定并发（不会为 8 帧开 8 个浏览器）。拼图看四件事：

1. **重叠**：文字压图、图标被切一半、连线穿过素材
2. **推近**：素材放大了吗？字能看清吗？
3. **圈注**：圈在关键内容上吗？压住字了吗？批注写在哪？
4. **连续性**：上一帧和这一帧是同一张纸往下走，还是换了一页

## 返修表

| 症状 | 改哪里 |
|---|---|
| 元素重叠 | 不要手写 `y`；检查是否绕过 `cursor` 直接塞了元素 |
| 圈注看不到 | `drawClip` 里 marks 是否在 `ctx.restore()` 之后（坐标系丢失） |
| 圈注位置不对 | 用 ViewImage 放大素材，重新量 `fx/fy`（是中心，不是左上） |
| 镜头回退 | `note.json` 的 `t` 倒序，看 `P02` 报哪个元素 |
| 素材压字幕 | 高度超 `2(406+camOff)`，或 `focus.z` 太大 |
| 字出画 | 检查是否用了 `len*size`；`layout` 会自动缩字号，没缩说明 `align` 判错 |
| 全景下素材上有小圈 | 有 `marks` 却没有 `focus` |
| 抽帧有空白 | `P15` 报的时刻，看该时刻前后元素的 `t` 间隔 |

## 交付前

```bash
python workflow/tools/safecheck.py films/<slug>            # 必须"内容门禁通过"
python workflow/tools/proptest.py  films/<slug> --fuzz 60  # 必须"全部通过"
node   workflow/engine/fast.mjs video films/<slug>
node   workflow/engine/hyperframes.mjs mux films/<slug>
```
