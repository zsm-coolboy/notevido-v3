#!/usr/bin/env python
"""人物/物体 -> 贴纸风格抠图。

u2netp (onnxruntime) 出前景蒙版，再加工成「真实贴纸」：
  1. 蒙版羽化 + 边缘收缩，去掉背景毛边
  2. 外扩 N px 填白，得到手绘贴纸的白色描边
  3. 独立一层柔和投影（右下偏移，与整页光向一致）
  4. 触边渐隐：原图在某条边被截断时（半身像的肩线、裁切的对象），
     该边做 smoothstep 渐隐，避免贴纸露出一条矩形硬边

用法:
  python cutout.py in.jpg out.png --halo 18 --shadow 0.28 --pad 40
  python cutout.py in.jpg out.png --proj /path/to/project   # 指定工程找模型
"""
import argparse
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

MODEL_NAME = "u2netp.onnx"


def find_model(proj: str | None) -> Path:
    cands = []
    if proj:
        cands.append(Path(proj) / ".models" / MODEL_NAME)
    env = os.environ.get("VNV_PROJ")
    if env:
        cands.append(Path(env) / ".models" / MODEL_NAME)
    here = Path(__file__).resolve()
    cands.append(here.parents[1] / "assets" / "models" / MODEL_NAME)   # skill 内
    cands.append(here.parents[2] / ".models" / MODEL_NAME)             # 旧布局 (proj/workflow/tools)
    for c in cands:
        if c.exists():
            return c
    sys.exit(
        "missing model: %s\n  候选路径:\n%s\n  下载 u2netp.onnx (4.4MB) 放到 <proj>/.models/ 下"
        % (MODEL_NAME, "\n".join("    " + str(c) for c in cands))
    )


def load_session(model: Path):
    import onnxruntime as ort

    so = ort.SessionOptions()
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.intra_op_num_threads = 4
    return ort.InferenceSession(str(model), sess_options=so, providers=["CPUExecutionProvider"])


