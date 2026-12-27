## SubMintAI 0.2.0

Drop a video or folder into the new desktop workspace, choose one or two subtitle languages, and start. Quick setup shows where to install media tools and how to download or reuse a speech model.

- **Choose the output language.** Select Chinese alone for a Chinese-only subtitle file, or choose two lines such as Chinese and English. Your selection is saved immediately for the next session.
- **Reuse existing subtitles.** SubMintAI checks matching sidecar files first, then embedded text tracks, then local speech recognition. Use the arrow beside the source subtitle button to pick a track or transcribe the audio. Image-based tracks such as PGS require OCR and are skipped.
- **Use the CLI.** Inspect tracks with `submint tracks video.mkv`. Run `submint run video.mkv --languages zh --format srt` to export Chinese subtitles. Use `--subtitle-track` with a listed stream index to override automatic selection.

| Platform | Download | Setup |
| --- | --- | --- |
| Windows x64 | `SubMintAI-0.2.0-windows-x64.exe` | Run Setup and open SubMintAI from Start. |
| Apple silicon | `SubMintAI-0.2.0-macos-arm64.dmg` | Drag the app into Applications and open it. |
| Intel Mac | `SubMintAI-0.2.0-macos-x64.dmg` | Drag the app into Applications and open it. |
| Linux x86-64 | `SubMintAI-0.2.0-linux-x86_64.tar.gz` | Extract and run `bash install.sh`, then `.submint/bin/submint gui`. |

Close the previous version before upgrading. Verify downloads against `SHA256SUMS`. Setup requires internet access. Model weights are separate. Windows Setup is unsigned and the macOS apps are not notarized. Reimport existing models as needed. Previous settings and queues are not migrated automatically.

Translation and proofreading may send subtitle text to the selected AI provider and use your quota.

[English guide](https://github.com/dakun666/SubMintAI/blob/v0.2.0/README.md) · [中文指南](https://github.com/dakun666/SubMintAI/blob/v0.2.0/README.zh-CN.md) · [界面预览](https://github.com/dakun666/SubMintAI/blob/v0.2.0/docs/ui-design.md)

## 中文说明

拖入视频或文件夹，在右侧选择字幕内容，点击「开始生成」。首次打开时，「快速配置」会引导安装媒体工具、下载或选择已有的本地识别模型。

- **纯中文和双语字幕**。只勾「中文」即可生成纯中文字幕，也可以勾选「中文」和「英文」生成双语字幕。切换语言后立即保存，重新打开窗口恢复队列时沿用选择。
- **自动匹配与手动选轨**。优先使用同名外挂字幕，其次读取视频内的文本字幕，最后才识别语音。点击「指定原文字幕」选择外挂文件，点击右侧箭头切换轨道或改用语音识别。暂不支持 PGS 等图片字幕的 OCR。
- **命令行批处理**。用 `submint tracks video.mkv` 查看轨道，使用 `--subtitle-track` 指定流序号。用 `--languages zh` 输出纯中文，用 `--languages zh,en` 输出中英双语。

升级前请关闭旧窗口，下载后对照 `SHA256SUMS` 校验。安装需要联网，模型单独下载。Windows 安装程序未签名，macOS 应用未经公证。旧版设置和队列不会自动迁移，已有模型可重新导入。翻译和校对可能会向所选 AI 服务发送字幕并消耗额度。
