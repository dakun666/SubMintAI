## SubMintAI 0.1.0

Choose the archive for your computer, verify it against `SHA256SUMS`, then extract it to a writable directory.

| Platform | Archive suffix | Install | Launch |
| --- | --- | --- | --- |
| Windows x64 | windows-x64.zip | Double-click `安装.cmd` | `Start-GUI.cmd` |
| macOS Intel | macos-x64.zip | `bash install.sh` | `Start-GUI.command` |
| macOS Apple silicon | macos-arm64.zip | `bash install.sh` | `Start-GUI.command` |
| Linux x86-64 | linux-x86_64.tar.gz | `bash install.sh` | `.submint/bin/submint gui` |

These are **online installers**. Setup downloads dependencies and, if needed, Python. To install only the CLI and local MCP server, use `.\install.cmd --cli-only` or `bash install.sh --cli-only`. Windows 32-bit is unsupported.

- Generate original or bilingual SRT, ASS and MKV subtitles. Batch jobs support pause and resume.
- Choose a Whisper model or supply an existing SRT or ASS. No model weights are bundled.
- Audio extraction and MKV export require FFmpeg. Install it in the Windows app, through Homebrew on macOS or through the Linux package manager.
- For translation and proofreading, configure a supported AI CLI. MCP translation requires explicit opt-in.

[English guide](https://github.com/dakun666/SubMintAI/blob/v0.1.0/README.md) · [中文指南](https://github.com/dakun666/SubMintAI/blob/v0.1.0/README.zh-CN.md)

## 中文说明

从上表选择对应架构的**联网安装包**，对照 `SHA256SUMS` 校验后解压。Windows 双击 `安装.cmd`，macOS 可双击 `install.command`，Linux 在解压目录执行 `bash install.sh`。仅使用命令行和 MCP 时可加 `--cli-only`。

支持原文、原文加中文或英文，支持批量队列、暂停和恢复。安装包不含模型。已有原文字幕可直接导出外挂字幕，语音识别需自行选择模型，提取音频和封装 MKV 需安装 FFmpeg。翻译与校对使用你选定的 AI CLI 和模型。
