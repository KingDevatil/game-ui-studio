# 游戏 UI 工作台

Antigravity 插件 ID 为 `game-ui-studio`。工作流入口为 [game-ui-studio](skills/game-ui-studio/SKILL.md)，支持从设计案、参考图、素材或已有原型进入工作流。

- [生图与拆层](skills/layer-studio/SKILL.md)根据宿主条件选择通道，输出独立素材、坐标记录与预览。
- [交互原型](skills/interactive-prototype-studio/SKILL.md)使用生成素材，处理布局、状态联动、测试面板与实际交互。
- [参考图回归](skills/ui-reference-regression/SKILL.md)量测目标、核对回贴合成图与原型运行图并报告差异。

回贴须执行参考图回归。调整回贴后点「导出原型制作包」。按[交接模板](skills/interactive-prototype-studio/references/handoff.md)确认新版预览与交互，再使用该版预览验收。

插件内已包含三项技能。按需使用 Python、Pillow、NumPy 与浏览器等能力，具体以各阶段说明为准。
