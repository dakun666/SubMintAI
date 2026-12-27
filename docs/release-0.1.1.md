## SubMintAI 0.1.1

**Install CLI + Skill** in the desktop app sets up the `submint` command and the Codex Skill for your user account. Select Claude Code from the arrow menu instead if you prefer. Restart your terminal and agent after installation. Run `submint --version` to verify.

- The Skill calls the local CLI directly. The MCP server and `submint mcp` command have been removed. Remove any previous SubMintAI MCP entry from your agent configuration.
- The combined installer backs up existing PATH settings before changing them and preserves customized launchers and Skills. For the Skill alone, use `submint skill install`.
- The agent uses its existing permissions. Only authorize external translation when you intend to send subtitle text to the selected AI provider.

| Platform | Download | Setup |
| --- | --- | --- |
| Windows x64 | `SubMintAI-0.1.1-windows-x64.exe` | Run Setup and open SubMintAI from Start. |
| Apple silicon | `SubMintAI-0.1.1-macos-arm64.dmg` | Drag the app into Applications and open it. |
| Intel Mac | `SubMintAI-0.1.1-macos-x64.dmg` | Drag the app into Applications and open it. |
| Linux x86-64 | `SubMintAI-0.1.1-linux-x86_64.tar.gz` | Extract and run `bash install.sh`, then `.submint/bin/submint gui`. |

Verify downloads against `SHA256SUMS`. Setup requires internet access and includes no model weights. Windows Setup is unsigned and the macOS apps are not notarized. macOS and fresh Linux installations use new directories. Reimport existing models from the old installation if needed. Settings and queues are not migrated automatically.

[English guide](https://github.com/dakun666/SubMintAI/blob/v0.1.1/README.md) · [中文指南](https://github.com/dakun666/SubMintAI/blob/v0.1.1/README.zh-CN.md)

## 中文说明

主窗口点击 **安装 CLI + Skill**，即可为当前用户安装 `submint` 命令和 Codex Skill。也可点右侧箭头选择 Claude Code。安装后重启终端和智能体，用 `submint --version` 验证。

- Skill 直接调用本地 CLI。本版已移除 MCP 服务和 `submint mcp` 命令。曾配置过的用户请移除旧的 SubMintAI MCP 配置。
- 修改 PATH 前会备份已有配置，遇到不同内容的启动脚本或 Skill 不会覆盖。只装 Skill 可用 `submint skill install`。
- 安装需要联网，不附带模型。Windows 安装程序未签名，macOS 应用未经公证。macOS 和新解压的 Linux 安装包按版本分目录，原有模型可从旧目录重新导入，设置和队列不会自动迁移。
