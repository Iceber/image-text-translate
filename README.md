# image-text-translate

English | [简体中文](README.zh-CN.md)

An [Agent Skill](https://agentskills.io/specification) that translates the text inside a single image (a map, poster, comic page or screenshot), keeps the original layout, and writes an image with the same specification as the master. macOS only. The skill's own instructions are written in Chinese.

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

Dependencies, the model and the project files of each image all live outside the skill directory:

| What | Where |
|---|---|
| Python dependencies | The scripts run with `uv run`, and [uv](https://docs.astral.sh/uv/) installs their dependencies into its own cache. Python 3.12 or newer is required |
| Inpainting model (196 MB, downloaded on demand) | `~/.cache/image-text-translate/`; set the environment variable `ITT_HOME` to put it elsewhere |
| Item list, intermediate results and output of each image | `image-text-translate/<master name>/` in the user's workspace. `work/` can be deleted and rebuilt at any time, `out/` holds the output |

Uninstall: remove the symlinks and `~/.cache/image-text-translate/`. `uv cache clean` removes the dependencies from uv's cache; it clears the whole uv cache.

## Usage

Both ways work in all three tools:

- **Just ask**: for example, "Translate the English text in `poster.jpg` into Simplified Chinese and keep the layout". The tool loads the skill automatically from its description.
- **Invoke it by name**:
  - Codex: type `$image-text-translate`, or pick it with `/skills`.
  - Claude Code: type `/image-text-translate`, optionally followed by the image path and the target language.
  - VS Code Copilot: type `/image-text-translate` in the chat box.

If a newly installed skill does not show up, start a new session or restart the tool. The skill first asks for the master image, the target language and a few other things, and stops for you to review the translation list before it changes any image.

## Validate against the specification

```sh
uvx --from "git+https://github.com/agentskills/agentskills#subdirectory=skills-ref" skills-ref validate skills/image-text-translate
```

## Smoke test

```sh
S=skills/image-text-translate/scripts
$S/fetch_model.sh
uv run trials/smoke/make.py && uv run $S/render.py trials/smoke && uv run $S/verify.py trials/smoke
```
