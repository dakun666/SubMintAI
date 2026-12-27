# SubMintAI

[English](README.md) · 简体中文

SubMintAI 支持在 Windows、macOS 和 Linux 上生成字幕，可通过桌面应用、命令行或本地 MCP 客户端使用。选择仅原文、原文 + 中文或原文 + 英文，即可生成独立的 ASS、SRT 文件，也可以把字幕作为可开关的轨道封装到新 MKV 中。

[下载 v0.1.0](https://github.com/dakun666/SubMintAI/releases/tag/v0.1.0) · [快速开始](#快速开始) · [领域库](#领域库) · [命令行](#命令行) · [MCP](#mcp) · [反馈问题](https://github.com/dakun666/SubMintAI/issues) · [Apache-2.0](LICENSE)

**原文识别在本机运行，中英文翻译和自动校对共用所选的 AI CLI 和模型。** 仅生成原文时无需安装或登录 AI CLI。有现成原文字幕时可以跳过音频提取和语音识别。

| 功能 | 使用的工具 |
| --- | --- |
| 本地语音识别 | Whisper、FFmpeg |
| GPU 加速 | CUDA、cuDNN |
| 中文字幕翻译、英文字幕翻译 | [六种 AI CLI](#翻译和自动校对) 任选一种 |
| 自动校对 | 与翻译共用所选 [AI CLI 和模型](#翻译和自动校对) |
| MKV 内挂字幕 | FFmpeg |

## 快速开始

### 1. 安装并启动

在 [v0.1.0 发布页](https://github.com/dakun666/SubMintAI/releases/tag/v0.1.0) 下载对应平台的安装包。对照 `SHA256SUMS` 核验压缩包的 SHA-256，然后解压到当前用户可写的目录。运行命令前先进入解压后的 `SubMintAI-0.1.0` 文件夹。

| 平台 | 安装包 | 首次安装 | 启动桌面应用 |
| --- | --- | --- | --- |
| Windows x64 | `SubMintAI-0.1.0-windows-x64.zip` | 双击 `安装.cmd`，或在 PowerShell 运行 `.\install.cmd` | `Start-GUI.cmd` |
| macOS，Apple 芯片 | `SubMintAI-0.1.0-macos-arm64.zip` | `install.command` 或 `bash install.sh` | `Start-GUI.command` |
| macOS，Intel 芯片 | `SubMintAI-0.1.0-macos-x64.zip` | `install.command` 或 `bash install.sh` | `Start-GUI.command` |
| Linux x86-64 | `SubMintAI-0.1.0-linux-x86_64.tar.gz` | `bash install.sh` | `.submint/bin/submint gui` |

**安装需要联网。** 安装脚本会在项目内创建独立的 `.submint` 环境并下载依赖。优先使用与当前架构匹配的 Python 3.10–3.12。找不到合适的 Python 时，脚本会通过 `uv` 下载 Python 3.11。如果本机没有 `uv`，脚本会先下载并校验它。macOS 和 Linux 在此情况下需要 `curl`、`tar` 和 `sha256sum` 或 `shasum`。不同平台和架构请分别安装。

服务器或无桌面环境可跳过 Qt，只安装[命令行](#命令行)和 [MCP 服务](#mcp)。Windows 运行 `.\install.cmd --cli-only`，macOS 或 Linux 运行 `bash install.sh --cli-only`。以后需要桌面应用时，去掉该参数重新安装即可。通过 Git 获取源码后也可使用相同的终端命令安装，[激活环境](#命令行)后运行 `submint gui`。

右上角「界面语言」默认跟随系统。中文系统使用简体中文，其他系统使用英文。可随时切换为简体中文或 English，设置自动保存，不影响字幕语言。

点击右上角「环境检测」可查看启动时的检测结果、安装说明并重新检测。修改系统 PATH 后请重启程序。

- 提取音频和封装 MKV 需要 FFmpeg。未安装时，已有原文字幕仍可生成外挂文件。
- macOS 使用 CPU 识别语音。Windows 和 Linux 会检查 NVIDIA 显卡、计算类型和 cuBLAS 12、cuDNN 9 运行库。CUDA 不可用时自动使用 CPU。实际推理仍取决于模型和可用显存。
- AI CLI 仅检查命令是否存在，不检查登录、模型权限和额度。缺少所选 CLI 时无法在线翻译或校对，仍可输出原文、复用缓存或使用全部命中的整句表。

#### FFmpeg

如果「环境检测」显示 FFmpeg 可用，无需重复下载。在 Windows x64 上，可在「环境检测」中一键下载安装 FFmpeg。程序从 [FFmpeg 官网](https://ffmpeg.org/download.html)列出的 Windows 构建提供方 [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) 下载 Essentials ZIP，校验 SHA-256 后安装到项目的 `.submint/ffmpeg/` 目录，并自动重新检测环境。程序优先使用该目录，不修改系统 `PATH`。

下载约 119 MB，请预留 400 MB 空间。修复时会将项目内的旧版本备份到 `.submint/ffmpeg-backup-<时间戳>/`。

手动安装时，请确保能从 `PATH` 找到 `ffmpeg` 和 `ffprobe`。Windows 可将解压后的 `bin` 目录加入 `PATH`。已安装 Homebrew 的 macOS 可运行 `brew install ffmpeg`。Linux 使用发行版的软件包管理器，例如 Debian 或 Ubuntu 上的 `apt install ffmpeg`。重启程序后查看「环境检测」结果。

#### 可选的 NVIDIA GPU 运行库

在已安装兼容 NVIDIA 驱动的 Windows x64 电脑上，打开「环境检测」。若 CUDA 已可用，直接使用现有运行库即可。若提示运行库不可用，点击「下载 GPU 运行库」，阅读 NVIDIA 许可条款并确认。也可以继续使用 CPU。

程序从 PyPI 下载固定版本的 [CUDA Runtime 12.6.77](https://pypi.org/project/nvidia-cuda-runtime-cu12/12.6.77/)、[cuBLAS 12.6.4.1](https://pypi.org/project/nvidia-cublas-cu12/12.6.4.1/) 和 [cuDNN 9.10.2.21](https://pypi.org/project/nvidia-cudnn-cu12/9.10.2.21/)。下载约 1.13 GB，请预留 3 GB 空间。程序先核对 SHA-256 并试加载核心 DLL，通过后安装到 `.submint/cuda-runtime/`，再自动检测环境。不会修改驱动、系统 PATH 或已有安装。

如果其他位置已有兼容的 DLL，可将 `SUBTITLE_CUDA_DIR` 指向该目录并重启程序。自定义路径优先，下载器不会覆盖已有目录或替换自定义路径。

Linux 用户可按照 [faster-whisper GPU 安装说明](https://github.com/SYSTRAN/faster-whisper#gpu)配置运行库。通过 pip 安装时，启动程序前要将 cuBLAS 和 cuDNN 的库目录加入 `LD_LIBRARY_PATH`。

### 2. 选择字幕来源

| 你手上的素材 | 操作 |
| --- | --- |
| 只有视频 | 点击「下载模型」自行选择型号，或用「导入模型」选择已有的本地模型目录。默认自动检测源语言，也可手动选择英语、日语、韩语、法语、德语、西班牙语或中文。 |
| 视频和原文字幕 | 选中视频，点击「指定原文字幕」，选择 UTF-8 编码的 SRT 或 ASS。程序直接读取字幕文本和时间轴，导出时重新应用样式。 |
| 需要翻译 | 选择双语字幕，并配置[一种 AI CLI](#翻译和自动校对)。 |

**安装包不附带模型，也没有预选型号。** 在桌面应用中点击「下载模型」，从 tiny、base、small、medium、large-v2、large-v3 和 large-v3-turbo 中选择。程序从 Hugging Face 下载对应的多语言模型，按字节统计进度，以 MB 显示所有模型文件的已下载量和总大小。模型保存到本机 `models/downloads/<型号>/`，校验成功后自动选中。

**手动导入**需要使用 CTranslate2 格式的 Whisper 模型，例如 [faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small)。下载完整的多语言模型目录，保留 `model.bin`、`config.json`、`tokenizer.json` 以及随附词表和配置。不能直接导入 GGUF 或原版 Whisper 的 `.pt` 文件。

如果有多个音轨，识别使用第一条音轨。自动检测会沿用首个音频片段的语言。如果片头有较长音乐或包含多种语言，建议指定主要语言。

**批量匹配原文**时，以 `lesson.mp4` 为例，自动模式会查找 `lesson.en.srt`、`lesson.eng.srt` 或 `lesson.orig.srt` 等同名文件，也支持 ASS。指定日语时匹配 `.ja`，英语兼容 `.en` 和 `.eng`，中文使用 `.orig`，避免误读已生成的 `.zh` 译文。手动指定的文件优先。

#### 翻译和自动校对

**只有选择「原文 + 中文」或「原文 + 英文」时，才会显示「AI CLI」和「AI 模型」。** 安装下表中的一种工具，登录或配置模型服务，确保 SubMintAI 能从 `PATH` 找到对应命令。翻译和自动校对可能消耗账号额度。

| AI CLI | 命令 | `--ai-cli` 参数值 |
| --- | --- | --- |
| [Codex CLI](https://developers.openai.com/codex/cli/)（默认） | `codex`，需支持 `codex exec` | `codex` |
| [Claude Code](https://code.claude.com/docs/en/setup) | `claude` | `claude` |
| [Gemini CLI](https://geminicli.com/docs/get-started/installation/) | `gemini` | `gemini` |
| [Cursor CLI](https://prod.cursor.com/blog/cli) | `agent` 或 `cursor-agent` | `cursor` |
| [OpenCode](https://opencode.ai/docs/cli/) | `opencode` | `opencode` |
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) | `dsh` | `deepseek` |

在「AI CLI」中选择已安装的工具，程序会自动加载「AI 模型」列表。点击「刷新模型」可重新获取。你可以从列表中选择、手动输入模型 ID，或清空输入框恢复 CLI 默认模型。刷新时会保留手动输入的内容。

| 工具 | 模型列表来源 |
| --- | --- |
| Codex CLI | 优先读取 CLI 返回的模型目录，获取失败时读取 CLI 的本地模型缓存。 |
| Claude Code | 优先读取 CLI 初始化时返回的模型列表，获取失败时读取本地设置和模型环境变量。 |
| Gemini CLI | 读取本地设置、`GEMINI_MODEL` 环境变量和已安装 npm 包中声明的模型与别名。 |
| Cursor CLI | 读取 Cursor Agent 返回的模型列表。请确认命令指向 Cursor Agent。 |
| OpenCode | 读取 CLI 返回的模型列表，使用 [`provider/model` 格式](https://opencode.ai/docs/models)。 |

将鼠标悬停在「AI 模型」上可查看列表来源。刷新失败时，程序保留上次获取的列表。没有可用列表时显示示例。具体可用性取决于 CLI 版本和账号权限。

**DeepSeek Harness** 使用 [headless 配置](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/bundle/headless/README.md)中的模型。请提前在 DSH 中配置模型和访问权限。标准 headless 配置从环境变量读取 `DEEPSEEK_API_KEY`，只登录网页无法使用。该模式没有单次指定模型的参数，请省略 `--ai-model`。

程序按 CLI 分别记住模型选择。翻译和自动校对共用所选的 CLI 和模型，语音识别单独使用本地 Whisper 模型。

### 3. 批量生成

1. 拖入视频或文件夹。文件夹会递归扫描子目录。可用「上移」「下移」调整处理顺序。
2. 选择字幕内容、格式和输出方式。默认生成仅原文外挂 ASS。保存目录留空时，字幕跟随各自的视频。
3. 点击「开始生成」。展开任务可以查看每一步的进度、耗时和缓存复用情况。完成后点击「打开输出目录」。

| 字幕内容 | 命令行参数 | 行为 |
| --- | --- | --- |
| 仅原文 | `--language en` | 保留源语言，不调用翻译。 |
| 原文 + 中文 | `--language bilingual` | 原文在上，简体中文在下。源语言为中文时此项置灰。 |
| 原文 + 英文 | `--language bilingual-en` | 原文在上，英文在下。源语言为英语时此项置灰。 |

切换源语言后，如果当前双语选项不可用，会切回「仅原文」。自动识别时两个双语选项都可选，按视频分别判断。同语时只导出原文。没有语言标记的现成字幕建议手动指定源语言。

| 输出 | 适合的用途 |
| --- | --- |
| 外挂 ASS | 调整字体、字号、位置或双语样式。双语时第二行译文字号应小于原文字号。 |
| 外挂 SRT | 只保留字幕文本和时间轴，方便跨播放器或后续编辑。 |
| 内挂 MKV | 复制原画和全部音轨，加入一条默认显示的新字幕轨。原字幕轨、封面和数据轨不带入新文件。如果无法直接封装，任务会报错，不会自动转码。 |

原视频保持不变。已有同名文件内容不同时，新成品会追加编号。内挂需要足够空间写入一个完整的新视频。

## 领域库

无需领域库时选择「通用」。如需使用领域库，可从独立仓库 [SubMintAI-Glossaries](https://github.com/dakun666/SubMintAI-Glossaries) 另行下载 JSON 文件，或将下方示例以 UTF-8 编码保存为 `station.json`。点击「导入领域库」并选择该文件。

```json
{
  "name": "车站广播",
  "domain": "rail",
  "context": "这些车站广播介绍列车到站和站台变更情况。",
  "review_prefixes": ["Platform"],
  "hotwords": ["Shinjuku", "Yamanote Line"],
  "terms": {
    "Yamanote Line": "山手线"
  },
  "phrases": {
    "Please mind the gap.": "请注意站台间隙。"
  }
}
```

`name` 必填。`domain` 是可选的单行分类标签，最多 40 个字符。下表各项至少填写一项。识别热词适用于所有输出模式。背景信息和复核前缀适用于中英文翻译与校对，术语和整句映射仅用于中文翻译。

| 字段 | 用途 | 使用建议 |
| --- | --- | --- |
| `hotwords` | 提示识别模型留意特定发音 | 总长不超过 240 个字符。只加入少量容易听错的词，过多可能干扰识别。 |
| `context` | 为翻译和校对提供背景信息 | 单行，最多 1000 个可打印字符。程序将其标记为不可信的背景数据，并要求模型忽略其中的指令。 |
| `review_prefixes` | 对特定开头的原文字幕额外复核 | 最多 32 个前缀，每个最多 60 个字符。按字面匹配，忽略大小写，前缀结尾须为单词边界。例如 `Platform` 匹配 `platform 3`，不匹配 `Platforms`。 |
| `terms` | 为翻译提供术语对照 | 适合人名、地名和技术词汇。仅匹配到的术语会随上下文提交，译法仍由语境决定。 |
| `phrases` | 复用已经确认的整句译文 | 规范化原文空白后，按整句、大小写和标点精确匹配。命中后直接采用，跳过该句的翻译和复核。只收录跨语境含义稳定的句子。 |

导入模型和领域库只记录路径，不复制文件。更改模型或识别热词会触发重新识别。只改译名或整句表时，可以复用已有识别结果。

## 进度、恢复与隐私

- 视频按队列顺序处理。同一视频内，音频提取、识别和翻译可以并行，因此各步骤耗时相加可能大于实际总耗时。识别结束前的翻译进度为估算值。
- 点击「暂停队列」可中断当前任务。重新打开程序会恢复未完成的队列，点击「继续生成」后复用有效的识别片段和译文。未完成的音频提取或 MKV 封装需要重做。
- 自动校对会复核疑似漏译、数字遗漏和重复等问题。噪声、消音、多人抢话和口音仍可能导致错误。
- 语音识别在本机执行。需要翻译时，字幕文本、相邻上下文、领域库中的背景信息、匹配的术语及待校对译文可能发送到所选 AI CLI 配置的服务。如果同批仍有其他句子需要翻译，命中整句表的原文也可能作为上下文发送。处理敏感内容前请确认有权提交这些文本。
- 翻译和校对缓存按 AI CLI 和模型设置分开保存。切换 CLI 或模型 ID 后，仍可复用有效的语音识别结果。在外部更改 CLI 默认模型不会使缓存失效。支持指定模型的 CLI 可手动填写模型 ID 以区分缓存。
- `control/subtitle-queue.json` 保存队列、设置和本地路径，`projects/fast-subtitles/` 保存任务缓存和中间结果。个人领域库可放在已忽略的 `libraries/local/` 目录。反馈问题时请先清除私人路径、字幕内容和凭据。

## 命令行

每次新开终端后，先进入安装目录并激活环境。也可以直接把示例中的 `submint` 换成下表的启动命令。

| 终端 | 激活环境 | 不激活时的启动命令 |
| --- | --- | --- |
| Windows PowerShell | `.\.submint\Scripts\Activate.ps1` | `.\.submint\Scripts\submint.cmd` |
| macOS/Linux Bash 或 Zsh | `source .submint/bin/activate` | `.submint/bin/submint` |

命令行以 UTF-8 JSON Lines 逐行输出任务进度和结果。先运行 `submint doctor` 检查依赖。完整安装后可用 `submint gui --ui-language zh` 启动中文界面，也可选 `en` 或 `auto`。

### 处理视频或文件夹

下面的例子只需要视频和已有的原文字幕，跳过识别和翻译。请将示例路径替换为自己的文件。

```sh
submint run talk.mp4 --source-subtitles talk.en.srt --output out --format srt
submint run --help
```

如果需要识别语音，请先安装 FFmpeg 并选择识别模型。以下命令下载多语言 small 模型、列出已登记的模型，再递归处理整个文件夹。省略 `--output` 时，结果保存在各视频旁。

```sh
submint models download small
submint models list
submint run videos --model small --source-language ja --format srt --output out
```

可用 `submint models import PATH` 或 `submint glossaries import PATH` 登记本地模型目录或领域库 JSON 文件。返回的名称可用于 `--model` 或 `--glossary`。运行 `submint glossaries list` 可查看领域库名称。如需直接指定路径，改用 `--model-dir` 或 `--library`，同一项只选名称或路径之一。

生成双语字幕前先配置[一种 AI CLI](#翻译和自动校对)。这些任务可能将字幕文本发送给相应服务。下面第二个生成命令使用[示例领域库](#领域库)，输出带双语字幕的新 MKV。

```sh
submint ai-models claude
submint run talk.mp4 --source-subtitles talk.ja.srt --source-language ja --language bilingual-en --ai-cli claude --format srt
submint run station.mp4 --model small --source-language en --language bilingual --library station.json --delivery mkv
```

`--source-language` 指定源语言。出于兼容性，`--language en` 始终表示**仅原文**。翻译工具默认为 Codex，`--ai-model` 可指定模型 ID，省略时使用所选 CLI 的默认模型。例如 `--ai-cli gemini --ai-model flash` 选择 Gemini 的 Flash 别名。有桌面环境时，可用 `submint open-output out` 打开已有输出目录。

**Windows x64** 可运行 `submint install ffmpeg` 安装或修复项目内的 FFmpeg。需要 GPU 加速时，先阅读 [NVIDIA 软件包及许可条款](#可选的-nvidia-gpu-运行库)，同意后再运行 `submint install cuda --accept-nvidia-license`。

### 管理持久化队列

```sh
submint queue --name lessons add videos --model small --format srt
submint queue --name lessons list
submint queue --name lessons run
```

队列运行时，在另一个终端执行 `submint queue --name lessons pause` 请求暂停。等待运行命令退出后，用 `submint queue --name lessons resume` 继续，已完成项会跳过。省略 `--name` 时使用 `default` 队列。

队列序号从 1 开始。在 `submint queue --name lessons` 后加 `move 2 1` 可将第 2 项移到第 1 位，`source 1 lesson.srt` 为第 1 项指定原文字幕，`source 1` 恢复自动匹配。`remove 1` 和 `clear` 只移除队列记录。命令行队列和已登记路径保存在 `control/cli/`，与桌面队列分开。

### 可选环境变量

| 变量 | 用途 |
| --- | --- |
| `SUBTITLE_MODEL` | 可显式指定本地 Whisper 模型目录。未设置且没有原文字幕时，需先选择模型或传入 `--model-dir`。 |
| `SUBTITLE_CUDA_DIR` | 包含兼容 CUDA 运行库的目录。识别优先使用可用的 CUDA 设备，无可用设备时使用 CPU。 |
| `PYVIDEOTRANS_HOME` | 可选的 pyVideoTrans 根目录，可从其 `ffmpeg/` 子目录读取工具。直接使用系统 `PATH` 时无需设置。 |

## MCP

在 MCP 客户端中配置本地 stdio 服务。每个连接同一时间只能处理一个视频。将 `--root` 指向已有的媒体文件夹，只让客户端访问需要处理的素材。以下示例适用于使用 `mcpServers` 配置的客户端，请将路径替换为本机绝对路径。

```json
{
  "mcpServers": {
    "submint": {
      "command": "/absolute/SubMintAI-0.1.0/.submint/bin/python",
      "args": [
        "/absolute/SubMintAI-0.1.0/app/submint.py",
        "mcp", "--root", "/absolute/media"
      ]
    }
  }
}
```

Windows 上将 `command` 改为 `C:/SubMintAI-0.1.0/.submint/Scripts/python.exe`，首个参数改为 `C:/SubMintAI-0.1.0/app/submint.py`，媒体目录可用 `D:/Media`。无需在终端激活环境。

示例只允许输出原文。没有原文字幕时，给 `args` 添加 `--model-dir` 和本地 Whisper 模型目录的绝对路径。也可添加 `--library` 和领域库文件的绝对路径。每个选项及其值各占一个数组元素。

**默认关闭翻译。** 如允许服务发送字幕文本进行翻译和校对，可添加 `--allow-translation`。还可通过 `--ai-cli codex` 和 `--ai-model MODEL` 指定工具和可用模型 ID。这些配置对整个连接生效。

| 工具 | 用法 |
| --- | --- |
| `generate` | 启动任务。只有 `video` 必填，可选 `source_subtitles`、`output`（目录）、`format`（`ass` 或 `srt`）、`delivery`（`standalone` 或 `mkv`）、`source_language`、`language`。路径相对于媒体根目录。 |
| `status` | 查询进度和最终输出路径。 |
| `pause` | 请求暂停，等待 `status` 返回 `paused`。 |
| `resume` | 在当前连接中继续暂停的任务或重试失败的任务。 |

例如，调用 `generate` 时传入 `{"video":"talk.mp4","source_subtitles":"talk.en.srt","format":"srt","output":"out"}`。`language` 默认为 `en`（仅原文），允许翻译后可选 `bilingual` 添加中文或 `bilingual-en` 添加英文。任务运行期间请保持连接。

## 开发与反馈

以下命令需要在 Git 源码仓库中运行。请先完成完整安装、激活环境并确认 FFmpeg 可用。自动测试使用本地测试数据，无需下载模型或调用真实翻译服务。打包脚本读取 `HEAD` 已提交的文件，在 `dist/` 下生成四个平台的安装包。

```sh
python -m unittest discover -s tests
python scripts/package_release.py --ref HEAD --version 0.1.0
```

可选的 Windows 启动器会从仓库根目录的 `.submint` 启动 GUI。在有 .NET Framework C# 编译器的 Windows 系统上，可以在仓库根目录编译。

```powershell
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /win32icon:app\SubMintAI.ico /out:SubMintAI.exe app\SubMintAI.cs
```

开发前请阅读源码仓库中的 [AGENTS.md](AGENTS.md)。提交 [Issue](https://github.com/dakun666/SubMintAI/issues) 时，请说明操作系统、处理器架构、Python 版本、所选模型、复现步骤和失败阶段。

## 许可证

SubMintAI 源码采用 [Apache License 2.0](LICENSE)。外部模型、第三方工具和依赖各自适用其原有许可证。分发时请核对所用版本和构建选项。
