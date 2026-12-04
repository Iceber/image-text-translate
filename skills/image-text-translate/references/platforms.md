# 各平台的情况

## 平台支持

| 平台 | 状态 |
|---|---|
| macOS | Apple Silicon 上全流程实测过，两种内置识别方式都可用 |
| Linux | x86_64 在 Debian 13 容器里实测过安装、`paddle` 识别、RGB 和 CMYK 项目的生成、校验和导出；内置识别方式只有 `paddle` |
| Windows | 支持 x86_64；内置识别方式只有 `paddle` |

`prepare.py status` 的第一行是本机平台。不在表里的平台（Intel Mac、ARM 的 Linux 和 Windows）没有全部依赖的安装包，`prepare.py` 会把各部分显示为不可用。在未实测的平台上遇到问题时，把报错原样告诉用户，不要绕过。

## Linux 的系统库

`paddle` 需要系统的 libGL、glib 和 OpenMP 运行库，Debian、Ubuntu 上是 `libgl1`、`libglib2.0-0`、`libgomp1`，精简安装的系统常常没有。缺的时候 `prepare.py install paddle` 的自检会失败，报错里有 `libGL.so.1` 或 `libgomp.so.1: cannot open shared object file`，这时请用户安装这几个系统库。`core` 不需要它们。

## 下载慢时用镜像

镜像只在 `prepare.py install` 时用得到，由用户决定用哪一个，通过环境变量给出；装好以后的离线运行不需要再设。

| 下载的内容 | 环境变量 | 说明 |
|---|---|---|
| Python 包 | `UV_DEFAULT_INDEX` | 填 PyPI 镜像的 simple 地址。镜像可能还没同步到脚本固定的版本，报 `there is no version of …` 时换一个镜像 |
| 修补模型 | `ITT_MODEL_URL` | 填模型文件的完整镜像地址，例如在 GitHub 地址前加代理前缀；下载后仍校验 SHA-256 |
| `paddle` 的模型 | `HF_ENDPOINT` | 填 Hugging Face 镜像的地址；下载后仍校验摘要 |

Linux 上的 torch 来自 PyTorch 自己的 CPU 包源，不受 `UV_DEFAULT_INDEX` 影响。

## 字体

`fonts.py` 搜索的是各平台的系统字体目录和用户字体目录。常见的选择：

| 用途 | macOS | Windows | Linux |
|---|---|---|---|
| 中文黑体 | 苹方（PingFang）、冬青黑体（Hiragino Sans GB） | 微软雅黑（Microsoft YaHei）、黑体（SimHei） | 思源黑体（Noto Sans CJK、Source Han Sans）、文泉驿 |
| 中文宋体、楷体 | 宋体（Songti）、楷体（Kaiti） | 宋体（SimSun）、楷体（KaiTi） | 思源宋体（Noto Serif CJK） |
| 中文圆体 | 圆体（Yuanti） | 幼圆（YouYuan） | 需要另装 |
| 拉丁无衬线 | Helvetica Neue、SF | Segoe UI、Arial | DejaVu Sans、Liberation Sans、Noto Sans |

Linux 常常没有装中日韩字体，Debian、Ubuntu 上的包是 `fonts-noto-cjk`。

`items.py check` 会检查译文的每个字在所选字体里有没有字形，缺字会画成方框，所以它算 error。本机没有覆盖目标语言的字体时，请用户安装一个，不要换成缺字的字体凑合。
