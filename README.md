# NoteVido v3

一页持续往下写的视觉笔记竖屏视频：lemo sketchnote 模板 + 全页真笔画手写 +
口播驱动的自动排版。成片规格 1080×1920 / 30fps，示例片 `films/paper-v3`。

## 这一版做了什么

- **标题**：lemo `ribbon` 横幅，纸白横幅 + 灰飘带 + 折角 + 双层墨线，左上角黄色 `NoteVido` 标签。
- **页面字**：≥18px 的中文按骨架笔画顺序一笔一笔写，不再整字淡入；字幕保持印刷体。
- **lemo 模板优先**：flow 用 `box + fatArrow`，卡片/标签用 `box + washi`，
  compare/check 用 `box + tick`，红章用双线 `stamp`；只有浏览器窗、终端窗、meter 内条、
  章内中文自绘。
- **导演案**：`plan.md` 每行带 `why / verb / template`，自动生成 `storyboard.md`。
- **速度**：示例片 1190 帧，整片渲染约 7 秒 / 170fps（3 worker），
  相对手工摆版路径约 3×。

## 目录

```
workflow/engine/   hyperframes.mjs / fast.mjs / sketch.js / serve.mjs / browser.mjs
workflow/tools/    plan.py / layout.py / glyphs.py / sfx.py / proptest.py / safecheck.py ...
templates/         plan.example.md / ui_panels.html
assets/            fonts/ + glyphs.json（增量字模缓存）
films/paper-v3/    plan.md / storyboard.md / note.json / film.json / media / audio
docs/skill/        notevido SKILL.md + references（工作流说明）
```

## 快速开始

要求：Node 18+、Python 3.10+、ffmpeg/ffprobe、Chrome；Node 依赖 `playwright-core`。

```powershell
npm install
$env:PY = "C:\Program Files\Python312\python.exe"
$env:PYTHONPATH = "$env:APPDATA\Python\Python312\site-packages"
node workflow/engine/hyperframes.mjs plan paper-v3
node workflow/engine/hyperframes.mjs stills paper-v3 1,9,17,29,34
node workflow/engine/hyperframes.mjs make paper-v3
node workflow/engine/hyperframes.mjs check paper-v3
```

`make` = plan + glyphs + layout + video + sfx + mux；输出在
`films/paper-v3/out/paper-v3.mp4`（成片视频未入库，仓库只保留可复现的 JSON/plan/素材）。
成片与源码包见 [v3.0.0 release](https://github.com/zsm-coolboy/notevido-v3/releases/tag/v3.0.0)。

## 配置

`workflow/engine/browser.mjs` 会找系统 Chrome；ffmpeg/ffprobe 需要放进 PATH，或在
`workflow/engine/hyperframes.mjs` / `tools/sfx.py` 里改成本机路径。
Python 依赖见 `docs/skill/references/09-performance.md` 与各 tool 的 import。

## 质检

`hyperframes check` 跑两层门禁：

- `proptest` 23 条版面/时间/渲染性质 + 60 份 fuzz；
- `safecheck` 内容门禁（音轨、字幕、素材、时长）。

示例结果：`23 条全过 / 60 份 fuzz 0 反例 / 39.667s / 1080×1920 / 30fps`。

## 说明

`films/paper-v3/out/paper-v3.mp4`、`films/*/audio/*.wav` 因体积较大未纳入 git；
需要完整成片请从原工程目录取，或用 `make paper-v3` 重新生成。
