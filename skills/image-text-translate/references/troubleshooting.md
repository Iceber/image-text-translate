# 排错

| 现象 | 原因和处理 |
|---|---|
| `render.py` 报 `nothing detected` | 框里没找到文字像素。先用 `view.py ruler` 放大看框是否对准；再看 `polarity` 是否反了；压在复杂底图上时改用颜色范围规则；都不行就给该条目设 `layout.rect: true`，把整个框擦掉 |
| 擦除后留下一圈淡淡的轮廓 | 蒙版没盖住抗锯齿边缘或描边，调大 `grow`；右下方有暗影是原文的投影，设 `shadow_grow` |
| 邻近的线条、图案被一起擦掉了 | 取字范围太大：调小该条目的 `layout.pad`；或开启 `drop_border`；颜色范围规则太宽时收紧 |
| 文字的一部分没被擦掉 | 那部分碰到了框边被 `drop_border` 丢掉，或落在框外。把框放大一点，或关掉 `drop_border` |
| 修补出来的背景发糊、有涂抹感 | 大块文字压在细节多的底图上时修补模型也有限度。缩小蒙版（减小 `grow`），或告诉用户这一处的效果 |
| 填色处与周围有色差 | 背景其实不是平滑的，把样式的 `erase` 改成 `inpaint` |
| CMYK 成品里擦除处颜色发白 | 日志里 `left to plain conversion` 的像素很多，说明附近找不到同色的参考像素。见 [color.md](./color.md) |
| 译文比原文大或小一圈 | `glyph_px` 不准。用 `view.py ruler` 量原文，一格是 5 像素；再调样式的 `k` |
| `does not fit its region` | `container` 条目缩到六成还放不下。这类问题应该在预排时就发现并交给用户选方案；漏掉的补做预排，把问题和方案报给用户 |
| `no plain background to widen into` | 要加宽的一侧不是均匀背景，或空白不够。用 `render.py --fit` 看两侧各有多少空白，改方向、减小加宽量，或换别的方案 |
| 填色后能看出原文的淡色轮廓 | 文字边缘的灰边比蒙版宽，调大 `grow` |
| `drawn over the text of items` | 译文压到了别的条目：在 `target` 里加 `\n` 换行、缩短译文，或用 `layout.dx`、`layout.dy` 挪开 |
| 斜排的文字被画成水平 | 样式没开 `follow_angle`，或条目有多行（只对单行生效）；可以用 `layout.angle` 直接指定 |
| `--changed` 变成了完整生成 | 框、样式或条目的 `action` 变了，擦除要重做，属于正常现象 |
| `render.py` 报 `inpainting model missing` | 征得用户同意后运行 `prepare.py install lama`；下载慢时设 `ITT_MODEL_URL` 为镜像地址 |
| `uv run --offline` 报 `Network connectivity is disabled` | 这个脚本需要的包还没安装。用 `prepare.py status` 确认缺哪一部分，征得用户同意后 `prepare.py install` |
| `prepare.py install` 下载很慢，或报缺系统库 | 告诉用户，由用户决定是否用镜像、安装系统库，做法见 [platforms.md](./platforms.md) |
| `ocr_paddle.py` 报 `model set … is not installed` | 这个模型组没装，或文件校验不过。征得用户同意后运行 `prepare.py install paddle --model 模型组` |
| `items.py check` 报 `has no glyph for` | 样式的字体里没有译文用到的字，画出来会是方框。换一个覆盖这些字的字体，本机没有就请用户安装，见 [platforms.md](./platforms.md) |
| `render.py` 报用户还没确认清单 | 回到人工审核那一步，用户确认后在 `project.json` 写 `review_confirmed` |
| OCR 把一行长文字切成两段 | 大图分块识别时文字跨了块边界：加 `--tile 0` 整张识别，或手工合并 |
| 编辑工具看到的文件内容与磁盘不一致 | 文件刚被脚本重写过。先重新读取确认，再编辑 |
