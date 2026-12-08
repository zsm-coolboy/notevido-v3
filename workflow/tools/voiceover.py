#!/usr/bin/env python
"""S0 配音: 文案 -> 剪映 TTS 配音 mp3

复用 jianying-editor 技能的 SAMI 配音能力（逐句生成 + ffmpeg 变速 + 拼接）。
输出 mp3 供 S1 ingest.py 摄入（抽音轨 + 词级时间戳）。

音色来源：voices.json（由 gen_voices.py 扫描剪映本地数据生成，含全部 176 个音色）。
支持显示名、speaker_id、关键词模糊匹配。

用法:
  python workflow/tools/voiceover.py --text-file copy.txt --voice 真人播客女 --speed 1.2 --out films/<slug>/audio/voice.mp3
  python workflow/tools/voiceover.py --list                 # 列出全部音色
  python workflow/tools/voiceover.py --list 播客            # 按关键词筛选音色
  python workflow/tools/voiceover.py --list --vip           # 只看 VIP/超仿真音色

音色新增后，先跑 gen_voices.py 刷新 voices.json。
"""
import argparse
import asyncio
import csv
import difflib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
JY_SKILL_ROOT = Path(
    os.environ.get("JIANYING_SKILL_ROOT", Path.home() / ".workbuddy" / "skills" / "jianying-editor")
)
JY_SCRIPTS = str(JY_SKILL_ROOT / "scripts")
os.environ["JY_SKILL_ROOT"] = str(JY_SKILL_ROOT)
sys.path.insert(0, JY_SCRIPTS)

VOICES_JSON = HERE / "voices.json"
CSV_FALLBACK = Path(os.environ.get("JIANYING_TTS_CSV", JY_SKILL_ROOT / "data" / "tts_speakers.csv"))

DEFAULT_SPEED = 1.2
DEFAULT_VOICE = "真人播客女"


# ---------- 音色库 ----------

def _load_voices() -> dict:
    """name -> {speaker, source, categories}。优先 voices.json，回退 CSV。"""
    if VOICES_JSON.exists():
        d = json.loads(VOICES_JSON.read_text(encoding="utf-8"))
        return d.get("voices", {})
    voices = {}
    if CSV_FALLBACK.exists():
        with CSV_FALLBACK.open(encoding="utf-8-sig") as f:
            reader = csv.DictReader((l for l in f if not l.startswith("#")))
            for row in reader:
                sid = (row.get("speaker_id") or "").strip()
                name = (row.get("name_hint") or "").strip()
                if sid and name:
                    voices[name] = {
                        "speaker": sid,
                        "source": "csv",
                        "categories": (row.get("categories") or "").strip(),
                    }
    return voices


VOICES = _load_voices()


def _all_speakers() -> set:
    return {v["speaker"] for v in VOICES.values()}


def resolve_speaker(voice: str) -> str:
    """显示名精确 -> speaker_id 精确 -> 关键词模糊（唯一命中）-> 报错并列候选。"""
    if voice in VOICES:
        return VOICES[voice]["speaker"]
    if voice in _all_speakers():
        return voice  # 直接给 speaker_id

    # 模糊：显示名包含输入，或 speaker_id 包含输入（忽略大小写）
    v = voice.lower()
    hits = [
        name for name, info in VOICES.items()
        if v in name.lower() or v in info["speaker"].lower()
    ]
    if len(hits) == 1:
        return VOICES[hits[0]]["speaker"]
    if len(hits) > 1:
        #  Trying exact-ish via difflib to disambiguate
        close = difflib.get_close_matches(voice, hits, n=6, cutoff=0.3)
        cand = close or hits[:6]
        sys.exit(
            f"音色「{voice}」匹配到多个候选，请写全一点：\n  "
            + "\n  ".join(f"{n} -> {VOICES[n]['speaker']}" for n in cand)
        )
    close = difflib.get_close_matches(voice, list(VOICES), n=6, cutoff=0.3)
    hint = ""
    if close:
        hint = "\n  你是不是想找：\n  " + "\n  ".join(
            f"{n} -> {VOICES[n]['speaker']}" for n in close
        )
    sys.exit(
        f"未知音色「{voice}」。共 {len(VOICES)} 个可用音色，用 --list 查看，"
        f"或 --list 关键词 搜索。{hint}"
    )


def print_voices(keyword: str = None, vip_only: bool = False):
    items = []
    for name, info in VOICES.items():
        if vip_only and "VIP" not in info.get("categories", "") and info.get("source") != "draft":
            continue
        if keyword:
            k = keyword.lower()
            if k not in name.lower() and k not in info["speaker"].lower():
                continue
        items.append((name, info))

    title = "可用音色"
    if vip_only:
        title += "（VIP/超仿真）"
    if keyword:
        title += f"（含「{keyword}」）"
    print(f"{title}：共 {len(items)} 个")
    print(f"  {'显示名':<18} {'speaker_id':<48} 来源")
    print("  " + "-" * 80)
    for name, info in sorted(
        items,
        key=lambda x: (x[1].get("source") != "draft", x[0]),
    ):
        tag = "VIP" if info.get("source") == "draft" else info.get("categories", "")
        print(f"  {name:<18} {info['speaker']:<48} {tag}")


