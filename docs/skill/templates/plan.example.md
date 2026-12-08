# plan.example.md — 一行一个元素，不写坐标、不写时间码
# 位置由 cursor 累加；时间由这句话去字幕里找对应字的发音时刻。
# v3：每行尽量带 why / verb / template；详细语法见 SKILL.md 与 references/10-plan.md、11-v3-lemo.md。

@id        demo-v3
@copy      copy.txt
@audio     audio/voice_48k.wav
@footer    素材：真实截图 · 2026-12
@end_hold  2.4
@camoff    -140
@promise   一条口播，会长成一张会写的纸
@thread    黄色 = 笔正在写的那一句
@turn      从“手写坐标”转到“一行 plan”
@ending    镜头拉远，整页是一张能直接发的笔记
@rhythm    0-3 钩子 / 3-8 规则 / 8-22 演示 / 22-30 对照 / 30-40 收

hero   一条口播 / 一张会写的纸 | frame=ribbon | sub=NoteVido | size=96 | dur=3.2 | why=开场就把会写立住 | verb=write | at=一条口播
w      不翻页 不切场，镜头跟着笔走 | size=52 | dur=2.2 | mark=0,4 | why=一条规则先说清楚 | verb=write | at=不翻页
flow   切句 → 配音 → 排版 → 渲染 | why=四步一眼看完 | verb=draw | template=box+fatArrow | at=第一步
window media/ui_plan_v3.jpg | cap=只写一份 plan | url=plan.md | z=1.70 | w=620 | crop=.02,.10,.90,.66 | box=.50,.58,.88,.66 | note=坐标交给它@0.80,0.10 | why=plan 是唯一人写的入口 | verb=push | template=custom/browser | at=plan
tags   真实图标 / 箭头流程 / 重点盖章 | why=名词贴真图标 | verb=stick | template=box+tape | at=名词贴真实图标
seal   重点 | size=180 | why=重点要有盖章动作 | verb=stamp | template=stamp | at=重点直接盖章
window media/ui_terminal_v3.jpg | cap=一条命令出片 | url=terminal | z=1.88 | w=520 | h=400 | why=一条命令是承诺 | verb=push | template=custom/terminal | at=一条命令出片
compare 旧流程 vs v3 :: 手写坐标 / 改一版看一次 :: 一行 plan / 三秒预览 | why=旧 vs 新，一眼能看懂 | verb=compare | template=box+tick | at=改一行 plan
meter  生产时间 | value=.33 | text=3x | why=3x 不是口号，是量尺 | verb=measure | template=box+meter | at=快三倍
w      快，是因为不用再手写坐标 | size=52 | dur=2.2 | mark=1,4 | why=快的原因不是渲染 | verb=write | at=手写坐标
check  本片要点 :: 一页到底 / 素材真实 / 一条命令 | why=收尾把三件事钉住 | verb=check | template=box+tick | at=一张会写的纸