def predict(sess, img: Image.Image) -> np.ndarray:
    """返回原图尺寸下的 float 蒙版，取值 0..1"""
    W, H = img.size
    small = img.convert("RGB").resize((320, 320), Image.BILINEAR)
    x = np.asarray(small, dtype=np.float32) / 255.0
    x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    x = np.transpose(x, (2, 0, 1))[None]
    name = sess.get_inputs()[0].name
    out = sess.run(None, {name: x})[0][0, 0]
    out = (out - out.min()) / max(out.max() - out.min(), 1e-6)
    m = Image.fromarray((out * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)
    return np.asarray(m, dtype=np.float32) / 255.0


def smoothstep(t: np.ndarray) -> np.ndarray:
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def touch_coverage(arr: np.ndarray) -> float:
    """某一行的平均不透明度，用来判断主体是否在该边被截断"""
    return float(arr.mean())


def edge_fade_mask(ch: int, cw: int, pad: int, W: int, H: int, alpha: np.ndarray,
                   thresh: float = 0.06, ratio: float = 0.06) -> np.ndarray:
    """对主体触及的每条边生成渐隐系数（与画布同形，1=保留）。

    方向约定：贴纸最外缘 -> 0，向图内 ratio*边长 处 -> 1，中间用 smoothstep 过渡。
    """
    k = np.ones((ch, cw), np.float32)
    inner = alpha[pad:pad + H, pad:pad + W]

    def band(n: int) -> np.ndarray:
        """n 个由外到内的位置，返回由 0 升到 1 的系数"""
        return smoothstep(np.arange(n, dtype=np.float32) / max(n - 1, 1))

    # 下：最底行系数 0，向上渐增；范围延伸到画布边缘，连带描边一起淡出
    if touch_coverage(inner[-1]) > thresh:
        fh = max(30, min(int(H * ratio), 96))
        top_y = pad + H - fh
        k[top_y:, :] *= band(ch - top_y)[::-1, None]
    # 上
    if touch_coverage(inner[0]) > thresh:
        fh = max(30, min(int(H * ratio), 96))
        k[:pad + fh, :] *= band(pad + fh)[:, None]
    # 左
    if touch_coverage(inner[:, 0]) > thresh:
        fw = max(30, min(int(W * ratio), 80))
        k[:, :pad + fw] *= band(pad + fw)[None, :]
    # 右
    if touch_coverage(inner[:, -1]) > thresh:
        fw = max(30, min(int(W * ratio), 80))
        k[:, pad + W - fw:] *= band(cw - (pad + W - fw))[None, :][:, ::-1]
    return k


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--halo", type=int, default=16, help="白色描边宽度 px")
    ap.add_argument("--shadow", type=float, default=0.26, help="投影不透明度，0=不要投影")
    ap.add_argument("--pad", type=int, default=12, help="四周留白 px")
    ap.add_argument("--erode", type=int, default=2, help="蒙版收缩，去背景毛边")
    ap.add_argument("--proj", default=None, help="工程根目录（用于定位 .models/u2netp.onnx）")
    ap.add_argument("--no-fade", action="store_true", help="关闭触边渐隐，保留原图硬边")
    ap.add_argument("--fade-ratio", type=float, default=0.10, help="渐隐高度占图高的比例")
    a = ap.parse_args()

    img = Image.open(a.src).convert("RGB")
    sess = load_session(find_model(a.proj))
    m = predict(sess, img)

    # 1. 收缩 + 轻微羽化，边缘更干净
    if a.erode > 0:
        m = np.asarray(
            Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(a.erode * 2 + 1)),
            dtype=np.float32,
        ) / 255.0

    W, H = img.size
    pad = a.pad + a.halo
    cw, ch = W + pad * 2, H + pad * 2

    rgb = np.zeros((ch, cw, 3), np.uint8)
    rgb[pad:pad + H, pad:pad + W] = np.asarray(img)

    alpha = np.zeros((ch, cw), np.float32)
    alpha[pad:pad + H, pad:pad + W] = m

    # 2. 白描边：alpha 膨胀后作为底色，原图叠在上面
    halo = np.asarray(
        Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(a.halo * 2 + 1)),
        dtype=np.float32,
    ) / 255.0
    halo = halo * (halo > 0.02)

    # 2b. 触边渐隐：贴纸边缘融入纸面，不留矩形硬边
    if not a.no_fade:
        k = edge_fade_mask(ch, cw, pad, W, H, alpha, ratio=a.fade_ratio)
        alpha = alpha * k
        halo = halo * k

    sticker = np.zeros((ch, cw, 4), np.uint8)
    sticker[..., :3] = 255
    sticker[..., 3] = (np.clip(halo, 0, 1) * 255).astype(np.uint8)
    base = Image.fromarray(sticker, "RGBA")

    fg = np.dstack([rgb, (np.clip(alpha, 0, 1) * 255).astype(np.uint8)])
    fg = Image.fromarray(fg, "RGBA")
    out = Image.alpha_composite(base, fg)

    # 3. 投影（独立图层，纯 alpha；这里烘焙成深灰）
    if a.shadow > 0:
        sh = np.zeros((ch, cw, 4), np.uint8)
        sh[..., :3] = 60
        s_alpha = np.asarray(
            Image.fromarray((halo * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(a.halo * 0.55 + 6)),
            dtype=np.float32,
        ) / 255.0
        sh[..., 3] = (np.clip(s_alpha, 0, 1) * 255 * a.shadow).astype(np.uint8)
        sh_img = Image.fromarray(sh, "RGBA")
        off = int(a.halo * 0.8) + 6
        shifted = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        shifted.paste(sh_img, (off, off), sh_img)
        out = Image.alpha_composite(shifted, out)

    Path(a.dst).parent.mkdir(parents=True, exist_ok=True)
    out.save(a.dst)
    cov = float((alpha > 0.5).mean())
    print(f"ok {a.dst}  {out.size[0]}x{out.size[1]}  subject={cov:.1%}")


if __name__ == "__main__":
    main()
