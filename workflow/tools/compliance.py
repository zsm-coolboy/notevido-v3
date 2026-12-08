#!/usr/bin/env python
"""compliance.py — 发布前合规审查（违禁词 / 涉政表述 / 广告法）

为什么单开一道门，而不是塞进 safecheck：
  safecheck 查的是「这片子做不做得出来」（画幅、音轨、留白、素材授权），
  compliance 查的是「这片子发不发得出去」。两件事的失败后果完全不同：
  前者是返工，后者是下架、限流、封号。混在一起会让人以为过了 safecheck 就安全。

分三级：
  FAIL  平台违禁 / 涉政红线 —— 出现即拦，退出码 1
  WARN  广告法绝对化、医疗金融承诺 —— 不拦，但每次都要看见
  OK    干净

扫的是全链路文本：copy.txt（口播原稿）、storyboard.json 字幕、
film.json 里所有会被渲染成字的字段（正文/标题/标签/圈注/要点条目）。
只扫文案不扫版面，等于只查了嘴没查脸 —— 屏幕上那行大字照样能被机器读出来。

用法：
  python tools/compliance.py films/<slug>
  python tools/compliance.py films/<slug> --strict     # WARN 也当失败
  python tools/compliance.py films/<slug> --json       # 机器可读
"""
import argparse
import json
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------- 规则
# 平台侧「裸身」这类词是硬违规：不是措辞难听，是会被直接判低俗限流。
# 改法是换中性描述（裸身生成 -> 私密影像生成），不是加拼音、加符号绕过去 ——
# 绕过等于对抗审核，处罚更重。
BAN = {
    "身体暴露": ["裸身", "裸体", "全裸", "半裸", "裸照", "裸聊", "裸露", "露点", "走光", "湿身"],
    "色情低俗": ["色情", "成人视频", "约炮", "一夜情", "援交", "嫖娼", "黄片"],
    "血腥暴力": ["血腥", "爆头", "分尸", "虐杀", "自残"],
    "违禁品": ["枪支", "毒品", "赌博平台", "代开", "办证"],
}

# 涉政：这里只做两类可机械判定的规则，不做「敏感词大表」——
# 大表既查不准也维护不动，真正有效的是**称谓规范**和**分裂表述**这两条硬规则。
REGIONS = ["台湾", "香港", "澳门"]
REGION_OK = {"台湾": "中国台湾", "香港": "中国香港", "澳门": "中国澳门"}
FORBIDDEN_POLITICS = [
    "台独", "港独", "藏独", "疆独", "台湾国", "台湾政府", "台湾总统",
    "中华民国", "两国论", "一边一国", "法轮功", "六四",
]

# 广告法第九条：绝对化用语。只列真正会被判违规的强表述，
# 不列裸「最」字 —— 「最炸裂」「最新」这类口语在短视频里是常态，全拦等于关掉这道门。
ABSOLUTE = ["最好的", "最强的", "第一名", "销量第一", "国家级", "唯一", "史上最",
            "全网最低", "100%有效", "绝对安全", "永久有效"]
# 医疗 / 金融承诺：普通账号发这些属于超范围经营宣传
PROMISE = ["治愈", "根治", "包治", "药到病除", "稳赚", "保本", "暴富", "躺赚",
           "翻倍收益", "零风险"]

CJK = re.compile(r"[\u4e00-\u9fff]")


def _snippet(text, i, j, pad=8):
    a, b = max(0, i - pad), min(len(text), j + pad)
    return ("…" if a > 0 else "") + text[a:b].replace("\n", " ") + ("…" if b < len(text) else "")


def scan_text(text, where, out):
    """逐条规则扫一段文本，命中就 append 到 out。"""
    for cat, words in BAN.items():
        for w in words:
            for m in re.finditer(re.escape(w), text):
                out.append(("FAIL", f"违禁·{cat}", where, w, _snippet(text, m.start(), m.end())))

    for w in FORBIDDEN_POLITICS:
        for m in re.finditer(re.escape(w), text):
            out.append(("FAIL", "涉政·分裂表述", where, w, _snippet(text, m.start(), m.end())))

    # 称谓规范：台湾/香港/澳门 出现时必须带「中国」前缀，且不得接「国/政府/总统」
    for w in REGIONS:
        for m in re.finditer(re.escape(w), text):
            i = m.start()
            head = text[max(0, i - 2):i]
            tail = text[m.end():m.end() + 2]
            if head != "中国":
                out.append(("FAIL", "涉政·称谓", where,
                            w, f"应写作「{REGION_OK[w]}」；原文：" + _snippet(text, i, m.end())))
            if tail[:1] in ("国", "政", "总"):
                out.append(("FAIL", "涉政·称谓", where, w + tail,
                            "不得把港澳台称作国家/政府/总统：" + _snippet(text, i, m.end() + 2)))

    for w in ABSOLUTE:
        for m in re.finditer(re.escape(w), text):
            out.append(("WARN", "广告法·绝对化", where, w, _snippet(text, m.start(), m.end())))
    for w in PROMISE:
        for m in re.finditer(re.escape(w), text):
            out.append(("WARN", "广告法·承诺", where, w, _snippet(text, m.start(), m.end())))


# ---------------------------------------------------------------- 取文本
def collect(d: Path):
    """(位置, 文本) 列表。宁可重复扫，也不要漏掉任何会显示在屏幕上的字。"""
    items = []
    cp = d / "copy.txt"
    if cp.exists():
        for n, line in enumerate(cp.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                items.append((f"copy.txt:{n}", line))

    sb = d / "storyboard.json"
    if sb.exists():
        for s in json.loads(sb.read_text(encoding="utf-8")).get("subs", []):
            if s.get("text"):
                items.append((f"storyboard.json[{s.get('id')}]", s["text"]))

    fj = d / "film.json"
    if fj.exists():
        for e in json.loads(fj.read_text(encoding="utf-8")).get("els", []):
            eid = e.get("id", "?")
            for k in ("text", "cap", "label", "title"):
                if e.get(k):
                    items.append((f"film.json[{eid}].{k}", e[k]))
            for it in (e.get("items") or []):
                items.append((f"film.json[{eid}].items", it))
            for m in (e.get("marks") or []):
                if m.get("text"):
                    items.append((f"film.json[{eid}].note", m["text"]))
    return items


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug")
    ap.add_argument("--strict", action="store_true", help="WARN 也算失败")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    d = Path(a.slug)
    if not (d / "film.json").exists() and (Path("films") / a.slug).exists():
        d = Path("films") / a.slug
    if not d.exists():
        sys.exit(f"找不到工程目录 {a.slug}")

    hits = []
    for where, text in collect(d):
        scan_text(text, where, hits)

    fails = [h for h in hits if h[0] == "FAIL"]
    warns = [h for h in hits if h[0] == "WARN"]

    if a.json:
        print(json.dumps({"fails": fails, "warns": warns}, ensure_ascii=False, indent=1))
    else:
        print("== 合规审查 ==")
        if not hits:
            print("  未命中任何规则（违禁 / 涉政 / 广告法）")
        for lvl, cat, where, word, ctx in hits:
            print(f"  [{lvl}] {cat}「{word}」  {where}\n         {ctx}")
        if warns and not fails:
            print(f"  {len(warns)} 条 WARN：广告法风险，不拦但建议改 / 加限定语")
        print("合规审查通过" if not fails else f"合规审查未通过（{len(fails)} 条必须改）")

    bad = fails or (a.strict and warns)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
