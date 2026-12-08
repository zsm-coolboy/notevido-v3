# plan.example.md — 一行一个元素，不写坐标、不写时间码
# 位置由 cursor 累加；时间由这句话去字幕里找对应字的发音时刻。
# 详细语法见 SKILL.md「plan.md 语法」与 references/10-plan.md。

@id        demo-v2
@copy      copy.txt
@audio     audio/voice_48k.wav
@footer    素材：真实截图 · 2026-12
@end_hold  2.4
@camoff    -140

banner 一条口播 一张会写的纸 | n=01 | sub=NoteVido v2
w      不翻页 不切场，镜头跟着笔走 | size=52 | mark=0,4
flow   切句 → 配音 → 排版 → 渲染
window media/ui_plan.png | cap=只写一份 plan | url=plan.md | z=1.88 | box=.5,.55,.9,.2 | note=坐标交给它@0.72,0.86
compare 旧流程 vs v2 :: 手写坐标 / 改一版看一次 :: 一行 plan / 三秒预览
meter  生产时间 | value=.33 | text=3×
window media/ui_terminal.png | cap=一条命令出片 | url=terminal | z=1.88 | hl=.5,.62,.86,.12 | stamp=9s
tags   逐字高亮 / 真图标 / 推近圈注 / 盖章
check  本片要点 :: 一页到底 / 素材真实 / 一条命令
