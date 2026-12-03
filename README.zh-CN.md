# image-text-translate

[English](README.md) | 简体中文

一个 [Agent Skill](https://agentskills.io/specification)：翻译单张图片（地图、海报、漫画单页、截图）里的文字，保持原版式，输出与母版同规格的图片。仅支持 macOS。

## 示例

### 地图：英文 → 简体中文

5775×7900 的 CMYK 印刷海报，翻译了 149 处标注。成品仍是 CMYK，ICC 配置和分辨率与母版相同。下面是其中一块区域：

| 原图 | 译图 |
|---|---|
| ![地图原图的局部](docs/examples/map-original.jpg) | ![同一区域的译图](docs/examples/map-translated.jpg) |

清单、样式和术语表在 [trials/leonida](trials/leonida)。

### 漫画单页：英文 → 简体中文

1 个手绘标题和 6 个对白气泡。

| 原图 | 译图 |
|---|---|
| ![漫画原图](docs/examples/comic-original.png) | ![漫画译图](docs/examples/comic-translated.png) |

清单、样式和术语表在 [trials/comic](trials/comic)。

## 目录

- `skills/image-text-translate/`：skill 本体，按 Agent Skills 规范组织。
  - `SKILL.md`：流程和规则。
  - `scripts/`：脚本。
  - `references/`：按需读取的说明。
  - `assets/`：空白的项目模板。
  - `agents/openai.yaml`：Codex 界面用的显示名和默认提示词。
- `trials/`：试跑项目。`leonida`（CMYK 地图）、`comic`（漫画页）、`screenshot`（聊天截图）、`smoke`（合成测试图，由 `make.py` 生成）。母版图片和含私人内容的截图项目不进 git。
- `docs/examples/`：上面展示的示例图。

## 安装

skill 的内容不依赖具体工具，各工具只是去不同的目录找它。仓库里的 `skills/` 是发布用的位置，下表是各工具读取的位置：

| 工具 | 个人（所有项目可用） | 项目（只在该仓库可用） |
|---|---|---|
| Codex | `~/.agents/skills/` | `<项目>/.agents/skills/` |
| Claude Code | `~/.claude/skills/` | `<项目>/.claude/skills/` |
| VS Code Copilot | `~/.copilot/skills/` | `<项目>/.github/skills/` |

把仓库克隆到本地，然后把 skill 目录软链接到要用的工具的目录，链接名必须是 `image-text-translate`：

```sh
SKILL="$PWD/skills/image-text-translate"            # 在仓库根目录执行
mkdir -p ~/.agents/skills ~/.claude/skills ~/.copilot/skills
ln -s "$SKILL" ~/.agents/skills/image-text-translate     # Codex
ln -s "$SKILL" ~/.claude/skills/image-text-translate     # Claude Code
ln -s "$SKILL" ~/.copilot/skills/image-text-translate    # VS Code Copilot
```

- 只用其中一个工具时只建对应的链接。只想在某个项目里用时，把链接建在该项目的对应目录下。
- Codex 和 Claude Code 的文档都写明支持软链接的 skill 目录；VS Code 的文档没有提，如果它没有列出这个 skill，改为复制整个目录。

## 运行环境和文件位置

依赖、模型和每张图的项目文件都不放在 skill 目录里：

| 内容 | 位置 |
|---|---|
| Python 依赖 | 脚本用 `uv run` 运行，依赖由 [uv](https://docs.astral.sh/uv/) 装在它自己的缓存里，需要 Python 3.12 或更新 |
| 修补模型（196 MB，按需下载） | `~/.cache/image-text-translate/`，可用环境变量 `ITT_HOME` 改到别处 |
| 每张图的清单、中间结果、成品 | 用户工作区的 `image-text-translate/<母版名>/`，其中 `work/` 可以随时删掉重建，`out/` 是成品 |

卸载：删掉软链接和 `~/.cache/image-text-translate/`。uv 缓存里的依赖用 `uv cache clean` 清理，这条命令会清掉 uv 的全部缓存。

## 使用

两种方式在三个工具里都能用：

- **直接提需求**：例如“把 `poster.jpg` 里的英文译成简体中文，保持版式”。工具按 skill 的描述自动加载它。
- **点名调用**：
  - Codex：输入 `$image-text-translate`，或用 `/skills` 选择。
  - Claude Code：输入 `/image-text-translate`，后面可以跟图片路径和目标语言。
  - VS Code Copilot：在聊天框输入 `/image-text-translate`。

新装的 skill 没有出现时，重开会话或重启工具。skill 会先问母版、目标语言等几项，在改动图片前停下来等你审核译文清单。

## 校验规范

```sh
uvx --from "git+https://github.com/agentskills/agentskills#subdirectory=skills-ref" skills-ref validate skills/image-text-translate
```

## 试跑

```sh
S=skills/image-text-translate/scripts
$S/fetch_model.sh
uv run trials/smoke/make.py && uv run $S/render.py trials/smoke && uv run $S/verify.py trials/smoke
```
