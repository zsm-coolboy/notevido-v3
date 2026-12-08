# 09 · 渲染性能：实测、瓶颈、以及为什么不是 100 倍

所有数字来自本机（20 逻辑核 / 10 物理核，Windows，headless Chrome，1080×1920@30fps，
54 秒成片 = 1617 帧）。要复现：`node workflow/engine/fast.mjs probe`。

## v3 现场数字（2026-12-08）

| 指标 | 实测 |
|---|---|
| 成片 | 39.65s / 1190 帧 / 1080×1920 / 30fps |
| 纸面 | 15 元素 / 13 字幕 / 4251px |
| 整片渲染 | **7.0s / 170fps**（3 worker，veryfast） |
| `make` 端到端 | **约 10s**（plan+glyphs+layout+video+sfx+mux） |
| 书写音 | 7 事件 / 37.17s |
| 相对手工摆版 | 约 **3×**；相对 v2（8.1s）反而更快，因为缓存与模板复用 |

---

## 一、结果

| 场景 | 旧链路 | fast.mjs | 倍数 |
|---|---|---|---|
| **全片** 54s / 1617 帧 | **75 s** | **9.2 s** | **8.2×** |
| 改稿后只看 5 秒段 | 75 s（整片重渲） | 3.0 s | 25× |
| 改稿后只看 1.5 秒 | 75 s | 2.2 s | 34× |
| 抽 8 帧审阅 | 4.0 s | 1.6 s | 2.5× |
| 单帧渲染（纯绘制） | 9.75 ms\* | 2.4 ms | 4× |

\* 旧的 9.75ms 里其实有 ~7ms 是**每帧一次 CDP 往返**，不是绘制。

---

## 二、四个瓶颈，逐个拆

### 1. 每帧一次 JPEG 编码 + 一次解码（最大头）

旧链路：`page.screenshot(jpeg)`（33ms）→ ffmpeg `-c:v mjpeg` 解码 → `libx264` 重编码。
**同一帧被编码两次**，而且 JPEG 是有损的，等于先降质再压。

改成页内 `VideoEncoder`（WebCodecs）直接出 H.264 裸流，ffmpeg 只做 `-c copy` 封装：

| 指标 | JPEG 路径 | WebCodecs |
|---|---|---|
| 单 worker 吞吐 | 35 fps | **117 fps**（纯编码段） |
| 每帧成本 | 33ms（截图+JPEG） | 3.2ms（H.264） |
| 画质 | 两次有损 | **一次编码，更好** |

### 2. 每帧一次 CDP 往返

```
for (f...) { await page.evaluate(t => render(t), f/FPS); }   // 每帧 7ms IPC
```
改成把整个循环塞进页面里跑一次 `evaluate`，IPC 从 1617 次降到 1 次。

### 3. ffmpeg 抢核

libx264 默认 `threads=0`（吃满所有核）。N 个 worker 就是 N×20 线程互相踢。
实测：8 并发比 4 并发**更慢**。现在 `-threads 2`，且 webcodecs 路径根本不用 x264 编码。

### 4. 并行度存在最优值

| workers | 吞吐 | 说明 |
|---|---|---|
| 1 | 74 fps | |
| 2 | 84 fps | |
| **3** | **175 fps** | ← 拐点 |
| 4 | 164 fps | |
| 6 | 164 fps | |
| 8 | 135 fps | 内存带宽饱和 |
| 10 | 108 fps | 互相拖累 |

**175fps 是这个架构的顶**。每帧 8.3MB RGBA，175fps = 1.45GB/s 写入，
加上两次读取与编码，已接近 DDR4 双通道的可用带宽。

> 2026-12-07 复测（同一条 53.9s 成片）：3 worker **8.6s / 189fps**，8 worker
> **14.0s / 116fps**。拐点仍是 3，但 `fast.mjs` 的默认值当时写的是 8，
> 于是"默认配置"比"手动指定 3"慢 1.63 倍。已改为默认 3，并由 `P21` 守着
> （文档表 ↔ 默认值，见 `08-invariants.md` I15）。

---

## 三、为什么不是 100 倍

100× 意味着 54 秒成片在 **0.75 秒**内渲完 = **2156 fps**。

- 1617 帧 × 2.4ms 纯绘制 = **3.9 s**（这已经是不含任何编码的理论下限）
- 加 H.264 编码（3.2ms/帧，CPU 软编）→ **9 s**
- 要到 0.75s，需要把单帧压到 0.46ms —— 比纯绘制还快 5 倍，物理上不成立

