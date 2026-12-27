# SubMintAI

[English](README.md) · 简体中文

SubMintAI 是一款 Windows 批量字幕工具。拖入视频或整个文件夹，选择仅原文、原文 + 中文或原文 + 英文，即可生成独立的 ASS、SRT 文件，也可以把字幕作为可开关的轨道封装到新 MKV 中。

[快速开始](#快速开始) · [领域库](#领域库) · [命令行](#命令行) · [反馈问题](https://github.com/dakun666/SubMintAI/issues) · [Apache-2.0](LICENSE)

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

在 Windows 10 或 11 上安装 Git 和 Python 3.10 或 3.11，然后在 PowerShell 中运行以下命令。启动后可在程序内安装 [FFmpeg](#ffmpeg)。

```powershell
git clone https://github.com/dakun666/SubMintAI.git
cd SubMintAI
py -3.11 -m venv .submint
.\.submint\Scripts\python.exe -m pip install -r requirements.txt
.\.submint\Scripts\python.exe app\subtitle_gui.py
```

如使用 Python 3.10，请将命令中的 `-3.11` 改为 `-3.10`。后续启动只需在仓库根目录运行最后一行。请把项目放在当前用户可写的目录中，程序会在项目下记录队列和缓存。

右上角「界面语言」默认跟随系统。中文系统使用简体中文，其他系统使用英文。可随时切换为简体中文或 English，设置自动保存，不影响字幕语言。

点击右上角「环境检测」可查看启动时的检测结果、安装说明并重新检测。修改系统 PATH 后请重启程序。

- 提取音频和封装 MKV 需要 FFmpeg。未安装时，已有原文字幕仍可生成外挂文件。
- CUDA 检测会检查显卡、计算类型和 cuBLAS 12、cuDNN 9 运行库。不可用时自动使用 CPU。实际推理仍取决于模型和可用显存。
- AI CLI 仅检查命令是否存在，不检查登录、模型权限和额度。缺少所选 CLI 时无法在线翻译或校对，仍可输出原文、复用缓存或使用全部命中的整句表。

#### FFmpeg

如果「环境检测」显示 FFmpeg 可用，无需重复下载。在 Windows x64 上，可在「环境检测」中一键下载安装 FFmpeg。程序从 [FFmpeg 官网](https://ffmpeg.org/download.html)列出的 Windows 构建提供方 [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) 下载 Essentials ZIP，校验 SHA-256 后安装到项目的 `.submint/ffmpeg/` 目录，并自动重新检测环境。程序优先使用该目录，不修改系统 `PATH`。

下载约 119 MB，请预留 400 MB 空间。修复时会将项目内的旧版本备份到 `.submint/ffmpeg-backup-<时间戳>/`。

如需手动安装，请解压 Windows 版 FFmpeg，将完整的 `bin` 目录加入 `PATH`，重启程序后查看「环境检测」结果。

#### 可选的 NVIDIA GPU 运行库

在已安装兼容 NVIDIA 驱动的 Windows x64 电脑上，打开「环境检测」。若 CUDA 已可用，直接使用现有运行库即可。若提示运行库不可用，点击「下载 GPU 运行库」，阅读 NVIDIA 许可条款并确认。也可以继续使用 CPU。

程序从 PyPI 下载固定版本的 [CUDA Runtime 12.6.77](https://pypi.org/project/nvidia-cuda-runtime-cu12/12.6.77/)、[cuBLAS 12.6.4.1](https://pypi.org/project/nvidia-cublas-cu12/12.6.4.1/) 和 [cuDNN 9.10.2.21](https://pypi.org/project/nvidia-cudnn-cu12/9.10.2.21/)。下载约 1.13 GB，请预留 3 GB 空间。程序先核对 SHA-256 并试加载核心 DLL，通过后安装到 `.submint/cuda-runtime/`，再自动检测环境。不会修改驱动、系统 PATH 或已有安装。

如果其他位置已有兼容的 DLL，可将 `SUBTITLE_CUDA_DIR` 指向该目录并重启程序。自定义路径优先，下载器不会覆盖已有目录或替换自定义路径。

### 2. 选择字幕来源

| 你手上的素材 | 操作 |
| --- | --- |
| 只有视频 | 点击「下载模型」自行选择型号，或用「导入模型」选择已有的本地模型目录。默认自动检测源语言，也可手动选择英语、日语、韩语、法语、德语、西班牙语或中文。 |
| 视频和原文字幕 | 选中视频，点击「指定原文字幕」，选择 UTF-8 编码的 SRT 或 ASS。程序直接读取字幕文本和时间轴，导出时重新应用样式。 |
| 需要翻译 | 选择双语字幕，并配置[一种 AI CLI](#翻译和自动校对)。 |

**仓库不附带模型，也没有预选型号。** 只有点击「下载模型」并选择型号后，程序才从 Hugging Face 下载对应的多语言模型。可选 tiny、base、small、medium、large-v2、large-v3 和 large-v3-turbo。下载窗口按字节统计进度，以 MB 显示所有模型文件的已下载量和总大小。模型保存到本机 `models/downloads/<型号>/`，校验成功后自动选中，该目录已被 Git 忽略。

**手动导入**需要使用 CTranslate2 格式的 Whisper 模型，例如 [faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small)。下载完整的多语言模型目录，保留 `model.bin`、`config.json`、`tokenizer.json` 以及随附词表和配置。不能直接导入 GGUF 或原版 Whisper 的 `.pt` 文件。

如果有多个音轨，识别使用第一条音轨。自动检测会沿用首个音频片段的语言。如果片头有较长音乐或包含多种语言，建议指定主要语言。

**批量匹配原文**时，以 `lesson.mp4` 为例，自动模式会查找 `lesson.en.srt`、`lesson.eng.srt` 或 `lesson.orig.srt` 等同名文件，也支持 ASS。指定日语时匹配 `.ja`，英语兼容 `.en` 和 `.eng`，中文使用 `.orig`，避免误读已生成的 `.zh` 译文。手动指定的文件优先。

#### 翻译和自动校对

**只有选择「原文 + 中文」或「原文 + 英文」时，才会显示「AI CLI」和「AI 模型」。** 安装下表中的一种工具，登录或配置模型服务，确保 Windows 能在 `PATH` 中找到对应命令。翻译和自动校对可能消耗账号额度。

| AI CLI | Windows 命令 | `--ai-cli` 参数值 |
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

以下示例均在仓库根目录运行。将示例路径替换为本地素材路径。

```powershell
$python = ".\.submint\Scripts\python.exe"

# 仅输出日语原文 SRT，指定本地模型
& $python app\fast_subtitles.py lesson.mp4 --output out --source-language ja --language en --model-dir models\downloads\small --format srt

# 使用现有英文字幕生成原文 + 中文双语 ASS
& $python app\fast_subtitles.py talk.mp4 --output out --source-subtitles talk.en.srt --source-language en --language bilingual --format ass

# 使用上方示例领域库，生成内挂原文 + 中文字幕的 MKV
& $python app\fast_subtitles.py station.mp4 --output out --source-language en --language bilingual --model-dir models\downloads\medium --library station.json --delivery mkv

# 使用现有日语字幕和 Claude Code 生成原文 + 英文 SRT
& $python app\fast_subtitles.py talk.mp4 --output out --source-subtitles talk.ja.srt --source-language ja --language bilingual-en --format srt --ai-cli claude

# 查看全部选项
& $python app\fast_subtitles.py --help
```

`--source-language` 指定源语言。出于兼容性，`--language en` 表示「仅原文」，不要求原文为英语。自定义领域库使用 `--library path\to\library.json`。

[`--ai-cli` 可选值](#翻译和自动校对)见上表，默认使用 `codex`。省略 `--ai-model` 时使用所选 CLI 的默认模型。例如，在双语命令末尾加上 `--ai-cli gemini --ai-model flash` 可选择 Gemini CLI 和 Flash 模型。请使用所选 CLI 和账号支持的模型 ID。`--model-dir` 只指定本地识别模型。

### 可选环境变量

| 变量 | 用途 |
| --- | --- |
| `SUBTITLE_MODEL` | 可显式指定本地 Whisper 模型目录。未设置且没有原文字幕时，需先选择模型或传入 `--model-dir`。 |
| `SUBTITLE_CUDA_DIR` | 包含兼容 CUDA 运行库的目录。识别优先使用可用的 CUDA 设备，无可用设备时使用 CPU。 |
| `PYVIDEOTRANS_HOME` | 可选的 pyVideoTrans 根目录，可从其 `ffmpeg/` 子目录读取工具。直接使用系统 `PATH` 时无需设置。 |

## 开发与反馈

可选的 Windows 启动器会从仓库根目录的 `.submint` 启动 GUI。在有 .NET Framework C# 编译器的 Windows 系统上，可以在仓库根目录编译。

```powershell
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /win32icon:app\SubMintAI.ico /out:SubMintAI.exe app\SubMintAI.cs
```

运行自动测试需要 FFmpeg，无需下载识别模型或调用真实翻译服务。

```powershell
.\.submint\Scripts\python.exe -m unittest discover -s tests
```

开发前请阅读 [AGENTS.md](AGENTS.md)。提交 [Issue](https://github.com/dakun666/SubMintAI/issues) 时，请说明 Windows 和 Python 版本、所选模型、复现步骤和失败阶段。

## 许可证

SubMintAI 源码采用 [Apache License 2.0](LICENSE)。外部模型、第三方工具和依赖各自适用其原有许可证。分发时请核对所用版本和构建选项。
