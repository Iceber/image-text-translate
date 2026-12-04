---
name: image-text-translate
description: '翻译图片里的文字并保持原版式：擦除原文，按原字体样式重排译文，输出保留母版规格的无损图片。Use when: 用户要把地图、海报、信息图、漫画单页、截图等单张图片里的文字换成另一种语言（图片翻译、图内文字翻译、汉化、嵌字、地名替换、translate text in an image, localize a poster / map / comic page / screenshot, replace labels），或要在已翻译的图片上修改个别译文。Not for: 多页漫画切分、整张图交给生成模型重画。'
compatibility: 'Requires uv. Supports macOS, Linux, and Windows; tested on macOS (Apple Silicon) and Linux x86_64 (Debian 13). Downloads only with the user''s consent: Python packages, a 196 MB inpainting model when needed, and the OCR engine the user chooses.'
---

# 图片内文字翻译

把一张图片里的文字擦掉，用目标语言按原样式重排，输出与母版同规格的成品，之后还能只改个别条目。

## 四条规则

1. **以母版为准。** 成品保留母版的尺寸、色彩模式、ICC 配置、位深、透明通道和 DPI；合成在母版自己的色彩空间里做，没改动的像素保持原值。高位深母版需经用户确认后转成 8 位，校验以转换后的像素为基准。主成品采用无损 PNG；无法用 PNG 保留色彩模式时采用无损 TIFF。其他格式只在用户要求时作为额外导出。母版文件本身永远不改。
2. **文字清单是唯一依据。** 图上改什么、改成什么，全部写在项目的 `items.json` 里；脚本里不写任何具体图片的内容。
3. **用户确认前不动图片。** 翻译和预排完成后必须停下来等用户审核清单，确认后才能生成图片。
4. **不替用户安装，也不替用户选识别方式。** 下载或安装任何东西之前，先说明是什么、多大，得到同意再做；识别图上文字的方式不止一种时由用户选。

## 准备

脚本在本 skill 的 [scripts](./scripts) 目录，下文用 `$S` 表示该目录的绝对路径。脚本都用 `uv run --offline $S/脚本名.py …` 运行，都支持 `--help`。`--offline` 让没装好的东西只会报错，不会被悄悄下载，所以每条命令都要带。不要往 skill 目录里写任何文件。

开始前运行 `uv run --offline $S/prepare.py status`，它报告本机平台、数据目录，以及下面几部分是否已安装、安装要下载多少：

- `core`：图像处理用的 Python 包，每一步都需要。
- 修补模型（`lama`，196 MB）：只在 `render.py` 提示缺少时才需要。
- 内置的识别引擎 `vision`、`paddle`：只在用户选了它时才需要，见第 2 步。

缺哪一部分，就先告诉用户要下载什么、多大，得到同意后运行 `uv run --offline $S/prepare.py install 部分`，只有这条命令会联网。

- 数据放在 `~/.cache/image-text-translate/`，要放到别处时设环境变量 `ITT_HOME`。
- GitHub 下载慢时，把修补模型的镜像地址放进环境变量 `ITT_MODEL_URL`。下载的模型都会校验 SHA-256。
- 没有 uv 时请用户安装。命令因为找不到 Python 而失败时，征得同意后运行 `uv python install 3.13`。

每张图一个项目目录，默认建在 `<用户工作区>/image-text-translate/<母版文件名，不含扩展名>/`，用户另有指定时按用户的。不要放在临时目录或 skill 目录里：

| 文件 | 内容 | 谁写 |
|---|---|---|
| `project.json` | 母版路径、语言、背景资料、不译规则、额外导出、识别方式、审核确认记录 | 立项时由你写 |
| `ocr.json` | 图上文字块的原文和位置 | 用户选定的识别方式，你补漏 |
| `items.json` | 文字清单：每个文字块怎么处理、译成什么、怎么排 | 你和用户 |
| `glossary.json` | 可选，专名的统一译法 `{原文: 译文}` | 你和用户 |
| `styles.json` | 每类文字的字体、取色、描边、排版方式 | 你 |
| `work/` | 中间结果、缓存、预览图 | 脚本 |
| `out/` | 成品和额外导出 | 脚本 |