# ---------- 配音生成 ----------

def sh(*args):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"failed: {' '.join(args)}\n{r.stderr[-800:]}")
    return r.stdout


async def _generate(text: str, speaker: str, speed: float, workdir: Path, out_path: Path, jobs: int = 4):
    from universal_tts import generate_voice_with_meta, speed_up_audio, split_voiceover_sentences

    sentences = split_voiceover_sentences(text)
    if not sentences:
        sys.exit("文案为空")
    print(f"[S0] 音色={speaker} 倍速={speed} 句子数={len(sentences)} 并发={jobs}")

    sem = asyncio.Semaphore(max(1, jobs))
    results = [None] * len(sentences)

    async def one(i, s):
        raw = workdir / f"raw_{i:03d}.ogg"
        fast = workdir / f"fast_{i:03d}.ogg"
        async with sem:
            p, backend = await generate_voice_with_meta(
                s, str(raw), speaker, backend="sami", allow_fallback=False, sami_retries=2
            )
            if not p or backend != "sami":
                raise RuntimeError(f"第 {i} 句配音失败: {s}")
            await asyncio.to_thread(speed_up_audio, str(raw), str(fast), speed)
        d = float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration",
                     "-of", "default=nw=1:nk=1", str(fast)).strip())
        results[i - 1] = (fast, d, s)
        print(f"  [{i}/{len(sentences)}] {d:5.2f}s  {s[:40]}")

    await asyncio.gather(*[one(i, s) for i, s in enumerate(sentences, 1)])

    fast_files = [r[0] for r in results]
    concat = workdir / "concat.txt"
    concat.write_text("".join(f"file '{p}'\n" for p in fast_files), encoding="utf-8")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    # 拼接 + 统一转 48k 立体声 mp3（供 ingest.py 摄入）
    sh("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
       "-vn", "-ac", "2", "-ar", "48000", "-c:a", "libmp3lame", "-b:a", "128k", str(out_path))

    # 逐句时间轴：配音本身就是分段生成的，句子边界是精确的，不必再跑 ASR。
    lines, acc = [], 0.0
    for _, d, s in results:
        lines.append({"text": s, "dur": round(d, 3), "t0": round(acc, 3), "t1": round(acc + d, 3)})
        acc += d
    (out_path.parent / "lines.json").write_text(
        json.dumps(lines, ensure_ascii=False, indent=1), encoding="utf-8")
    # 48k wav：给成片合音用（同一时间轴，避免再解码一次 mp3）
    wav48 = out_path.parent / "voice_48k.wav"
    sh("ffmpeg", "-v", "error", "-y", "-i", str(out_path), "-ac", "2", "-ar", "48000", str(wav48))

    dur = float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration",
                   "-of", "default=nw=1:nk=1", str(out_path)).strip())
    print(f"[S0] 完成: {out_path}  ({dur:.2f}s)  逐句时间轴 -> {out_path.parent/'lines.json'}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text-file", help="文案文本文件（UTF-8）")
    ap.add_argument("--text", help="文案字符串（与 --text-file 二选一）")
    ap.add_argument("--voice", default=DEFAULT_VOICE,
                    help=f"音色显示名 / speaker_id / 关键词（默认 {DEFAULT_VOICE}）")
    ap.add_argument("--speed", type=float, default=DEFAULT_SPEED, help=f"倍速（默认 {DEFAULT_SPEED}）")
    ap.add_argument("--jobs", type=int, default=4, help="逐句并发数（默认 4）")
    ap.add_argument("--out", required=False, help="输出 mp3 路径")
    ap.add_argument("--list", nargs="?", const="", default=None,
                    help="列出可用音色；可跟关键词筛选")
    ap.add_argument("--vip", action="store_true", help="配合 --list 只看 VIP/超仿真音色")
    a = ap.parse_args()

    if a.list is not None:
        print_voices(a.list or None, a.vip)
        return
    if not a.text_file and not a.text:
        sys.exit("必须提供 --text-file 或 --text")
    if not a.out:
        sys.exit("必须提供 --out")

    text = Path(a.text_file).read_text(encoding="utf-8") if a.text_file else a.text
    speaker = resolve_speaker(a.voice)
    out = Path(a.out)

    with tempfile.TemporaryDirectory(prefix="voiceover_") as td:
        asyncio.run(_generate(text, speaker, a.speed, Path(td), out, a.jobs))


if __name__ == "__main__":
    main()