**除非**：有硬件编码器（NVENC / QSV / VideoToolbox）。本机 headless 环境没有，
`hardwareAcceleration: 'prefer-hardware'` 与 `prefer-software` 实测同速（309 vs 313 fps 纯编码），
说明走的是同一个软件实现。

所以：**整片冷渲 8.2× 是这台机器的诚实上限**。
"快 100 倍"在**改稿迭代**这个口径上成立——只重渲改动的那一段，
把 75 秒的等待变成 2–3 秒，接近"改完立刻看到"。

---

## 四、试过但失败的方案（别再走一遍）

| 方案 | 期望 | 实测 | 结论 |
|---|---|---|---|
| `@napi-rs/canvas` 在 Node 里直接画 | 省掉浏览器 | render **16.3ms**（浏览器 2.4ms）；JPEG 编码 70ms | 慢 7 倍。SKIA 纯 CPU 光栅化，无 GPU 合成 |
| 多进程（每 worker 独立浏览器） | 线性扩展 | 8 进程 28.6s ≈ 单进程多 page | 瓶颈在内存带宽，不在 Node 主线程 |
| `--disable-gpu` 强制软件光栅 | 避免 GPU 串行 | 54 fps（原 57） | 无变化 |
| 单 browser 多 page | 省启动开销 | 175 fps（3 worker）已是此形态 | ✔ 采用 |
| 提高 workers 到 8/10 | 更快 | 135 / 108 fps | 更慢 |

---

## 五、怎么用

```bash
# 全片（默认 3 worker + WebCodecs）
node workflow/engine/fast.mjs video films/<slug>

# 改了一句文案，只看这段效果（3 秒内出片）
node workflow/engine/fast.mjs video films/<slug> --range 12:17

# 抽帧审阅（自动按帧数决定并发，不会为 8 帧开 8 个浏览器）
node workflow/engine/fast.mjs stills films/<slug> 3,8,13,18

# 报单帧成本拆解
node workflow/engine/fast.mjs probe films/<slug>
```

参数：`--workers`（默认 3，**别超过 4**）、`--enc webcodecs|jpeg`（jpeg 为兼容回退）、
`--latency quality|realtime`（默认 quality；realtime 快 ~5%，压缩率略低）、
`--bitrate`（默认 10 Mbps）。

---

## 六、v2 实测（2026-12-08，40 秒片）

| 环节 | 数字 | 口径 |
|---|---|---|
| 配音 13 句 | **9.2s** | 4 路并发，输出 `audio/lines.json`（每句 t0/t1） |
| 字模 111 字 | **3.8s** | scikit-image `skeletonize` + 增量 `assets/glyphs.json`；旧 Zhang-Suen 81.9s |
| plan.py | 瞬时 | 15 元素 / 13 字幕 / 4325px 纸面，一行一个元素 |
| 整片 1190 帧 | **7.3–9.8s / 121–164fps**（PCHIP 镜头 + 15 元素版） | 3 worker，veryfast，1080×1920@30fps |
| 改稿预览 | 3–4s | `plan` + `stills` 5 帧 |
| `make` 端到端 | **17.7s** | plan+glyphs+layout+video+sfx+mux，含浏览器启动 |

v2 的"快 3 倍"不在编码器，而在**制作链路**：v1 每片要手写约 60KB `index.html`
和手调 `events.json/timeline.json`，v2 只写 15 行 `plan.md`。
把「摆版时间」从小时级压到分钟级；渲染本身仍是 8–10× 实时。

**失败方案档案（v2 新增）**：`destination-in` 蒙版不能分多次画——每次都会把上一次保留区裁掉，
结果是全空。必须先把所有笔画/整格画到一张独立蒙版画布，再 `drawImage` 合成一次。

---

## 六、还能再快的地方（按性价比排序）

1. **常驻渲染进程**：把浏览器启动（~1.8s）从每次迭代里去掉，
   1.5 秒段能从 2.2s 降到 ~0.3s。代价是一个 daemon 的生命周期管理。
2. **预览分辨率**：改稿时用 540×960 渲染（4 倍速），确认后再出 1080p。
3. **静态层缓存**：纸面（点阵 + 颗粒）占 0.56ms/帧（23%），
   预渲染成大图后每帧只做一次 `drawImage`，预计省 0.4ms —— 但编码占 3.2ms，
   总收益 < 5%，不值得现在的复杂度。
