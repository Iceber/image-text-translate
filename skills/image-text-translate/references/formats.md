# 项目文件格式

所有坐标和长度都是母版像素，原点在左上角。框写作 `[x0, y0, x1, y1]`。

## project.json

| 字段 | 说明 |
|---|---|
| `master` | 母版文件，相对项目目录的路径。支持 RGB、RGBA、CMYK、灰度；可读取的无符号 16 位需经用户确认后转为 8 位，其他高位深格式暂不自动转换 |
| `source_language`、`target_language` | 语言代码。`target_language` 会用在成品文件名里 |
| `context.subject` | 图片是什么：作品、产品、出处 |
| `context.references` | 翻译时可检索的资料：链接、术语表、用户给的说明 |
| `context.notes` | 语气、受众、译名约定；用户没给资料时写你看图的判断 |
| `keep_rules` | 用户给的不译规则，每条一句话 |
| `exports` | 额外导出，见下 |
| `ocr` | 用户选定的识别方式：`method`（`vision`、`paddle:模型组` 或其他工具的名字）和 `decided`（日期和确认方式） |
| `bit_depth_conversion_confirmed` | 用户同意将高位深母版转换为 8 位后，填写 `master.py` 检查得到的母版 SHA-256；母版变化时需重新确认 |
| `review_confirmed` | 用户确认清单后才写：日期和确认方式。没有这一项 `render.py` 不运行 |

`exports` 的每一项：`name`（不带目录的文件名，扩展名决定格式，可用 `.png`、`.jpg`、`.tif`、`.webp`、`.bmp`）必填；`profile`（`"sRGB"` 或 ICC 文件路径）、`size`（`[宽, 高]`）、`quality`（1–100）可选。质量不写时 JPEG 用 95，WebP 用 90；显式指定时使用指定值。JPEG 启用优化编码；不同编码器的相同质量值不一定对应相同画质或文件大小。只有 `name` 且扩展名与无损结果相同时直接复制。

## ocr.json

```json
{"image": "poster.jpg", "size": [5775, 7900], "blocks": [
{"text": "Hamlet", "quad": [[3044, 5369], [3434, 5369], [3434, 5456], [3044, 5456]], "confidence": 0.98, "direction": "horizontal", "source": "apple-vision"}
]}
```

| 字段 | 说明 |
|---|---|
| `size` | 识别时所用图片的宽高，必须等于母版的宽高 |
| `blocks[].text` | 一行（竖排时一列）文字 |
| `blocks[].quad` | 四个角点，从文字的左上角起顺时针 |
| `blocks[].confidence` | 0–1，引擎不提供时填 1 |
| `blocks[].direction` | `horizontal` 或 `vertical` |
| `blocks[].source` | 识别方式：`apple-vision`、`paddle:识别模型名`，或其他工具的名字；目视补上的填 `visual` |

任何工具的结果整理成这个格式并通过 `items.py check-ocr` 即可接入，做法见 [ocr.md](./ocr.md)。

## items.json

一个数组，每个文字块一个对象，建议每个对象占一行。绘制顺序就是数组顺序。

| 字段 | 说明 |
|---|---|
| `id` | 1–65535 的整数，不重复，与预览图上的编号对应 |
| `source` | 原文，写法与图上一致 |
| `category` | 自由填写的类别，例如对白、标题、设施 |
| `action` | `translate`、`keep`、`pending` |
| `target` | 译文；`\n` 表示强制换行；`pending` 时是建议译文 |
| `origin` | `user`、`glossary`、`web`、`inferred` |
| `ref` | 译名出处 |
| `reason` | 保留或待定的原因 |
| `style` | `styles.json` 里的样式名，`translate` 时必填 |
| `boxes` | 原文每一行一个框，要框住整行文字，尽量贴紧 |
| `glyph_px` | 原文字高：拉丁字母是大写字母高度，中日文是整行字的高度 |
| `layout` | 可选的逐条调整，见下 |
| `issue` | 预排发现的问题，写给用户看，带数字 |
| `options` | 可选方案的数组，每项 `{"name": "…", "effect": "…"}`；按该条的实际情况写，不是固定的几种 |
| `recommended` | 推荐方案的 `name` |
| `decision` | 用户选定的方案；写入后删掉 `options` 和 `recommended`。用户确认后，有 `options` 而没有 `decision` 的条目是 error，`render.py` 不会生成 |

