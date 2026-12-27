# SubMintAI 功能与工具清单

这是重构前的产品快照，依据本仓库 `6fa692f` 的源码、测试和安装脚本整理。记录的是源码行为，发布包界面可能不同。后续设计以此核对保留项和有意调整项。产品可按场景查依赖，研发可按模块和测试定位实现。

## 一次任务到底需要什么

| 用户的素材和目标 | 实际步骤 | 最少准备 |
| --- | --- | --- |
| 有视频及原文，导出原文 | 选视频 → 匹配或指定字幕 → 读取时间轴 → 导出并回读 | 已安装的应用、可读视频和 UTF-8 SRT/ASS、可写目录。无需下载模型或安装媒体工具 |
| 只有视频，生成原文 | 选视频 → 提取第一条音轨 → 本机识别 → 断句 → 导出并回读 | FFmpeg 和 ffprobe、一套本地多语言 Whisper 模型及对应引擎。CPU 可用，无需翻译账号 |
| 在上述任一路径生成双语 | 选择目标语言 → 获取原文 → 复用整句或分批翻译 → 复核疑似问题 → 导出两行 | 未命中缓存或整句表时才需要选定的 AI 命令、登录、网络及额度。已知源语言与目标相同时只出原文 |
| 输出可切换字幕的新 MKV | 完成字幕 → 复制媒体流并封装 → 核对轨道与时间 → 发布 | 额外需要 FFmpeg、ffprobe 和约一个完整视频的可用空间。已有原文也一样 |
| 继续未完成任务 | 恢复队列 → 跳过完成项 → 校验成品、原文及分段 → 补齐缺失步骤 | 保留源文件、相关配置和本地缓存。未完成的提取或封装重做 |

默认是自动检测源语言、仅原文、外挂 ASS，写在每个视频旁。重复使用时沿用选择。GUI 的基本操作是拖入、选择输出、开始生成、打开输出目录。

## 入口、流程与边界

| 阶段 | 用户能做的事与结果 | 工具、模块和边界 |
| --- | --- | --- |
| 安装 | Windows x64 安装程序或 `install.cmd`，macOS Intel/Apple Silicon 使用 DMG，Linux x86_64 或 macOS 源码使用 `install.sh`。可选 `--cli-only` | `install.py`、`scripts/bootstrap.*` 创建独立 `.submint`，使用 Python 3.10–3.12，缺少时可经 uv 获取。CLI 依赖 faster-whisper、NumPy、pysubs2，桌面再加 PySide6 |
| 启动 | 桌面、`submint gui [路径…]`、Windows 可选 C# 启动器、纯 CLI、Agent Skill | `subtitle_gui.py` 先显示界面，`dependency_ui.py` 用独立进程运行 `dependency_check.py`。界面语言跟随系统或选中/英文，独立于字幕语言 |
| 选择素材 | 拖放、多选、递归文件夹，去重、调整顺序、移除、清空。扫描目录过滤本程序命名的 MKV | `subtitle_inputs.py` 支持 MP4/MKV/MOV/AVI/WebM/M4V/TS/M2TS。GUI 共用一组生成参数，CLI 队列可按任务存参数。移除记录保留文件 |
| 确定原文 | 每个视频单独指定 SRT/ASS 优先，其次按源语言匹配，最后识别 | `match_source` 自动模式依次查 .en、.eng、.orig，每种先 SRT 再 ASS。英语查 .en/.eng，中文只查 .orig，其他查对应代码。未标语言的字幕可手动指定。pysubs2 保留时间轴、取纯文本，重新应用样式 |
| 检测与准备 | 设置里查看环境、下载或修复、重新检测。缺模型时在开始后提示推荐、导入或其他型号 | `setup_guide.py`、`gpu_info.py`、`runtime_install.py`。检测命令存在或可运行，不验证账号权限或实际 GPU 推理。旧版没有独立的首次配置页 |
| 提取与识别 | 第一条音轨转单声道 16 kHz PCM。长音频靠近 7–8 分钟处寻找停顿分段，边提取边识别。自动语言沿用首段，也可手选 | `fast_asr.py`、`ffmpeg_progress.py`、`whisper_cpp.py`。FFprobe 取时长，FFmpeg 解码，NumPy 读取。CTranslate2 路径用词级时间戳、VAD、补查空档及断句。GGML 调用 whisper-cli |
| 定制用词 | 通用模式、导入领域库、添加翻译语言、提示热词或复用整句 | `subtitle_library.py` 校验 ≤8 MiB 的 UTF-8 JSON、名称、代码、重复键及长度。language 指定目标，domain 为分类，hotwords 影响识别，context 和 review_prefixes 用于上下文及复核。terms、phrases 仅在目标匹配时使用 |
| 翻译与校对 | 按工具记住 AI 模型，可刷新列表、手输 ID 或使用默认。已知同语跳过。原文在上、译文在下 | `fast_subtitles.py`、`ai_cli.py`、`provider_models.py`、`configured_models.py`。每批最多 96 条、最多 4 个并发请求，带相邻上下文。校验行数、ID、顺序及内容，异常重试一次。疑似漏译、漏数字、重复、消音或指定前缀等每批最多 24 条复核。整句精确命中跳过该句翻译与复核 |
| 排版与交付 | 外挂 SRT 或 ASS，或两者之一内挂 MKV。按视频目录或自选目录保存，完成后打开所在目录 | SRT 只含文本和时间轴。ASS 以 1920×1080 排版，字体、字号、九宫格位置和垂直边距可调，默认底部居中，48/32、边距 40，双语第二行须更小。pysubs2 回读校验，先写临时文件，再独占发布 |
| 封装 | 新 MKV 保留非封面画面和所有原音轨，新增一条默认字幕，排除旧字幕、封面与数据轨 | `subtitle_mux.py` 用 FFmpeg 流复制，ffprobe 核对轨道数量、编码属性、标签、默认标志、起点、章节数、时长和字幕终点。失败明确报错，无自动转码 |
| 查看与恢复 | 队列串行，展开看分步进度、耗时、缓存、设备和错误。可暂停、关闭后继续，失败项可重试 | `subtitle_timing.py`、`process_control.py`、`runtime_io.py`。提取、识别、翻译可重叠，识别结束前译文总数是估算。总耗时按实际经过时间。工作进程逐行输出 UTF-8 JSON，父进程负责状态、终止进程树和保存 |

