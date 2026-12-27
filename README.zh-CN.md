# SubMintAI

[English](README.md) · 简体中文

SubMintAI 是一款轻量的开源字幕工具，帮助视频创作者和字幕译者为本地视频生成原文、纯译文或双语字幕。

拖入一个视频或整个文件夹，选好输出方式，点击「开始生成」。程序先匹配同名外挂字幕，再查找视频内的文本字幕轨，沿用原时间轴。没有可用原文时才用 Whisper 在本机识别语音。

[下载 v0.2.0](https://github.com/dakun666/SubMintAI/releases/tag/v0.2.0) · [快速开始](#快速开始) · [领域库](#领域库) · [命令行](#命令行) · [Agent Skill](#agent-skill) · [反馈问题](https://github.com/dakun666/SubMintAI/issues) · [Apache-2.0](LICENSE)

字幕可导出为 SRT 或 ASS 文件，也可作为可切换的字幕轨封装到新 MKV 中。翻译和校对时，可自选 AI CLI 和模型。使用[领域库](#领域库)可以统一不同视频中的人名和术语译法，也可在默认的中文、英文之外[添加其他语言](#添加翻译语言)。

支持 Windows、macOS 和 Linux。可使用桌面应用、[命令行](#命令行)或 [Agent Skill](#agent-skill)。

| 功能 | 使用的工具 |
| --- | --- |
| 内挂文本字幕探测和提取 | ffprobe、FFmpeg |
| 本地语音识别 | Whisper、FFmpeg |
| GPU 加速 | NVIDIA CUDA 与 cuDNN、AMD Vulkan、Apple Metal |
| 多语种字幕翻译 | [六种 AI CLI](#翻译和自动校对) 任选一种 |
| 自动校对 | 与翻译共用所选 [AI CLI 和模型](#翻译和自动校对) |
| MKV 内挂字幕 | FFmpeg |

## 快速开始

### 1. 安装并启动

桌面应用可在 [v0.2.0 发布页](https://github.com/dakun666/SubMintAI/releases/tag/v0.2.0) 下载对应平台的安装包，打开前对照 `SHA256SUMS` 核验文件的 SHA-256。

| 平台 | 安装包 | 首次安装 | 启动桌面应用 |
| --- | --- | --- | --- |
| Windows x64 | `SubMintAI-0.2.0-windows-x64.exe` | 运行 Inno Setup 安装程序，选择当前用户可写的目录。 | 从开始菜单打开 SubMintAI。 |
| macOS，Apple 芯片 | `SubMintAI-0.2.0-macos-arm64.dmg` | 打开 DMG，把 SubMintAI 拖入「应用程序」。 | 打开应用，首次运行时确认下载依赖。 |
| macOS，Intel 芯片 | `SubMintAI-0.2.0-macos-x64.dmg` | 打开 DMG，把 SubMintAI 拖入「应用程序」。 | 打开应用，首次运行时确认下载依赖。 |
| Linux x86-64 | `SubMintAI-0.2.0-linux-x86_64.tar.gz` | 解压到可写目录，进入 `SubMintAI-0.2.0` 后运行 `bash install.sh`。 | 运行 `.submint/bin/submint gui`。 |

**安装需要联网。** Windows 安装程序将依赖下载到所选目录，默认为 `%LOCALAPPDATA%\Programs\SubMintAI`。macOS 首次打开时将依赖下载到 `~/Library/Application Support/SubMintAI/0.2.0`。在终端中使用这个目录，安装失败时可查看其中的 `install.log`。

程序会创建独立的 `.submint` 环境，优先使用与当前架构匹配的 Python 3.10–3.12。找不到合适的 Python 时，脚本会通过 `uv` 下载 Python 3.11。如果本机没有 `uv`，脚本会先下载并校验它。macOS 和 Linux 在此情况下需要 `curl`、`tar` 和 `sha256sum` 或 `shasum`。不同平台和架构请分别安装。

**源码安装与无桌面环境。** 在源码目录中，Windows 用 PowerShell 运行 `.\install.cmd`，macOS 或 Linux 运行 `bash install.sh`。只需[命令行](#命令行)时，给源码安装命令加上 `--cli-only`，或在解压后的 Linux 发布包中运行 `bash install.sh --cli-only`，即可跳过 Qt。以后需要桌面应用时，去掉该参数重新安装，[激活环境](#命令行)后运行 `submint gui`。

**首次打开时**，在「快速配置」里看两项即可。

1. **媒体工具**用于提取音轨、内挂字幕和写入 MKV。已就绪会显示实际目录。缺少时，Windows x64 可点击「下载安装」，macOS 或 Linux 按本机提示安装后点击「重新检测」。
2. **本机识别模型**用于将语音转成字幕。点「下载 small」或选择本地模型目录。已有下载可直接选用。校验后点击「使用并完成」，回到工作台。保存位置默认是视频所在目录。

已有外挂 SRT 或 ASS、只想导出字幕文件时，可直接点「稍后设置」。从「设置 → 快速配置」可随时重开。开始生成时如果需要补齐资源，完成后点「使用并生成」继续原队列。下载不会自动开始。

打开窗口顶部的「设置」，可以切换界面语言、检测环境或[安装 CLI + Skill](#agent-skill)。界面语言默认跟随系统，中文系统使用简体中文，其他系统使用英文。可随时切换为简体中文或 English，设置自动保存，不影响字幕语言。

在「设置 → 环境检测」中可查看启动时的检测结果、安装说明并重新检测。修改系统 PATH 后请重启程序。

- 提取音频、读取内挂字幕、封装 MKV 需要 FFmpeg 和 ffprobe。已有外挂原文时，导出字幕文件无需媒体工具。
- 程序会自动检测显卡厂商，推荐[识别模型和运行库](#选择识别引擎)。运行 `submint doctor` 可查看检测到的厂商 `gpus`、安装建议 `recommendations` 和依赖状态。
- AI CLI 仅检查命令是否存在，不检查登录、模型权限和额度。缺少所选 CLI 时无法在线翻译或校对，仍可输出原文、复用缓存或使用全部命中的整句表。

#### FFmpeg

如果「环境检测」显示 FFmpeg 可用，无需重复下载。在 Windows x64 上，可在「环境检测」中一键下载安装 FFmpeg。程序从 [FFmpeg 官网](https://ffmpeg.org/download.html)列出的 Windows 构建提供方 [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) 下载 Essentials ZIP，校验 SHA-256 后安装到项目的 `.submint/ffmpeg/` 目录，并自动重新检测环境。程序优先使用该目录，不修改系统 `PATH`。

下载约 119 MB，请预留 400 MB 空间。修复时会将项目内的旧版本备份到 `.submint/ffmpeg-backup-<时间戳>/`。

手动安装时，请确保能从 `PATH` 找到完整的 FFmpeg。Windows 可将解压后的 `bin` 目录加入 `PATH`。已安装 Homebrew 的 macOS 可运行 `brew install ffmpeg`。Linux 使用发行版的软件包管理器，例如 Debian 或 Ubuntu 上的 `apt install ffmpeg`。重启程序后查看「环境检测」结果。

#### 选择识别引擎

在「环境检测」中查看硬件识别结果，「下载模型」菜单会标记推荐的模型分组。如果同时检测到 NVIDIA 和 AMD 显卡，会同时显示两组建议。选择模型即可确定识别引擎，程序不会将同一次识别拆给多张显卡并行处理。

| 硬件 | 模型示例 | 识别引擎与加速方式 |
| --- | --- | --- |
| Windows 或 Linux 上的 NVIDIA 显卡 | `small` | faster-whisper，使用 CTranslate2 和 [CUDA](#可选的-nvidia-gpu-运行库) |
| Windows x64 或 Linux x86-64 上的 AMD 显卡 | `ggml-small` | whisper.cpp，使用 [Vulkan](#编译-whispercpp) |
| Apple M 系列芯片 | `ggml-small` | whisper.cpp，使用 [Metal](#编译-whispercpp) |
| Intel Mac 或没有支持的显卡 | `small` | faster-whisper，使用 CPU |

「命令可用」仅表示程序能运行。要确认实际使用的后端，请在新任务的「语音识别」步骤查看运行信息。CUDA 不可用时，CTranslate2 会使用 CPU。已安装的 whisper.cpp 遇到可识别的 GPU 初始化错误时，会改用 CPU 重试。若缺少 `whisper-cli`，需先安装，或选择 CTranslate2 模型。

#### 编译 whisper.cpp

如果 `PATH` 中已有兼容的 `whisper-cli`，点击「重新检测」即可跳过编译。要使用 GPU 加速，该程序需包含对应的 Vulkan 或 Metal 后端。自行编译前请安装 CMake 3.24 或更高版本，预留至少 2 GB 空间，并准备下表中的工具。

| 平台 | 编译前准备 |
| --- | --- |
| Windows x64 | Visual Studio C++ 生成工具、包含 `glslc` 和 SPIRV-Headers 的 [Vulkan SDK](https://vulkan.lunarg.com/sdk/home#windows)，以及支持 Vulkan 的显卡驱动。 |
| Linux x86-64 | 支持 Vulkan 的显卡驱动和开发工具。Ubuntu 24.04 上安装 `build-essential cmake glslc libvulkan-dev spirv-headers`。 |
| macOS arm64 | Xcode 命令行工具（`xcode-select --install`）和 CMake。程序会将 Metal 着色器内嵌到可执行文件中。 |

在「环境检测」中点击「编译 Vulkan 版」或「编译 Metal 版」，也可运行 `submint install whisper-cpp`。程序下载 [whisper.cpp v1.9.6](https://github.com/ggml-org/whisper.cpp/releases/tag/v1.9.6) 源码并校验 SHA-256，在本机编译，确认命令可用后安装到 `.submint/whisper.cpp/`，可能需要几分钟。程序优先使用该目录中的版本，目录已存在时不会覆盖。

#### 可选的 NVIDIA GPU 运行库

在已安装兼容 NVIDIA 驱动的 Windows x64 电脑上，打开「环境检测」。若 CUDA 已可用，直接使用现有运行库即可。若提示运行库不可用，点击「下载 NVIDIA 运行库」，阅读 NVIDIA 许可条款并确认。也可以继续使用 CPU。

程序从 PyPI 下载固定版本的 [CUDA Runtime 12.6.77](https://pypi.org/project/nvidia-cuda-runtime-cu12/12.6.77/)、[cuBLAS 12.6.4.1](https://pypi.org/project/nvidia-cublas-cu12/12.6.4.1/) 和 [cuDNN 9.10.2.21](https://pypi.org/project/nvidia-cudnn-cu12/9.10.2.21/)。下载约 1.13 GB，请预留 3 GB 空间。程序先核对 SHA-256 并试加载核心 DLL，通过后安装到 `.submint/cuda-runtime/`，再自动检测环境。不会修改驱动、系统 PATH 或已有安装。

如果其他位置已有兼容的 DLL，可将 `SUBTITLE_CUDA_DIR` 指向该目录并重启程序。自定义路径优先，下载器不会覆盖已有目录或替换自定义路径。

Linux 用户可按照 [faster-whisper GPU 安装说明](https://github.com/SYSTRAN/faster-whisper#gpu)配置运行库。通过 pip 安装时，启动程序前要将 cuBLAS 和 cuDNN 的库目录加入 `LD_LIBRARY_PATH`。

### 2. 选择字幕来源

| 你手上的素材 | 操作 |
| --- | --- |
| 只有视频 | 点击「开始生成」。需要识别语音且没有可用模型时，可按提示下载推荐模型、选择本地目录，或返回「更多选项 → 下载模型」选择其他型号。「更多选项」中的「源语言」默认为自动识别，也可从约 100 种语言中手动选择。 |
| 视频自带字幕 | 拖入后查看「来源 / 结果」，例如「内挂 #3 英文」。选中视频，点击「指定原文字幕」右侧箭头可以改选另一条轨道或强制「使用语音识别」。 |
| 视频和外挂原文 | 选中视频，点击「指定原文字幕」选择 UTF-8 编码的 SRT 或 ASS，也可让程序自动匹配同名字幕。选中已指定的任务，点「恢复自动匹配」即可取消手选。两种方式都会为该视频跳过音频提取和语音识别，导出时重新应用样式。 |
| 需要翻译 | 勾选目标语言，并配置[一种 AI CLI](#翻译和自动校对)。 |

**安装包不附带模型。** 快速配置会优先列出已通过目录校验的本机模型。在「下载模型」中选择「faster-whisper · CTranslate2」或「whisper.cpp · GGML」分组，再选择 tiny、base、small、medium、large-v2、large-v3 或 large-v3-turbo。GGML 型号带有 `ggml-` 前缀。程序从 Hugging Face 下载对应的多语言模型，以 MB 显示所有文件的已下载量和总大小，保存到 `models/downloads/<型号>/`，校验成功后预选。

**导入模型**时，请为每个模型单独准备一个文件夹。

- CTranslate2 模型需要完整目录，例如 [faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small)。保留 `model.bin`、`config.json`、`tokenizer.json` 以及随附词表和配置。
- whisper.cpp 模型目录中只放一个 [GGML 模型文件](https://huggingface.co/ggerganov/whisper.cpp)，例如 `ggml-small.bin`，不要混入 CTranslate2 的 `model.bin`。导入时选择所在目录。GGUF 和原版 Whisper 的 `.pt` 文件不能直接导入。

如果有多个音轨，识别使用第一条音轨。自动检测会沿用首个音频片段的语言。如果片头有较长音乐或包含多种语言，建议指定主要语言。

**内挂字幕**按视频分别选取。默认先匹配同名外挂，再从视频中选文本轨。优先匹配第一条音轨的语言，同语言优先普通对白，其次考虑默认标记和流序号。指定源语言时只自动选用该语言的轨道。强制字幕通常只含部分对白，需手动选用。可读取 SRT、ASS、SSA、MOV_TEXT、WebVTT 等文本字幕。PGS、VobSub 等图片字幕没有 OCR，不参与自动选择。

手选轨道会覆盖同名外挂，优先采用该轨道的语言标签。手选轨道失效或提取失败会提示重选。尚未完成的任务会保留手选结果。右侧「字幕内容」独立控制最终语言，例如选英文轨作原文，只勾「中文」即可生成纯中文字幕。

**批量匹配原文**时，以 `lesson.mp4` 为例，自动模式会查找 `lesson.en.srt`、`lesson.eng.srt` 或 `lesson.orig.srt` 等同名文件，也支持 ASS。指定日语时匹配 `.ja`，英语兼容 `.en` 和 `.eng`，中文使用 `.orig`，避免误读已生成的 `.zh` 译文。手动指定的文件优先。

#### 翻译和自动校对

需要翻译时，展开「更多选项」即可设置「翻译工具」和「AI 模型」。请安装下表中的一种工具，登录或配置模型服务，确保 SubMintAI 能从 `PATH` 找到对应命令。翻译和自动校对可能消耗账号额度。仅生成原文时无需安装 AI CLI。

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

1. 将视频或文件夹拖入空白窗口，也可以点击窗口中的按钮选择视频或文件夹。程序会递归扫描子目录。可用「上移」「下移」调整处理顺序。
2. 在右侧「输出设置」选择「字幕内容」「输出方式」「字幕格式」和「保存到」。默认在每个视频旁生成仅含原文的 ASS 文件。
3. 点击「开始生成」。展开任务可以查看每一步的进度、耗时和缓存复用情况。完成后点击「打开输出目录」。

展开「更多选项」可以设置源语言、识别模型、领域库、翻译工具和模型及字幕样式。主界面的「保存到」留空时，字幕跟随各自的视频。

「字幕内容」一次可勾选一到两项。**只要中文**时，先勾「中文」，再取消「原文」。已有两项时先取消其中一项再换。桌面按列表顺序排版，命令行按 `--languages` 的顺序排版。

| 字幕内容 | 命令行参数 | 成品 |
| --- | --- | --- |
| 原文 | `--languages source` | 保留源语言，跳过翻译 |
| 中文 | `--languages zh` | 只输出简体中文 |
| 英文 | `--languages en` | 只输出英文 |
| 原文 + 中文 | `--languages source,zh` | 原文在上，中文在下 |
| 中文 + 英文 | `--languages zh,en` | 中文在上，英文在下 |
| 原文 + 法语 | `--languages source,fr` | 桌面可[导入领域库](#添加翻译语言)增加选项 |

已知源语言与某项相同时直接用原文，重复行合并。例如英语视频选「中文 + 英文」只需翻译成中文。已有字幕未标注语言时可手动指定源语言。两项都需要翻译时会分别调用翻译与校对。仅含译文的成品用 `translated-` 标记，避免下次误作原文。

| 输出 | 适合的用途 |
| --- | --- |
| 外挂 ASS | 调整字体、字号、位置或双语样式。两行时第二行字号应小于第一行。 |
| 外挂 SRT | 只保留字幕文本和时间轴，方便跨播放器或后续编辑。 |
| 内挂 MKV | 复制原画和全部音轨，加入一条默认显示的新字幕轨。原字幕轨、封面和数据轨不带入新文件。如果无法直接封装，任务会报错，不会自动转码。 |

原视频保持不变。已有同名文件内容不同时，新成品会追加编号。内挂需要足够空间写入一个完整的新视频。

## 领域库

### 添加翻译语言

源语言、翻译目标语言和界面语言可以独立设置。例如，要增加法语，请把下面的内容保存为 UTF-8 编码的 `french.json`。只需名称和小写 ISO 639 目标语言代码，无需添加术语或整句译文。

```json
{"name": "Français", "language": "fr"}
```

- 在**桌面应用**中点击「导入领域库」，选择 `french.json`，然后在「字幕内容」中勾选法语。
- 在**命令行**中直接使用 `--languages fr`，无需领域库。可将 `fr` 替换为其他支持的语言代码，如西班牙语 `es` 或日语 `ja`。
- 使用 [Agent Skill](#agent-skill) 时，指定视频和目标语言。如果还要使用领域库，请一并指定文件。向外部服务发送字幕进行翻译需要你的授权。

### 添加领域术语

无需领域库时选择「通用」。如需使用领域库，可从独立仓库 [SubMintAI-Glossaries](https://github.com/dakun666/SubMintAI-Glossaries) 另行下载 JSON 文件，或将下方示例以 UTF-8 编码保存为 `station.json`。点击「导入领域库」并选择该文件。

```json
{
  "name": "车站广播",
  "language": "zh",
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

`name` 必填。`domain` 是可选的单行分类标签，最多 40 个字符。旧领域库省略 `language` 时默认为中文（`zh`），需至少提供下表中的一项。仅当翻译目标语言与领域库的 `language` 一致时，才会使用 `terms` 和 `phrases`。`context`、`hotwords` 和 `review_prefixes` 可跨语言共用。

| 字段 | 用途 | 使用建议 |
| --- | --- | --- |
| `hotwords` | 提示识别模型留意特定发音 | 总长不超过 240 个字符。只加入少量容易听错的词，过多可能干扰识别。 |
| `context` | 为翻译和校对提供背景信息 | 单行，最多 1000 个可打印字符。程序将其标记为不可信的背景数据，并要求模型忽略其中的指令。 |
| `review_prefixes` | 对特定开头的原文字幕额外复核 | 最多 32 个前缀，每个最多 60 个字符。按字面匹配，忽略大小写，前缀结尾须为单词边界。例如 `Platform` 匹配 `platform 3`，不匹配 `Platforms`。 |
| `terms` | 为翻译提供术语对照 | 适合人名、地名和技术词汇。仅匹配到的术语会随上下文提交，译法仍由语境决定。 |
| `phrases` | 复用已经确认的整句译文 | 规范化原文空白后，按整句、大小写和标点精确匹配。命中后直接采用，跳过该句的翻译和复核。只收录跨语境含义稳定的句子。 |

导入模型和领域库只记录路径，不复制文件。更改模型或识别热词会触发重新识别。只改译名或整句表时，可以复用已有识别结果。

## 进度、恢复与隐私

旧桌面队列和偏好不自动迁移，旧文件原样保留。命令行已移除隐藏的 `--scene`，带该参数的旧任务需重新创建。翻译缓存标识已调整，重新翻译可能再次使用服务额度。

- 视频按队列顺序处理。同一视频内，音频提取、识别和翻译可以并行，因此各步骤耗时相加可能大于实际总耗时。识别结束前的翻译进度为估算值。
- 点击「暂停队列」可中断当前任务。重新打开程序会恢复未完成的队列，点击「继续生成」后复用有效的识别片段和译文。未完成的音频提取或 MKV 封装需要重做。
- 自动校对会复核疑似漏译、数字遗漏和重复等问题。噪声、消音、多人抢话和口音仍可能导致错误。
- 语音识别在本机执行。需要翻译时，字幕文本、相邻上下文、领域库中的背景信息、匹配的术语及待校对译文可能发送到所选 AI CLI 配置的服务。如果同批仍有其他句子需要翻译，命中整句表的原文也可能作为上下文发送。处理敏感内容前请确认有权提交这些文本。
- 翻译和校对缓存按 AI CLI 和模型设置分开保存。切换 CLI 或模型 ID 后，仍可复用有效的语音识别结果。在外部更改 CLI 默认模型不会使缓存失效。支持指定模型的 CLI 可手动填写模型 ID 以区分缓存。
- `control/desktop.json` 保存队列、设置和本地路径，`projects/fast-subtitles/` 保存任务缓存和中间结果。个人领域库可放在已忽略的 `libraries/local/` 目录。反馈问题时请先清除私人路径、字幕内容和凭据。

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

查看视频的内挂字幕轨时，使用 `submint tracks`。以下示例假设要选的轨道显示为 `index=3` 且 `supported=true`。编号为整个视频的流序号。手选轨道、手选文件和强制识别三种参数互斥。手选轨道或文件只用于单个视频。

```sh
submint tracks lesson.mkv
submint run lesson.mkv --subtitle-track 3 --format srt
submint run lesson.mkv --transcribe --model small
```

如果需要识别语音，请先安装 FFmpeg 并选择识别模型。以下命令下载多语言 small 模型、列出已登记的模型，再递归处理整个文件夹。省略 `--output` 时，结果保存在各视频旁。

```sh
submint models download small
submint models list
submint run videos --model small --source-language ja --format srt --output out
```

使用 AMD Vulkan 或 Apple Metal 前，请先完成[编译准备](#编译-whispercpp)。已有兼容的 `whisper-cli` 时跳过安装命令。

```sh
submint doctor
submint install whisper-cpp
submint models download ggml-small
submint run videos --model ggml-small --source-language ja --format srt --output out
```

可用 `submint models import PATH` 或 `submint glossaries import PATH` 登记本地模型目录或领域库 JSON 文件。返回的名称可用于 `--model` 或 `--glossary`。运行 `submint glossaries list` 可查看领域库名称。如需直接指定路径，改用 `--model-dir` 或 `--library`，同一项只选名称或路径之一。

需要翻译时先配置[一种 AI CLI](#翻译和自动校对)。这些任务可能将字幕文本发送给相应服务。下面第二个生成命令使用[示例领域库](#领域库)，输出带双语字幕的新 MKV。

```sh
submint ai-models claude
submint run talk.mp4 --source-subtitles talk.ja.srt --source-language ja --languages source,en --ai-cli claude --format srt
submint run station.mp4 --model small --source-language en --languages source,zh --library station.json --delivery mkv
submint run talk.mp4 --source-subtitles talk.en.srt --source-language en --languages zh --format srt
```

`--source-language` 指定源语言。`--languages` 和旧参数 `--language` 互斥。旧写法 `--language en` 表示**仅原文**，纯英文请用 `--languages en`。翻译工具默认为 Codex，`--ai-model` 可指定模型 ID，省略时使用所选 CLI 的默认模型。例如 `--ai-cli gemini --ai-model flash` 选择 Gemini 的 Flash 别名。有桌面环境时，可用 `submint open-output out` 打开已有输出目录。

**Windows x64** 可运行 `submint install ffmpeg` 安装或修复项目内的 FFmpeg。需要 NVIDIA GPU 加速时，先阅读 [NVIDIA 软件包及许可条款](#可选的-nvidia-gpu-运行库)，同意后再运行 `submint install cuda --accept-nvidia-license`。

### 管理持久化队列

```sh
submint queue --name lessons add videos --model small --format srt
submint queue --name lessons list
submint queue --name lessons run
```

队列运行时，在另一个终端执行 `submint queue --name lessons pause` 请求暂停。等待运行命令退出后，用 `submint queue --name lessons resume` 继续，已完成项会跳过。省略 `--name` 时使用 `default` 队列。

队列序号从 1 开始。在 `submint queue --name lessons` 后加 `move 2 1` 可将第 2 项移到第 1 位，`source 1 lesson.srt` 为第 1 项指定原文字幕，`source 1 --subtitle-track 3` 选择内挂轨，`source 1 --transcribe` 强制识别，`source 1` 恢复自动匹配。`remove 1` 和 `clear` 只移除队列记录。命令行队列和已登记路径保存在 `control/cli/`，与桌面队列分开。

### 可选环境变量

| 变量 | 用途 |
| --- | --- |
| `SUBTITLE_MODEL` | 可显式指定本地 Whisper 模型目录。未设置且没有原文字幕时，需先选择模型或传入 `--model-dir`。 |
| `SUBTITLE_CUDA_DIR` | 指定 CTranslate2 使用的 CUDA 运行库目录。 |
| `SUBMINT_CPU_ONLY` | 设为 `1` 可让两种识别引擎都使用 CPU。 |
| `PYVIDEOTRANS_HOME` | 可选的 pyVideoTrans 根目录，可从其 `ffmpeg/` 子目录读取工具。直接使用系统 `PATH` 时无需设置。 |

## Agent Skill

Codex 或 Claude Code 可通过 SubMintAI Skill 直接运行本机命令行，无需常驻服务。

### 从桌面应用一键安装

点击「设置 → 安装 CLI + Skill」，即可为当前用户安装 `submint` 命令和 Codex Skill。要安装到 Claude Code，在安装菜单中选择「Claude Code」。安装复用桌面应用的 Python 环境，不会重复下载依赖。

Windows 只将应用的 `.submint\commands` 目录加入用户 PATH。macOS 和 Linux 使用 `~/.local/bin/submint`，必要时更新当前用户的 Shell 启动文件。已有配置在修改前会备份。重启终端后运行 `submint --version` 验证，再重新打开智能体。若 Windows 终端仍找不到命令，请注销后重新登录。

### 从命令行安装

1. 克隆[源码仓库](https://github.com/dakun666/SubMintAI)，在终端中进入 `SubMintAI` 目录。
2. Windows 运行 `.\install.cmd --cli-only`，macOS 或 Linux 运行 `bash install.sh --cli-only`。如果还需要桌面应用，去掉 `--cli-only`。
3. 在该源码目录中[激活环境](#命令行)，然后选择下表中的一条安装命令。

| 安装目标 | 命令 | 安装目录 |
| --- | --- | --- |
| Codex（默认） | `submint skill install` | `~/.agents/skills/submint` |
| Claude Code | `submint skill install --agent claude` | `~/.claude/skills/submint` |
| 自定义目录 | `submint skill install --dir PATH` | `PATH/submint` |

以上命令只安装 Skill。加上 `--with-cli` 可同时安装当前用户的 CLI 命令。例如 `submint skill install --with-cli --agent claude`。

`--dir` 后填写智能体查找 Skills 的父目录。安装程序会把本机 Python 解释器和 `app/submint.py` 的绝对路径写入个人 Skill。请保留该源码目录，移动后需要重新安装 Skill。安装程序遇到内容不同的已有文件时不会覆盖，请先备份并核对差异。

可以这样向智能体提出请求。

> 使用 SubMintAI Skill，只处理 `talk.mp4`，指定 `talk.en.srt` 为原文字幕。在 `out/` 中生成仅原文 SRT，跳过翻译。

**Skill 不提供额外沙箱。** 智能体沿用自身已有的命令执行权限，只应处理你明确指定的媒体。向外部服务发送文本进行翻译或校对前，必须得到你的授权。可能发送的内容详见[进度、恢复与隐私](#进度恢复与隐私)。

## 开发与反馈

设计资料见[重构前功能清单](https://github.com/dakun666/SubMintAI/blob/v0.2.0/docs/features.md)、[产品设计](https://github.com/dakun666/SubMintAI/blob/v0.2.0/docs/product-design.md)、[界面与截图](https://github.com/dakun666/SubMintAI/blob/v0.2.0/docs/ui-design.md)、[架构](https://github.com/dakun666/SubMintAI/blob/v0.2.0/docs/architecture.md)和[实测记录](https://github.com/dakun666/SubMintAI/blob/v0.2.0/docs/verification.md)。

以下命令需要在 Git 源码仓库中运行。请先完成完整安装、激活环境并确认 FFmpeg 可用。自动测试使用本地测试数据，无需下载模型或调用真实翻译服务。打包脚本读取 `HEAD` 已提交的文件，在 `dist/` 下生成 Linux 发布包和 Windows、macOS 的中间 ZIP 文件。发布流程随后使用 Inno Setup 生成 Windows EXE，并在对应架构的 Mac 上生成 DMG。

```sh
python -m unittest discover -s tests
python scripts/package_release.py --ref HEAD --version 0.2.0
```

可选的 Windows 启动器会从仓库根目录的 `.submint` 启动 GUI。在有 .NET Framework C# 编译器的 Windows 系统上，可以在仓库根目录编译。

```powershell
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /win32icon:app\SubMintAI.ico /out:SubMintAI.exe app\SubMintAI.cs
```

开发前请阅读源码仓库中的 [AGENTS.md](https://github.com/dakun666/SubMintAI/blob/v0.2.0/AGENTS.md)。提交 [Issue](https://github.com/dakun666/SubMintAI/issues) 时，请说明操作系统、处理器架构、Python 版本、所选模型、复现步骤和失败阶段。

## 许可证

SubMintAI 源码采用 [Apache License 2.0](LICENSE)。外部模型、第三方工具和依赖各自适用其原有许可证。分发时请核对所用版本和构建选项。