各文件的字段见 [formats.md](./references/formats.md)，空白模板在 [assets](./assets)。所有坐标和长度都是母版像素。

## 流程

### 1. 立项

向用户确认下面六项，写进 `project.json`（模板 [project.json](./assets/project.json)）。需要问的尽量在一条消息里问完：

- **母版**：以哪个文件为准。有多个版本时选分辨率最高的。
- **目标语言**：含地区用语，例如简体中文用大陆译名。
- **背景资料**：作品或产品名称、图片出处、官网或百科链接、已有术语表、语气和受众、前后文。用户没给时，你先看图，把你对内容的判断写进 `context.notes`，并在审核时请用户确认。
- **不译规则**：按类别的要求，例如“徽标不动”“缩写不译”。
- **额外导出**：需要的其他格式、色彩配置、尺寸，以及有损格式的画质或文件大小要求；用户未指定质量时采用默认值，见 [formats.md](./references/formats.md)。
- **识别方式**：用什么识别图上的文字，按第 2 步的规则确定。

选定母版后、识别文字前，运行 `uv run --offline $S/master.py 母版` 检查位深。若报告高于 8 位，立即告诉用户转成 8 位会丢失精度、未修改区域也会变化，并停下来等待用户明确确认是否继续；未确认不得继续处理。检查结果的 `conversion_supported` 为 `true` 且用户确认后，将 `sha256` 写进 `project.json` 的 `bit_depth_conversion_confirmed`。母版内容改变后须重新检查并确认。不支持的高位深格式需告知用户暂不能自动转换。

### 2. 盘点文字

1. 确定识别方式。候选有三类：当前会话里可用的其他 OCR skill、agent 或工具，以及用户已有的识别结果；内置的 `vision`（仅 macOS）；内置的 `paddle`（`prepare.py status` 列出它的模型组和各自能读的语言）。选择规则：
   - 用户在请求里指定了方式，或者 `prepare.py status` 显示有记住的偏好、而且现在的候选都在当时的候选之内：直接用，并在回复里说明。
   - 可用的方式不止一种，或者唯一的方式还没有安装：列出每种方式的状态、安装大小和特点，等用户选。不要替用户选，也不要先把内置方式装上。
   - 只有一种方式而且已经装好：直接用，并在回复里说明。
   - 用户说以后都用某种方式时，运行 `uv run --offline $S/prepare.py prefer 方式 当时的全部候选…` 记住；用户要取消时运行 `prepare.py forget`。

   选定后写进 `project.json` 的 `ocr`。询问时该说什么、各方式的实测表现、怎样接入其他工具的结果，见 [ocr.md](./references/ocr.md)。
2. 运行选定的方式，得到 `项目/ocr.json`。`--lang` 填原文语言，可多个，逗号分隔；超过 3000 像素的图会自动分块识别：
   - `vision`：`uv run --offline $S/ocr_vision.py 母版 项目/ocr.json --lang en-US`
   - `paddle`：`uv run --offline $S/ocr_paddle.py 母版 项目/ocr.json --lang en-US --model small`
   - 其他方式：按它自己的用法运行，把结果整理成同样格式的 `ocr.json`。

   然后运行 `uv run --offline $S/items.py check-ocr 项目/ocr.json 母版`，必须通过。
3. 目视补漏：OCR 会漏掉小字、弯排字、手绘字。小图直接看母版；大图用 `uv run --offline $S/view.py tiles 母版 项目/work/sweep` 切块，逐块查看，一次只看一张。漏掉的文字块加进 `ocr.json`，`source` 填 `visual`；识别错的原文直接改正。
4. 运行 `uv run --offline $S/items.py init 项目` 生成 `items.json`。它把相邻的行合并成一个条目，合并错的手工改；把图标误认成的“文字”删掉。

