# Game UI Studio · 游戏 UI 工作台

从参考图与设计案出发，制作游戏 UI 素材、可交互原型与对照验收报告。

- [Codex 插件](plugins/codex/game-ui-studio) 和 [Antigravity 插件](plugins/antigravity/game-ui-studio) 各自包含工作流入口与三个核心 Skill。
- [layer-studio](skills/layer-studio) 负责素材拆层与制作，[interactive-prototype-studio](skills/interactive-prototype-studio) 负责原型制作，[ui-reference-regression](skills/ui-reference-regression) 负责视觉验收。
- [同步维护工具](tools/game-ui-studio-sync/使用说明.md) 支持差异预览、本地构建、备份与回退。

## 本地使用

下载或克隆本仓库，使用 Python 3.10+。将 skills 下的三项目录复制到当前用户的 ~/.codex/skills/，再运行 tools/game-ui-studio-sync/一键更新.cmd。已有同名技能时先保存修改。重新打开宿主会话以加载更新。
