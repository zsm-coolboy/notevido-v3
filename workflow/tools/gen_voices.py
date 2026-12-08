#!/usr/bin/env python
"""扫描剪映本地数据源，生成完整音色表 voices.json

数据源:
  1. jianying-editor 技能音色库 tts_speakers.csv（约 163 个基础音色）
  2. 本机所有剪映草稿 template.json 里的 tone_type -> tone_speaker 映射
     （含 CSV 没有的 VIP/超仿真音色，如「真人播客女」）

用法:
  python workflow/tools/gen_voices.py            # 重新扫描并生成 voices.json
  python workflow/tools/gen_voices.py --stats    # 只看统计

剪映新增音色后，重跑本脚本即可刷新。
"""
import argparse
import csv
import json
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
VOICES_JSON = HERE / "voices.json"

JY_SKILL_ROOT = Path(
    os.environ.get("JIANYING_SKILL_ROOT", Path.home() / ".workbuddy" / "skills" / "jianying-editor")
)
CSV_PATH = Path(os.environ.get("JIANYING_TTS_CSV", JY_SKILL_ROOT / "data" / "tts_speakers.csv"))
DRAFT_BASE = Path(
    os.environ.get(
        "JIANYING_DRAFT_BASE",
        Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        / "JianyingPro" / "User Data" / "Projects" / "com.lveditor.draft",
    )
)

# 显示名 -> 音色信息
# 结构: {"name": {"speaker": str, "source": "csv"|"draft", "categories": str}}


def load_csv(voices: dict):
    if not CSV_PATH.exists():
        print(f"[warn] CSV 不存在: {CSV_PATH}")
        return
    with CSV_PATH.open(encoding="utf-8-sig") as f:
        reader = csv.DictReader((l for l in f if not l.startswith("#")))
        for row in reader:
            sid = (row.get("speaker_id") or "").strip()
            name = (row.get("name_hint") or "").strip()
            if not sid or not name:
                continue
            voices[name] = {
                "speaker": sid,
                "source": "csv",
                "categories": (row.get("categories") or "").strip(),
            }


def load_drafts(voices: dict):
    if not DRAFT_BASE.exists():
        print(f"[warn] 草稿目录不存在: {DRAFT_BASE}")
        return
    scanned = 0
    for root, _dirs, files in os.walk(DRAFT_BASE):
        for fn in files:
            if fn != "template.json":
                continue
            p = os.path.join(root, fn)
            try:
                if os.path.getsize(p) > 30 * 1024 * 1024:
                    continue
                txt = open(p, encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            scanned += 1
            for m in re.finditer(r'"tone_type"\s*:\s*"([^"]{1,40})"', txt):
                name = m.group(1)
                seg = txt[m.end():m.end() + 3000]
                sm = re.search(r'"tone_speaker"\s*:\s*"([^"]{1,80})"', seg)
                if not sm:
                    continue
                speaker = sm.group(1)
                # 草稿里的 tone_type 有些就是 speaker_id 本身，跳过这种无显示名的
                if name == speaker or not name:
                    continue
                # CSV 已有同名：保留 CSV 记录（更规范），不覆盖
                if name in voices:
                    continue
                voices[name] = {
                    "speaker": speaker,
                    "source": "draft",
                    "categories": "超仿真|VIP",
                }
    print(f"[gen] 扫描草稿模板 {scanned} 个")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", action="store_true", help="只统计，不写文件")
    a = ap.parse_args()

    voices = {}
    load_csv(voices)
    csv_count = len(voices)
    load_drafts(voices)

    csv_n = sum(1 for v in voices.values() if v["source"] == "csv")
    draft_n = sum(1 for v in voices.values() if v["source"] == "draft")
    print(f"[gen] 基础音色 {csv_n} + 草稿新增 {draft_n} = 共 {len(voices)} 个")

    if a.stats:
        print("[gen] 草稿新增（VIP/超仿真）音色:")
        for name, v in sorted(voices.items()):
            if v["source"] == "draft":
                print(f"  {name:<16} -> {v['speaker']}")
        return

    payload = {
        "schema": "jianying-voices-v1",
        "sources": [str(CSV_PATH), str(DRAFT_BASE)],
        "voices": voices,
    }
    VOICES_JSON.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[gen] 已写入 {VOICES_JSON}")


if __name__ == "__main__":
    main()