## 资源位置和安装决策

路径均相对应用根目录。导入模型或领域库只登记，移动文件后需重新指定。

| 资源 | 获取、选择与检查 | 路径和限制 |
| --- | --- | --- |
| FFmpeg + ffprobe | Windows x64 可下载、校验并安装，修复前备份应用内旧版。其他平台用系统包管理器 | `.submint/ffmpeg/` 优先，另支持 `PYVIDEOTRANS_HOME/ffmpeg/` 和 PATH，见 `subtitle_paths.py`。两条命令均需可运行 |
| 本地模型 | 两组各有 tiny、base、small、medium、large-v2、large-v3、large-v3-turbo。默认推荐 small，已具备对应引擎的 AMD/Apple 设备可推荐 ggml-small | `download_model.py` 从 Hugging Face 获取同一版本文件，按字节显示进度、核对大小并校验目录，成功选中 `models/downloads/<型号>/`。可导入本地目录或设 `SUBTITLE_MODEL` |
| faster-whisper | CTranslate2 模型至少有非空 model.bin、config.json、tokenizer.json，保留附带配置和词表 | CPU 可用。Windows x64 上可经许可确认后下载 NVIDIA CUDA/cuBLAS/cuDNN 到 `.submint/cuda-runtime/`，支持 `SUBTITLE_CUDA_DIR`。Linux 手动配置。可识别的 GPU 初始化故障可退 CPU |
| whisper.cpp | 独立目录仅一份有效 ggml-*.bin，不混入 model.bin。须有 whisper-cli | `.submint/whisper.cpp/` 或 PATH。可校验源码后本机编译，需 CMake、C++ 工具链及对应 SDK。Windows/Linux 可选 Vulkan，Apple Silicon 可选 Metal。两种引擎均可用 `SUBMINT_CPU_ONLY=1` |
| 翻译工具 | Codex → codex，Claude Code → claude，Gemini CLI → gemini，Cursor → agent 或 cursor-agent，OpenCode → opencode，DeepSeek Harness → dsh | 任选一种，自行安装并登录或配置，在 PATH 可见。默认 Codex。DSH 在工具内配模型，其余可指定 ID。列表来自工具、本地配置或候选示例，列出不代表可调用 |

## 自动化、持久化和验收

- `submint run` 直接生成，`queue --name NAME` 支持 add/list/move/source/remove/clear/run/pause/resume。序号从 1 开始，source 不传路径恢复自动匹配。单次明确指定原文只适用一个视频。旧参数 `--language en` 代表原文，`bilingual` 代表原文加中文，`bilingual-CODE` 指定目标，源语言由 `--source-language` 控制。工作进程还接受仅中文的 `zh`。
- `doctor` 查环境，`install` 管媒体工具及可选引擎，`models`、`glossaries` 注册或列出资源，`ai-models` 查候选，`open-output` 打开目录。`skill install` 安装到 Codex、Claude Code 或指定目录，显式选择 `--with-cli` 才同时写入用户命令和必要 PATH。Skill 沿用调用者权限。
- GUI 的 `control/subtitle-queue.json` 保存偏好、路径和未完成项。CLI 使用独立的 `control/cli/`。任务锁、音频、分段、原文、翻译和成品记录位于 `projects/fast-subtitles/`。视频或源字幕身份按路径、大小和修改时间识别。模型文件、源语言、热词影响识别，翻译请求按提示内容和工具/模型区分，改样式可复用原文。外部改变 CLI 默认模型无法自动感知。
- 同名不同内容追加编号，等同外挂可复用。成品记录核对文件身份，外挂还校验摘要。保留源文件、用户导入的资源和其他成品。不要将队列、缓存、个人词库、凭据或用户素材放入仓库。
- 本机识别不上传视频。双语可能把原文、相邻上下文、领域信息、命中术语和待校对译文发往所选服务，可能消耗额度。整句表命中的文本仍可能随相邻句发送。模型下载、第三方许可和外部处理须由用户选择。
- 回归入口为 `tests/test_subtitle_gui.py`、`test_setup_guide.py`、`test_dependency_ui.py`、`test_cli.py`、`test_fast_asr.py`、`test_fast_subtitles.py`、`test_subtitle_mux.py` 以及安装、资源、平台测试。用合成素材分别验收有无原文、同语与双语、故障恢复、输出防覆盖及 MKV。离屏通过不能替代真实推理或跨平台验收。
