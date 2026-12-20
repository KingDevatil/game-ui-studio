# Game UI Studio · 游戏 UI 工作台

从参考图与设计案出发，制作游戏 UI 素材、可交互原型与对照验收报告。

- [Codex 插件](plugins/codex/game-ui-studio) 和 [Antigravity 插件](plugins/antigravity/game-ui-studio) 各自包含工作流入口与三个核心 Skill。
- [layer-studio](skills/layer-studio) 负责素材拆层与制作，[interactive-prototype-studio](skills/interactive-prototype-studio) 负责原型制作，[ui-reference-regression](skills/ui-reference-regression) 负责视觉验收。
- [同步维护工具](tools/game-ui-studio-sync/使用说明.md) 支持差异预览、本地构建、备份与回退。

## 一站式维护菜单

双击 **[维护菜单.cmd](tools/game-ui-studio-sync/维护菜单.cmd)**，在同一个窗口完成本地同步、GitHub 更新、差异预览、备份回退和自测。选择「工具与检查」可以创建桌面菜单快捷方式。输入 0 返回上级或退出。原有单命令入口保留。

## 从 GitHub 安装或更新

1. 安装 Python 3.10+ 和 GitHub CLI，运行 `gh auth login`，确保账号可读取本仓库。
2. 下载并解压仓库，进入 `tools/game-ui-studio-sync`。双击 **预览GitHub更新.cmd**，检查变动。
3. 双击 **从GitHub更新.cmd**，安装默认分支中的两个插件和两端各三项独立技能。重新打开宿主会话。

远程安装会替换同名目录，请先保存本地修改。可用 **回退上次更新.cmd** 恢复上一批。日常从本机 Codex 技能构建时，继续使用 **一键更新.cmd**。这些操作均不会推送到 GitHub。

## 离线使用

下载或克隆本仓库，使用 Python 3.10+。将 skills 下的三项目录复制到当前用户的 ~/.codex/skills/，再运行 tools/game-ui-studio-sync/一键更新.cmd。已有同名技能时先保存修改。重新打开宿主会话以加载更新。