### 3. 翻译

给每个条目填 `action`、`target`、`origin`，必要时填 `reason`、`ref`、`category`：

- `action` 三选一：`translate`（翻译）、`keep`（保留原文）、`pending`（待定，留给用户决定）。
- 专名先查 `glossary.json`，再按 `project.json` 的背景资料检索官方或通行译名；查到的写进术语表，`origin` 填 `web`，`ref` 写出处。同一地区的译名可能不止一套，按目标语言的地区选，并在审核时告诉用户有哪些选择。
- `origin` 如实填写：`user`（用户给的或确认过的）、`glossary`、`web`、`inferred`（你自己推出的）。
- 默认建议 `keep`：徽标、纯数字和单位、已经是目标语言的文字、用户的不译规则覆盖的文字。写明 `reason`。
- 默认 `pending`：拟声词、手绘艺术字标题、查不到可靠译名的专名、有歧义的短句。在 `target` 里给出建议译文，`reason` 写明为什么待定。
- 译文需要强制换行时，在 `target` 里写 `\n`。成段的中日文译文按语义手工断行，自动折行不认词，会把词拆开。

### 4. 定样式

1. 把外观相同的文字归为一类，每类在 `styles.json` 里写一个样式，条目的 `style` 填样式名。先读与图片类型对应的要点：[地图和海报](./references/maps-posters.md)、[漫画](./references/comics.md)、[截图](./references/screenshots.md)。信息图等其他类型没有单独的要点，按地图和海报的来。
2. 字体：用 `uv run --offline $S/fonts.py 名称片段` 找本机字体的路径和序号，选与原文气质最接近、且覆盖目标语言的字体。各平台常见的字体见 [platforms.md](./references/platforms.md)。
3. 字高：运行 `uv run --offline $S/measure.py 项目 --write`，把原文的字高写入每个条目的 `glyph_px`。细小的字自动测量会偏高，每类抽几个用 `uv run --offline $S/view.py ruler` 放大核对后手工改。同一类文字应当等大时，把该样式的条目统一成一个值。
4. 取色规则：默认按“比周围背景暗（或亮）”找文字像素，够用就不用配。压在复杂底图上的文字用 `uv run --offline $S/view.py colors` 看颜色分布，再写颜色范围规则。
5. 运行 `uv run --offline $S/items.py check 项目`，没有 error 才能继续。它也会检查每个样式的字体能否读取、译文的每个字在字体里有没有字形。

### 5. 预排，列出问题和可选方案

运行 `uv run --offline $S/render.py 项目 --fit`。它不生成图片、不改清单，只报告每条译文按原字号能不能放进原来的位置：能放下的最大字号、保持原字号还差多少宽度、文字所在的纯色形状（气泡、按钮）的范围和两侧还有多少空白可以加宽。以 `!!` 开头的行是有问题的条目。

对每个有问题的条目，在 `items.json` 里写三个字段，交给用户在审核时决定，不要自己替用户选：

- `issue`：问题是什么，带上数字（需要多宽、现有多宽）。译文偏长时在这里建议缩短译文。
- `options`：可选方案，每项有 `name` 和 `effect`（具体做什么、结果怎样、代价是什么）。方案不固定，按这一条的实际情况组合，常用的手段有：
  - 缩短译文：给出具体的短译文，并说明省掉了什么意思。
  - 用小字号：写明字号和占原字号的比例。只要能放下就要把这一项列出来。
  - 加宽形状：文字在纯色气泡或按钮里、旁边有空白时可以用 `layout.widen` 加宽；写明方向和像素数，不要超出图中同类形状的最大范围。
  - 换行、挪动位置、保留原文，以及以上几种的组合。
- `recommended`：你推荐的那一项的 `name`。

方案里的数字要量过再写：`uv run --offline $S/render.py 项目 --fit 编号 "候选译文" 加宽像素数` 报告这一条换成候选译文、加宽这么多之后的结果。字号需要缩小不到一成的条目可以不列为问题。

