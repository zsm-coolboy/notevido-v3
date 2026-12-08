# 可用手绘图案（DOODLES）

全部由 `engine/sketch.js` 的 `inkPath()` 用笔触生长方式绘制，不是位图。所以任何尺寸都清晰，颜色随页面墨色。

## 清单

| shape | 形态 | 适合 |
|---|---|---|
| `star` | 五角星 | 开场装饰、重点标记 |
| `spark` | 三向十字闪光（三组） | 强调、数字旁 |
| `check` | 对勾 | 片尾清单（**唯一允许重复**） |
| `arrowDown` | 下箭头 | 指向下方素材 |
| `arrowRight` | 右箭头 | 对照、流程 |
| `wave` | 手绘波浪线 | 分隔、填充空白 |
| `bracket` | 左方括号 | 括注、引用 |
| `cloud` | 云朵 | 柔和标注、想法 |
| `heart` | 心形 | 情绪、结尾 |
| `bolt` | 闪电 | 冲击、转折 |
| `sun` | 太阳（圆 + 8 芒） | 时间、白天 |
| `plus` | 十字 | 补充、结尾 |
| `pin` | 图钉 | 钉住素材角 |
| `circle` | 手绘圈（走 `annotation`） | 圈重点部位 |
| `underline` | 手绘下划（走 `annotation`） | 划重点 |
| `arrow` | 手绘曲线箭头（走 `annotation`） | 指向局部 |

## 硬规则

1. **同一条片子里，同一个 shape 只能用一次**（`check` 除外，它是清单符号，不是装饰）。
2. `safecheck.py` 会查重，重复直接 FAIL。
3. 装饰只放边缘（x 接近 ±390 或 y 接近段落上下沿），不要压在正文上。
4. 一条片子 8–14 个装饰足够。超过 16 个会显得吵。
5. 颜色固定：`INK` 墨黑，`GRYD` 深灰，`YEL` 黄。**黄色只在"这是重点"时用**。

## 添加新图案

在 `engine/sketch.js` 的 `DOODLES` 里加一个方法，签名 `(ctx, p)`，`p` 是 0→1 的生长进度：

```js
moon(ctx, p) {
  const pts = [];
  for (let i = 0; i <= 26; i++) {
    const a = -1.2 + 3.6 * i / 26;
    pts.push([Math.cos(a) * 26, Math.sin(a) * 26]);
  }
  inkPath(ctx, pts, p, { w: 3, amp: 1.2 });
},
```

然后在 `storyboard.json` 里写 `"shape": "moon"`。
