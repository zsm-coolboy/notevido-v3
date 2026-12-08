@id        paper-v3
@copy      copy.txt
@audio     audio/voice_48k.wav
@footer    真实截图 · 自制 UI · 2026-12
@end_hold  2.4
@camoff    -140
@source    真实文件截图 / 自制 UI
@promise   一条口播，会长成一张会写的纸
@thread    黄色 = 笔正在写的那一句
@turn      从“手写坐标”转到“一行 plan”
@ending    镜头拉远，整页是一张能直接发的笔记
@rhythm    0-3 钩子 / 3-8 规则 / 8-22 演示 / 22-30 对照 / 30-40 收

hero   一条口播 / 一张会写的纸 | frame=ribbon | sub=NoteVido | size=96 | dur=3.2 | why=开场就把“会写”立住 | verb=write | at=一条口播
w      不翻页 不切场，镜头跟着笔走 | size=50 | dur=2.2 | why=一条规则先说清楚 | verb=write | at=不翻页
w      视觉笔记流水线 · NoteVido | size=58 | dur=2.2 | mark=0,2 | why=点名产品，不绕 | verb=write | at=NoteVido
flow   切句 → 配音 → 排版 → 渲染 | dur=1.5 | why=四步流程一眼看完 | verb=draw | template=box+fatArrow | at=第一步
w      句子念多长，纸上就占多长 | size=52 | dur=2.2 | mark=4,8 | why=句子长度就是纸上长度 | verb=write | at=句子念多长
window media/ui_plan_v3.jpg | url=plan.md | z=1.62 | w=520 | h=380 | crop=.02,.10,.94,.60 | box=.48,.55,.90,.62 | note=坐标交给它@0.78,0.08 | why=plan 是唯一人写的入口 | verb=push | template=custom/browser | at=plan
tags   真实图标 / 箭头流程 / 重点盖章 | dur=1.4 | why=名词贴真图标，不是装饰 | verb=stick | template=box+tape | at=名词贴真实图标
seal   重点 | size=180 | why=“重点”要有盖章动作 | verb=stamp | template=stamp | at=重点直接盖章
w      截图装进窗口，推近 1.88× | size=46 | dur=2.0 | why=窗口把截图变成证据 | verb=write | at=截图装进浏览器窗口
window media/ui_terminal_v3.jpg | cap=一条命令出片 | url=terminal | z=1.88 | w=520 | h=400 | hl=.50,.63,.86,.10 | why=一条命令是承诺 | verb=push | template=custom/terminal | at=一条命令出片
compare 旧流程 vs v3 :: 手写坐标 / 改一版看一次 :: 一行 plan / 三秒预览 | why=旧 vs 新，一眼能看懂 | verb=compare | template=box+tick | at=改一行 plan
meter  生产时间 | value=.33 | text=3x | why=3x 不是口号，是量尺 | verb=measure | template=box+meter | at=快三倍
window media/old_case.jpg | cap=上一代：手工摆版 | w=560 | crop=0,0.36,1,0.24 | why=上一代是手工摆版 | verb=push | template=custom/browser | at=不是因为渲得快
w      快，是因为不用再手写坐标 | size=52 | dur=2.2 | mark=1,4 | why=快的原因不是渲染 | verb=write | at=手写坐标
check  本片要点 :: 一页到底 / 素材真实 / 一条命令 | dur=1.8 | why=收尾把三件事钉住 | verb=check | template=box+tick | at=一张会写的纸
