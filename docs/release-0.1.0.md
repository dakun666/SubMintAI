## SubMintAI 0.1.0

| Platform | File | Getting started |
| --- | --- | --- |
| Windows x64 | `SubMintAI-0.1.0-windows-x64.exe` | Run Setup, then open SubMintAI from the Start menu. |
| macOS Intel | `SubMintAI-0.1.0-macos-x64.dmg` | Drag the app into Applications and open it. |
| macOS Apple silicon | `SubMintAI-0.1.0-macos-arm64.dmg` | Drag the app into Applications and open it. |
| Linux x86-64 | `SubMintAI-0.1.0-linux-x86_64.tar.gz` | Extract, run `bash install.sh`, then `.submint/bin/submint gui`. |

These are **online installers**. Check your download against `SHA256SUMS`. The Windows installer has no publisher signature and the macOS apps are not notarized. Setup downloads dependencies and, if needed, Python. No model weights are bundled.

- Choose an existing subtitle file or download a Whisper model. FFmpeg is required for audio extraction and MKV export.
- Export original or bilingual SRT, ASS and MKV subtitles. Chinese and English are built in. Add another target by importing a UTF-8 JSON glossary such as `{"name":"Français","language":"fr"}`.
- Check GPU recommendations in Dependencies. NVIDIA uses CUDA. AMD Vulkan and Apple Metal require a compatible whisper.cpp build and a separate GGML model. See the guide for build prerequisites.
- Use persistent CLI queues or connect an agent over MCP stdio. Translation through an AI CLI requires explicit opt-in on the MCP server.

[English guide](https://github.com/dakun666/SubMintAI/blob/v0.1.0/README.md) · [中文指南](https://github.com/dakun666/SubMintAI/blob/v0.1.0/README.zh-CN.md)

## 中文说明

选择对应架构的安装包并对照 `SHA256SUMS` 校验。Windows 运行 EXE，macOS 打开 DMG 后把应用拖入「应用程序」，Linux 解压并执行 `bash install.sh`。首次安装需要联网。Windows 安装包无发行者签名，macOS 应用未经公证。

- 可直接使用原文字幕，或自行下载识别模型。支持外挂 ASS、SRT 和内挂 MKV。
- 默认可选仅原文、原文加中文或英文。导入带 `language` 字段的领域库即可扩展其他目标语言。
- 环境检测按显卡提供安装建议。NVIDIA 使用 CUDA。AMD Vulkan 和 Apple Metal 需另装对应的 whisper.cpp 并选择 GGML 模型。
- 支持 CLI 批量队列、暂停恢复和 MCP 接入。MCP 默认关闭外部翻译。
