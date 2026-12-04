# image-text-translate

English | [简体中文](README.zh-CN.md)

An [Agent Skill](https://agentskills.io/specification) that translates text in a single image, keeps its layout and pixel specifications, and delivers a lossless PNG or, for CMYK, TIFF. It supports macOS, Linux, and Windows; it has been tested on macOS (Apple Silicon) and Linux x86_64 (Debian 13). The skill's own instructions are written in Chinese.

## Examples

#### Map: English → Simplified Chinese

A 5775×7900 CMYK print poster with 149 labels translated. The output is still CMYK, with the master's ICC profile and resolution. A detail:

| Original | Translated |
|---|---|
| ![Detail of the original map](docs/examples/map-original.jpg) | ![The same detail, translated](docs/examples/map-translated.jpg) |

The item list, styles and glossary are in [trials/leonida](trials/leonida).

#### Comic page: English → Simplified Chinese

One hand-drawn title and six speech bubbles.

| Original | Translated |
|---|---|
| ![The original comic page](docs/examples/comic-original.png) | ![The translated comic page](docs/examples/comic-translated.png) |

The item list, styles and glossary are in [trials/comic](trials/comic).

## Install

The skill does not depend on a particular tool; each tool just looks for it in a different directory. `skills/` in this repository is where the skill is published, and the table lists where each tool reads skills from:

| Tool | Personal (all projects) | Project (that repository only) |
|---|---|---|
| Codex | `~/.agents/skills/` | `<project>/.agents/skills/` |
| Claude Code | `~/.claude/skills/` | `<project>/.claude/skills/` |
| VS Code Copilot | `~/.copilot/skills/` | `<project>/.github/skills/` |

Clone the repository, then symlink the skill directory into the directory of each tool you use. The link must be named `image-text-translate`:

```sh
SKILL="$PWD/skills/image-text-translate"            # run from the repository root
mkdir -p ~/.agents/skills ~/.claude/skills ~/.copilot/skills
ln -s "$SKILL" ~/.agents/skills/image-text-translate     # Codex
ln -s "$SKILL" ~/.claude/skills/image-text-translate     # Claude Code
ln -s "$SKILL" ~/.copilot/skills/image-text-translate    # VS Code Copilot
```

- Create only the links for the tools you use. To use the skill in one project only, create the link in that project's directory instead.
- The Codex and Claude Code documentation both state that symlinked skill directories are supported. The VS Code documentation does not mention them; if the skill is not listed there, copy the whole directory instead.

## Runtime and file locations

Packages, models and the project files of each image all live outside the skill directory, and nothing is downloaded before you agree: the skill first reports what is missing and how large it is.

| What | Where |
|---|---|
| Python packages | The scripts run with `uv run --offline`; [uv](https://docs.astral.sh/uv/) keeps their packages in its own cache |
| Inpainting model (196 MB) and PaddleOCR models, each only when needed | `~/.cache/image-text-translate/`; set the environment variable `ITT_HOME` to put them elsewhere |
| Item list, intermediate results and output of each image | `image-text-translate/<master name>/` in the user's workspace. `work/` can be deleted and rebuilt at any time, `out/` holds the output |

You choose how the text in the image is recognised: another OCR skill or tool available in the session, the built-in Apple Vision engine (macOS only), or the built-in PaddleOCR engine with several model sets. When there is more than one option the skill asks, and it can remember your choice.

Uninstall: remove the symlinks and `~/.cache/image-text-translate/`. `uv cache clean` removes the dependencies from uv's cache; it clears the whole uv cache.

## Usage

Both ways work in all three tools:

- **Just ask**: for example, "Translate the English text in `poster.jpg` into Simplified Chinese and keep the layout". The tool loads the skill automatically from its description.
- **Invoke it by name**:
  - Codex: type `$image-text-translate`, or pick it with `/skills`.
  - Claude Code: type `/image-text-translate`, optionally followed by the image path and the target language.
  - VS Code Copilot: type `/image-text-translate` in the chat box.

If a newly installed skill does not show up, start a new session or restart the tool. The skill first asks for the master image, the target language, how to recognise the text and a few other things, asks before it downloads anything, and stops for you to review the translation list before it changes any image.

For supported unsigned 16-bit masters, the skill warns that conversion to 8-bit loses precision and waits for your confirmation before continuing. Other high-bit-depth formats are not automatically converted.

## Validate against the specification

```sh
uvx --from "git+https://github.com/agentskills/agentskills#subdirectory=skills-ref" skills-ref validate skills/image-text-translate
```

## Smoke test

`prepare.py install` is the only command that downloads; `status` shows how much. The two fonts below are macOS paths: on other systems pass a font with Chinese glyphs and a Latin one, which `fonts.py` lists.

```sh
S=skills/image-text-translate/scripts
uv run --offline $S/prepare.py status
uv run --offline $S/prepare.py install core
uv run --offline trials/smoke/make.py "/System/Library/Fonts/Hiragino Sans GB.ttc" /System/Library/Fonts/HelveticaNeue.ttc
uv run --offline $S/render.py trials/smoke && uv run --offline $S/verify.py trials/smoke
```