### 6. 人工审核（必经）

1. 运行 `uv run --offline $S/view.py preview 项目`，得到 `work/preview*.jpg`：母版上每个条目带框和编号，绿色是翻译，橙色是待定，灰色是保留。
2. 运行 `uv run --offline $S/items.py review 项目`，得到按把握程度排序的表（待定、保留、推测的译文、检索到的译文、术语表和用户给的译文），以及每个问题条目的问题、可选方案和推荐。
3. 把表、问题和方案、预览图的路径交给用户，说明哪些需要他决定，然后**停下来等回复**。
4. 用户可以直接改 `items.json`，也可以在对话里说，由你写回。用户选定方案后，按方案改 `target` 和 `layout`，把选择记在 `decision` 里，并删掉 `options` 和 `recommended`。
5. 用户明确确认、且所有问题都有了决定后，在 `project.json` 写入 `"review_confirmed": "日期和确认方式"`。此时仍是 `pending` 的条目按保留处理，最后报告里要列出。

### 7. 生成

运行 `uv run --offline $S/render.py 项目`。它先按 `items.py check` 的规则检查清单，有 error（包括还没有决定的问题条目）就列出来并停止。通过后依次做三件事：

- **擦除**：按样式找出每个条目的文字像素。文字周围大部分是纯色或平滑渐变时直接填色，否则用修补模型，结果按条目缓存。有 `layout.widen` 的条目在这一步加宽所在的纯色形状。
- **重排**：`label` 方式保持原位置、角度和字高；`container` 方式在条目的区域内自动换行，放不下时缩小字号，最多缩到六成。
- **输出**：`out/<母版名>_<目标语言>.png`，CMYK 母版则为 `.tif`；保留母版的像素规格，`work/result.*` 是相同的无损中间结果。

日志里以 `!!` 开头的行需要处理：没找到文字、译文放不进区域、旁边没有空白可以加宽、压到了别的条目的文字。

### 8. 校验

1. 运行 `uv run --offline $S/verify.py 项目`：对比成品与母版的像素规格，确认成品与无损结果完全一致、改动的像素都落在擦除或绘制范围内，并列出需要处理的条目。必须通过。
2. 直接查看成品；大图运行 `uv run --offline $S/view.py compare 项目`，得到 `work/compare_*.jpg`：每个条目的母版（上）和结果（下）。逐张查看，一次一张，检查擦除痕迹、字号、位置、换行、与邻近内容的间距。擦除痕迹要放大看 `work/erased.*`（只擦不画的中间结果）。
3. 有问题就改 `styles.json`，或改 `items.json` 的 `layout`（`size`、`dx`、`dy`、`angle`、`region`、`pad`）和 `target` 里的换行，然后重新生成。只改了译文和排版时用 `uv run --offline $S/render.py 项目 --changed`，只重绘变动的条目，其余像素不变。要改译文的措辞或处理方式时，先问用户。
4. 常见问题的处理办法见 [troubleshooting.md](./references/troubleshooting.md)。

### 9. 额外导出

`project.json` 的 `exports` 不为空时运行 `uv run --offline $S/export.py 项目`，从无损结果转换出用户要的其他格式。

### 10. 交付

告诉用户：成品和导出文件的路径；高位深母版是否转成了 8 位；有损导出的格式、质量值和文件大小；改了多少条、保留了多少条、哪些待定条目被保留；`verify.py` 的结果；仍然不理想的地方。译文中 `origin` 为 `inferred` 的要提醒用户核对。

## 改动已完成的项目

用户之后要改个别译文时：改 `items.json`，运行 `uv run --offline $S/render.py 项目 --changed`，再运行 `verify.py` 和 `export.py`。改了框的位置、样式、加宽量或条目的 `action` 时，脚本会自动改为完整生成。色彩处理的原理见 [color.md](./references/color.md)。
