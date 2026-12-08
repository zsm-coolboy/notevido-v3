#!/usr/bin/env python
"""素材摄入: 视频/音频 -> 文案与词级时间戳

输出到 <film>/:
  audio/voice.wav   16k 单声道(渲染与 ASR 共用)
  words.json        词级 [[t0,t1,text]]  -> 供卡拉OK逐字高亮
  transcript.txt    全文
  segments.json     句级分段(给分镜用)

用法: python workflow/tools/ingest.py <视频或音频> <film目录>
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path


def sh(*args):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"failed: {' '.join(args)}\n{r.stderr[-800:]}")
    return r.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("media")
    ap.add_argument("film")
    ap.add_argument("--model", default="small")
    a = ap.parse_args()

    film = Path(a.film)
    (film / "audio").mkdir(parents=True, exist_ok=True)
    wav = film / "audio" / "voice.wav"

    dur = float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration",
                   "-of", "default=nw=1:nk=1", a.media).strip())
    # 抽音轨: 16k 单声道(whisper 需要), 同时保留一份 48k 给成片
    sh("ffmpeg", "-v", "error", "-y", "-i", a.media, "-vn", "-ac", "1", "-ar", "16000", str(wav))
    sh("ffmpeg", "-v", "error", "-y", "-i", a.media, "-vn", "-ac", "2", "-ar", "48000",
       str(film / "audio" / "voice_48k.wav"))

    import os
    os.environ.setdefault("HF_HUB_OFFLINE", "1")       # 模型已缓存时不再联网
    from faster_whisper import WhisperModel
    try:
        model = WhisperModel(a.model, device="cpu", compute_type="int8", local_files_only=True)
    except Exception:
        os.environ.pop("HF_HUB_OFFLINE", None)
        model = WhisperModel(a.model, device="cpu", compute_type="int8")
    # 直接用 numpy 传音频, 避开 PyAV 版本差异
    import numpy as np
    import wave as wv
    with wv.open(str(wav), "rb") as f:
        pcm = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    segs, _ = model.transcribe(pcm, language="zh", word_timestamps=True,
                               vad_filter=True, beam_size=5)
    words, segments = [], []
    for s in segs:
        segments.append({"t0": round(s.start, 3), "t1": round(s.end, 3), "text": s.text.strip()})
        for w in (s.words or []):
            words.append({"t0": round(w.start, 3), "t1": round(w.end, 3), "text": w.word.strip()})
    words = [w for w in words if w["text"]]
    (film / "words.json").write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
    (film / "segments.json").write_text(json.dumps(segments, ensure_ascii=False, indent=1), encoding="utf-8")
    (film / "transcript.txt").write_text("\n".join(s["text"] for s in segments), encoding="utf-8")
    print(f"dur={dur:.2f}s  segments={len(segments)}  words={len(words)}")
    print("transcript:")
    for s in segments:
        print(f"  [{s['t0']:6.2f}-{s['t1']:6.2f}] {s['text']}")


if __name__ == "__main__":
    main()