`layout` 的键：

| 键 | 说明 |
|---|---|
| `size` | 直接指定译文字号，不再用 `k × glyph_px` |
| `dx`、`dy` | 译文整体平移 |
| `angle` | 指定倾斜角度（度），覆盖自动检测 |
| `pad` | 找文字像素时框向外扩多少，覆盖样式的 `pad`；邻近有别的文字时调小 |
| `rect` | `true` 时把整个框当作文字擦除，用于检测不出来的文字 |
| `region` | `container` 方式下译文可用的区域，默认是各行框的并集 |
| `widen` | `{"left": 像素, "right": 像素}`，把文字所在的纯色形状（气泡、按钮）向左或向右加宽，译文可用区域随之变宽。做法是重复形状中间的一列像素，圆角和尖角保持原样；要求加宽的一侧是均匀的背景，否则不加宽并报告 |

## glossary.json

`{"原文": "译文"}`。`items.py init` 会按它预填译文，`items.py check` 会提示与它不一致的条目。

## styles.json

`{"样式名": {…}}`。除 `font` 外都有默认值。

| 键 | 默认 | 说明 |
|---|---|---|
| `font`、`font_index` | 无、0 | 字体文件路径和集合内序号，用 `fonts.py` 查 |
| `k` | 1.0 | 译文字号 ÷ 原文字高 |
| `mode` | `label` | `label` 保持原位置居中重画；`container` 在区域内自动换行 |
| `align` | `center` | `container` 方式下 `center` 或 `left`（靠区域左上角） |
| `line_height` | 1.16 | 行距 ÷ 字号 |
| `track` | 0 | 字距 ÷ 字号；为 0 时整行绘制，保留字体自带的字偶间距 |
| `spread` | 无 | `[占原宽比例, 最小字距, 最大字距]`，把字距拉开到接近原文宽度，用于大标题 |
| `polarity` | `dark` | 文字比背景暗（`dark`）还是亮（`light`） |
| `detect` | `{}` | 找文字像素的规则，见下 |
| `drop_border` | `true` | 丢掉碰到框边缘的连通块（穿过框的线条）；文字本身常碰到框边时关掉 |
| `pad` | 4 | 找文字像素时框向外扩多少 |
| `grow` | 2 | 文字蒙版向外扩多少，要盖住抗锯齿边缘和描边 |
| `shadow_grow` | 0 | 蒙版再向右下扩多少，用于盖住原文的投影 |
| `erase` | `auto` | `auto` 背景平滑就填色、否则用模型；`fill` 强制填色；`inpaint` 强制用模型 |
| `fill` | 无 | 译文颜色；不填时取原文文字像素的中位色 |
| `dark` | 无 | 描边和投影的颜色 |
| `stroke`、`stroke_opacity`、`stroke_blur` | 0 | 描边宽度、不透明度、模糊半径 |
| `shadow` | 无 | `[dx, dy, 模糊半径, 不透明度]` |
| `shear` | 0 | 斜体的倾斜量 |
| `follow_angle` | `false` | 单行文字沿原文角度重画；接近竖直时改为逐字竖排 |

`detect` 两种写法：

- 相对背景：`{"window": 43, "delta": 14}`。像素比周围 `window` 范围的中位亮度暗（`polarity` 为 `light` 时是亮）至少 `delta` 就算文字。`window` 取奇数，要明显大于笔画宽度。什么都不写就是这组默认值。
- 颜色范围：`{"min": [r, g, b], "max": [r, g, b], "linear": [[a, b, c, d]]}`。三个键都可省略；`linear` 的每一项表示 `a·r + b·g + c·b ≥ d`。用于文字压在明暗都有的底图上的情况。

颜色的写法：母版是 CMYK 时 `fill` 和 `dark` 按 sRGB 写，脚本用母版的 ICC 配置换算；其他母版直接写母版自己的像素值。
